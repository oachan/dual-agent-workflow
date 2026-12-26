#!/usr/bin/env python3
"""daw: local coordination layer for two coding agents, with GitHub Issues as the source of truth.

GitHub Issues own: what the tasks are, dependencies (blocked_by), status labels, owner labels,
comments, closing, and the human arbiter's decisions.
Local SQLite owns only what GitHub cannot guarantee:
  1. an atomic claim lock (BEGIN IMMEDIATE),
  2. lease expiry, reclaimed lazily at the start of every command (no daemon),
  3. enforcing the human-arbiter lock (status:needs-human can only be cleared by the human's account).
GitHub writes go through an outbox, so an agent without network (e.g. Codex's sandbox) can still
claim; the outbox is flushed by the next `daw sync` that can reach GitHub. On conflict, GitHub wins.
Standard library only, Python 3.9+. GitHub access goes through the `gh` CLI (`gh api`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

L_CLAIMED, L_REVIEW, L_BLOCKED, L_HUMAN = "status:claimed", "status:review", "status:blocked", "status:needs-human"
STATUS_LABELS = (L_HUMAN, L_CLAIMED, L_REVIEW, L_BLOCKED)
LABEL_TEXT = {L_HUMAN: "等人決定", L_CLAIMED: "進行中", L_REVIEW: "待 review", L_BLOCKED: "卡住"}
MAX_ROUNDS = 2


class Fail(Exception):
    """A rule was violated; exit code 1."""


class Offline(Exception):
    """GitHub could not be reached; writes stay queued."""


# ---------- environment ----------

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


def overlaps(a: str, b: str) -> bool:
    a, b = a.strip("./"), b.strip("./")
    return a == b or a.startswith(b.rstrip("/") + "/") or b.startswith(a.rstrip("/") + "/")


# ---------- GitHub ----------

class GitHub:
    def __init__(self, repo: str):
        self.repo = repo

    def call(self, method: str, path: str, body=None):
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
            if "404" in r.stderr and method == "DELETE":
                return None
            raise Offline(r.stderr.strip()[:200] or "gh api failed")
        return json.loads(r.stdout) if r.stdout.strip() else None

    def r(self, sub: str) -> str:
        return f"repos/{self.repo}/{sub}"

    def issues(self) -> list:
        out, page = [], 1
        while True:
            batch = self.call("GET", self.r(f"issues?state=all&per_page=100&page={page}"))
            out += [i for i in batch if "pull_request" not in i]
            if len(batch) < 100:
                return out
            page += 1

    def blocked_by(self, n: int) -> list:
        return self.call("GET", self.r(f"issues/{n}/dependencies/blocked_by?per_page=100")) or []

    def events(self, n: int) -> list:
        return self.call("GET", self.r(f"issues/{n}/events?per_page=100")) or []

    def apply(self, op: str, n, p: dict):
        if op == "add_labels":
            return self.call("POST", self.r(f"issues/{n}/labels"), {"labels": p["labels"]})
        if op == "remove_label":
            return self.call("DELETE", self.r(f"issues/{n}/labels/{quote(p['label'], safe='')}"))
        if op == "comment":
            return self.call("POST", self.r(f"issues/{n}/comments"), {"body": p["body"]})
        if op == "close":
            return self.call("PATCH", self.r(f"issues/{n}"), {"state": "closed", "state_reason": p["reason"]})
        if op == "create":
            return self.call("POST", self.r("issues"), {"title": p["title"], "body": p["body"], "labels": p["labels"]})
        raise ValueError(op)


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
        CREATE TABLE IF NOT EXISTS issues(number INTEGER PRIMARY KEY, title TEXT, state TEXT, state_reason TEXT,
          labels TEXT NOT NULL DEFAULT '[]', blocked_by TEXT NOT NULL DEFAULT '[]', fetched_at INTEGER);
        CREATE TABLE IF NOT EXISTS locks(number INTEGER PRIMARY KEY, holder TEXT NOT NULL, lease_until INTEGER NOT NULL,
          scope TEXT NOT NULL DEFAULT '[]', claimed_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS released(number INTEGER PRIMARY KEY, by TEXT, at INTEGER);
        CREATE TABLE IF NOT EXISTS human_locks(number INTEGER PRIMARY KEY, since INTEGER);
        CREATE TABLE IF NOT EXISTS rounds(parent INTEGER PRIMARY KEY, n INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS fixes(child_title TEXT PRIMARY KEY, parent INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, op TEXT, number INTEGER,
          payload TEXT, created_at INTEGER, done_at INTEGER, error TEXT);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, actor TEXT,
          number INTEGER, kind TEXT, to_actor TEXT, message TEXT, read_at INTEGER);
        """)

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
            raise Fail(f"本地沒有 #{n} 的資料，先執行 daw sync。")
        return row

    def labels(self, n: int) -> list:
        return json.loads(self.issue(n)["labels"])

    def owner(self, labels: list):
        for a in (self.main_agent, self.support):
            if f"agent:{a}" in labels:
                return a
        return None

    def enqueue(self, op, n, **payload):
        self.db.execute("INSERT INTO outbox(op,number,payload,created_at) VALUES(?,?,?,?)",
                        (op, n, json.dumps(payload, ensure_ascii=False), now()))
        if n is not None and op in ("add_labels", "remove_label", "close"):  # optimistic local view
            row = self.db.execute("SELECT labels FROM issues WHERE number=?", (n,)).fetchone()
            if row:
                labels = json.loads(row["labels"])
                if op == "add_labels":
                    labels = sorted(set(labels) | set(payload["labels"]))
                elif op == "remove_label":
                    labels = [x for x in labels if x != payload["label"]]
                self.db.execute("UPDATE issues SET labels=? WHERE number=?", (json.dumps(labels), n))
                if op == "close":
                    self.db.execute("UPDATE issues SET state='closed', state_reason=? WHERE number=?", (payload["reason"], n))

    def release_lock(self, n, by, why, notify=True):
        lock = self.db.execute("SELECT * FROM locks WHERE number=?", (n,)).fetchone()
        if not lock:
            return
        self.db.execute("DELETE FROM locks WHERE number=?", (n,))
        self.db.execute("INSERT INTO released VALUES(?,?,?) ON CONFLICT(number) DO UPDATE SET by=excluded.by, at=excluded.at",
                        (n, lock["holder"], now()))
        self.log(by, "lock_released", n, why, to=lock["holder"] if notify else None)

    def sweep(self) -> list:
        """Lazily reclaim expired leases at the start of every command."""
        rows = self.db.execute("SELECT * FROM locks WHERE lease_until < ?", (now(),)).fetchall()
        for lock in rows:
            self.release_lock(lock["number"], "daw", f"{lock['holder']} 的 lease 到期，鎖已釋放，可被接手。")
            self.enqueue("remove_label", lock["number"], label=L_CLAIMED)
            self.enqueue("comment", lock["number"], body=f"daw：{lock['holder']} 的認領 lease 在 {fmt(lock['lease_until'])} 到期，已釋放。")
        return [r["number"] for r in rows]


