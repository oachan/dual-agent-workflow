"""專案自己的 skill 快照：建立、固定、升級、衝突、遷移與回退。"""
import hashlib, importlib.util, io, json, os, shutil, signal, subprocess, sys, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import test_project as base
from test_project import GIT, REPO, SCRIPT, SNAP, VERSION


class Snapshot(base.T):
    def lock(self, root=None):
        return json.loads(((root or self.r) / SNAP / "lock.json").read_text(encoding="utf-8"))

    def files(self, root=None):
        d = (root or self.r) / SNAP
        return {str(p.relative_to(d)): p.read_bytes() for p in d.rglob("*") if p.is_file()}

    def commit(self, text, root=None):
        for a in (("add", "-A"), ("commit", "-qm", text)):
            subprocess.run([*GIT, *a], cwd=root or self.r, env=self.env, check=True, capture_output=True)

    def source(self, *a):
        return subprocess.run(["git", *a], cwd=SCRIPT.parents[1], check=True, capture_output=True).stdout

    def test_snapshot_matches_source_and_rerun_changes_nothing(self):
        self.assertIn(SNAP, self.go("init"))
        self.assertFalse((self.r / SNAP).exists())
        self.go("init", "--apply")
        lock, files = self.lock(), self.files()
        self.assertEqual(lock["version"], VERSION)
        self.assertEqual(lock["source"], "github.com/o/skill")
        self.assertEqual(lock["commit"], self.source("rev-parse", f"v{VERSION}^{{commit}}").decode().strip())
        del files["lock.json"]
        self.assertEqual(set(files), set(lock["files"]))
        self.assertIn("references/protocol.md", files)
        self.assertFalse([f for f in files if f.startswith(("scripts", "assets"))])
        for rel, data in files.items():
            self.assertEqual(data, self.source("show", f"{lock['commit']}:./{rel}"))
            self.assertEqual(hashlib.sha256(data).hexdigest(), lock["files"][rel])
        block = self.text("AGENTS.md")
        self.assertIn(f"{SNAP}/SKILL.md", block)
        self.assertNotIn("raw.githubusercontent", block)
        before = self.tree()
        self.go("init", "--apply")
        self.go("init", "--apply", "--upgrade", VERSION)
        self.assertEqual(before, self.tree())

    def test_projects_stay_on_their_own_version(self):
        other = self.t / "other"
        other.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=other, env=self.env, check=True)
        for root in (self.r, other):
            self.go("init", "--apply", "--no-github", "--upgrade", "1.1.0", cwd=root, code=3)
            self.assertEqual(self.lock(root)["version"], "1.1.0")
            self.assertEqual((root / ".github/pull_request_template.md").read_text(encoding="utf-8"), "舊範本\n")
            self.commit("1.1.0", root)
        before = self.tree()
        self.assertIn("--upgrade", self.go("init", "--apply", "--no-github", code=3))  # 一般初始化只提醒有新版
        self.assertEqual(before, self.tree())
        self.assertIn("references/old.md", self.go("init", "--no-github", "--upgrade", VERSION))  # 預覽看得到差異
        self.assertEqual(before, self.tree())
        self.go("init", "--apply", "--no-github", "--upgrade", VERSION, code=3)
        self.assertEqual(self.lock()["version"], VERSION)
        self.assertNotIn("references/old.md", self.files())
        self.assertNotEqual(self.text(".github/pull_request_template.md"), "舊範本\n")
        self.assertEqual(self.lock(other)["version"], "1.1.0")
        self.assertEqual(subprocess.run(["git", "status", "--short"], cwd=other, env=self.env, capture_output=True, text=True).stdout, "")
        self.commit("upgrade")
        self.git(*GIT[1:], "revert", "--no-edit", "HEAD")
        self.assertEqual(self.lock()["version"], "1.1.0")
        self.assertIn("references/old.md", self.files())
        self.assertIn(f"[完成] {SNAP}", self.go("check", "--no-github", code=3))

    def migrate(self, block):
        text = (REPO / "tests/data/AGENTS.section.5.5.0.md").read_text(encoding="utf-8")
        for old, new in {"v<版號>": "v5.5.0", "<owner/name>": "o/r", "<稱呼或角色>": "小明", "<沒有就寫「無」>": "要先跑測試"}.items():
            text = text.replace(old, new)
        self.put("AGENTS.md", "開頭\n\n" + block(text) + "\n結尾\n")

    def test_migrate_from_public_main(self):
        self.migrate(lambda t: t.replace("v5.5.0", "v1.1.0"))
        self.go("init", "--apply")
        a = self.text("AGENTS.md")
        for keep in ("開頭\n", "\n結尾\n", "專案負責人：小明", "### 專案例外\n- 要先跑測試\n", f"{SNAP}/SKILL.md"):
            self.assertIn(keep, a)
        self.assertNotIn("raw.githubusercontent", a)
        self.assertEqual(self.lock()["version"], VERSION)

    def test_edited_block_writes_neither_block_nor_snapshot(self):
        self.migrate(lambda t: t.replace("v5.5.0", "v1.1.0").replace("這裡不重寫", "我們自己改的"))
        self.put(".github/pull_request_template.md", "舊範本\n")
        before = self.text("AGENTS.md")
        self.assertIn("[衝突] AGENTS.md", self.go("init", "--apply", code=1))
        self.assertEqual(self.text("AGENTS.md"), before)
        self.assertEqual(self.text(".github/pull_request_template.md"), "舊範本\n")
        self.assertFalse((self.r / SNAP).exists())
        self.go("init", "--apply", "--replace-block")
        self.assertIn("我們自己改的", self.text("AGENTS.md").split("### 專案例外")[1])
        self.assertTrue((self.r / SNAP / "lock.json").is_file())

    def test_damaged_snapshot_is_never_overwritten(self):
        self.go("init", "--apply", "--upgrade", "1.1.0")
        good = self.t / "good"
        shutil.copytree(self.r / SNAP, good)
        d = self.r / SNAP

        def relock(change):
            lock = self.lock()
            change(lock)
            (d / "lock.json").write_text(json.dumps(lock), encoding="utf-8")

        def both():  # 檔案和紀錄一起改，仍和來源 commit 不同
            (d / "SKILL.md").write_text("改過", encoding="utf-8")
            relock(lambda l: l["files"].update({"SKILL.md": hashlib.sha256("改過".encode()).hexdigest()}))

        cases = {
            "改過": lambda: (d / "SKILL.md").write_text("改過", encoding="utf-8"),
            "少檔": lambda: (d / "references/protocol.md").unlink(),
            "多檔": lambda: (d / "references/mine.md").write_text("我的", encoding="utf-8"),
            "沒有紀錄": lambda: (d / "lock.json").unlink(),
            "紀錄壞掉": lambda: (d / "lock.json").write_text("{", encoding="utf-8"),
            "紀錄不是物件": lambda: (d / "lock.json").write_text("[]", encoding="utf-8"),
            "路徑跑出去": lambda: relock(lambda l: l["files"].update({"../AGENTS.md": "0" * 64})),
            "一起改": both,
            "版本不符": lambda: relock(lambda l: l.update(version="1.2.0")),
            "symlink": lambda: ((d / "SKILL.md").unlink(), (d / "SKILL.md").symlink_to(good / "SKILL.md")),
            "資料夾是 symlink": lambda: (shutil.rmtree(d), d.symlink_to(good)),
        }
        for name, damage in cases.items():
            with self.subTest(name):
                damage()
                before = self.tree()
                self.assertIn(f"[衝突] {SNAP}", self.go("check", code=1))
                self.assertIn(f"[衝突] {SNAP}", self.go("init", "--apply", "--upgrade", VERSION, code=1))
                self.assertEqual(before, self.tree())
            d.unlink() if d.is_symlink() else shutil.rmtree(d)
            shutil.copytree(good, d)
        (d / ".DS_Store").write_text("x")
        self.assertIn(f"[完成] {SNAP}", self.go("check", code=3))

    def test_incomplete_or_unknown_source(self):
        self.assertIn("v9.9.9", self.go("init", "--apply", "--upgrade", "9.9.9", code=1))
        self.assertFalse((self.r / SNAP).exists())
        self.assertFalse((self.r / "AGENTS.md").exists())
        script = base.skill_repo(self.t)
        k = script.parents[1]
        g = lambda *a: subprocess.run([*GIT, *a], cwd=k, env=self.env, check=True, capture_output=True)
        for rel in ("templates/issue.md", "references/protocol.md"):
            (k / rel).unlink()
            g("commit", "-qam", "incomplete"); g("tag", "-f", f"v{VERSION}")
            self.assertIn("不完整", self.go("init", "--apply", script=script, code=1))
            self.assertFalse((self.r / SNAP).exists())
        copy = self.t / "plain"  # 沒有 Git 紀錄的安裝
        shutil.copytree(base.SKILL, copy)
        self.assertIn(f"[衝突] {SNAP}", self.go("init", "--apply", script=copy / "scripts/project.py", code=1))
        self.assertFalse((self.r / SNAP).exists())

    def test_edited_installation_writes_nothing(self):
        for rel in ("references/protocol.md", "assets/CLAUDE.md"):
            with self.subTest(rel):
                where = self.t / rel.split("/")[0]
                where.mkdir()
                script = base.skill_repo(where)
                p = script.parents[1] / rel
                p.write_text(p.read_text(encoding="utf-8") + "沒有提交的修改\n", encoding="utf-8")
                self.assertIn("本機修改", self.go("init", "--apply", script=script, code=1))
                self.assertEqual([p.name for p in self.r.iterdir()], [".git"])

    def test_lost_snapshot_is_not_replaced_by_another_version(self):
        self.go("init", "--apply", "--upgrade", "1.1.0")
        self.commit("1.1.0")
        shutil.rmtree(self.r / SNAP)
        for args, code in ((("check",), 1), (("init", "--apply"), 1)):
            self.assertIn("git restore", self.go(*args, code=code))
            self.assertFalse((self.r / SNAP).exists())
        (self.r / "AGENTS.md").unlink()  # 入口也不見時，Git 紀錄仍看得出來
        self.assertIn(f"[衝突] {SNAP}", self.go("init", "--apply", code=1))
        self.go("init", "--apply", "--upgrade", "1.1.0")  # 明確指定版本才重建
        self.assertEqual(self.lock()["version"], "1.1.0")

    def test_entry_conflict_stops_the_upgrade(self):
        self.go("init", "--apply", "--upgrade", "1.1.0")
        self.put("other.md", "別的規則\n")
        (self.r / "CLAUDE.md").unlink()
        (self.r / "CLAUDE.md").symlink_to("other.md")
        before = self.tree()
        self.go("init", "--apply", "--upgrade", VERSION, code=1)
        self.assertEqual(before, self.tree())

    def test_plain_init_after_the_skill_moves_on(self):
        """安裝的 skill 之後改了共用規則與 CLAUDE.md 範本，一般 init 只補設定，不換規則。"""
        self.git("remote", "remove", "origin")
        script = base.skill_repo(self.t)
        self.go("init", "--apply", "--no-github", script=script, code=3)
        k = script.parents[1]
        for rel, old, new in (("SKILL.md", f"版本：{VERSION}", "版本：99.0.0"), ("assets/AGENTS.section.md", "這裡不重寫", "這裡不再重寫"), ("assets/CLAUDE.md", "@AGENTS.md", "@AGENTS.md\n\n新的一行")):
            p = k / rel
            self.assertIn(old, p.read_text(encoding="utf-8"))
            p.write_text(p.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
        for a in (("commit", "-qam", "99"), ("tag", "v99.0.0")):
            subprocess.run([*GIT, *a], cwd=k, env=self.env, check=True, capture_output=True)
        first, claude = self.text("AGENTS.md"), self.text("CLAUDE.md")
        self.assertIn("GitHub repo：待補", first)
        spaced = first.replace("### 本專案設定\n", "### 本專案設定\n\n")
        self.assertNotEqual(first, spaced)
        for agents in (first, spaced):  # 標題下有空白行也一樣
            self.put("AGENTS.md", agents)
            self.go("init", "--apply", "--no-github", "--repo", "o/r", script=script, code=3)
            self.assertEqual(self.text("AGENTS.md"), agents.replace("GitHub repo：待補", "GitHub repo：o/r"))
        self.assertEqual(self.text("CLAUDE.md"), claude)

    def test_moved_tag_is_reported(self):
        script = base.skill_repo(self.t)
        self.go("init", "--apply", script=script)
        g = lambda *a: subprocess.run([*GIT, *a], cwd=script.parent, env=self.env, check=True, capture_output=True)
        g("commit", "-q", "--allow-empty", "-m", "x"); g("tag", "-f", f"v{VERSION}")
        for args in (("init", "--apply", "--upgrade", VERSION), ("init", "--apply"), ("check",)):
            self.assertIn(f"標籤 v{VERSION} 現在指到", self.go(*args, script=script, code=1))

    def test_different_global_versions_do_not_matter(self):
        self.install()
        self.go("init", "--apply", "--upgrade", "1.1.0")
        other = self.t / ".agents/skills/dual-agent-workflow"
        other.unlink()
        other.mkdir()
        (other / "SKILL.md").write_text("版本：1.0.0\n", encoding="utf-8")
        before = self.tree()
        self.assertIn("以專案的快照為準", self.go("check"))
        self.assertEqual(before, self.tree())

    def test_crlf_checkout_is_not_a_change(self):
        self.go("init", "--apply")
        p = self.r / SNAP / "SKILL.md"
        p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
        self.assertIn(f"[完成] {SNAP}", self.go("check", "--no-github", code=3))

    def test_ignored_snapshot_is_pointed_out(self):
        self.put(".gitignore", f"{SNAP}/templates/\n")
        self.assertIn(f"{SNAP}/templates/issue.md", self.go("init", "--apply"))
        self.assertIn(".gitignore", self.go("check", code=3))

    def test_file_added_by_the_upgrade_is_ignored(self):
        script = base.skill_repo(self.t)
        self.go("init", "--apply", "--upgrade", "1.1.0", script=script)
        k = script.parents[1]
        (k / "references/new.md").write_text("新規則\n", encoding="utf-8")
        for a in (("add", "-A"), ("commit", "-qm", "new"), ("tag", "-f", f"v{VERSION}")):
            subprocess.run([*GIT, *a], cwd=k, env=self.env, check=True, capture_output=True)
        self.put(".gitignore", f"{SNAP}/references/new.md\n")
        self.assertIn(f"讀不到：{SNAP}/references/new.md", self.go("init", "--apply", "--upgrade", VERSION, script=script))

    def module(self):
        spec = importlib.util.spec_from_file_location("project_script", SCRIPT)
        m = importlib.util.module_from_spec(spec)
        sys.dont_write_bytecode, old = True, sys.dont_write_bytecode
        spec.loader.exec_module(m)
        sys.dont_write_bytecode = old
        return m

    def upgrade_with(self, m, **patches):
        """在測試程序裡執行升級，讓指定的 os 函式出錯；回傳結束碼與輸出。"""
        for sig in (signal.SIGINT, signal.SIGTERM):
            self.addCleanup(signal.signal, sig, signal.getsignal(sig))
        argv, out = ["project.py", "init", "--apply", "--no-github", "--upgrade", VERSION, "--dir", str(self.r)], io.StringIO()
        with mock.patch.object(sys, "argv", argv), mock.patch.multiple(m.os, **patches), mock.patch("sys.stdout", out), mock.patch("sys.stderr", out):
            return m.main(), out.getvalue()

    def plain(self):
        return {k: v[0] for k, v in self.tree().items() if "/.git/" not in k}

    def test_failed_swap_restores_everything(self):
        self.go("init", "--apply", "--no-github", "--upgrade", "1.1.0", code=3)
        before, m, rename = self.plain(), self.module(), os.rename
        for failing, late, error in [(n, late, e) for n in (1, 2) for late in (False, True) for e in (OSError("磁碟壞了"), KeyboardInterrupt())]:
            calls = []

            def flaky(a, b):
                calls.append(a)
                if len(calls) == failing and not late:
                    raise error
                rename(a, b)
                if len(calls) == failing:
                    raise error
            with self.subTest(failing=failing, late=late, error=error):
                self.assertEqual(self.upgrade_with(m, rename=flaky)[0], 2)
                self.assertEqual(before, self.plain())
                self.assertEqual([p.name for p in self.r.iterdir() if p.name.startswith(SNAP)], [SNAP])

    def test_restore_keeps_edits_made_meanwhile(self):
        self.go("init", "--apply", "--no-github", "--upgrade", "1.1.0", code=3)

        def flaky(a, b):
            self.put(".github/pull_request_template.md", "別人剛改的\n")
            raise OSError("磁碟壞了")
        code, out = self.upgrade_with(self.module(), rename=flaky)
        self.assertEqual(code, 2)
        self.assertEqual(self.text(".github/pull_request_template.md"), "別人剛改的\n")
        self.assertIn(".github/pull_request_template.md", out)
        self.assertEqual(self.lock()["version"], "1.1.0")

    def test_restore_keeps_a_new_file_shortened_meanwhile(self):
        self.go("init", "--apply", "--no-github", "--upgrade", "1.1.0", code=3)
        (self.r / "CLAUDE.md").unlink()

        def flaky(a, b):
            self.put("CLAUDE.md", "@AGENTS.md\n")
            raise OSError("磁碟壞了")
        code, out = self.upgrade_with(self.module(), rename=flaky)
        self.assertEqual((code, self.text("CLAUDE.md")), (2, "@AGENTS.md\n"))
        self.assertIn("CLAUDE.md（期間被別人改過", out)


for name in [n for n in dir(base.T) if n.startswith("test_")]:  # 只借用 setUp 和工具，不重跑原本的測試
    setattr(Snapshot, name, None)


if __name__ == "__main__":
    unittest.main()
