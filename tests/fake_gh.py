#!/usr/bin/env python3
"""A tiny stand-in for `gh api`, backed by a JSON file. Used only by tests.

Env:
  FAKE_GH_STATE   path of the JSON state file
  FAKE_GH_ACTOR   login doing the call (default "agent-bot")
  FAKE_GH_OFFLINE "1" simulates no network
  FAKE_GH_FAIL    "METHOD:suffix" makes the next matching call fail once with HTTP 422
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
    actor = os.environ.get("FAKE_GH_ACTOR", "agent-bot")
    issues = st["issues"]

    fail = os.environ.get("FAKE_GH_FAIL")
    if fail and not st.get("failed_once"):
        fm, suffix = fail.split(":", 1)
        if fm == method and path_only.endswith(suffix):
            st["failed_once"] = True
            json.dump(st, open(state_path, "w"))
            print("gh: Validation Failed (HTTP 422)", file=sys.stderr)
            return 1

    def page(items):
        m = re.search(r"[?&]page=(\d+)", path)
        p = int(m.group(1)) if m else 1
        return items[(p - 1) * 100: p * 100]

    def view(i):
        v = {"number": i["number"], "title": i["title"], "state": i["state"], "body": i.get("body", ""),
             "labels": [{"name": l} for l in i["labels"]], "updated_at": str(i.get("rev", 0))}
        if i.get("pr"):
            v["pull_request"] = {}
        return v

    def touch(i):
        i["rev"] = i.get("rev", 0) + 1

    def event(i, kind, label=None):
        e = {"event": kind, "actor": {"login": actor}}
        if label:
            e["label"] = {"name": label}
        i.setdefault("events", []).append(e)

    out = None
    m = re.fullmatch(r"repos/[^/]+/[^/]+/issues(?:/(\d+))?(?:/(.*))?", path_only)
    num, rest = (m.group(1), m.group(2)) if m else (None, None)
    if method == "GET" and num is None:
        out = page([view(i) for i in sorted(issues.values(), key=lambda x: x["number"])])
    elif method == "POST" and num is None:
        n = st["next"]; st["next"] += 1
        issues[str(n)] = {"number": n, "title": body["title"], "body": body.get("body", ""), "state": "open",
                          "labels": body.get("labels", []), "blocked_by": [], "events": []}
        out = view(issues[str(n)])
    else:
        if num not in issues:
            print("gh: Not Found (HTTP 404)", file=sys.stderr)
            return 1
        i = issues[num]
        if method == "GET" and rest is None:
            out = view(i)
        elif method == "GET" and rest == "dependencies/blocked_by":
            out = page([view(issues[str(x)]) for x in i.get("blocked_by", [])])
        elif method == "GET" and rest == "comments":
            out = page([c for c in st.get("comments", []) if c["issue"] == i["number"]])
        elif method == "POST" and rest == "labels":
            for l in body["labels"]:
                if l not in i["labels"]:
                    i["labels"].append(l); event(i, "labeled", l); touch(i)
            out = [{"name": l} for l in i["labels"]]
        elif method == "DELETE" and rest and rest.startswith("labels/"):
            l = unquote(rest[len("labels/"):])
            if l not in i["labels"]:
                print("gh: Label does not exist (HTTP 404)", file=sys.stderr)
                return 1
            i["labels"].remove(l); event(i, "unlabeled", l); touch(i)
        elif method == "POST" and rest == "comments":
            st.setdefault("comments", []).append({"issue": i["number"], "actor": actor, "body": body["body"]}); touch(i)
            out = {"id": len(st["comments"])}
        elif method == "PATCH" and rest is None:
            i["state"] = body.get("state", i["state"]); i["state_reason"] = body.get("state_reason"); touch(i)
            if i["state"] == "closed":
                event(i, "closed")
            out = view(i)
        else:
            print(f"fake gh: unsupported {method} {path} (HTTP 400)", file=sys.stderr)
            return 1
    json.dump(st, open(state_path, "w"))
    if out is not None:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