# ---------- sync with GitHub (GitHub wins) ----------

def flush(b: Board) -> int:
    gh, sent = b.gh(), 0
    for row in b.db.execute("SELECT * FROM outbox WHERE done_at IS NULL ORDER BY id").fetchall():
        try:
            res = gh.apply(row["op"], row["number"], json.loads(row["payload"]))
        except Offline as e:
            b.db.execute("UPDATE outbox SET error=? WHERE id=?", (str(e), row["id"]))
            raise
        if row["op"] == "create" and res:
            p = json.loads(row["payload"])
            b.db.execute("INSERT OR REPLACE INTO issues(number,title,state,labels,fetched_at) VALUES(?,?,?,?,?)",
                         (res["number"], res["title"], "open", json.dumps(p["labels"]), now()))
            fix = b.db.execute("SELECT parent FROM fixes WHERE child_title=?", (p["title"],)).fetchone()
            if fix:
                b.db.execute("UPDATE fixes SET child_title=? WHERE child_title=?", (f"#{res['number']}", p["title"]))
            print(f"已在 GitHub 建立 #{res['number']}：{res['title']}")
        b.db.execute("UPDATE outbox SET done_at=?, error=NULL WHERE id=?", (now(), row["id"]))
        sent += 1
    return sent


def pull(b: Board) -> None:
    gh = b.gh()
    issues = gh.issues()
    seen = set()
    for i in issues:
        n = i["number"]
        seen.add(n)
        labels = sorted(l["name"] for l in i.get("labels", []))
        old = b.db.execute("SELECT labels FROM issues WHERE number=?", (n,)).fetchone()
        old_labels = json.loads(old["labels"]) if old else []
        blockers = []
        if i["state"] == "open":
            blockers = [{"number": x["number"], "state": x["state"],
                         "owner": b.owner([l["name"] for l in x.get("labels", [])])} for x in gh.blocked_by(n)]
        b.db.execute("INSERT INTO issues(number,title,state,state_reason,labels,blocked_by,fetched_at) VALUES(?,?,?,?,?,?,?)"
                     " ON CONFLICT(number) DO UPDATE SET title=excluded.title, state=excluded.state,"
                     " state_reason=excluded.state_reason, labels=excluded.labels, blocked_by=excluded.blocked_by,"
                     " fetched_at=excluded.fetched_at",
                     (n, i["title"], i["state"], i.get("state_reason"), json.dumps(labels), json.dumps(blockers), now()))
        reconcile(b, n, i, labels, old_labels)
    b.set_meta("last_pull", now())


