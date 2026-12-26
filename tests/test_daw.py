"""End-to-end tests for daw v3 against a fake GitHub. Run: python3 -m unittest discover -s tests"""
import json
import sqlite3
import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAW = HERE.parent / "skill/dual-agent-workflow/scripts/daw.py"
FAKE = HERE / "fake_gh.py"
T0 = 1798272000
sys.path.insert(0, str(DAW.parent))
import daw  # noqa: E402


def issue(n, title, labels, blocked_by=()):
    return {"number": n, "title": title, "state": "open", "body": "", "labels": list(labels),
            "blocked_by": list(blocked_by), "events": []}


class PathTest(unittest.TestCase):
    def test_overlap_normalization(self):
        self.assertTrue(daw.overlaps(".", "src/a"))
        self.assertTrue(daw.overlaps("src", "other/../src/a"))
        self.assertFalse(daw.overlaps(".github", "github"))
        self.assertTrue(daw.overlaps("SRC/x.py", "src/"))
        self.assertFalse(daw.overlaps("src/ab", "src/a"))
        with self.assertRaises(daw.Fail):
            daw.norm_path("../outside")
        with self.assertRaises(daw.Fail):
            daw.norm_path("/etc/passwd")


class DawTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo, self.home, self.state = base / "proj", base / "state", base / "github.json"
        self.repo.mkdir()
        g = lambda *a: subprocess.run(["git", *a], cwd=self.repo, check=True, capture_output=True)
        g("init", "-q", "-b", "main"); g("config", "user.email", "t@example.com"); g("config", "user.name", "t")
        (self.repo / "README.md").write_text("x"); g("add", "."); g("commit", "-qm", "init")
        self.wt = base / "proj-wt" / "codex-2"
        g("worktree", "add", "-q", "-b", "codex/2", str(self.wt))
        self.gh = {"issues": {
            "1": issue(1, "寄件地址對照表", ["agent:claude"]),
            "2": issue(2, "盤點腳本離線測試", ["agent:codex"]),
            "3": issue(3, "主線被支線擋住", ["agent:claude"], blocked_by=[2]),
            "4": issue(4, "任何人都能做", []),
        }, "next": 5, "comments": []}
        self.save()
        self.clock = T0
        self.extra = {}
        self.ok("init", "--repo", "guan/gso", "--human", "guan")
        self.ok("sync")

    def tearDown(self):
        self.tmp.cleanup()

    def save(self):
        self.state.write_text(json.dumps(self.gh))

    def load(self):
        self.gh = json.loads(self.state.read_text())
        return self.gh

    def env(self, offline=False):
        e = {**os.environ, "DAW_HOME": str(self.home), "DAW_NOW": str(self.clock),
             "DAW_GH": f"{shlex.quote(sys.executable)} {shlex.quote(str(FAKE))}", "FAKE_GH_STATE": str(self.state)}
        e.pop("DAW_AS", None); e.pop("DAW_TOKEN", None)
        e.update(self.extra)
        if offline:
            e["FAKE_GH_OFFLINE"] = "1"
        return e

    def run_daw(self, *args, cwd=None, offline=False):
        return subprocess.run([sys.executable, str(DAW), *args], cwd=cwd or self.repo, env=self.env(offline),
                              capture_output=True, text=True)

    def ok(self, *args, **kw):
        r = self.run_daw(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        return r.stdout

    def bad(self, *args, contains="", **kw):
        r = self.run_daw(*args, **kw)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(contains, r.stderr)

    def claim(self, n, who, scope="src/", **kw):
        out = self.ok("claim", str(n), "--as", who, "--scope", scope, **kw)
        return re.search(r"認領代號：(\S+)", out).group(1)

    def human(self, method, path, body=None):
        e = {**self.env(), "FAKE_GH_ACTOR": "guan"}
        cmd = [sys.executable, str(FAKE), "api", "--method", method, f"repos/guan/gso/{path}"]
        if body is not None:
            cmd += ["--input", "-"]
        subprocess.run(cmd, input=json.dumps(body) if body is not None else None, env=e, check=True, capture_output=True, text=True)

    def labels(self, n):
        return self.load()["issues"][str(n)]["labels"]

    # --- A: mutual exclusion ---

    def test_claim_writes_labels_and_returns_token(self):
        tok = self.claim(1, "claude")
        self.assertTrue(tok.startswith("claude-1-1-"))
        self.assertIn("status:claimed", self.labels(1))

    def test_state_shared_across_worktrees_and_outside_git(self):
        self.claim(2, "codex", "tests/", cwd=self.wt)
        self.assertIn("codex 持有", self.ok("status"))
        self.assertNotIn("/.git", self.ok("where", cwd=self.wt).split("狀態檔：")[1])

    def test_concurrent_claims_only_one_wins(self):
        results = []
        def go(who):
            results.append(self.run_daw("claim", "4", "--as", who, "--scope", "src/").returncode)
        ts = [threading.Thread(target=go, args=(w,)) for w in ("claude", "codex") * 3]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(results.count(0), 1, results)

    def test_holder_commands_need_the_token(self):
        tok = self.claim(1, "claude")
        self.bad("complete", "1", "--as", "claude", contains="--token")
        self.bad("complete", "1", "--as", "claude", "--token", "claude-1-1-wrong", contains="不是由這個認領代號持有")
        self.ok("complete", "1", "--as", "claude", "--token", tok)
        self.assertEqual(self.load()["issues"]["1"]["state"], "closed")

    def test_fencing_rejects_stale_holder_after_takeover(self):
        old = self.claim(2, "codex", "tests/", cwd=self.wt)
        self.clock += 25 * 3600
        self.assertIn("lease 已到期", self.ok("status"))
        new = self.claim(2, "claude", "tests/")
        self.assertIn("-2-2-", new)
        self.assertIn("agent:claude", self.labels(2)); self.assertNotIn("agent:codex", self.labels(2))
        self.bad("complete", "2", "--as", "codex", "--token", old, contains="不是由這個認領代號持有")
        self.bad("heartbeat", "2", "--as", "codex", "--token", old, contains="不是由這個認領代號持有")

    def test_stale_queued_writes_are_dropped_by_fence(self):
        self.claim(2, "codex", "tests/", cwd=self.wt)
        self.clock += 25 * 3600
        self.ok("status", offline=True)   # expiry queued offline (fence 1)
        self.claim(2, "claude", "tests/", offline=True)  # fence 2
        self.ok("sync")
        self.assertIn("status:claimed", self.labels(2))   # fence-1 removal did not wipe fence-2 claim
        self.assertIn("agent:claude", self.labels(2))

    def test_expired_heartbeat_fails_but_expiry_persists(self):
        tok = self.claim(2, "codex", "tests/")
        self.clock += 25 * 3600
        self.bad("heartbeat", "2", "--as", "codex", "--token", tok, contains="不是由這個認領代號持有")
        self.assertIn("目前沒有人持有卡", self.ok("locks"))

    def test_scope_and_owner_rules(self):
        self.bad("claim", "2", "--as", "claude", "--scope", "x/", contains="負責人是 codex")
        self.claim(1, "claude", "src/")
        self.bad("claim", "4", "--as", "codex", "--scope", "other/../src/mail.py", contains="範圍和 #1")
        self.bad("claim", "4", "--as", "codex", "--scope", ".", contains="範圍和 #1")

    def test_blocked_dependency_and_blocked_label(self):
        self.bad("claim", "3", "--as", "claude", "--scope", "src/", contains="違反「主線不依賴支線」")
        self.bad("doctor", contains="有問題")
        tok = self.claim(4, "codex", "lib/")
        self.ok("block", "4", "--as", "codex", "--token", tok, "--reason", "等外部 API")
        self.bad("claim", "4", "--as", "codex", "--scope", "lib/", contains="標成卡住")

    def test_reassignment_clears_takeover_right(self):
        tok = self.claim(2, "codex", "tests/")
        self.ok("release", "2", "--as", "codex", "--token", tok, "--note", "先停")
        self.human("DELETE", "issues/2/labels/agent%3Acodex")
        self.human("POST", "issues/2/labels", {"labels": ["agent:codex"]})  # still codex: right kept
        self.ok("sync")
        self.claim(2, "claude", "tests/")  # takeover OK
        self.load()
        tok2 = self.claim(1, "claude")
        self.human("DELETE", "issues/1/labels/agent%3Aclaude")
        self.human("POST", "issues/1/labels", {"labels": ["agent:codex"]})
        self.ok("sync")
        self.assertIn("負責人是 codex", self.ok("inbox", "--as", "claude"))
        self.bad("claim", "1", "--as", "claude", "--scope", "src/", contains="負責人是 codex")

    def test_offline_claim_queued_then_flushed(self):
        out = self.ok("claim", "2", "--as", "codex", "--scope", "tests/", cwd=self.wt, offline=True)
        self.assertIn("尚未確認", out)
        self.assertNotIn("status:claimed", self.labels(2))
        self.ok("sync")
        self.assertIn("status:claimed", self.labels(2))

    # --- GitHub wins ---

    def test_offline_complete_does_not_override_newer_human_decision(self):
        tok = self.claim(2, "codex", "tests/")
        self.ok("complete", "2", "--as", "codex", "--token", tok, offline=True)
        self.human("POST", "issues/2/labels", {"labels": ["status:needs-human"]})
        out = self.ok("sync")
        self.assertIn("沒有送到 GitHub", out)
        self.assertEqual(self.load()["issues"]["2"]["state"], "open")
        self.assertIn("沒有送出", self.ok("inbox", "--as", "codex"))

    def test_claim_reports_failure_when_github_already_closed(self):
        self.human("PATCH", "issues/4", {"state": "closed", "state_reason": "not_planned"})
        self.bad("claim", "4", "--as", "codex", "--scope", "lib/", contains="被撤銷")
        self.assertIn("目前沒有人持有卡", self.ok("locks"))

    def test_github_close_and_new_blocker_revoke_locks(self):
        self.claim(1, "claude")
        self.human("PATCH", "issues/1", {"state": "closed", "state_reason": "not_planned"})
        self.ok("sync")
        self.assertIn("已關閉", self.ok("inbox", "--as", "claude"))
        self.claim(4, "codex", "lib/")
        st = self.load(); st["issues"]["4"]["blocked_by"] = [2]; self.save()
        self.ok("sync")
        self.assertIn("新的相依", self.ok("inbox", "--as", "codex"))

    def test_two_owners_or_removed_claimed_label_revoke_lock(self):  # M4
        self.claim(1, "claude")
        self.human("POST", "issues/1/labels", {"labels": ["agent:codex"]})
        self.ok("sync")
        self.assertIn("負責人是 claude, codex", self.ok("inbox", "--as", "claude"))
        self.assertIn("目前沒有人持有卡", self.ok("locks"))
        self.claim(4, "codex", "lib/")
        self.human("DELETE", "issues/4/labels/status%3Aclaimed")
        self.ok("sync")
        self.assertIn("進行中標籤被移除", self.ok("inbox", "--as", "codex"))

    def test_second_flusher_waits_while_first_holds_send_right(self):  # M3
        self.claim(2, "codex", "tests/", offline=True)
        db = self.ok("where").split("狀態檔：")[1].strip()
        con = sqlite3.connect(db)
        con.execute("INSERT OR REPLACE INTO meta VALUES('flusher','other')")
        con.execute("INSERT OR REPLACE INTO meta VALUES('flusher_until',?)", (str(self.clock + 60),))
        con.commit(); con.close()
        self.ok("sync")
        self.assertNotIn("status:claimed", self.labels(2))  # held by the other sender: nothing sent twice
        self.clock += 121
        self.ok("sync")
        self.assertIn("status:claimed", self.labels(2))

    # --- B is out of scope: needs-human enforced for daw commands only ---

    def test_needs_human_blocks_daw_and_escalate_revokes_lock(self):
        tok = self.claim(1, "claude")
        self.ok("escalate", "1", "--as", "codex", "--reason", "規格看法不同")
        self.assertIn("status:needs-human", self.labels(1))
        self.bad("complete", "1", "--as", "claude", "--token", tok, contains="不是由這個認領代號持有")
        self.bad("claim", "1", "--as", "claude", "--scope", "src/", contains="在等 guan 決定")
        self.assertIn("#1", self.ok("waiting"))
        self.human("DELETE", "issues/1/labels/status%3Aneeds-human")
        self.ok("sync")
        self.claim(1, "claude")

    def test_offline_complete_is_voided_by_escalate(self):
        tok = self.claim(1, "claude")
        self.ok("complete", "1", "--as", "claude", "--token", tok, offline=True)
        self.ok("escalate", "1", "--as", "codex", "--reason", "不該關", offline=True)
        self.ok("sync")
        st = self.load()["issues"]["1"]
        self.assertEqual(st["state"], "open")
        self.assertIn("status:needs-human", st["labels"])

    # --- review ---

    def add_pr(self, n):
        st = self.load(); st["issues"][str(n)] = {**issue(n, f"PR {n}", []), "pr": True}; self.save()

    def test_review_needs_a_submitted_pr(self):
        self.bad("review", "1", "changes", "--as", "codex", "--note", "x", contains="沒有待審的 PR")

    def test_submit_releases_lock_and_review_runs_on_same_pr(self):
        self.add_pr(10)
        t = self.claim(1, "claude")
        out = self.ok("submit", "1", "--as", "claude", "--token", t, "--pr", "10")
        self.assertIn("可以接下一張卡", out)
        self.assertIn("目前沒有人持有卡", self.ok("locks"))
        self.assertIn("status:review", self.labels(1))
        self.bad("review", "1", "approve", "--as", "claude", contains="不能 review 自己")
        self.ok("review", "1", "changes", "--as", "codex", "--note", "缺邊界測試")
        self.assertIn("review:changes-requested", self.labels(10))
        self.assertNotIn("status:review", self.labels(1))
        t2 = self.claim(1, "claude")                       # fix on the same PR
        self.ok("submit", "1", "--as", "claude", "--token", t2, "--pr", "10")
        self.ok("review", "1", "approve", "--as", "codex")
        self.assertIn("review:approved", self.labels(10))
        self.assertNotIn("review:changes-requested", self.labels(10))
        self.assertEqual(self.load()["issues"]["1"]["state"], "open")   # only Guan merges/closes
        self.bad("review", "1", "approve", "--as", "codex", contains="沒有待審的 PR")  # one verdict per submit

    def cycle(self, n, pr, verdict_note):
        t = self.claim(n, "claude")
        self.ok("submit", str(n), "--as", "claude", "--token", t, "--pr", str(pr))
        return self.ok("review", str(n), "changes", "--as", "codex", "--note", verdict_note)

    def test_third_changes_request_goes_to_guan(self):
        self.add_pr(10)
        self.cycle(1, 10, "a"); self.cycle(1, 10, "b")
        self.assertIn("交給 guan 決定", self.cycle(1, 10, "c"))
        self.assertIn("status:needs-human", self.labels(1))
        self.bad("claim", "1", "--as", "claude", "--scope", "src/", contains="在等 guan 決定")

    def test_rounds_rebuild_from_github_after_state_loss(self):
        self.add_pr(10)
        self.cycle(1, 10, "a"); self.cycle(1, 10, "b")
        for f in self.home.rglob("coord.sqlite3"):
            f.unlink()
        self.ok("init", "--repo", "guan/gso", "--human", "guan"); self.ok("sync")
        self.assertIn("交給 guan 決定", self.cycle(1, 10, "c"))

    # --- outbox robustness ---

    def test_rejected_write_is_quarantined_and_pull_continues(self):
        self.extra["FAKE_GH_FAIL"] = "POST:issues/1/comments"
        self.ok("note", "第一則", "--issue", "1", "--as", "claude")
        self.claim(4, "codex", "lib/")
        self.extra.pop("FAKE_GH_FAIL")
        self.assertIn("status:claimed", self.labels(4))
        self.assertIn("note/comment", self.ok("outbox"))

    def test_interrupted_create_is_not_duplicated(self):
        self.extra["DAW_TEST_CRASH_AFTER_APPLY"] = "create"
        self.run_daw("add", "新任務", "--as", "claude")
        self.extra.pop("DAW_TEST_CRASH_AFTER_APPLY")
        self.ok("sync"); self.ok("sync")
        titles = [i["title"] for i in self.load()["issues"].values()]
        self.assertEqual(titles.count("新任務"), 1)

    def test_blocked_by_pagination(self):
        st = self.load()
        for k in range(100, 202):
            st["issues"][str(k)] = {**issue(k, f"b{k}", []), "state": "closed"}
        st["issues"]["201"]["state"] = "open"
        st["issues"]["4"]["blocked_by"] = list(range(100, 202))
        self.save(); self.ok("sync")
        self.bad("claim", "4", "--as", "codex", "--scope", "lib/", contains="#201")

    # --- communication ---

    def test_release_hands_off_to_other_agent_by_default(self):
        tok = self.claim(2, "codex", "tests/")
        self.ok("release", "2", "--as", "codex", "--token", tok, "--note", "做到一半，下一步補邊界")
        self.assertIn("下一步補邊界", self.ok("inbox", "--as", "claude"))
        self.assertTrue(any("交接給 claude" in c["body"] for c in self.load()["comments"]))
        self.bad("note", "x", "--to", "codex", "--as", "claude", contains="--issue")

    def test_human_cannot_use_daw(self):
        self.bad("claim", "1", "--as", "guan", "--scope", "src/", contains="直接在 GitHub 上操作")

    def test_snapshot_and_backup(self):
        self.assertIn("看板快照", self.ok("snapshot"))
        self.assertIn("已備份", self.ok("backup"))


if __name__ == "__main__":
    unittest.main()
