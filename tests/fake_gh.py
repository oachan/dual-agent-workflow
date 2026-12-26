#!/usr/bin/env python3
"""A tiny stand-in for `gh api`, backed by a JSON file. Used only by tests.

Env: FAKE_GH_STATE (path), FAKE_GH_ACTOR (login doing the call), FAKE_GH_OFFLINE=1 (simulate no network).
"""
import json
import os
import re
import sys
from urllib.parse import unquote


def main():
    if os.environ.get("FAKE_GH_OFFLINE") == "1":
        print("error connecting to api.github.com", file=sys.stderr)
        return 1
    args = sys.argv[1:]
    assert args[0] == "api"
    method = args[args.index("--method") + 1]
    path = [a for a in args[1:] if a.startswith("repos/")][0]
    body = json.loads(sys.stdin.read()) if "--input" in args else None
    path_only = path.split("?")[0]
    state_path = os.environ["FAKE_GH_STATE"]
    st = json.load(open(state_path))
    actor = os.environ.get("FAKE_GH_ACTOR", "bot")
    issues = st["issues"]

    def view(i):
        return {"number": i["number"], "title": i["title"], "state": i["state"], "state_reason": i.get("state_reason"),
                "labels": [{"name": l} for l in i["labels"]]}

    def event(i, kind, label=None):
        e = {"event": kind, "actor": {"login": actor}}
        if label:
            e["label"] = {"name": label}
        i.setdefault("events", []).append(e)

    out = None
    m = re.fullmatch(r"repos/[^/]+/[^/]+/issues(?:/(\d+))?(?:/(.*))?", path_only)
    num, rest = (m.group(1), m.group(2)) if m else (None, None)
    if method == "GET" and num is None:
        page = int(re.search(r"[?&]page=(\d+)", path).group(1))
        out = [view(i) for i in sorted(issues.values(), key=lambda x: x["number"])][(page - 1) * 100: page * 100]
    elif method == "POST" and num is None:
        n = st["next"]; st["next"] += 1
        issues[str(n)] = {"number": n, "title": body["title"], "body": body.get("body", ""), "state": "open",
                          "labels": body.get("labels", []), "blocked_by": [], "events": []}
        out = view(issues[str(n)])
    else:
        i = issues[num]
        if method == "GET" and rest and rest.startswith("dependencies/blocked_by"):
            out = [view(issues[str(x)]) for x in i.get("blocked_by", [])]
        elif method == "GET" and rest == "events":
            out = i.get("events", [])
        elif method == "POST" and rest == "labels":
            for l in body["labels"]:
                if l not in i["labels"]:
                    i["labels"].append(l); event(i, "labeled", l)
            out = [{"name": l} for l in i["labels"]]
        elif method == "DELETE" and rest and rest.startswith("labels/"):
            l = unquote(rest[len("labels/"):])
            if l not in i["labels"]:
                print("HTTP 404: Label does not exist", file=sys.stderr)
                return 1
            i["labels"].remove(l); event(i, "unlabeled", l)
        elif method == "POST" and rest == "comments":
            st.setdefault("comments", []).append({"issue": i["number"], "actor": actor, "body": body["body"]})
            out = {"id": len(st["comments"])}
        elif method == "PATCH" and rest is None:
            i["state"] = body.get("state", i["state"]); i["state_reason"] = body.get("state_reason")
            if i["state"] == "closed":
                event(i, "closed")
            out = view(i)
        else:
            print(f"fake gh: unsupported {method} {path}", file=sys.stderr)
            return 1
    json.dump(st, open(state_path, "w"))
    if out is not None:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