def reconcile(b: Board, n: int, issue: dict, labels: list, old_labels: list) -> None:
    """Make local locks agree with GitHub. GitHub wins, except an agent clearing the human lock."""
    lock = b.db.execute("SELECT * FROM locks WHERE number=?", (n,)).fetchone()
    human_locked = b.db.execute("SELECT 1 FROM human_locks WHERE number=?", (n,)).fetchone()
    if L_HUMAN in labels:
        if not human_locked:
            b.db.execute("INSERT OR IGNORE INTO human_locks VALUES(?,?)", (n, now()))
        if lock:
            b.release_lock(n, "github", "這張卡在等人決定，鎖已釋放。")
    elif human_locked:
        last = None
        for e in b.gh().events(n):
            if e.get("event") == "unlabeled" and (e.get("label") or {}).get("name") == L_HUMAN:
                last = e
        who = ((last or {}).get("actor") or {}).get("login")
        if who == b.human or issue["state"] == "closed" and _closed_by(b, n) == b.human:
            b.db.execute("DELETE FROM human_locks WHERE number=?", (n,))
            b.log("github", "human_decided", n, f"{b.human} 已在 GitHub 做出決定。")
        else:
            b.enqueue("add_labels", n, labels=[L_HUMAN])
            b.enqueue("comment", n, body=f"daw：`{L_HUMAN}` 只能由 @{b.human} 解除（這次是 {who or '未知帳號'}），已加回。")
            b.log("daw", "human_lock_restored", n, f"{who or '未知帳號'} 移除了等人決定的標籤，已加回。")
            return
    if not lock:
        return
    owner = b.owner(labels)
    if issue["state"] == "closed":
        b.release_lock(n, "github", "GitHub 上這張卡已關閉，鎖已釋放。")
    elif owner and owner != lock["holder"]:
        b.release_lock(n, "github", f"GitHub 上負責人改成 {owner}，鎖已釋放。")
    elif L_CLAIMED not in labels and L_REVIEW not in labels and not _pending(b, n, L_CLAIMED):
        b.release_lock(n, "github", "GitHub 上的進行中標籤被移除，鎖已釋放。")


def _closed_by(b: Board, n: int):
    for e in reversed(b.gh().events(n)):
        if e.get("event") == "closed":
            return (e.get("actor") or {}).get("login")
    return None


def _pending(b: Board, n: int, label: str) -> bool:
    rows = b.db.execute("SELECT payload FROM outbox WHERE done_at IS NULL AND number=? AND op='add_labels'", (n,))
    return any(label in json.loads(r["payload"])["labels"] for r in rows)


