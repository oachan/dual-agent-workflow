"""protocol.md 的合併後核對指令：直接取出文件裡的指令，在暫存 repo 執行。"""
import os, re, shutil, subprocess, tempfile, unittest
from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "skill/dual-agent-workflow/references/protocol.md"


class MergeCheck(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        self.git("init", "-q", "-b", "main")
        self.commit("a.txt", "a\n" * 9)
        self.git("switch", "-q", "-c", "feature")
        self.reviewed = self.commit("b.txt", "reviewed\n")

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.t, env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name, text):
        (self.t / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-qm", name)
        return self.git("rev-parse", "HEAD")

    def merge(self, *a):
        self.git("switch", "-q", "main")
        self.git("merge", "-q", *(a or ("--no-ff", "--no-edit")), "feature")
        return self.git("rev-parse", "HEAD")

    def check(self, merged):
        blocks = [b for b in re.findall(r"```sh\n(.*?)```", DOC.read_text(encoding="utf-8"), re.S) if "merge-tree" in b]
        self.assertEqual(len(blocks), 1, "protocol.md 要有一段合併後核對的指令")
        script = blocks[0].replace("<受審 commit>", self.reviewed).replace("<合併 commit>", merged)
        return subprocess.run(["sh", "-c", script], cwd=self.t, env=self.env, capture_output=True, text=True).stdout.strip()

    def test_merge_commit_with_newer_main(self):
        self.git("switch", "-q", "main")
        self.commit("c.txt", "main moved\n")
        merged = self.merge()
        self.assertNotEqual(merged, self.reviewed)
        self.assertEqual(self.check(merged), "相同")

    def test_main_synced_into_branch_after_review(self):
        self.git("switch", "-q", "main")
        self.commit("c.txt", "main moved\n")
        self.git("switch", "-q", "feature")
        self.git("merge", "-q", "--no-edit", "main")
        self.assertEqual(self.check(self.merge()), "相同")

    def test_unreviewed_commit(self):
        self.commit("b.txt", "changed after review\n")
        self.assertEqual(self.check(self.merge()), "不同，停下回報")

    def test_change_slipped_into_merge_commit(self):
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "--no-commit", "feature")
        (self.t / "a.txt").write_text("slipped in\n")
        self.git("commit", "-qam", "merge")
        self.assertEqual(self.check(self.git("rev-parse", "HEAD")), "不同，停下回報")

    def test_conflict_and_missing_commit(self):
        self.git("switch", "-q", "main")
        self.commit("b.txt", "other\n")
        self.git("merge", "-q", "--no-commit", "-X", "ours", "feature")
        self.git("commit", "-qm", "merge")
        self.assertEqual(self.check(self.git("rev-parse", "HEAD")), "不同，停下回報")
        self.assertEqual(self.check("0" * 40), "不同，停下回報")


if __name__ == "__main__":
    unittest.main()
