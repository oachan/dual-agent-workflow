"""python3 -m unittest discover tests ；只用暫存 repo 和假的 gh，不連網路。"""
import hashlib, json, os, re, shutil, stat, subprocess, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skill/dual-agent-workflow"
VERSION = re.search(r"^版本：(\S+)", (SKILL / "SKILL.md").read_text(encoding="utf-8"), re.M)[1]
SNAP = ".dual-agent-workflow"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]


def skill_repo(where):
    """一份 skill repo：v1.1.0 用 5.5.0 的協作區塊，多一個 references/old.md；接著是目前版本。"""
    s = where / "skillrepo"
    k = s / "skill/dual-agent-workflow"
    shutil.copytree(SKILL, k, ignore=shutil.ignore_patterns("__pycache__"))
    g = lambda *a: subprocess.run([*GIT, *a], cwd=s, check=True, capture_output=True, env=dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1"))
    now = {p: (k / p).read_text(encoding="utf-8") for p in ("SKILL.md", "assets/AGENTS.section.md", "templates/pr.md")}
    (k / "SKILL.md").write_text(now["SKILL.md"].replace(VERSION, "1.1.0"), encoding="utf-8")
    (k / "assets/AGENTS.section.md").write_text((REPO / "tests/data/AGENTS.section.5.5.0.md").read_text(encoding="utf-8"), encoding="utf-8")
    (k / "templates/pr.md").write_text("舊範本\n", encoding="utf-8")
    (k / "references/old.md").write_text("舊規則\n", encoding="utf-8")
    g("init", "-q"); g("remote", "add", "origin", "https://x:SECRET@github.com/o/skill.git"); g("add", "-A"); g("commit", "-qm", "1.1.0"); g("tag", "v1.1.0")
    for p, text in now.items():
        (k / p).write_text(text, encoding="utf-8")
    (k / "references/old.md").unlink()
    g("add", "-A"); g("commit", "-qm", VERSION); g("tag", "-a", f"v{VERSION}", "-m", "x")
    return k / "scripts/project.py"


SHARED = Path(tempfile.mkdtemp()).resolve()
unittest.addModuleCleanup(shutil.rmtree, SHARED, True)
SCRIPT = skill_repo(SHARED)
GH = """#!/bin/sh
[ -f "$FAKE/offline" ] && { echo "error connecting to api.github.com" >&2; exit 1; }
case "$1 $2" in
"repo view") echo PRIVATE;;
"label list") cat "$FAKE/labels";;
"label create") if [ -f "$FAKE/fail" ] && [ "$3" = blocked ]; then echo "HTTP 403" >&2; exit 1; fi; echo "$3" >> "$FAKE/labels";;
esac
"""


class T(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.fake, self.r = self.t / "fake", self.t / "repo"
        (self.fake / "bin").mkdir(parents=True)
        gh = self.fake / "bin/gh"
        gh.write_text(GH)
        gh.chmod(0o755)
        (self.fake / "labels").write_text("bug\n")
        self.r.mkdir()
        self.env = dict(os.environ, FAKE=str(self.fake), HOME=str(self.t), PATH=f"{self.fake}/bin:{os.environ['PATH']}",
                        GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q")
        self.git("remote", "add", "origin", "https://x:SECRET@github.com/o/r.git")

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.r, env=self.env, check=True, capture_output=True, text=True).stdout

    def go(self, *a, code=0, cwd=None, script=SCRIPT):
        p = subprocess.run([sys.executable, str(script), *a], cwd=cwd or self.r, env=self.env, capture_output=True, text=True)
        self.assertNotIn("Traceback", p.stderr)
        self.assertNotIn("SECRET", p.stdout + p.stderr)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def tree(self):
        return {str(p.relative_to(self.t)): (p.read_bytes(), p.stat().st_mtime_ns) for p in self.t.rglob("*")
                if p.is_file() and p.relative_to(self.t).parts[0] != "Library"}  # macOS 內建 Python 的快取

    def put(self, rel, text):
        p = self.r / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode())
        return p

    def text(self, rel):
        return (self.r / rel).read_bytes().decode()

    def install(self):
        for d in (".claude", ".agents"):
            (self.t / d / "skills").mkdir(parents=True)
            (self.t / d / "skills/dual-agent-workflow").symlink_to(SKILL)

    def test_new_repo_from_subdirectory(self):
        sub = self.r / "a/b"
        sub.mkdir(parents=True)
        before = self.tree()
        self.assertIn("沒有寫入任何東西", self.go("init", cwd=sub))
        self.assertEqual(before, self.tree())
        self.go("init", "--apply", cwd=sub)
        a = self.text("AGENTS.md")
        self.assertIn(f"begin v{VERSION} ", a)
        self.assertIn("GitHub repo：o/r；", a)
        body = a.replace("`<agent>/<issue>-<簡述>`", "").replace("<agent>", "")
        self.assertNotRegex(body, r"<(?!!--)")
        self.assertTrue(self.text("CLAUDE.md").startswith("@AGENTS.md\n"))
        self.assertTrue((self.r / ".github/ISSUE_TEMPLATE/task.md").is_file())
        self.assertTrue((self.r / ".github/pull_request_template.md").is_file())
        self.assertEqual(len((self.fake / "labels").read_text().split()), 6)
        self.assertFalse(any(sub.iterdir()))
        self.assertEqual(self.git("log", "--all", "--oneline"), "")
        before = self.tree()
        self.assertIn("沒有可以自動補的項目", self.go("init"))
        self.go("init", "--apply")
        self.assertEqual(before, self.tree())
        self.install()
        self.go("check")

    def test_existing_files_are_kept(self):
        self.put("AGENTS.md", "# 規則\n一定要測試")
        self.git("add", "-A")
        self.put("AGENTS.md", "# 規則\n一定要測試，未提交")
        self.put("CLAUDE.md", "# Claude\r\n專屬設定\r\n")
        self.put(".github/ISSUE_TEMPLATE/task.md", "## 目標\n自訂\n")
        self.put("docs/PULL_REQUEST_TEMPLATE.md", "自訂")
        os.chmod(self.r / "AGENTS.md", 0o600)
        out = self.go("init", "--apply")
        self.assertTrue(self.text("AGENTS.md").startswith("# 規則\n一定要測試，未提交\n\n<!-- dual"))
        self.assertEqual(stat.S_IMODE((self.r / "AGENTS.md").stat().st_mode), 0o600)
        self.assertEqual(self.text("CLAUDE.md"), "@AGENTS.md\r\n\r\n# Claude\r\n專屬設定\r\n")
        self.assertEqual(self.text(".github/ISSUE_TEMPLATE/task.md"), "## 目標\n自訂\n")
        self.assertFalse((self.r / ".github/pull_request_template.md").exists())
        self.assertIn("沒有這些段落", out)
        saved = list((self.r / ".git/dual-agent-workflow-backup").rglob("AGENTS.md"))
        self.assertEqual(saved[0].read_text(encoding="utf-8"), "# 規則\n一定要測試，未提交")
        before = self.tree()
        self.go("init", "--apply")
        self.assertEqual(before, self.tree())

    def test_claude_symlink_and_reference_in_code(self):
        self.put("AGENTS.md", "x\n")
        (self.r / "CLAUDE.md").symlink_to("AGENTS.md")
        self.go("init", "--apply")
        self.assertTrue((self.r / "CLAUDE.md").is_symlink())
        (self.r / "CLAUDE.md").unlink()
        self.put("CLAUDE.md", "```\n@AGENTS.md\n```\n")
        self.go("init", "--apply")
        self.assertTrue(self.text("CLAUDE.md").startswith("@AGENTS.md\n\n```"))

    def test_symlink_outside_repo_is_not_touched(self):
        out = self.t / "outside.md"
        out.write_text("別的專案")
        (self.r / "AGENTS.md").symlink_to(out)
        self.assertIn("[衝突] AGENTS.md", self.go("init", "--apply", code=1))
        self.assertEqual(out.read_text(), "別的專案")

    def old_skill(self):
        """一份 skill：第一個 commit 是 1.0.0，現在是目前版本。"""
        s = self.t / "skillrepo"
        shutil.copytree(SKILL, s / "skill/dual-agent-workflow")
        sec, skill = s / "skill/dual-agent-workflow/assets/AGENTS.section.md", s / "skill/dual-agent-workflow/SKILL.md"
        now = sec.read_text(encoding="utf-8"), skill.read_text(encoding="utf-8")
        g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=s, env=self.env, check=True, capture_output=True)
        sec.write_text(now[0].replace("\n### 專案例外", "\n### 核心規則\n0. 舊規則\n\n### 專案例外"), encoding="utf-8")  # 5.1.0 以前的完整格式
        skill.write_text(now[1].replace(VERSION, "1.0.0"), encoding="utf-8")
        g("init", "-q"); g("add", "-A"); g("commit", "-qm", "old"); g("tag", "v1.0.0")
        script = s / "skill/dual-agent-workflow/scripts/project.py"
        self.go("init", "--apply", script=script)
        sec.write_text(now[0], encoding="utf-8")
        skill.write_text(now[1], encoding="utf-8")
        g("add", "-A"); g("commit", "-qm", "new"); g("tag", f"v{VERSION}")
        return script

    def test_upgrade_keeps_settings_and_exceptions(self):
        script = self.old_skill()
        a = self.text("AGENTS.md")
        self.assertIn("0. 舊規則", a)
        a = a.replace("專案負責人：repo 擁有者", "專案負責人：小明").replace("### 專案例外\n- 無", "### 專案例外\n- 要先跑測試")
        self.put("AGENTS.md", "開頭\n" + a + "結尾\n")
        before = self.tree()
        self.go("init", "--apply", script=script)  # 沒有要求升級就不換規則
        self.assertEqual(before, self.tree())
        self.go("init", "--apply", "--upgrade", VERSION, script=script)
        a = self.text("AGENTS.md")
        self.assertNotIn("0. 舊規則", a)
        for s in ("專案負責人：小明", "### 專案例外\n- 要先跑測試\n<!--", f"begin v{VERSION} "):
            self.assertIn(s, a)
        self.assertTrue(a.startswith("開頭\n") and a.endswith("結尾\n"))
        self.assertIn("[完成] AGENTS.md", self.go("check", script=script, code=3))

    def test_only_version_differs(self):
        self.go("init", "--apply")
        old = self.text("AGENTS.md").replace(f"begin v{VERSION} ", "begin v5.0.9 ").replace("專案例外\n- 無", "專案例外\n- 要先跑測試")
        self.put("AGENTS.md", old)
        self.assertIn("[完成] AGENTS.md", self.go("init", "--apply"))
        self.assertEqual(self.text("AGENTS.md"), old)
        self.put("AGENTS.md", old.replace("- 技術文件：README.md\n", ""))
        self.go("init", "--apply")
        self.assertIn("- 技術文件：README.md", self.text("AGENTS.md"))
        self.assertIn("- 要先跑測試", self.text("AGENTS.md"))
        self.put("AGENTS.md", old.replace("這裡不重寫", "我們自己改的"))
        self.assertIn("[衝突] AGENTS.md", self.go("init", "--apply", code=1))

    def test_own_headings_in_block_are_kept(self):
        script = self.old_skill()
        old = self.text("AGENTS.md")
        own = "### 我們的測試\n- 要先跑測試\n"
        self.put("AGENTS.md", old.replace("\n### 核心規則", "\n" + own + "\n### 核心規則"))  # 舊格式，加在設定後面
        self.go("init", "--apply", "--upgrade", VERSION, script=script)
        self.assertIn(own, self.text("AGENTS.md"))
        self.assertNotIn("0. 舊規則", self.text("AGENTS.md"))
        thin = self.text("AGENTS.md")
        self.go("init", "--apply", "--replace-block", script=script)  # 精簡格式
        self.assertEqual(self.text("AGENTS.md"), thin)

    def test_own_text_is_never_lost(self):
        """在區塊的每一行後面插入自己的內容，不管哪種標題，更新後都要還在。"""
        script = self.old_skill()
        old = self.text("AGENTS.md")
        self.go("init", "--apply", "--upgrade", VERSION, script=script)
        for block in (old, self.text("AGENTS.md")):
            lines = block.rstrip("\n").split("\n")
            for i in range(len(lines) + 1):
                for title in ("", "### 核心規則\n", "  ### 自訂\n", "自訂\n---\n"):
                    self.put("AGENTS.md", "\n".join(lines[:i] + [title + "- 自己的內容"] + lines[i:]) + "\n")
                    p = subprocess.run([sys.executable, str(script), "init", "--apply", "--replace-block", "--no-github"], cwd=self.r, env=self.env, capture_output=True, text=True)
                    self.assertNotIn("Traceback", p.stderr)
                    self.assertIn("- 自己的內容", self.text("AGENTS.md"), (i, title))

    def test_old_claude_template_is_updated(self):
        script = self.old_skill()
        claude, assets = self.text("CLAUDE.md"), script.parents[1] / "assets/CLAUDE.md"
        assets.write_text("@AGENTS.md\n新範本\n", encoding="utf-8")
        for a in (("commit", "-qam", "template"), ("tag", "-f", f"v{VERSION}")):
            subprocess.run([*GIT, *a], cwd=assets.parent, env=self.env, check=True, capture_output=True)
        self.go("init", "--apply", "--upgrade", VERSION, script=script)
        self.assertEqual(self.text("CLAUDE.md"), "@AGENTS.md\n新範本\n")
        self.put("CLAUDE.md", claude + "自己加的\n")
        self.go("init", "--apply", script=script)
        self.assertEqual(self.text("CLAUDE.md"), claude + "自己加的\n")

    def test_edited_block_is_a_conflict(self):
        script = self.old_skill()
        self.put("AGENTS.md", self.text("AGENTS.md").replace("0. 舊規則", "0. 我們自己改的"))
        before = self.text("AGENTS.md")
        self.assertIn("[衝突] AGENTS.md", self.go("init", "--apply", script=script, code=1))
        self.assertEqual(before, self.text("AGENTS.md"))
        self.go("init", "--apply", "--replace-block", script=script)
        a = self.text("AGENTS.md")
        self.assertNotIn("核心規則", a)
        self.assertIn("### 專案例外\n0. 我們自己改的\n<!--", a)
        self.assertIn("[完成] AGENTS.md", self.go("check", script=script, code=3))

    def test_broken_or_newer_block(self):
        self.go("init", "--apply")
        good = self.text("AGENTS.md")
        for bad in (good + good, good.replace("<!-- dual-agent-workflow:end -->", ""), good.replace(f"begin v{VERSION}", "begin v99.0.0"),
                    good.replace("### 專案例外\n- 無", "### 專案例外 \n- 要先跑測試")):
            self.put("AGENTS.md", bad)
            self.go("init", "--apply", "--replace-block", code=1)
            self.assertEqual(self.text("AGENTS.md"), bad)

    def test_offline_no_remote_and_partial_labels(self):
        (self.fake / "offline").touch()
        self.assertIn("[無法查驗] GitHub 標籤", self.go("init", "--apply", code=3))
        self.assertTrue((self.r / "AGENTS.md").exists())
        (self.fake / "offline").unlink()
        (self.fake / "fail").touch()
        self.assertIn("還沒建立的標籤：blocked", self.go("init", "--apply", code=1))
        (self.fake / "fail").unlink()
        self.go("init", "--apply")
        self.assertEqual(sorted((self.fake / "labels").read_text().split()), sorted(["bug", "agent:claude", "agent:codex", "needs:owner", "blocked", "review:requested"]))
        self.git("remote", "remove", "origin")
        self.assertIn("沒有設定 remote", self.go("check", code=3))
        self.git("remote", "add", "a", "git@github.com:o/a.git")
        self.git("remote", "add", "b", "git@github.com:o/b.git")
        self.assertIn("有多個 remote", self.go("check", code=3))

    def test_repo_is_filled_in_later(self):
        self.git("remote", "remove", "origin")
        self.assertIn("沒有設定 remote", self.go("init", "--apply", code=3))
        self.assertIn("還是「待補」", self.go("check", code=3))
        self.git("remote", "add", "origin", "git@github.com:o/r.git")
        self.go("init", "--apply")
        self.assertIn("GitHub repo：o/r；", self.text("AGENTS.md"))

    def test_remote_formats(self):
        for url, want in {"git@github.com:o/r.git": "GitHub o/r｜", "https://github.com/o/r": "GitHub o/r｜", "ssh://git@ghe.example.com:22/o/r.git": "GitHub ghe.example.com/o/r｜",
                          "../x/y": "GitHub 未知｜", "/a/b/c": "GitHub 未知｜", "file:///a/b/c": "GitHub 未知｜"}.items():
            self.git("remote", "set-url", "origin", url)
            self.assertIn(want, self.go("init"), url)

    @unittest.skipIf(os.geteuid() == 0, "root 不受權限限制")
    def test_failure_midway_restores_files(self):
        self.put("AGENTS.md", "原本\n")
        (self.r / ".github").mkdir()
        os.chmod(self.r / ".github", 0o500)
        try:
            self.assertIn("已全部還原", self.go("init", "--apply", code=2))
        finally:
            os.chmod(self.r / ".github", 0o700)
        self.assertEqual(self.text("AGENTS.md"), "原本\n")
        self.assertFalse((self.r / "CLAUDE.md").exists())
        self.assertEqual((self.fake / "labels").read_text(), "bug\n")
        self.go("init", "--apply")

    def test_existing_temp_named_files_survive(self):
        names = [f"{d}{n}.daw-tmp" for d, n in (("", "AGENTS.md"), ("", "CLAUDE.md"), (".github/", "pull_request_template.md"))]
        for n in names:
            self.put(n, f"我的檔案 {n}")
        self.put("AGENTS.md", "原本\n")
        listing = lambda: sorted(str(p.relative_to(self.r)) for p in self.r.rglob("*") if not {".git", SNAP} & set(p.relative_to(self.r).parts))
        intact = lambda: [self.assertEqual(self.text(n), f"我的檔案 {n}") for n in names]
        before = listing()
        if os.geteuid():
            os.chmod(self.r / ".github", 0o500)  # 寫到一半失敗
            try:
                self.go("init", "--apply", code=2)
            finally:
                os.chmod(self.r / ".github", 0o700)
            self.assertEqual(listing(), before)
            intact()
        for _ in range(2):  # 成功、重跑
            self.go("init", "--apply")
            intact()
            self.assertEqual(listing(), sorted(before + ["CLAUDE.md", ".github/ISSUE_TEMPLATE", ".github/ISSUE_TEMPLATE/task.md", ".github/pull_request_template.md"]))

    def test_conflicting_flow_rules(self):
        bad = ["Codex 必須審查每一個 PR。", "需求需先在 Notion 核准。", "PR 開好後，由 Codex 審查，不必等其他人。", "Every pull request must be reviewed by Codex.", "Approval in Jira is required before work starts.", "設計要經外部平台批准才能開工"]
        fine = ["PR 不經 Codex 審核。", "Codex 不審 PR。", "不需要在 Notion 核准。", "Codex 審核母單。", "Notion 放長期規劃。", "PR 由專案負責人核准後合併。"]
        self.put("AGENTS.md", "\n".join(bad + fine) + "\n")
        self.go("init", "--apply")
        self.assertTrue(self.text("AGENTS.md").startswith("\n".join(bad + fine) + "\n"))
        for cmd in ("init", "check"):
            out = self.go(cmd, code=0 if cmd == "init" else 3)
            self.assertEqual(sorted(set(map(int, re.findall(r"AGENTS\.md:(\d+)", out)))), list(range(1, len(bad) + 1)), out)

    def test_claude_references(self):
        code = "```md\n@AGENTS.md\n```\n~~~~\n~~~\n@AGENTS.md\n~~~~\n    @AGENTS.md\n用 `@AGENTS.md` 引用\n<!-- @AGENTS.md -->\n"
        for text, state in ((f"@AGENTS.md\n中間\n@AGENTS.md\n{code}", "衝突"), ("@AGENTS.md\n規則見 @./AGENTS.md。\n", "衝突"), (f"@AGENTS.md\n{code}", "完成"), ("規則見 @AGENTS.md。\n", "完成")):
            self.put("CLAUDE.md", text)
            out = self.go("init", "--apply", code=1 if state == "衝突" else 0)
            self.assertIn(f"[{state}] CLAUDE.md", out, text)
            self.assertEqual(self.text("CLAUDE.md"), text)
        self.put("CLAUDE.md", "@AGENTS.md\n中間\n@AGENTS.md\n")
        self.assertIn("第 1、3 行", self.go("check", code=1))
        self.put("CLAUDE.md", code)
        self.go("init", "--apply")
        self.assertEqual(self.text("CLAUDE.md"), "@AGENTS.md\n\n" + code)

    def test_linked_worktree(self):
        self.put("a.md", "x")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x")
        self.git("worktree", "add", "-q", str(self.t / "wt"))
        (self.t / "wt/sub").mkdir()
        self.go("init", "--apply", cwd=self.t / "wt/sub")
        self.assertTrue((self.t / "wt/AGENTS.md").is_file())
        self.assertFalse((self.r / "AGENTS.md").exists())

    def test_old_rules_are_listed(self):
        self.put("CLAUDE.md", "@AGENTS.md\n提交 PR 供 Codex 審查。\n")
        self.put("docs/engineering-workflow.md", "先開設計卡\n")  # 還沒 git add 也要查到
        out = self.go("init")
        self.assertIn("CLAUDE.md:2", out)
        self.assertIn("docs/engineering-workflow.md:1", out)
        self.go("init", "--apply")
        self.assertNotIn("[提醒] AGENTS.md", self.go("init"))

    def test_wrong_place(self):
        self.go("init", cwd=self.t, code=2)
        self.go("init", cwd=SCRIPT.parent, code=2)
        self.go("check", "--apply", code=2)

    def test_check_reports_different_versions(self):
        self.install()
        other = self.t / ".agents/skills/dual-agent-workflow"
        other.unlink()
        other.mkdir()
        (other / "SKILL.md").write_text("版本：1.0.0\n", encoding="utf-8")
        before = self.tree()
        self.assertIn("讀到不同版本", self.go("check", code=1))
        self.assertEqual(before, self.tree())


if __name__ == "__main__":
    unittest.main()