def try_sync(b: Board, quiet=True) -> bool:
    try:
        sent = flush(b)
        pull(b)
        if not quiet:
            print(f"已同步 GitHub（送出 {sent} 筆變更）。")
        return True
    except Offline as e:
        pending = b.db.execute("SELECT COUNT(*) FROM outbox WHERE done_at IS NULL").fetchone()[0]
        print(f"提示：連不上 GitHub，{pending} 筆變更已排隊，下次 daw sync 會送出。（{str(e)[:80]}）")
        return False


def command(sync_after=True):
    def deco(fn):
        def wrapper(args):
            b = Board(must_exist=fn.__name__ != "cmd_init")
            b.db.execute("BEGIN IMMEDIATE")
            try:
                if fn.__name__ != "cmd_init":
                    for n in b.sweep():
                        print(f"提示：#{n} 的 lease 已到期，已釋放。")
                fn(b, args)
                b.db.execute("COMMIT")
            except BaseException:
                b.db.execute("ROLLBACK")
                raise
            if sync_after and not getattr(args, "offline", False):
                try_sync(b)  # no transaction held across network calls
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
                 ("lease", duration(a.lease)), ("stale_after", duration(a.stale_after)), ("project", b.main)):
        b.set_meta(k, v)
    print(f"已初始化。狀態檔：{b.db_path}\nGitHub repo：{a.repo}；仲裁者帳號：{a.human}")
    print("請在 GitHub 建立這些 labels：" + "、".join([*STATUS_LABELS, f"agent:{a.main}", f"agent:{a.support}"]))
    print("接著執行 daw sync。")


def swept_board() -> Board:
    b = Board()
    b.db.execute("BEGIN IMMEDIATE")
    try:
        for n in b.sweep():
            print(f"提示：#{n} 的 lease 已到期，已釋放。")
        b.db.execute("COMMIT")
    except BaseException:
        b.db.execute("ROLLBACK")
        raise
    return b


def cmd_sync(a):
    b = swept_board()
    ok = try_sync(b, quiet=False)
    if not ok:
        raise Fail("同步沒有完成。")


def _blockers_text(b: Board, row) -> list:
    return [x for x in json.loads(row["blocked_by"]) if x["state"] == "open"]


@command()
def cmd_claim(b: Board, a):
    who = b.actor(a.as_)
    n = a.number
    row = b.issue(n)
    labels = json.loads(row["labels"])
    stale_after = int(b.meta("stale_after"))
    if row["fetched_at"] is None or now() - row["fetched_at"] > stale_after:
        print(f"注意：#{n} 的資料是 {fmt(row['fetched_at'])} 同步的。連得上 GitHub 時下一次同步會以 GitHub 為準，必要時放掉這個鎖。")
    if row["state"] != "open":
        raise Fail(f"#{n} 已關閉。")
    if L_HUMAN in labels or b.db.execute("SELECT 1 FROM human_locks WHERE number=?", (n,)).fetchone():
        raise Fail(f"#{n} 在等 {b.human} 決定，agent 不能認領。")
    if b.db.execute("SELECT 1 FROM locks WHERE number=?", (n,)).fetchone():
        raise Fail(f"#{n} 已經被認領。")
    owner = b.owner(labels)
    takeover = False
    if owner not in (None, who):
        released = b.db.execute("SELECT 1 FROM released WHERE number=?", (n,)).fetchone()
        if who == b.main_agent and owner == b.support and released:
            takeover = True
        else:
            raise Fail(f"#{n} 的負責人是 {owner}。只有支線的卡在 lease 到期或被釋放後，主線才能接手。")
    blockers = _blockers_text(b, row)
    if blockers:
        bad = [x for x in blockers if who == b.main_agent and x["owner"] == b.support]
        hint = "（主線被支線的卡擋住，違反「主線不依賴支線」；請 daw escalate 讓人決定。）" if bad else ""
        raise Fail(f"#{n} 被 {', '.join('#' + str(x['number']) for x in blockers)} 擋住，還不能認領。{hint}")
    scope = split(a.scope)
    if not scope:
        raise Fail("認領時要寫範圍（--scope 路徑），才能檢查和其他人有沒有衝突。")
    for lock in b.db.execute("SELECT * FROM locks"):
        hits = [f"{x} ↔ {y}" for x in scope for y in json.loads(lock["scope"]) if overlaps(x, y)]
        if hits:
            raise Fail(f"範圍和 #{lock['number']}（{lock['holder']}）重疊：{'；'.join(hits)}。")
    until = now() + int(b.meta("lease"))
    b.db.execute("INSERT INTO locks VALUES(?,?,?,?,?)", (n, who, until, json.dumps(scope), now()))
    b.db.execute("DELETE FROM released WHERE number=?", (n,))
    if takeover:
        b.enqueue("remove_label", n, label=f"agent:{b.support}")
    b.enqueue("add_labels", n, labels=[L_CLAIMED, f"agent:{who}"])
    b.enqueue("comment", n, body=f"daw：{who} {'接手' if takeover else '認領'}，範圍 {', '.join(scope)}，lease 到 {fmt(until)}。")
    b.log(who, "takeover" if takeover else "claim", n)
    print(f"{'已接手' if takeover else '已認領'} #{n}，lease 到 {fmt(until)}。工作中請定期 daw heartbeat。")


