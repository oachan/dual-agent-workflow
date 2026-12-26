"""End-to-end tests for daw against a fake GitHub. Run: python3 -m unittest discover -s tests"""
import json
import os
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


def issue(n, title, labels, blocked_by=()):
    return {"number": n, "title": title, "state": "open", "labels": list(labels), "blocked_by": list(blocked_by), "events": []}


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
             "DAW_GH": f"{shlex.quote(sys.executable)} {shlex.quote(str(FAKE))}", "FAKE_GH_STATE": str(self.state), "FAKE_GH_ACTOR": "guan-agents"}
        e.pop("DAW_AS", None)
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

    def fail(self, *args, contains="", **kw):
        r = self.run_daw(*args, **kw)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(contains, r.stderr)

    def human(self, *args):
        """Guan acting on GitHub from the phone."""
        e = {**self.env(), "FAKE_GH_ACTOR": "guan"}
        subprocess.run([sys.executable, str(FAKE), "api", *args[:-1], "--input", "-"] if isinstance(args[-1], dict) else
                       [sys.executable, str(FAKE), "api", *args], input=json.dumps(args[-1]) if isinstance(args[-1], dict) else None,
                       env=e, check=True, capture_output=True, text=True)

    def labels(self, n):
        return self.load()["issues"][str(n)]["labels"]

    # --- tests ---

    def test_claim_writes_labels_to_github(self):
        self.ok("claim", "1", "--as", "claude", "--scope", "src/")
        self.assertIn("status:claimed", self.labels(1))
        self.assertTrue(any("認領" in c["body"] for c in self.load()["comments"]))

    def test_state_shared_across_worktrees_and_outside_git(self):
        self.ok("claim", "2", "--as", "codex", "--scope", "tests/", cwd=self.wt)
        self.assertIn("codex 持有", self.ok("status", cwd=self.repo))
        where = self.ok("where", cwd=self.wt)
        self.assertNotIn("/.git", where.split("狀態檔：")[1])

    def test_concurrent_claims_only_one_wins(self):
        results = []
        def go(who):
            results.append(self.run_daw("claim", "4", "--as", who, "--scope", "src/").returncode)
        ts = [threading.Thread(target=go, args=(w,)) for w in ("claude", "codex") * 3]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(results.count(0), 1, results)

    def test_blocked_issue_cannot_be_claimed_and_flags_main_on_support(self):
        self.fail("claim", "3", "--as", "claude", "--scope", "src/", contains="違反「主線不依賴支線」")
        self.fail("doctor", contains="有問題")

    def test_owner_and_scope_rules(self):
        self.fail("claim", "2", "--as", "claude", "--scope", "x/", contains="負責人是 codex")
        self.ok("claim", "1", "--as", "claude", "--scope", "src/")
        self.fail("claim", "4", "--as", "codex", "--scope", "src/mail.py", contains="範圍和 #1")

    def test_lease_expires_lazily_then_main_takes_over(self):
        self.ok("claim", "2", "--as", "codex", "--scope", "tests/", cwd=self.wt)
        self.clock += 25 * 3600
        out = self.ok("status")
        self.assertIn("lease 已到期", out)
        self.assertNotIn("status:claimed", self.labels(2))
        self.assertIn("接手", self.ok("claim", "2", "--as", "claude", "--scope", "tests/"))
        self.assertIn("agent:claude", self.labels(2))
        self.assertNotIn("agent:codex", self.labels(2))

    def test_codex_offline_claim_is_queued_then_flushed(self):
        out = self.ok("claim", "2", "--as", "codex", "--scope", "tests/", cwd=self.wt, offline=True)
        self.assertIn("已排隊", out)
        self.assertNotIn("status:claimed", self.labels(2))
        self.ok("sync")  # e.g. Claude, which has network
        self.assertIn("status:claimed", self.labels(2))
        self.assertIn("codex 持有", self.ok("status"))

    def test_github_wins_when_guan_reassigns_or_closes(self):
        self.ok("claim", "2", "--as", "codex", "--scope", "tests/")
        self.human("--method", "DELETE", "repos/guan/gso/issues/2/labels/agent%3Acodex")
        self.human("--method", "POST", "repos/guan/gso/issues/2/labels", {"labels": ["agent:claude"]})
        self.ok("sync")
        self.assertIn("鎖已釋放", self.ok("inbox", "--as", "codex"))
        self.ok("claim", "1", "--as", "claude", "--scope", "src/")
        self.human("--method", "PATCH", "repos/guan/gso/issues/1", {"state": "closed", "state_reason": "not_planned"})
        self.ok("sync")
        self.assertNotIn("claude 持有", self.ok("status"))

    def test_only_guan_can_clear_needs_human(self):
        self.ok("escalate", "1", "--as", "claude", "--reason", "規格看法不同")
        self.assertIn("status:needs-human", self.labels(1))
        self.fail("claim", "1", "--as", "claude", "--scope", "src/", contains="在等 guan 決定")
        # an agent (bot account) removes the label directly on GitHub -> restored
        e = self.env()
        subprocess.run([sys.executable, str(FAKE), "api", "--method", "DELETE",
                        "repos/guan/gso/issues/1/labels/status%3Aneeds-human"], env=e, check=True, capture_output=True)
        self.ok("sync"); self.ok("sync")
        self.assertIn("status:needs-human", self.labels(1))
        # Guan removes it from the phone -> unlocked
        self.human("--method", "DELETE", "repos/guan/gso/issues/1/labels/status%3Aneeds-human")
        self.ok("sync")
        self.assertIn("已認領", self.ok("claim", "1", "--as", "claude", "--scope", "src/"))

    def test_review_optional_and_escalates_after_two_rounds(self):
        self.ok("claim", "1", "--as", "claude", "--scope", "src/")
        self.ok("request-review", "1", "--as", "claude")
        self.ok("complete", "1", "--as", "claude")  # not blocked by the pending review
        self.assertEqual(self.load()["issues"]["1"]["state"], "closed")
        self.ok("review", "1", "changes", "--as", "codex", "--note", "缺邊界測試")      # creates #5
        self.ok("review", "5", "changes", "--as", "codex", "--note", "還是缺")          # creates #6
        out = self.ok("review", "6", "changes", "--as", "codex", "--note", "第三次")
        self.assertIn("交給 guan 決定", out)
        self.assertIn("status:needs-human", self.labels(6))
        self.assertIn("agent:claude", self.labels(5))

    def test_human_cannot_use_daw_and_agents_cannot_review_own(self):
        self.fail("claim", "1", "--as", "guan", "--scope", "src/", contains="直接在 GitHub 上操作")
        self.fail("review", "1", "pass", "--as", "claude", contains="不能 review 自己的卡")

    def test_handoff_inbox_and_comment(self):
        self.ok("note", "介面在 src/api.py", "--issue", "2", "--to", "codex", "--as", "claude")
        self.assertIn("介面在", self.ok("inbox", "--as", "codex"))
        self.assertTrue(any("→ codex" in c["body"] for c in self.load()["comments"]))

    def test_waiting_and_snapshot(self):
        self.ok("escalate", "4", "--as", "codex", "--reason", "要不要做")
        self.assertIn("#4", self.ok("waiting"))
        self.assertIn("等人決定", self.ok("snapshot"))
        self.assertIn("已備份", self.ok("backup"))


if __name__ == "__main__":
    unittest.main()
