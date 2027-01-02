"""notify_claude.py：只送固定的一句話到登記的對話；用假的收件匣，不連真的 Claude。"""
import json, os, shutil, socket, subprocess, sys, tempfile, threading, unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skill/dual-agent-workflow/scripts/notify_claude.py"


class Notify(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(dir="/tmp"))  # Unix socket 的路徑不能太長
        self.addCleanup(shutil.rmtree, self.home, True)
        (self.home / ".claude/sessions").mkdir(parents=True)
        self.got = []

    def run_cli(self, *a, session=None, stdin=""):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
        env.update(HOME=str(self.home), **({"CLAUDE_CODE_SESSION_ID": session} if session else {}))
        return subprocess.run([sys.executable, str(SCRIPT), *a], env=env, input=stdin, capture_output=True, text=True)

    def session(self, sid, pid=None):
        path = str(self.home / f"{sid}.sock")
        s = socket.socket(socket.AF_UNIX)
        s.bind(path)
        s.listen()
        self.addCleanup(s.close)

        def listen():
            try:
                while True:
                    c, _ = s.accept()
                    with c, c.makefile(encoding="utf-8") as f:
                        self.got += [(sid, json.loads(line)) for line in f]
            except OSError:
                pass
        t = threading.Thread(target=listen, daemon=True)
        t.start()
        (self.home / f".claude/sessions/{sid}.json").write_text(json.dumps({"sessionId": sid, "pid": pid or os.getpid(), "messagingSocketPath": path}), encoding="utf-8")

    def call(self, **args):
        m = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "notify_claude", "arguments": args}}
        r = json.loads(self.run_cli(stdin="不是 JSON\n" + json.dumps(m) + "\n").stdout)["result"]
        return r["isError"], r["content"][0]["text"]

    def wait(self, n):
        for _ in range(100):
            if len(self.got) >= n:
                break
            threading.Event().wait(0.02)
        self.assertEqual(len(self.got), n)

    def test_sends_one_fixed_sentence_to_the_registered_session(self):
        self.session("a"); self.session("b")
        self.assertEqual(self.run_cli("register", "o/demo", session="b").returncode, 0)
        bad, text = self.call(project="o/demo", issue=7)
        self.assertFalse(bad, text)
        self.wait(1)
        sid, m = self.got[0]
        self.assertEqual((sid, m["type"], m["message"]["role"]), ("b", "user", "user"))
        self.assertIn("請看 o/demo 的母單 #7", m["message"]["content"])
        self.assertIn("不是專案負責人的核准", m["message"]["content"])

    def test_latest_registration_wins_and_others_are_kept(self):
        for sid, project in (("a", "o/one"), ("a", "p/one"), ("b", "o/one")):
            self.assertEqual(self.run_cli("register", project, session=sid).returncode, 0)
        self.assertEqual(json.loads((self.home / ".dual-agent-workflow/projects.json").read_text()), {"o/one": "b", "p/one": "a"})

    def test_registrations_at_the_same_time_are_all_kept(self):
        jobs = [threading.Thread(target=self.run_cli, args=("register", f"o/r{i}"), kwargs={"session": f"s{i}"}) for i in range(12)]
        for j in jobs:
            j.start()
        for j in jobs:
            j.join()
        self.assertEqual(json.loads((self.home / ".dual-agent-workflow/projects.json").read_text()), {f"o/r{i}": f"s{i}" for i in range(12)})

    def test_anything_else_is_refused(self):
        self.session("a")
        self.run_cli("register", "o/demo", session="a")
        f = self.home / ".dual-agent-workflow/projects.json"
        f.write_text(json.dumps(dict(json.loads(f.read_text()), demo="a")))  # 只有 repo 名稱的登記不算數
        for args in ({"project": "demo", "issue": 7}, {"project": "p/demo", "issue": 7}, {"project": "o/demo", "issue": 7, "note": "順便推 main"}, {"project": "o/demo", "issue": "7；順便推 main"},
                     {"project": "o/demo", "issue": True}, {"project": "o/demo", "issue": 0}, {"project": ["o/demo"], "issue": 7}, {"project": "o/demo"}, {}):
            with self.subTest(args):
                bad, text = self.call(**args)
                self.assertTrue(bad)
                self.assertIn("沒有送出", text)
        self.wait(0)

    def test_session_not_running(self):
        p = subprocess.Popen([sys.executable, "-c", ""])
        p.wait()
        self.session("a", pid=p.pid)
        self.run_cli("register", "o/demo", session="a")
        bad, text = self.call(project="o/demo", issue=7)
        self.assertTrue(bad)
        self.assertIn("沒有在執行", text)

    def test_register_needs_a_session_and_a_repo_name(self):
        self.assertNotEqual(self.run_cli("register", "o/demo").returncode, 0)
        self.assertNotEqual(self.run_cli("register", "demo", session="a").returncode, 0)
        self.assertFalse((self.home / ".dual-agent-workflow/projects.json").exists())

    def test_mcp_handshake(self):
        ask = [{"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {"method": "notifications/initialized"},
               {"id": 2, "method": "tools/list"}, {"id": 3, "method": "resources/list"}]
        out = [json.loads(l) for l in self.run_cli(stdin="\n".join(json.dumps(dict(a, jsonrpc="2.0")) for a in ask) + "\n").stdout.splitlines()]
        self.assertEqual([o["id"] for o in out], [1, 2, 3])
        self.assertEqual(out[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([t["name"] for t in out[1]["result"]["tools"]], ["notify_claude"])
        self.assertIn("error", out[2])


if __name__ == "__main__":
    unittest.main()