def _held(b: Board, n: int, who: str):
    lock = b.db.execute("SELECT * FROM locks WHERE number=?", (n,)).fetchone()
    if not lock or lock["holder"] != who:
        raise Fail(f"#{n} 目前不是由你持有（持有者：{lock['holder'] if lock else '無'}）。")
    return lock


@command()
def cmd_heartbeat(b: Board, a):
    who = b.actor(a.as_)
    rows = [_held(b, a.number, who)] if a.number else b.db.execute("SELECT * FROM locks WHERE holder=?", (who,)).fetchall()
    if not rows:
        print("你目前沒有持有任何卡。")
    for lock in rows:
        until = now() + int(b.meta("lease"))
        b.db.execute("UPDATE locks SET lease_until=? WHERE number=?", (until, lock["number"]))
        print(f"#{lock['number']} lease 延長到 {fmt(until)}。")


@command()
def cmd_release(b: Board, a):
    who = b.actor(a.as_)
    _held(b, a.number, who)
    b.release_lock(a.number, who, a.note, notify=False)
    b.enqueue("remove_label", a.number, label=L_CLAIMED)
    b.enqueue("comment", a.number, body=f"daw：{who} 釋放這張卡。交接：{a.note}")
    print(f"已釋放 #{a.number}。")


@command()
def cmd_complete(b: Board, a):
    who = b.actor(a.as_)
    _held(b, a.number, who)
    b.release_lock(a.number, who, "完成", notify=False)
    b.enqueue("remove_label", a.number, label=L_CLAIMED)
    b.enqueue("remove_label", a.number, label=L_REVIEW)
    if a.needs_accept:
        b.enqueue("add_labels", a.number, labels=[L_HUMAN])
        b.db.execute("INSERT OR IGNORE INTO human_locks VALUES(?,?)", (a.number, now()))
        b.enqueue("comment", a.number, body=f"daw：{who} 已完成，請 @{b.human} 驗收。{a.note or ''}")
    else:
        b.enqueue("comment", a.number, body=f"daw：{who} 已完成。{a.note or ''}")
        b.enqueue("close", a.number, reason="completed")
    print(f"#{a.number} {'已交給人驗收' if a.needs_accept else '已完成並關閉'}。")


@command()
def cmd_request_review(b: Board, a):
    who = b.actor(a.as_)
    _held(b, a.number, who)
    reviewer = b.support if who == b.main_agent else b.main_agent
    b.enqueue("add_labels", a.number, labels=[L_REVIEW])
    b.enqueue("comment", a.number, body=f"daw：{who} 請 {reviewer} 在 {fmt(now() + duration(a.due))} 前 review。不擋完成。{a.note or ''}")
    b.log(who, "review_request", a.number, a.note or "", to=reviewer)
    print(f"已請 {reviewer} review #{a.number}，不會擋住你。")


