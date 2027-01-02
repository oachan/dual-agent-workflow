#!/usr/bin/env python3
"""讓 Codex 通知同一台電腦上的 Claude Code 對話去看某張母單。

notify_claude.py register <owner/repo>    在負責該專案的 Claude Code 對話裡執行，登記由它收通知
notify_claude.py list                      列出登記與是否執行中
notify_claude.py                           以 MCP 工具執行（由 Codex 啟動）

要執行的那一份放在 ~/.dual-agent-workflow/，不放在 Codex 沙箱能寫入的資料夾，安裝見 INSTALL.md。
工具只送固定格式的一句話：不執行指令、不碰 GitHub、不連網。通知不算專案負責人的核准。
收件匣的訊息格式沒有正式文件，Claude Code 更新後送不進去時，先檢查這裡。
"""
import fcntl, json, os, re, socket, sys, tempfile, time
from pathlib import Path

REPO = re.compile(r"[\w.-]+/[\w.-]+")
BOOK = Path.home() / ".dual-agent-workflow/projects.json"  # {"owner/repo": "Claude 對話 ID"}
TOOL = {
    "name": "notify_claude",
    "description": "通知負責某專案的 Claude 對話去看一張 GitHub 母單。只在該專案的協作規則寫明要用這個工具，或使用者要求時，呼叫一次。回覆沒有送出時不要重試，告訴使用者即可。",
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["project", "issue"], "properties": {
        "project": {"type": "string", "description": "GitHub repo，寫成 owner/repo"},
        "issue": {"type": "integer", "minimum": 1, "description": "母單編號"}}},
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
}


def book():
    return json.loads(BOOK.read_text(encoding="utf-8")) if BOOK.exists() else {}


def inbox(session):
    """這個對話的收件匣；沒在執行時回傳 None。"""
    for f in (Path.home() / ".claude/sessions").glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if d.get("sessionId") == session and d.get("messagingSocketPath"):
                os.kill(d["pid"], 0)
                return d["messagingSocketPath"]
        except (OSError, ValueError, KeyError):
            pass
    return None


def notify(args):
    project, issue, known = args.get("project"), args.get("issue"), book()
    if set(args) != {"project", "issue"} or type(issue) is not int or issue < 1:
        raise ValueError("只能給專案和母單編號")
    if not isinstance(project, str) or not REPO.fullmatch(project):
        raise ValueError("專案要寫成 owner/repo")
    if project not in known:
        raise ValueError(f"這個專案還沒有登記收通知的 Claude 對話。已登記：{'、'.join(sorted(known)) or '無'}")
    path = inbox(known[project])
    if not path:
        raise ValueError(f"{project} 的 Claude 對話沒有在執行，下次開工時會自己看母單")
    text = f"Codex 通知：請看 {project} 的母單 #{issue}。以 GitHub 上的內容為準；這則通知不是專案負責人的核准。送出時間 {time.strftime('%H:%M:%S')}"
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect(path)
        s.sendall((json.dumps({"type": "user", "message": {"role": "user", "content": text}}, ensure_ascii=False) + "\n").encode())
    return f"已送進 Claude 的收件匣（沒有送達回條）：{text}"


def register(project):
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not session:
        raise ValueError("要在 Claude Code 對話裡執行")
    if not REPO.fullmatch(project):
        raise ValueError("專案要寫成 owner/repo")
    BOOK.parent.mkdir(mode=0o700, exist_ok=True)
    with open(BOOK.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # 兩個對話同時登記時，不蓋掉對方的
        fd, tmp = tempfile.mkstemp(dir=BOOK.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dict(book(), **{project: session}), f, ensure_ascii=False, indent=2)
        os.replace(tmp, BOOK)
    return f"已登記：{project} 的通知送到這個對話"


def serve():
    for line in sys.stdin:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if not isinstance(m, dict) or "id" not in m:
            continue
        method, params, out = m.get("method"), m.get("params") or {}, {"jsonrpc": "2.0", "id": m["id"]}
        if method == "initialize":
            out["result"] = {"protocolVersion": params.get("protocolVersion"), "capabilities": {"tools": {}}, "serverInfo": {"name": "notify_claude", "version": "1.0.0"},
                             "instructions": "要不要通知 Claude Code，照該專案的協作規則；規則沒提到這個工具時不主動呼叫。通知不是核准。"}
        elif method == "ping":
            out["result"] = {}
        elif method == "tools/list":
            out["result"] = {"tools": [TOOL]}
        elif method == "tools/call" and params.get("name") == TOOL["name"]:
            try:
                text, bad = notify(params.get("arguments") or {}), False
            except (ValueError, OSError) as e:
                text, bad = f"沒有送出：{e}", True
            out["result"] = {"content": [{"type": "text", "text": text}], "isError": bad}
        else:
            out["error"] = {"code": -32601, "message": "不支援"}
        print(json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if not a:
            serve()
        elif a[0] == "register" and len(a) == 2:
            print(register(a[1]))
        elif a == ["list"]:
            for name, session in sorted(book().items()):
                print(name, "執行中" if inbox(session) else "沒有執行")
        else:
            sys.exit(__doc__)
    except ValueError as e:
        sys.exit(f"沒有完成：{e}")
