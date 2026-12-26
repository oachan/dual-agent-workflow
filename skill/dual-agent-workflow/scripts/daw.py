#!/usr/bin/env python3
"""daw v3: local coordination layer for two coding agents. GitHub Issues are the source of truth.

Two separate concerns:
  A. Mutual exclusion (implemented): a claim gets a unique token and a monotonically increasing
     fencing number per issue, held under a lease. Every write by the holder must present the token;
     queued GitHub writes carry the fence and are dropped if a newer claim exists. Leases expire
     lazily (no daemon). Same machine: SQLite BEGIN IMMEDIATE. Cross-machine: not implemented
     (see protocol.md, "Git ref compare-and-swap").
  B. Human-only arbitration (not implemented in v1): without a separate agent identity on GitHub,
     status:needs-human is enforced by daw for daw commands only; anyone using the human's GitHub
     account can still remove the label. See protocol.md.

GitHub writes go through an outbox. Before each write group, daw re-reads the issue and quarantines
the group if GitHub has moved on (closed, reassigned, needs-human). Standard library + `gh` CLI only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import re
import shlex
import sqlite3
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

L_CLAIMED, L_REVIEW, L_BLOCKED, L_HUMAN = "status:claimed", "status:review", "status:blocked", "status:needs-human"
STATUS_LABELS = (L_HUMAN, L_CLAIMED, L_REVIEW, L_BLOCKED)
LABEL_TEXT = {L_HUMAN: "等人決定", L_CLAIMED: "進行中", L_REVIEW: "待 review", L_BLOCKED: "卡住"}
MAX_ROUNDS = 2
ROUND_MARK = re.compile(r"<!-- daw:review-changes round=(\d+) -->")
R_APPROVED, R_CHANGES = "review:approved", "review:changes-requested"
OP_MARK = "<!-- daw-op:{} -->"


class Fail(Exception):
    """A rule was violated; exit code 1."""


class Offline(Exception):
    """GitHub could not be reached (network, timeout, 5xx, 429)."""


class ApiError(Exception):
    """GitHub answered with a 4xx that retrying will not fix."""

    def __init__(self, status: int, msg: str):
        super().__init__(f"HTTP {status}: {msg}")
        self.status = status


# ---------- helpers ----------

def now() -> int:
    v = os.environ.get("DAW_NOW")
    return int(v) if v else int(time.time())


def fmt(ts) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else "—"


def duration(text: str) -> int:
    m = re.fullmatch(r"(\d+)\s*([mhd])", text.strip())
    if not m:
        raise Fail(f"時間長度格式要像 90m、24h、2d：{text}")
    return int(m.group(1)) * {"m": 60, "h": 3600, "d": 86400}[m.group(2)]


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        raise Fail("這裡不是 git repo（或找不到 git）。請在專案或它的 worktree 裡執行。")


def main_worktree() -> Path:
    common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
    return common.parent if common.name == ".git" else common


def state_dir(main: Path) -> Path:
    root = Path(os.environ.get("DAW_HOME", Path.home() / ".local/state/dual-agent-workflow"))
    return root / f"{main.name}-{hashlib.sha1(str(main).encode()).hexdigest()[:8]}"


def split(text) -> list:
    return [p.strip() for p in re.split(r"[,，]", text or "") if p.strip()]


def norm_path(p: str) -> tuple:
    """Repo-relative path as case-folded components. () means the whole repo."""
    raw = p.strip().replace("\\", "/")
    if raw.startswith("/"):
        raise Fail(f"範圍要用 repo 內的相對路徑：{p}")
    n = posixpath.normpath(raw)
    if n == ".":
        return ()
    if n == ".." or n.startswith("../"):
        raise Fail(f"範圍不能超出 repo：{p}")
    return tuple(c.casefold() for c in n.split("/"))


def overlaps(a: str, b: str) -> bool:
    x, y = norm_path(a), norm_path(b)
    k = min(len(x), len(y))
    return x[:k] == y[:k]


# ---------- GitHub ----------

class GitHub:
    def __init__(self, repo: str):
        self.repo = repo

    def call(self, method: str, path: str, body=None, ok_404=False):
        cmd = [*shlex.split(os.environ.get("DAW_GH", "gh")), "api", "--method", method, path]
        env = dict(os.environ)
        if os.environ.get("DAW_GH_TOKEN"):
            env["GH_TOKEN"] = os.environ["DAW_GH_TOKEN"]
        if body is not None:
            cmd += ["--input", "-"]
        try:
            r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None,
                               capture_output=True, text=True, env=env, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Offline(str(e))
        if r.returncode != 0:
            m = re.search(r"HTTP (\d{3})", r.stderr)
            status = int(m.group(1)) if m else None
            if status is None or status >= 500 or status == 429:
                raise Offline(r.stderr.strip()[:200] or "gh api failed")
            if status == 404 and ok_404:
                return None
            raise ApiError(status, r.stderr.strip()[:200])
        return json.loads(r.stdout) if r.stdout.strip() else None

    def r(self, sub: str) -> str:
        return f"repos/{self.repo}/{sub}"

    def pages(self, sub: str) -> list:
        out, page = [], 1
        sep = "&" if "?" in sub else "?"
        while True:
            batch = self.call("GET", self.r(f"{sub}{sep}per_page=100&page={page}")) or []
            out += batch
            if len(batch) < 100:
                return out
            page += 1

    def issues(self) -> list:
        return [i for i in self.pages("issues?state=all") if "pull_request" not in i]

    def issue(self, n: int) -> dict:
        return self.call("GET", self.r(f"issues/{n}"))

    def blocked_by(self, n: int) -> list:
        return self.pages(f"issues/{n}/dependencies/blocked_by")

    def comments(self, n: int) -> list:
        return self.pages(f"issues/{n}/comments")

    def apply(self, op: str, n, p: dict, op_id: str):
        if op == "add_labels":
            return self.call("POST", self.r(f"issues/{n}/labels"), {"labels": p["labels"]})
        if op == "remove_label":
            try:
                return self.call("DELETE", self.r(f"issues/{n}/labels/{quote(p['label'], safe='')}"))
            except ApiError as e:
                if e.status == 404 and "Label does not exist" in str(e):
                    return None  # already absent
                raise
        if op == "comment":
            return self.call("POST", self.r(f"issues/{n}/comments"), {"body": p["body"] + "\n" + OP_MARK.format(op_id)})
        if op == "close":
            return self.call("PATCH", self.r(f"issues/{n}"), {"state": "closed", "state_reason": p["reason"]})
        if op == "create":
            return self.call("POST", self.r("issues"),
                             {"title": p["title"], "body": p["body"] + "\n" + OP_MARK.format(op_id), "labels": p["labels"]})
        raise ValueError(op)

    def already_applied(self, op: str, n, op_id: str):
        """For non-idempotent ops interrupted mid-send: find the result by its marker."""
        mark = OP_MARK.format(op_id)
        if op == "create":
            for i in self.issues():
                if mark in (i.get("body") or ""):
                    return i
        if op == "comment":
            for c in self.comments(n):
                if mark in (c.get("body") or ""):
                    return c
        return None


def owners_of(labels) -> set:
    return {l[len("agent:"):] for l in labels if l.startswith("agent:")}


# ---------- local state ----------

class Board:
    def __init__(self, must_exist: bool = True):
        self.main = main_worktree()
        self.dir = state_dir(self.main)
        self.db_path = self.dir / "coord.sqlite3"
        if must_exist and not self.db_path.exists():
            raise Fail(f"這個專案還沒初始化，先執行 daw init。（狀態檔位置：{self.db_path}）")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.db_path, timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA busy_timeout=30000")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS issues(number INTEGER PRIMARY KEY, title TEXT, state TEXT,
          labels TEXT NOT NULL DEFAULT '[]', blocked_by TEXT NOT NULL DEFAULT '[]',
          review_round INTEGER NOT NULL DEFAULT 0, updated_at TEXT, fetched_at INTEGER);
        CREATE TABLE IF NOT EXISTS locks(number INTEGER PRIMARY KEY, holder TEXT NOT NULL, token TEXT NOT NULL,
          fence INTEGER NOT NULL, lease_until INTEGER NOT NULL, scope TEXT NOT NULL, claimed_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS fences(number INTEGER PRIMARY KEY, last INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS eligible(number INTEGER PRIMARY KEY, released_by TEXT NOT NULL, at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS human_locks(number INTEGER PRIMARY KEY, since INTEGER, reason TEXT);
        CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY AUTOINCREMENT, number INTEGER NOT NULL,
          requester TEXT NOT NULL, reviewer TEXT NOT NULL, pr INTEGER, status TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, op_id TEXT NOT NULL, intent TEXT NOT NULL,
          kind TEXT NOT NULL, actor TEXT, op TEXT NOT NULL, number INTEGER, payload TEXT NOT NULL, fence INTEGER,
          expect_owner TEXT, created_at INTEGER, state TEXT NOT NULL DEFAULT 'pending', error TEXT);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, actor TEXT,
          number INTEGER, kind TEXT, to_actor TEXT, message TEXT, read_at INTEGER);
        """)
        self._intent = None

    # --- meta & roles ---
    def meta(self, key, default=None):
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_meta(self, key, value):
        self.db.execute("INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))

    @property
    def main_agent(self): return self.meta("main")
    @property
    def support(self): return self.meta("support")
    @property
    def human(self): return self.meta("human")

    def other(self, who): return self.support if who == self.main_agent else self.main_agent

    def gh(self) -> GitHub:
        return GitHub(self.meta("repo"))

    def actor(self, given) -> str:
        who = given or os.environ.get("DAW_AS")
        if not who:
            raise Fail("請用 --as 指定你是誰（或設定環境變數 DAW_AS）。")
        if who not in (self.main_agent, self.support):
            raise Fail(f"daw 只給 agent 用（{self.main_agent}、{self.support}）。{self.human} 請直接在 GitHub 上操作。")
        return who

    def log(self, actor, kind, number=None, msg="", to=None):
        self.db.execute("INSERT INTO events(ts,actor,number,kind,to_actor,message) VALUES(?,?,?,?,?,?)",
                        (now(), actor, number, kind, to, msg))

    def issue(self, n: int):
        row = self.db.execute("SELECT * FROM issues WHERE number=?", (n,)).fetchone()
        if not row:
            raise Fail(f"本地沒有 #{n} 的資料，先執行 daw sync（需要能連 GitHub）。")
        return row

    def labels(self, n: int) -> list:
        return json.loads(self.issue(n)["labels"])

    def human_locked(self, n: int) -> bool:
        return L_HUMAN in self.labels(n) or bool(self.db.execute("SELECT 1 FROM human_locks WHERE number=?", (n,)).fetchone())

    # --- outbox ---
    def begin_intent(self, kind: str, actor: str = "daw"):
        self._intent = (uuid.uuid4().hex, kind, actor)

    def enqueue(self, op, n, fence=None, expect_owner=None, **payload):
        intent, kind, actor = self._intent or (uuid.uuid4().hex, op, "daw")
        self.db.execute("INSERT INTO outbox(op_id,intent,kind,actor,op,number,payload,fence,expect_owner,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (uuid.uuid4().hex, intent, kind, actor, op, n, json.dumps(payload, ensure_ascii=False), fence, expect_owner, now()))
        if n is not None and op in ("add_labels", "remove_label", "close"):  # optimistic local view
            row = self.db.execute("SELECT labels FROM issues WHERE number=?", (n,)).fetchone()
            if row:
                labels = set(json.loads(row["labels"]))
                if op == "add_labels":
                    labels |= set(payload["labels"])
                elif op == "remove_label":
                    labels.discard(payload["label"])
                self.db.execute("UPDATE issues SET labels=? WHERE number=?", (json.dumps(sorted(labels)), n))
                if op == "close":
                    self.db.execute("UPDATE issues SET state='closed' WHERE number=?", (n,))

    def pending(self, n: int, fence=None) -> bool:
        q = "SELECT 1 FROM outbox WHERE number=? AND state IN ('pending','sending')"
        args = [n]
        if fence is not None:
            q += " AND fence=?"; args.append(fence)
        return bool(self.db.execute(q, args).fetchone())

    def quarantine_issue_ops(self, n: int, why: str, keep_kinds=("escalate", "note")):
        rows = self.db.execute("SELECT DISTINCT intent, kind FROM outbox WHERE number=? AND state='pending'", (n,)).fetchall()
        for r in rows:
            if r["kind"] not in keep_kinds:
                self.db.execute("UPDATE outbox SET state='quarantined', error=? WHERE intent=? AND state='pending'", (why, r["intent"]))

    # --- locks ---
    def lock(self, n: int):
        return self.db.execute("SELECT * FROM locks WHERE number=?", (n,)).fetchone()

    def revoke(self, lock, by: str, why: str, notify=True):
        """Remove exactly this lock (by token), never a newer one."""
        cur = self.db.execute("DELETE FROM locks WHERE number=? AND token=?", (lock["number"], lock["token"]))
        if cur.rowcount:
            self.log(by, "lock_revoked", lock["number"], why, to=lock["holder"] if notify else None)
        return bool(cur.rowcount)

    def sweep(self) -> list:
        rows = self.db.execute("SELECT * FROM locks WHERE lease_until < ?", (now(),)).fetchall()
        for lock in rows:
            if self.revoke(lock, "daw", f"{lock['holder']} 的 lease 在 {fmt(lock['lease_until'])} 到期，鎖已釋放。"):
                if lock["holder"] == self.support:
                    self.db.execute("INSERT OR REPLACE INTO eligible VALUES(?,?,?)", (lock["number"], lock["holder"], now()))
                self.begin_intent("expire")
                self.enqueue("remove_label", lock["number"], fence=lock["fence"], label=L_CLAIMED)
                self.enqueue("comment", lock["number"], fence=lock["fence"],
                             body=f"daw：{lock['holder']} 的認領（fence {lock['fence']}）lease 在 {fmt(lock['lease_until'])} 到期，已釋放。")
        return [r["number"] for r in rows]


def txn(b: Board, fn, *args):
    b.db.execute("BEGIN IMMEDIATE")
    try:
        out = fn(*args)
        b.db.execute("COMMIT")
        return out
    except BaseException:
        b.db.execute("ROLLBACK")
        raise


def swept(must_exist=True) -> Board:
    b = Board(must_exist)
    if must_exist:
        for n in txn(b, b.sweep):
            print(f"提示：#{n} 的 lease 已到期，已釋放。")
    return b


# ---------- sync ----------

def take_flusher(b: Board, me: str) -> bool:
    def go():
        holder, until = b.meta("flusher"), int(b.meta("flusher_until", "0"))
        if holder and holder != me and until > now():
            return False
        b.set_meta("flusher", me); b.set_meta("flusher_until", now() + 120)
        return True
    return txn(b, go)


def drop_flusher(b: Board, me: str):
    def go():
        if b.meta("flusher") == me:
            b.set_meta("flusher_until", 0)
    txn(b, go)


def check_remote(b: Board, gh: GitHub, rows) -> str | None:
    """Return a reason to quarantine this intent, or None if GitHub still agrees."""
    first = rows[0]
    n, kind = first["number"], first["kind"]
    if n is None:
        return None
    if first["fence"] is not None:
        last = b.db.execute("SELECT last FROM fences WHERE number=?", (n,)).fetchone()
        if last and first["fence"] < last["last"]:
            return f"這組寫入屬於較舊的認領（fence {first['fence']}，最新 {last['last']}）"
    issue = gh.issue(n)
    labels = {l["name"] for l in issue.get("labels", [])}
    if issue["state"] == "closed" and kind not in ("note", "pr_note", "review"):
        return "GitHub 上這張卡已關閉"
    if L_HUMAN in labels and kind not in ("escalate", "note", "needs_accept", "review_escalate", "review_round", "pr_note", "review"):
        return "GitHub 上這張卡在等人決定"
    if first["expect_owner"]:
        owners = owners_of(labels)
        expected = set(json.loads(first["expect_owner"]))
        if owners != expected:
            return f"GitHub 上的負責人是 {', '.join(sorted(owners)) or '無'}，不是預期的 {', '.join(sorted(expected))}"
    return None


def flush(b: Board) -> tuple:
    gh, me, sent, bad = b.gh(), uuid.uuid4().hex, 0, 0
    if not take_flusher(b, me):
        return (0, 0)
    try:
        while True:
            first = b.db.execute("SELECT * FROM outbox WHERE state IN ('pending','sending') ORDER BY id LIMIT 1").fetchone()
            if not first:
                break
            rows = b.db.execute("SELECT * FROM outbox WHERE intent=? AND state IN ('pending','sending') ORDER BY id",
                                (first["intent"],)).fetchall()
            why = check_remote(b, gh, rows)
            if why:
                def q():
                    b.db.execute("UPDATE outbox SET state='quarantined', error=? WHERE intent=? AND state IN ('pending','sending')",
                                 (why, first["intent"]))
                    if first["kind"] == "claim":
                        lock = b.lock(first["number"])
                        if lock and lock["fence"] == first["fence"]:
                            b.revoke(lock, "daw", f"認領沒有送到 GitHub：{why}。")
                    else:
                        b.log("daw", "quarantined", first["number"], f"{first['kind']} 沒有送出：{why}。",
                              to=first["actor"] if first["actor"] in (b.main_agent, b.support) else None)
                txn(b, q)
                print(f"注意：#{first['number']} 的 {first['kind']} 沒有送到 GitHub：{why}。")
                bad += 1
                continue
            for row in rows:
                if row["state"] == "sending" and gh.already_applied(row["op"], row["number"], row["op_id"]):
                    txn(b, lambda: b.db.execute("UPDATE outbox SET state='done' WHERE id=?", (row["id"],)))
                    continue
                txn(b, lambda: b.db.execute("UPDATE outbox SET state='sending' WHERE id=?", (row["id"],)))
                try:
                    res = gh.apply(row["op"], row["number"], json.loads(row["payload"]), row["op_id"])
                except ApiError as e:
                    def fail():
                        b.db.execute("UPDATE outbox SET state='failed', error=? WHERE id=?", (str(e), row["id"]))
                        b.db.execute("UPDATE outbox SET state='quarantined', error=? WHERE intent=? AND state='pending'",
                                     (f"同組寫入失敗：{e}", row["intent"]))
                    txn(b, fail)
                    print(f"注意：#{row['number'] or '新卡'} 的 {row['op']} 被 GitHub 拒絕：{e}")
                    bad += 1
                    break
                if os.environ.get("DAW_TEST_CRASH_AFTER_APPLY") == row["op"]:
                    raise SystemExit("test crash")
                txn(b, lambda: b.db.execute("UPDATE outbox SET state='done', error=NULL WHERE id=?", (row["id"],)))
                if row["op"] == "create" and res:
                    print(f"已在 GitHub 建立 #{res['number']}：{res['title']}")
                sent += 1
    finally:
        drop_flusher(b, me)
    return (sent, bad)


def pull(b: Board) -> None:
    gh = b.gh()
    remote = {}
    for i in gh.issues():
        n = i["number"]
        blockers = []
        if i["state"] == "open":
            blockers = [{"number": x["number"], "state": x["state"], "owners": sorted(owners_of(l["name"] for l in x.get("labels", [])))}
                        for x in gh.blocked_by(n)]
        labels = sorted(l["name"] for l in i.get("labels", []))
        cached = b.db.execute("SELECT updated_at, review_round FROM issues WHERE number=?", (n,)).fetchone()
        rounds = cached["review_round"] if cached else 0
        if i["state"] == "open" and owners_of(labels) and (not cached or cached["updated_at"] != i.get("updated_at")):
            found = [int(x) for c in gh.comments(n) for x in ROUND_MARK.findall(c.get("body") or "")]
            rounds = max(found, default=0)
        remote[n] = (i, labels, blockers, rounds)

    def apply():
        for n, (i, labels, blockers, rounds) in remote.items():
            b.db.execute("INSERT INTO issues(number,title,state,labels,blocked_by,review_round,updated_at,fetched_at) VALUES(?,?,?,?,?,?,?,?)"
                         " ON CONFLICT(number) DO UPDATE SET title=excluded.title, state=excluded.state, labels=excluded.labels,"
                         " blocked_by=excluded.blocked_by, review_round=MAX(issues.review_round, excluded.review_round),"
                         " updated_at=excluded.updated_at, fetched_at=excluded.fetched_at",
                         (n, i["title"], i["state"], json.dumps(labels), json.dumps(blockers), rounds, i.get("updated_at"), now()))
            if L_HUMAN in labels:
                b.db.execute("INSERT OR IGNORE INTO human_locks VALUES(?,?,?)", (n, now(), "GitHub 標籤"))
            elif not b.db.execute("SELECT 1 FROM outbox WHERE number=? AND state IN ('pending','sending') AND kind IN ('escalate','needs_accept','review_escalate')", (n,)).fetchone():
                if b.db.execute("DELETE FROM human_locks WHERE number=?", (n,)).rowcount:
                    b.log("github", "human_decided", n, "GitHub 上的等人決定標籤已移除。")
            owners = owners_of(labels)
            elig = b.db.execute("SELECT * FROM eligible WHERE number=?", (n,)).fetchone()
            if elig and (i["state"] != "open" or owners != {b.support}):
                b.db.execute("DELETE FROM eligible WHERE number=?", (n,))
        for lock in b.db.execute("SELECT * FROM locks").fetchall():
            reconcile(b, lock, remote.get(lock["number"]))
        b.set_meta("last_pull", now())
    txn(b, apply)


def reconcile(b: Board, lock, entry):
    n = lock["number"]
    if entry is None:
        b.log("daw", "missing", n, f"#{n} 不在 GitHub 的 issue 列表裡（可能被轉移、刪除或權限改變），鎖暫時保留，請人確認。",
              to=lock["holder"])
        return
    issue, labels, blockers, _ = entry
    unsent = b.pending(n, lock["fence"])
    reason = None
    if issue["state"] != "open":
        reason = "GitHub 上這張卡已關閉"
    elif L_HUMAN in labels:
        reason = "這張卡在等人決定"
    elif [x for x in blockers if x["state"] == "open"]:
        reason = "GitHub 上這張卡被新的相依擋住"
    elif not unsent:
        owners = owners_of(labels)
        if owners != {lock["holder"]}:
            reason = f"GitHub 上的負責人是 {', '.join(sorted(owners)) or '無'}"
        elif L_CLAIMED not in labels:
            reason = "GitHub 上的進行中標籤被移除"
    if reason:
        b.revoke(lock, "github", f"{reason}，鎖已釋放，請停止這張卡的工作。")


def try_sync(b: Board, quiet=True) -> bool:
    try:
        sent, bad = flush(b)
        pull(b)
        if not quiet:
            print(f"已同步 GitHub（送出 {sent} 筆，{bad} 組沒有送出）。")
        return True
    except Offline as e:
        pending = b.db.execute("SELECT COUNT(*) FROM outbox WHERE state IN ('pending','sending')").fetchone()[0]
        print(f"提示：連不上 GitHub，{pending} 筆變更排隊中，之後 daw sync 會送出。（{str(e)[:80]}）")
        return False


def command(sync_after=True):
    def deco(fn):
        def wrapper(args):
            b = swept(must_exist=fn.__name__ != "cmd_init")
            result = txn(b, fn, b, args)
            online = None
            if sync_after and not getattr(args, "offline", False):
                online = try_sync(b)
            post = getattr(wrapper, "post", None)
            if post:
                post(b, args, result, online)
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco


# ---------- commands ----------

@command(sync_after=False)
def cmd_init(b: Board, a):
    if b.meta("repo"):
        raise Fail(f"已經初始化過了：{b.db_path}")
    if len({a.main, a.support, a.human}) != 3:
        raise Fail("主線、支線、人三個名字要不一樣。")
    for k, v in (("repo", a.repo), ("main", a.main), ("support", a.support), ("human", a.human),
                 ("lease", duration(a.lease)), ("project", b.main)):
        b.set_meta(k, v)
    print(f"已初始化。狀態檔：{b.db_path}\nGitHub repo：{a.repo}")
    print("請在 GitHub 建立這些 labels：" + "、".join([*STATUS_LABELS, f"agent:{a.main}", f"agent:{a.support}"]))
    print("接著由能連網的一方執行 daw sync，讓本機有 issue 資料。")


def cmd_sync(a):
    b = swept()
    if not try_sync(b, quiet=False):
        raise Fail("同步沒有完成。")


def open_blockers(row) -> list:
    return [x for x in json.loads(row["blocked_by"]) if x["state"] == "open"]


@command()
def cmd_claim(b: Board, a):
    who = b.actor(a.as_)
    n = a.number
    row = b.issue(n)
    labels = json.loads(row["labels"])
    if row["state"] != "open":
        raise Fail(f"#{n} 已關閉。")
    if b.human_locked(n):
        raise Fail(f"#{n} 在等 {b.human} 決定，agent 不能認領。")
    if L_BLOCKED in labels:
        raise Fail(f"#{n} 標成卡住（{L_BLOCKED}）。解除後（在 GitHub 移除這個標籤）才能認領。")
    if b.lock(n):
        raise Fail(f"#{n} 已經被認領。")
    owners = owners_of(labels)
    takeover = False
    if len(owners) > 1:
        raise Fail(f"#{n} 有多個負責人標籤（{', '.join(sorted(owners))}），請 {b.human} 在 GitHub 上整理。")
    owner = next(iter(owners), None)
    if owner not in (None, who):
        if who == b.main_agent and owner == b.support and b.db.execute("SELECT 1 FROM eligible WHERE number=?", (n,)).fetchone():
            takeover = True
        else:
            raise Fail(f"#{n} 的負責人是 {owner}。只有支線的卡在 lease 到期或被支線釋放後，主線才能接手。")
    blockers = open_blockers(row)
    if blockers:
        bad = [x for x in blockers if who == b.main_agent and b.support in x["owners"]]
        hint = "（主線被支線的卡擋住，違反「主線不依賴支線」；請 daw escalate 讓人決定。）" if bad else ""
        raise Fail(f"#{n} 被 {', '.join('#' + str(x['number']) for x in blockers)} 擋住，還不能認領。{hint}")
    scope = split(a.scope)
    if not scope:
        raise Fail("認領時要寫範圍（--scope 路徑，整個 repo 用 .），才能檢查衝突。")
    for s in scope:
        norm_path(s)
    for other in b.db.execute("SELECT * FROM locks"):
        hits = [f"{x} ↔ {y}" for x in scope for y in json.loads(other["scope"]) if overlaps(x, y)]
        if hits:
            raise Fail(f"範圍和 #{other['number']}（{other['holder']}，lease 到 {fmt(other['lease_until'])}）重疊：{'；'.join(hits)}。"
                       "可以改做別張卡，或請人改派。")
    fence = (b.db.execute("SELECT last FROM fences WHERE number=?", (n,)).fetchone() or {"last": 0})["last"] + 1
    b.db.execute("INSERT INTO fences VALUES(?,?) ON CONFLICT(number) DO UPDATE SET last=excluded.last", (n, fence))
    token = f"{who}-{n}-{fence}-{uuid.uuid4().hex[:8]}"
    until = now() + int(b.meta("lease"))
    b.db.execute("INSERT INTO locks VALUES(?,?,?,?,?,?,?)", (n, who, token, fence, until, json.dumps(scope), now()))
    b.db.execute("DELETE FROM eligible WHERE number=?", (n,))
    b.begin_intent("claim", who)
    expect = json.dumps([owner] if owner else [])
    if takeover:
        b.enqueue("remove_label", n, fence=fence, expect_owner=expect, label=f"agent:{b.support}")
        expect = None
    b.enqueue("add_labels", n, fence=fence, expect_owner=expect, labels=[L_CLAIMED, f"agent:{who}"])
    b.enqueue("comment", n, fence=fence, body=f"daw：{who} {'接手' if takeover else '認領'}（fence {fence}），範圍 {', '.join(scope)}，lease 到 {fmt(until)}。")
    b.log(who, "takeover" if takeover else "claim", n)
    return {"n": n, "token": token, "fence": fence, "until": until, "takeover": takeover}


def _claim_post(b: Board, a, r, online):
    lock = b.lock(r["n"])
    if not lock or lock["token"] != r["token"]:
        raise Fail(f"#{r['n']} 的認領在同步時被撤銷（見 daw inbox），請不要開始這張卡。")
    state = "GitHub 已確認" if online and not b.pending(r["n"], r["fence"]) else "GitHub 尚未確認（排隊中）"
    print(f"{'已接手' if r['takeover'] else '已認領'} #{r['n']}，lease 到 {fmt(r['until'])}，{state}。")
    print(f"認領代號：{r['token']}")
    print("之後 heartbeat、release、submit、complete、block 都要加 --token 這個代號；請記在你的工作筆記裡。")


cmd_claim.post = _claim_post


def _held(b: Board, n: int, who: str, token):
    if not token:
        raise Fail("要加 --token（認領時拿到的代號）。")
    lock = b.lock(n)
    if not lock or lock["token"] != token or lock["holder"] != who:
        raise Fail(f"#{n} 不是由這個認領代號持有。可能 lease 已到期、被接手或被撤銷；請停止這張卡的工作並看 daw inbox。")
    if b.human_locked(n):
        raise Fail(f"#{n} 在等 {b.human} 決定。")
    return lock


@command()
def cmd_heartbeat(b: Board, a):
    who = b.actor(a.as_)
    lock = _held(b, a.number, who, a.token)
    until = now() + int(b.meta("lease"))
    b.db.execute("UPDATE locks SET lease_until=? WHERE number=? AND token=?", (until, a.number, lock["token"]))
    print(f"#{a.number} lease 延長到 {fmt(until)}。")


@command()
def cmd_release(b: Board, a):
    who = b.actor(a.as_)
    lock = _held(b, a.number, who, a.token)
    to = a.to or b.other(who)
    b.revoke(lock, who, "自願釋放", notify=False)
    if who == b.support:
        b.db.execute("INSERT OR REPLACE INTO eligible VALUES(?,?,?)", (a.number, who, now()))
    b.begin_intent("release", who)
    b.enqueue("remove_label", a.number, fence=lock["fence"], expect_owner=json.dumps([who]), label=L_CLAIMED)
    b.enqueue("comment", a.number, fence=lock["fence"], body=f"daw：{who} 釋放這張卡（fence {lock['fence']}）。交接給 {to}：{a.note}")
    b.log(who, "handoff", a.number, a.note, to=to)
    print(f"已釋放 #{a.number}，交接已留給 {to}。")


@command()
def cmd_complete(b: Board, a):
    who = b.actor(a.as_)
    lock = _held(b, a.number, who, a.token)
    b.revoke(lock, who, "完成", notify=False)
    if a.needs_accept:
        b.begin_intent("needs_accept", who)
        b.db.execute("INSERT OR IGNORE INTO human_locks VALUES(?,?,?)", (a.number, now(), "請人驗收"))
        b.enqueue("remove_label", a.number, fence=lock["fence"], expect_owner=json.dumps([who]), label=L_CLAIMED)
        b.enqueue("add_labels", a.number, fence=lock["fence"], labels=[L_HUMAN])
        b.enqueue("comment", a.number, fence=lock["fence"], body=f"daw：{who} 已完成，請 @{b.human} 驗收。{a.note or ''}")
    else:
        b.begin_intent("complete", who)
        b.enqueue("remove_label", a.number, fence=lock["fence"], expect_owner=json.dumps([who]), label=L_CLAIMED)
        b.enqueue("remove_label", a.number, fence=lock["fence"], label=L_REVIEW)
        b.enqueue("comment", a.number, fence=lock["fence"], body=f"daw：{who} 已完成（fence {lock['fence']}）。{a.note or ''}")
        b.enqueue("close", a.number, fence=lock["fence"], reason="completed")
    print(f"#{a.number} {'已交給人驗收' if a.needs_accept else '已完成，會關閉 issue'}。")


@command()
def cmd_submit(b: Board, a):
    """The developer opened a PR: release the lock, mark the issue for review, keep working on other cards."""
    who = b.actor(a.as_)
    lock = _held(b, a.number, who, a.token)
    reviewer = b.other(who)
    b.revoke(lock, who, f"已開 PR #{a.pr} 送審", notify=False)
    b.db.execute("UPDATE reviews SET status='superseded' WHERE number=? AND status='open'", (a.number,))
    b.db.execute("INSERT INTO reviews(number,requester,reviewer,pr,status) VALUES(?,?,?,?,'open')", (a.number, who, reviewer, a.pr))
    b.begin_intent("submit", who)
    b.enqueue("remove_label", a.number, fence=lock["fence"], expect_owner=json.dumps([who]), label=L_CLAIMED)
    b.enqueue("add_labels", a.number, fence=lock["fence"], labels=[L_REVIEW])
    b.enqueue("comment", a.number, fence=lock["fence"], body=f"daw：{who} 已開 PR #{a.pr}，請 {reviewer} 在 PR 上 review。{a.note or ''}")
    b.begin_intent("pr_note", who)
    b.enqueue("remove_label", a.pr, label=R_APPROVED)
    b.enqueue("remove_label", a.pr, label=R_CHANGES)
    b.enqueue("comment", a.pr, body=f"daw：{who} 送審（issue #{a.number}），請 {reviewer} review。合併由 @{b.human} 決定。")
    b.log(who, "submit", a.number, f"PR #{a.pr}", to=reviewer)
    print(f"已送審 #{a.number}（PR #{a.pr}），鎖已釋放，可以接下一張卡。{reviewer} 要求修改時，重新認領這張卡，在同一個分支與 PR 上修正。")


def rounds_of(b: Board, n: int) -> int:
    k = b.db.execute("SELECT review_round FROM issues WHERE number=?", (n,)).fetchone()["review_round"] or 0
    for r in b.db.execute("SELECT payload FROM outbox WHERE number=? AND op='comment' AND state IN ('pending','sending')", (n,)):
        k = max([k, *[int(x) for x in ROUND_MARK.findall(json.loads(r["payload"])["body"])]])
    return k


@command()
def cmd_review(b: Board, a):
    who = b.actor(a.as_)
    b.issue(a.number)
    req = b.db.execute("SELECT * FROM reviews WHERE number=? AND status='open' ORDER BY id DESC LIMIT 1", (a.number,)).fetchone()
    if not req:
        raise Fail(f"#{a.number} 沒有待審的 PR（開發者要先 daw submit）。想給意見請用 daw note，或開一張新卡。")
    if req["requester"] == who:
        raise Fail("不能 review 自己送審的 PR。")
    if b.human_locked(a.number):
        raise Fail(f"#{a.number} 在等 {b.human} 決定，請改用 daw note 補充意見。")
    pr = req["pr"]
    if a.verdict == "approve":
        b.db.execute("UPDATE reviews SET status='approved' WHERE id=?", (req["id"],))
        b.begin_intent("review", who)
        b.enqueue("remove_label", pr, label=R_CHANGES)
        b.enqueue("add_labels", pr, labels=[R_APPROVED])
        b.enqueue("comment", pr, body=f"daw：{who} review 通過（以標籤代替 GitHub 正式 Approve）。等 @{b.human} 決定是否合併。{a.note or ''}")
        b.log(who, "review_approve", a.number, a.note or "", to=req["requester"])
        print(f"已標記 PR #{pr} 通過，等 {b.human} 合併。")
        return
    if not a.note:
        raise Fail("要求修改時請用 --note 寫清楚問題與驗收方式（逐行意見可以直接留在 PR 上）。")
    b.db.execute("UPDATE reviews SET status='changes' WHERE id=?", (req["id"],))
    k = rounds_of(b, a.number) + 1
    b.begin_intent("review", who)
    b.enqueue("remove_label", pr, label=R_APPROVED)
    b.enqueue("add_labels", pr, labels=[R_CHANGES])
    b.enqueue("comment", pr, body=f"daw：{who} 要求修改（第 {k}/{MAX_ROUNDS} 輪）：{a.note}")
    b.begin_intent("review_round", who)
    b.enqueue("comment", a.number, body=f"daw：PR #{pr} 第 {k}/{MAX_ROUNDS} 輪要求修改。\n<!-- daw:review-changes round={k} -->")
    if k > MAX_ROUNDS:
        escalate(b, who, a.number, f"PR #{pr} 已退回 {MAX_ROUNDS} 輪仍有意見：{a.note}", kind="review_escalate")
        print(f"PR #{pr} 修正已超過 {MAX_ROUNDS} 輪，#{a.number} 交給 {b.human} 決定。")
        return
    b.begin_intent("review_return", who)
    b.enqueue("remove_label", a.number, label=L_REVIEW)
    b.log(who, "review_changes", a.number, a.note, to=req["requester"])
    print(f"已在 PR #{pr} 要求修改（第 {k}/{MAX_ROUNDS} 輪）。{req['requester']} 重新認領 #{a.number} 後在同一個 PR 修正。")


def escalate(b: Board, who: str, n: int, reason: str, kind="escalate"):
    lock = b.lock(n)
    if lock:
        b.revoke(lock, who, f"交給 {b.human} 決定：{reason}")
    b.quarantine_issue_ops(n, "這張卡已交給人決定")
    b.db.execute("INSERT OR IGNORE INTO human_locks VALUES(?,?,?)", (n, now(), reason))
    b.begin_intent(kind, who)
    b.enqueue("remove_label", n, label=L_CLAIMED)
    b.enqueue("add_labels", n, labels=[L_HUMAN])
    b.enqueue("comment", n, body=f"daw：{who} 請 @{b.human} 決定：{reason}\n\n決定方式：移除 `{L_HUMAN}` 表示照現況繼續；改 `agent:` 標籤換負責人；關閉表示不做。")
    b.log(who, "escalate", n, reason, to=b.human)


@command()
def cmd_escalate(b: Board, a):
    who = b.actor(a.as_)
    b.issue(a.number)
    escalate(b, who, a.number, a.reason)
    print(f"#{a.number} 已交給 {b.human} 決定。若有人持有，鎖已撤銷並通知對方。")


@command()
def cmd_block(b: Board, a):
    who = b.actor(a.as_)
    lock = _held(b, a.number, who, a.token)
    b.revoke(lock, who, a.reason, notify=False)
    b.begin_intent("block", who)
    b.enqueue("remove_label", a.number, fence=lock["fence"], expect_owner=json.dumps([who]), label=L_CLAIMED)
    b.enqueue("add_labels", a.number, fence=lock["fence"], labels=[L_BLOCKED])
    b.enqueue("comment", a.number, fence=lock["fence"], body=f"daw：{who} 標記卡住：{a.reason}（解除方式：在 GitHub 移除 `{L_BLOCKED}`）")
    print(f"#{a.number} 標成卡住。")


@command()
def cmd_add(b: Board, a):
    who = b.actor(a.as_)
    owner = a.owner or who
    if owner not in (b.main_agent, b.support):
        raise Fail(f"負責人要是 {b.main_agent} 或 {b.support}。指派給人請直接在 GitHub 上建立。")
    b.begin_intent("add", who)
    b.enqueue("create", None, title=a.title, body=(a.body or "") + f"\n\n（由 {who} 透過 daw 建立）", labels=[f"agent:{owner}"])
    print(f"會在 GitHub 建立：{a.title}（負責：{owner}）。相依請在 GitHub 上設定 blocked by。")


@command()
def cmd_note(b: Board, a):
    who = b.actor(a.as_)
    if a.to and not a.number:
        raise Fail("交接給對方時要加 --issue，讓紀錄留在 GitHub 上。")
    if a.number:
        b.issue(a.number)
        b.begin_intent("note", who)
        b.enqueue("comment", a.number, body=f"daw：{who}{' → ' + a.to if a.to else ''}：{a.message}")
    b.log(who, "handoff" if a.to else "note", a.number, a.message, to=a.to)
    print("已記錄。" + (f"{a.to} 下次執行 daw inbox 會看到，GitHub 上也有留言。" if a.to else ""))


@command(sync_after=False)
def cmd_inbox(b: Board, a):
    who = b.actor(a.as_)
    rows = b.db.execute("SELECT * FROM events WHERE to_actor=? AND read_at IS NULL ORDER BY id", (who,)).fetchall()
    if not rows:
        print("沒有新訊息。")
    for r in rows:
        print(f"[{fmt(r['ts'])}] {r['actor']} {('#' + str(r['number'])) if r['number'] else ''} {r['kind']}：{r['message']}")
    if rows and not a.peek:
        b.db.execute("UPDATE events SET read_at=? WHERE to_actor=? AND read_at IS NULL", (now(), who))


def line(b: Board, row) -> str:
    labels = json.loads(row["labels"])
    status = next((LABEL_TEXT[l] for l in STATUS_LABELS if l in labels), "待辦")
    lock = b.lock(row["number"])
    extra = []
    if lock:
        extra.append(f"{lock['holder']} 持有，lease 到 {fmt(lock['lease_until'])}")
    blockers = open_blockers(row)
    if blockers:
        extra.append("被 " + ", ".join("#" + str(x["number"]) for x in blockers) + " 擋住")
    if b.db.execute("SELECT 1 FROM eligible WHERE number=?", (row["number"],)).fetchone() and not lock:
        extra.append("支線已停擺或釋放，主線可接手")
    owner = ", ".join(sorted(owners_of(labels))) or "未指定"
    return f"#{row['number']:<4} {status:<5} {owner:<8} {row['title']}" + (f"  （{'；'.join(extra)}）" if extra else "")


def summary(b: Board) -> str:
    pend = b.db.execute("SELECT COUNT(*) FROM outbox WHERE state IN ('pending','sending')").fetchone()[0]
    bad = b.db.execute("SELECT COUNT(*) FROM outbox WHERE state IN ('quarantined','failed')").fetchone()[0]
    return (f"GitHub：{b.meta('repo')}　最後同步 {fmt(int(b.meta('last_pull', '0')) or None)}　"
            f"排隊 {pend} 筆　沒送出 {bad} 筆（daw outbox 可看）")


def cmd_status(a):
    b = swept()
    if not a.offline:
        try_sync(b)
    print(summary(b))
    rows = b.db.execute("SELECT * FROM issues WHERE state='open' ORDER BY number").fetchall()
    order = lambda r: next((i for i, l in enumerate(STATUS_LABELS) if l in json.loads(r["labels"])), 9)
    for r in sorted(rows, key=lambda r: (order(r), r["number"])):
        if not a.mine or a.mine in owners_of(json.loads(r["labels"])):
            print(line(b, r))
    if not rows:
        print("沒有開著的卡。")


def cmd_waiting(a):
    b = swept()
    if not a.offline:
        try_sync(b)
    rows = [r for r in b.db.execute("SELECT * FROM issues WHERE state='open' ORDER BY number") if b.human_locked(r["number"])]
    print(f"等 {b.human} 決定的卡：{len(rows)} 張（GitHub 上用 label:{L_HUMAN} 篩選即可看到）")
    for r in rows:
        print(f"#{r['number']} {r['title']}")


def cmd_locks(a):
    b = swept()
    rows = b.db.execute("SELECT * FROM locks ORDER BY number").fetchall()
    if not rows:
        print("目前沒有人持有卡。")
    for l in rows:
        print(f"#{l['number']} {l['holder']} fence {l['fence']} lease 到 {fmt(l['lease_until'])} 範圍 {', '.join(json.loads(l['scope']))}")


def cmd_outbox(a):
    b = swept()
    for r in b.db.execute("SELECT * FROM outbox WHERE state<>'done' ORDER BY id"):
        print(f"[{r['state']}] #{r['number'] or '新卡'} {r['kind']}/{r['op']} {r['error'] or ''}")


def cmd_doctor(a):
    b = swept()
    problems = 0
    for r in b.db.execute("SELECT * FROM issues WHERE state='open'"):
        labels = json.loads(r["labels"])
        owners = owners_of(labels)
        if len(owners) > 1:
            print(f"ERROR #{r['number']} 有多個負責人標籤"); problems += 1
        for x in open_blockers(r):
            if b.main_agent in owners and b.support in x["owners"]:
                print(f"ERROR #{r['number']}（主線）被支線的 #{x['number']} 擋住"); problems += 1
        if L_CLAIMED in labels and not b.lock(r["number"]) and not b.pending(r["number"]):
            print(f"WARN  #{r['number']} 在 GitHub 標成進行中，但本地沒有人持有鎖")
        if L_CLAIMED in labels and L_BLOCKED in labels:
            print(f"WARN  #{r['number']} 同時是進行中與卡住")
    locks = b.db.execute("SELECT * FROM locks").fetchall()
    for i, x in enumerate(locks):
        for y in locks[i + 1:]:
            if any(overlaps(p, q) for p in json.loads(x["scope"]) for q in json.loads(y["scope"])):
                print(f"ERROR #{x['number']} 和 #{y['number']} 範圍重疊"); problems += 1
    bad = b.db.execute("SELECT COUNT(*) FROM outbox WHERE state IN ('quarantined','failed')").fetchone()[0]
    print(f"檢查完成：{problems} 個問題，{bad} 筆沒送出的寫入。")
    if problems:
        raise Fail("有問題，見上方。")


def cmd_where(a):
    b = Board(must_exist=False)
    print(f"專案主目錄：{b.main}\n狀態目錄：{b.dir}\n狀態檔：{b.db_path}")


def cmd_backup(a):
    b = swept()
    folder = Path(a.to).expanduser() if a.to else b.dir / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"coord-{datetime.fromtimestamp(now()):%Y%m%d-%H%M%S}.sqlite3"
    out = sqlite3.connect(target)
    b.db.backup(out)
    out.close()
    print(f"已備份到 {target}（任務在 GitHub；這裡只有鎖、排隊中的寫入與交接紀錄）")


def cmd_snapshot(a):
    b = swept()
    print(f"# 看板快照（{summary(b)}，以 GitHub 為準）\n")
    for r in b.db.execute("SELECT * FROM issues WHERE state='open' ORDER BY number"):
        print(f"- {line(b, r)}")


# ---------- argument parsing ----------

def parser():
    p = argparse.ArgumentParser(prog="daw", description="雙 agent 本地協調層 v3（GitHub Issues 為準）")
    sub = p.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, help_):
        s = sub.add_parser(name, help=help_)
        s.set_defaults(fn=fn)
        s.add_argument("--offline", action="store_true", help="不連 GitHub，變更先排隊")
        return s

    def who(s, token=False):
        s.add_argument("--as", dest="as_", help="你的 agent 名字（或設 DAW_AS）")
        if token:
            s.add_argument("--token", default=os.environ.get("DAW_TOKEN"), help="認領代號（或設 DAW_TOKEN）")

    s = cmd("init", cmd_init, "初始化")
    s.add_argument("--repo", required=True, help="owner/name")
    s.add_argument("--human", required=True, help="仲裁者的 GitHub 帳號（v1 只用來 @ 提及）")
    s.add_argument("--main", default="claude"); s.add_argument("--support", default="codex")
    s.add_argument("--lease", default="24h")
    sub.add_parser("sync", help="送出排隊的變更並從 GitHub 拉回").set_defaults(fn=cmd_sync)
    s = cmd("claim", cmd_claim, "認領，取得認領代號"); who(s); s.add_argument("number", type=int); s.add_argument("--scope")
    s = cmd("heartbeat", cmd_heartbeat, "延長 lease"); who(s, True); s.add_argument("number", type=int)
    s = cmd("release", cmd_release, "釋放並交接"); who(s, True); s.add_argument("number", type=int)
    s.add_argument("--note", required=True); s.add_argument("--to")
    s = cmd("complete", cmd_complete, "完成"); who(s, True); s.add_argument("number", type=int); s.add_argument("--note")
    s.add_argument("--needs-accept", action="store_true")
    s = cmd("submit", cmd_submit, "開好 PR 後送審並釋放鎖"); who(s, True); s.add_argument("number", type=int)
    s.add_argument("--pr", type=int, required=True); s.add_argument("--note")
    s = cmd("review", cmd_review, "在送審的 PR 上給結果"); who(s); s.add_argument("number", type=int)
    s.add_argument("verdict", choices=["approve", "changes"]); s.add_argument("--note")
    s = cmd("block", cmd_block, "標記卡住"); who(s, True); s.add_argument("number", type=int); s.add_argument("--reason", required=True)
    s = cmd("escalate", cmd_escalate, "交給人決定"); who(s); s.add_argument("number", type=int); s.add_argument("--reason", required=True)
    s = cmd("add", cmd_add, "在 GitHub 建立卡片"); who(s); s.add_argument("title"); s.add_argument("--owner"); s.add_argument("--body")
    s = cmd("note", cmd_note, "留言或交接"); who(s); s.add_argument("message"); s.add_argument("--issue", dest="number", type=int)
    s.add_argument("--to")
    s = cmd("inbox", cmd_inbox, "讀給我的訊息"); who(s); s.add_argument("--peek", action="store_true")
    s = cmd("status", cmd_status, "看進度"); s.add_argument("--mine")
    cmd("waiting", cmd_waiting, "列出等人決定的卡")
    for name, fn, h in (("locks", cmd_locks, "列出持有中的鎖"), ("outbox", cmd_outbox, "列出還沒送出或被擋下的寫入"),
                        ("doctor", cmd_doctor, "檢查一致性"), ("where", cmd_where, "顯示狀態檔位置"),
                        ("snapshot", cmd_snapshot, "離線看板快照")):
        sub.add_parser(name, help=h).set_defaults(fn=fn)
    s = sub.add_parser("backup", help="備份本地協調資料"); s.set_defaults(fn=cmd_backup); s.add_argument("--to")
    return p


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        args.fn(args)
        return 0
    except Fail as e:
        print(f"錯誤：{e}", file=sys.stderr)
        return 1
    except sqlite3.OperationalError as e:
        print(f"錯誤：資料庫忙碌或無法寫入（{e}）。若是 Codex 沙箱，請確認 INSTALL.md 的 writable_roots 設定。", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