@command()
def cmd_review(b: Board, a):
    who = b.actor(a.as_)
    labels = b.labels(a.number)
    author = b.owner(labels)
    if author == who:
        raise Fail("不能 review 自己的卡。")
    if a.verdict == "pass":
        b.enqueue("comment", a.number, body=f"daw：{who} review 通過。{a.note or ''}")
        b.log(who, "review_pass", a.number, a.note or "", to=author)
        print(f"已記錄 #{a.number} review 通過。")
        return
    if not a.note:
        raise Fail("要求修改時請用 --note 寫清楚問題與驗收方式。")
    if L_HUMAN in labels:
        raise Fail(f"#{a.number} 在等 {b.human} 決定，請改用 daw note 補充意見。")
    fix = b.db.execute("SELECT parent FROM fixes WHERE child_title=?", (f"#{a.number}",)).fetchone()
    parent = fix["parent"] if fix else a.number
    row = b.db.execute("SELECT n FROM rounds WHERE parent=?", (parent,)).fetchone()
    n = (row["n"] if row else 0) + 1
    b.db.execute("INSERT INTO rounds VALUES(?,?) ON CONFLICT(parent) DO UPDATE SET n=excluded.n", (parent, n))
    if n > MAX_ROUNDS:
        b.enqueue("add_labels", a.number, labels=[L_HUMAN])
        b.db.execute("INSERT OR IGNORE INTO human_locks VALUES(?,?)", (a.number, now()))
        b.enqueue("comment", a.number, body=f"daw：#{parent} 的 review 已退回 {MAX_ROUNDS} 輪仍有意見，請 @{b.human} 決定。{who} 的意見：{a.note}")
        print(f"#{parent} 的修正已超過 {MAX_ROUNDS} 輪，#{a.number} 交給 {b.human} 決定。")
        return
    title = f"修正 #{a.number}：{a.note[:40]}"
    b.db.execute("INSERT OR REPLACE INTO fixes VALUES(?,?)", (title, parent))
    labels_new = [f"agent:{author}"] if author else []
    b.enqueue("create", None, title=title, labels=labels_new,
              body=f"{who} 對 #{a.number} 的 review 意見（#{parent} 第 {n}/{MAX_ROUNDS} 輪）：\n\n{a.note}")
    b.enqueue("comment", a.number, body=f"daw：{who} 要求修改，已開修正卡（第 {n}/{MAX_ROUNDS} 輪）。原卡不受影響。")
    print(f"會建立修正卡給 {author or '未指定'}（第 {n}/{MAX_ROUNDS} 輪），原卡不受影響。")


@command()
def cmd_block(b: Board, a):
    who = b.actor(a.as_)
    _held(b, a.number, who)
    b.release_lock(a.number, who, a.reason, notify=False)
    b.enqueue("remove_label", a.number, label=L_CLAIMED)
    b.enqueue("add_labels", a.number, labels=[L_BLOCKED])
    b.enqueue("comment", a.number, body=f"daw：{who} 標記卡住：{a.reason}")
    print(f"#{a.number} 標成卡住。")


@command()
def cmd_escalate(b: Board, a):
    who = b.actor(a.as_)
    b.issue(a.number)
    b.release_lock(a.number, who, "交給人決定", notify=False)
    b.db.execute("INSERT OR IGNORE INTO human_locks VALUES(?,?)", (a.number, now()))
    b.enqueue("remove_label", a.number, label=L_CLAIMED)
    b.enqueue("add_labels", a.number, labels=[L_HUMAN])
    b.enqueue("comment", a.number, body=f"daw：{who} 請 @{b.human} 決定：{a.reason}\n\n決定方式：移除 `{L_HUMAN}` 標籤；要換負責人就改 `agent:` 標籤；不做就關閉。")
    print(f"#{a.number} 已交給 {b.human} 決定。")


@command()
def cmd_add(b: Board, a):
    who = b.actor(a.as_)
    owner = a.owner or who
    if owner not in (b.main_agent, b.support):
        raise Fail(f"負責人要是 {b.main_agent} 或 {b.support}。指派給人請直接在 GitHub 上建立。")
    b.enqueue("create", None, title=a.title, body=(a.body or "") + f"\n\n（由 {who} 透過 daw 建立）", labels=[f"agent:{owner}"])
    print(f"會在 GitHub 建立：{a.title}（負責：{owner}）。相依關係請在 GitHub 上設定 blocked by。")


@command()
def cmd_note(b: Board, a):
    who = b.actor(a.as_)
    if a.number:
        b.issue(a.number)
        prefix = f"→ {a.to}：" if a.to else ""
        b.enqueue("comment", a.number, body=f"daw：{who} {prefix}{a.message}")
    b.log(who, "handoff" if a.to else "note", a.number, a.message, to=a.to)
    print("已記錄。" + (f"{a.to} 下次執行 daw inbox 會看到。" if a.to else ""))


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
    lock = b.db.execute("SELECT * FROM locks WHERE number=?", (row["number"],)).fetchone()
    extra = []
    if lock:
        extra.append(f"{lock['holder']} 持有，lease 到 {fmt(lock['lease_until'])}")
    blockers = _blockers_text(b, row)
    if blockers:
        extra.append("被 " + ", ".join("#" + str(x["number"]) for x in blockers) + " 擋住")
    if b.db.execute("SELECT 1 FROM released WHERE number=?", (row["number"],)).fetchone() and not lock:
        extra.append("前一位停擺或已釋放")
    owner = b.owner(labels) or "未指定"
    return f"#{row['number']:<4} {status:<5} {owner:<8} {row['title']}" + (f"  （{'；'.join(extra)}）" if extra else "")


def cmd_status(a):
    b = swept_board()
    if not a.offline:
        try_sync(b)
    print(f"GitHub：{b.meta('repo')}　最後同步 {fmt(int(b.meta('last_pull', '0')) or None)}　"
          f"排隊中的變更 {b.db.execute('SELECT COUNT(*) FROM outbox WHERE done_at IS NULL').fetchone()[0]} 筆")
    rows = b.db.execute("SELECT * FROM issues WHERE state='open' ORDER BY number").fetchall()
    order = lambda r: next((i for i, l in enumerate(STATUS_LABELS) if l in json.loads(r["labels"])), 9)
    for r in sorted(rows, key=lambda r: (order(r), r["number"])):
        if not a.mine or b.owner(json.loads(r["labels"])) == a.mine:
            print(line(b, r))
    if not rows:
        print("沒有開著的卡。")


def cmd_waiting(a):
    b = swept_board()
    if not a.offline:
        try_sync(b)
    rows = [r for r in b.db.execute("SELECT * FROM issues WHERE state='open' ORDER BY number")
            if L_HUMAN in json.loads(r["labels"])]
    print(f"等 {b.human} 決定的卡：{len(rows)} 張（GitHub 上用 label:{L_HUMAN} 篩選即可看到）")
    for r in rows:
        print(f"#{r['number']} {r['title']}")


def cmd_doctor(a):
    b = Board()
    problems = 0
    for r in b.db.execute("SELECT * FROM issues WHERE state='open'"):
        labels = json.loads(r["labels"])
        owner = b.owner(labels)
        for x in _blockers_text(b, r):
            if owner == b.main_agent and x["owner"] == b.support:
                print(f"ERROR #{r['number']}（主線）被支線的 #{x['number']} 擋住"); problems += 1
        if L_CLAIMED in labels and not b.db.execute("SELECT 1 FROM locks WHERE number=?", (r["number"],)).fetchone():
            print(f"WARN  #{r['number']} 在 GitHub 標成進行中，但本地沒有人持有鎖")
    locks = b.db.execute("SELECT * FROM locks").fetchall()
    for i, x in enumerate(locks):
        for y in locks[i + 1:]:
            if any(overlaps(p, q) for p in json.loads(x["scope"]) for q in json.loads(y["scope"])):
                print(f"ERROR #{x['number']} 和 #{y['number']} 範圍重疊"); problems += 1
    pending = b.db.execute("SELECT COUNT(*) FROM outbox WHERE done_at IS NULL").fetchone()[0]
    print(f"檢查完成：{problems} 個問題，{pending} 筆變更排隊中。")
    if problems:
        raise Fail("有問題，見上方。")


def cmd_where(a):
    b = Board(must_exist=False)
    print(f"專案主目錄：{b.main}\n狀態目錄：{b.dir}\n狀態檔：{b.db_path}")


def cmd_backup(a):
    b = Board()
    folder = Path(a.to).expanduser() if a.to else b.dir / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"coord-{datetime.fromtimestamp(now()):%Y%m%d-%H%M%S}.sqlite3"
    out = sqlite3.connect(target)
    b.db.backup(out)
    out.close()
    print(f"已備份到 {target}（任務本身在 GitHub；這裡只有鎖、lease 與交接紀錄）")


def cmd_snapshot(a):
    """Offline fallback: print the last synced board as Markdown."""
    b = Board()
    print(f"# 看板快照（最後同步 {fmt(int(b.meta('last_pull', '0')) or None)}，以 GitHub 為準）\n")
    for r in b.db.execute("SELECT * FROM issues WHERE state='open' ORDER BY number"):
        print(f"- {line(b, r)}")


# ---------- argument parsing ----------

def parser():
    p = argparse.ArgumentParser(prog="daw", description="雙 agent 本地協調層（GitHub Issues 為準）")
    sub = p.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, help_):
        s = sub.add_parser(name, help=help_)
        s.set_defaults(fn=fn)
        s.add_argument("--offline", action="store_true", help="不連 GitHub，變更先排隊")
        return s

    def who(s):
        s.add_argument("--as", dest="as_", help="你的 agent 名字（或設 DAW_AS）")

    s = cmd("init", cmd_init, "初始化")
    s.add_argument("--repo", required=True, help="owner/name")
    s.add_argument("--human", required=True, help="仲裁者的 GitHub 帳號")
    s.add_argument("--main", default="claude"); s.add_argument("--support", default="codex")
    s.add_argument("--lease", default="24h"); s.add_argument("--stale-after", default="30m")
    s = sub.add_parser("sync", help="送出排隊的變更並從 GitHub 拉回"); s.set_defaults(fn=cmd_sync)
    s = cmd("claim", cmd_claim, "認領（本地原子鎖）"); who(s); s.add_argument("number", type=int); s.add_argument("--scope")
    s = cmd("heartbeat", cmd_heartbeat, "延長 lease"); who(s); s.add_argument("number", type=int, nargs="?")
    s = cmd("release", cmd_release, "釋放並交接"); who(s); s.add_argument("number", type=int); s.add_argument("--note", required=True)
    s = cmd("complete", cmd_complete, "完成"); who(s); s.add_argument("number", type=int); s.add_argument("--note")
    s.add_argument("--needs-accept", action="store_true")
    s = cmd("request-review", cmd_request_review, "請對方 review（不擋）"); who(s); s.add_argument("number", type=int)
    s.add_argument("--due", default="24h"); s.add_argument("--note")
    s = cmd("review", cmd_review, "給 review 結果"); who(s); s.add_argument("number", type=int)
    s.add_argument("verdict", choices=["pass", "changes"]); s.add_argument("--note")
    s = cmd("block", cmd_block, "標記卡住"); who(s); s.add_argument("number", type=int); s.add_argument("--reason", required=True)
    s = cmd("escalate", cmd_escalate, "交給人決定"); who(s); s.add_argument("number", type=int); s.add_argument("--reason", required=True)
    s = cmd("add", cmd_add, "在 GitHub 建立卡片"); who(s); s.add_argument("title"); s.add_argument("--owner"); s.add_argument("--body")
    s = cmd("note", cmd_note, "留言或交接"); who(s); s.add_argument("message"); s.add_argument("--issue", dest="number", type=int)
    s.add_argument("--to")
    s = cmd("inbox", cmd_inbox, "讀給我的訊息"); who(s); s.add_argument("--peek", action="store_true")
    s = cmd("status", cmd_status, "看進度"); s.add_argument("--mine")
    s = cmd("waiting", cmd_waiting, "列出等人決定的卡")
    for name, fn, h in (("doctor", cmd_doctor, "檢查一致性"), ("where", cmd_where, "顯示狀態檔位置"),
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
