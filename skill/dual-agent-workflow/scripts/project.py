#!/usr/bin/env python3
"""把目前的 repo 設定成可以用 dual-agent-workflow 協作。

  project.py init            只預覽，不寫入任何東西
  project.py init --apply    套用預覽的內容
  project.py init --upgrade X.Y.Z    預覽把專案固定的 skill 換成這一版，加 --apply 才寫入
  project.py check           唯讀檢查

專案固定的 skill 放在 .dual-agent-workflow/；沒有加 --upgrade 就不會換版本。
只處理執行時所在的 repo。不 commit、不推送，也不改權限或全域設定。
結束碼：0 完成；1 還有缺漏或衝突；2 無法執行；3 其餘完成，但有項目無法查驗。
需要 Python 3.9 以上與 git；標籤另外需要已登入的 gh。
"""
import argparse, difflib, hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
BLOCK = re.compile(r"<!-- dual-agent-workflow:begin v(\S+) -->.*?<!-- dual-agent-workflow:end -->", re.S)
MARK = re.compile(r"<!-- dual-agent-workflow:(begin|end)\b")
SETTINGS, EXCEPTIONS = "### 本專案設定", "### 專案例外"
LABELS = {
    "agent:claude": ("D97757", "由 Claude Code 負責"),
    "agent:codex": ("1F6FEB", "由 Codex 負責"),
    "needs:owner": ("D93F0B", "等專案負責人決定"),
    "blocked": ("B60205", "外部原因卡住"),
    "review:requested": ("FBCA04", "母單已完成，等 Codex 審核"),
}
OLD_RULES = [
    (re.compile(r"review:(approved|changes-requested)"), "已不使用的審查標籤"),
    (re.compile(r"needs:(?!owner\b)[a-z]\w*"), "舊的待決定標籤，現在是 needs:owner"),
    (re.compile(r"設計卡|設計 ?PR"), "可能另開設計卡或設計 PR"),
]
# 同一句裡同時出現一組裡的每個字詞，而且沒有「不審」「不經 Codex」這類否定，才算。
OLD_FLOWS = [
    ([r"Codex", r"審|review", r"(?<![a-z])PRs?(?![a-z])|pull request"], "可能要求 Codex 審 PR"),
    ([r"Notion|Jira|Confluence|Linear|Trello|Asana|外部|其他平台", r"核准|批准|審批|簽核|approv"], "可能要求先在其他平台核准"),
]
NEGATED = re.compile(r"(不|無須|無需|免|\bnot |n't )(必|用|需|要|再|由|請|經|在|到|be |need |require )*\s*(Codex|Notion|Jira|外部|其他平台|審|看|核准|批准|review|approv)", re.I)
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
SNAP = ".dual-agent-workflow"  # 專案固定的 skill；內容取自 skill repo 的標籤，不取工作目錄
PARTS = ("SKILL.md", "references", "templates")
OK, TODO, CONFLICT, UNKNOWN, NOTE = "完成", "要補", "衝突", "無法查驗", "提醒"


class Stop(Exception):
    pass


def run(*cmd, cwd=None):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0")
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    except FileNotFoundError:
        return 127, "", f"找不到 {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", "逾時"
    return p.returncode, p.stdout, p.stderr


def version(skill):
    m = re.search(r"^版本：(\d+\.\d+\.\d+)\s*$", (skill / "SKILL.md").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else None


def nums(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def history(rel):
    """skill 這個檔案的所有歷史版本，用來分辨「舊版原文」和「專案自己改過」。"""
    code, out, _ = run("git", "log", "--all", "--format=%H", "--", rel, cwd=SKILL)
    texts = []
    for sha in out.split() if code == 0 else []:
        c, text, _ = run("git", "show", f"{sha}:./{rel}", cwd=SKILL)
        if c == 0:
            texts.append(text)
    return texts


def digest(text):
    data = text if isinstance(text, bytes) else text.encode()
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()  # 換行格式不同不算改過


def commit_of(v):
    code, out, _ = run("git", "rev-parse", "--verify", "--quiet", f"refs/tags/v{v}^{{commit}}", cwd=SKILL)
    return out.strip() if code == 0 else None


def contents(sha):
    """skill repo 在這個 commit 的規則檔；讀不到或不完整時回傳 None。"""
    code, out, _ = run("git", "ls-tree", "-r", "-z", sha, "--", *PARTS, cwd=SKILL)
    files = {}
    for entry in out.split("\0") if code == 0 else []:
        if entry:
            head, rel = entry.split("\t", 1)
            code, text, _ = run("git", "show", f"{sha}:./{rel}", cwd=SKILL)
            if code or not head.startswith("100"):
                return None
            files[rel] = text
    used = set(re.findall(r"(?:references|templates)/[\w-]+\.md", "\n".join(files.values())))
    return files if "SKILL.md" in files and used and used <= set(files) else None


def split_block(text):
    """回傳（共用規則, 專案設定, 專案例外）；結構不符時回傳 None。5.1.0 以前，設定和例外之間還有完整流程；專案在設定裡自己加的標題算專案設定。"""
    m = re.fullmatch(r"(.*?" + SETTINGS + r"\n)(.*?)(\n(?:### (?:預設分工|核心規則)\n.*?\n)?" + EXCEPTIONS + r"\n)(.*?)(\n?<!-- dual-agent-workflow:end -->)", text, re.S)
    if not m or text.count(SETTINGS) != 1 or text.count(EXCEPTIONS) != 1:
        return None
    shared = re.sub(r"(begin v)\S+", r"\1", m[1]) + m[3] + m[5].lstrip("\n")
    return shared, m[2].strip("\n"), m[4].strip("\n")


def references(text):
    """CLAUDE.md 裡有效引用 AGENTS.md 的行號；程式碼區塊、行內程式碼與註解裡的不算。"""
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    found, fence = [], None
    for n, line in enumerate(text.split("\n"), 1):
        m = FENCE.match(line)
        if fence:
            if m and m[1].startswith(fence) and not m[2].strip():
                fence = None
        elif m:
            fence = m[1]
        elif not re.match(r" {4}|\t", line):
            line = re.sub(r"(`+).*?\1", "", line)
            found += [n] * len(re.findall(r"(?<![\w/.@])@(?:\./)?AGENTS\.md(?![\w/-])", line))
    return found


def key(line):
    return re.split(r"[：（]", line)[0].strip()


class Project:
    def __init__(self, a):
        code, out, _ = run("git", "rev-parse", "--show-toplevel", cwd=a.dir)
        if code or not out.strip():
            raise Stop("這裡不是 Git repo。請到要設定的 repo 裡執行，或用 --dir 指定。")
        self.a, self.root = a, Path(out.strip())
        if self.root in Path(__file__).resolve().parents:
            raise Stop("這是 skill 自己的目錄，不在裡面套用。請到要設定的 repo 執行。")
        self.items, self.writes, self.labels = [], {}, []
        self.pinned, self.swap, self.before = None, None, None  # 目前固定的紀錄、要換上的檔案、預覽時的狀態
        self.version = version(SKILL)
        self.repo, self.why = (a.repo, "") if a.repo else self.remote()

    def add(self, state, name, text=""):
        self.items.append((state, name, text))

    def remote(self):
        names = run("git", "remote", cwd=self.root)[1].split()
        name = "origin" if "origin" in names else names[0] if len(names) == 1 else None
        if not name:
            return None, "有多個 remote，請用 --repo 指定" if names else "沒有設定 remote"
        url = run("git", "remote", "get-url", name, cwd=self.root)[1].strip()
        m = ":" in url and re.match(r"(?:\w+://)?(?:[^@/]*@)?([^:/.][^:/]*)(?::\d+)?[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", url)
        if not m:
            return None, "看不出 remote 對應哪個 GitHub repo，請用 --repo 指定"
        host, owner, repo = m.groups()
        return (f"{owner}/{repo}" if host == "github.com" else f"{host}/{owner}/{repo}"), ""

    def read(self, rel):
        """回傳文字；不存在回傳 None；不能安全修改時記為衝突並回傳 False。"""
        p = self.root / rel
        parent = p.parent.resolve()
        if parent != self.root.resolve() and self.root.resolve() not in parent.parents:
            self.add(CONFLICT, rel, "所在資料夾指向 repo 外面，沒有修改")
            return False
        if p.is_symlink():
            self.add(CONFLICT, rel, "是 symlink，沒有修改；請人工處理")
            return False
        if not p.exists():
            return None
        try:
            return p.read_bytes().decode("utf-8")
        except (UnicodeDecodeError, OSError):
            self.add(CONFLICT, rel, "無法用 UTF-8 讀取，沒有修改")
            return False

    def write(self, rel, old, new, text):
        if old and "\r\n" in old:
            new = new.replace("\r\n", "\n").replace("\n", "\r\n")
        self.writes[rel] = (old, new)
        if run("git", "check-ignore", "-q", rel, cwd=self.root)[0] == 0:
            text += "；這個檔案被 .gitignore 排除，雲端 Agent 會讀不到"
        self.add(TODO, rel, text)

    # ---- 各項目 ----
    def lost(self):
        """這個專案原本就有快照：入口指向它，或 Git 裡有紀錄。"""
        try:
            entry = (self.root / "AGENTS.md").read_bytes().decode("utf-8", "ignore")
        except OSError:
            entry = ""
        block = BLOCK.search(entry.replace("\r\n", "\n"))
        return block and f"{SNAP}/SKILL.md" in block.group(0) or run("git", "cat-file", "-e", f"HEAD:{SNAP}/lock.json", cwd=self.root)[0] == 0

    def unreleased(self):
        """安裝的 skill 和它自己版號的標籤不同，就不能拿來寫進專案。"""
        sha = commit_of(self.version)
        if not sha:
            return f"安裝的 skill {self.version} 沒有對應的標籤"
        return "" if run("git", "diff", "--quiet", sha, "--", ".", cwd=SKILL)[0] == 0 else f"安裝的 skill 有本機修改，和標籤 v{self.version} 不同"

    def on_disk(self):
        """快照資料夾現在的檔案與雜湊；有 symlink 等不能安全處理的東西時回傳 None。"""
        d, found = self.root / SNAP, {}
        if d.is_symlink() or d.exists() and not d.is_dir():
            return None
        for p in d.rglob("*") if d.is_dir() else []:
            if p.is_symlink() or not (p.is_file() or p.is_dir()):
                return None
            if p.is_file() and p.name != ".DS_Store":
                found[p.relative_to(d).as_posix()] = digest(p.read_bytes())
        return found

    def lock(self, found):
        """回傳（紀錄, 問題）。"""
        try:
            lock = json.loads((self.root / SNAP / "lock.json").read_text(encoding="utf-8"))
            v, sha, files = lock["version"], lock["commit"], dict(lock["files"])
            if not (re.fullmatch(r"\d+\.\d+\.\d+", v) and re.fullmatch(r"[0-9a-f]{40}", sha) and "SKILL.md" in files):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            return None, "lock.json 不存在或看不懂"
        have = {k: h for k, h in found.items() if k != "lock.json"}
        wrong = sorted(k for k in set(have) | set(files) if have.get(k) != files.get(k))
        if wrong:
            return None, f"這些檔案和紀錄不同：{'、'.join(wrong[:5])}"
        if version(self.root / SNAP) != v:
            return None, f"紀錄寫 v{v}，和 SKILL.md 的版號不同"
        if run("git", "cat-file", "-e", sha + "^{commit}", cwd=SKILL)[0]:
            self.add(NOTE, f"{SNAP} 的來源", f"本機的 skill repo 沒有 {sha[:7]}，只核對了紀錄裡的雜湊")
        elif {k: digest(t) for k, t in (contents(sha) or {}).items()} != files:
            return None, f"內容和來源 commit {sha[:7]} 不同"
        return lock, ""

    def snapshot(self):
        found = self.before = self.on_disk()
        if found is None:
            return self.add(CONFLICT, SNAP, "是 symlink 或裡面有 symlink，沒有修改；請人工處理")
        if not (self.root / SNAP).is_dir():
            if not self.a.upgrade and self.lost():
                return self.add(CONFLICT, SNAP, f"專案原本固定的快照不見了，不會自動換成其他版本。用 git restore {SNAP} 還原，或用 init --upgrade X.Y.Z 明確指定版本")
        else:
            self.pinned, why = self.lock(found)
            if not self.pinned:
                return self.add(CONFLICT, SNAP, why + "，沒有修改。用 git 還原這個資料夾；要重建就先刪掉，再用 init --upgrade X.Y.Z 指定版本")
        have = self.pinned and self.pinned["version"]
        want = self.a.upgrade or have or self.version
        sha = commit_of(want)
        if have == want and sha and sha != self.pinned["commit"]:
            return self.add(CONFLICT, SNAP, f"標籤 v{want} 現在指到 {sha[:7]}，和紀錄的 {self.pinned['commit'][:7]} 不同，沒有修改")
        if have and want == have:
            self.ignored(self.pinned["files"])
        if have and not self.a.upgrade:
            self.add(OK, SNAP, f"固定在 v{have}（{self.pinned['commit'][:7]}）")
            if nums(self.version) > nums(have):
                self.add(NOTE, SNAP, f"已安裝 v{self.version}；專案要升級時用 init --upgrade {self.version}")
            return
        if nums(want) > nums(self.version):
            return self.add(CONFLICT, SNAP, f"v{want} 比安裝的 skill {self.version} 新；請先更新安裝的 skill")
        if not sha:
            return self.add(CONFLICT, SNAP, f"安裝的 skill 找不到標籤 v{want}，沒有寫入。skill 要用 git clone 安裝，並先 git fetch --tags")
        if have == want:
            return self.add(OK, SNAP, f"已經是 v{want}（{sha[:7]}）")
        files = contents(sha)
        if not files or not re.search(rf"^版本：{re.escape(want)}\s*$", files["SKILL.md"], re.M):
            return self.add(CONFLICT, SNAP, f"v{want} 的來源不完整，沒有寫入")
        m = re.search(r"([\w.-]+)[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", run("git", "remote", "get-url", "origin", cwd=SKILL)[1].strip())
        lock = {"version": want, "source": "/".join(m.groups()) if m else "未知", "commit": sha, "files": {k: digest(files[k]) for k in sorted(files)}}
        self.swap = dict(files, **{"lock.json": json.dumps(lock, ensure_ascii=False, indent=2) + "\n"})
        text = f"固定的 skill 由 v{have} 換成 v{want}" if have else f"新建，專案固定使用 v{want}（{sha[:7]}）"
        self.add(TODO, SNAP, text)
        self.ignored(files)

    def ignored(self, files):
        out = run("git", "check-ignore", *[f"{SNAP}/{rel}" for rel in [*files, "lock.json"]], cwd=self.root)[1].split("\n")
        out = [rel for rel in out if rel]
        if out:
            self.add(NOTE, SNAP, f"有 {len(out)} 個檔案被 .gitignore 排除，其他電腦和雲端 Agent 會讀不到：{'、'.join(out[:3])}")

    def source(self, rel):
        """範本跟著專案固定的版本走。"""
        if self.swap:
            return self.swap.get(rel)
        p = (self.root / SNAP if self.pinned else SKILL) / rel
        return p.read_text(encoding="utf-8") if p.is_file() else None

    def show_swap(self):
        if not self.pinned:
            return print(f"新建 {SNAP}/：{'、'.join(sorted(self.swap))}\n")
        for rel in sorted(set(self.before) | set(self.swap)):
            p = self.root / SNAP / rel
            old, new = p.read_text(encoding="utf-8") if rel in self.before else None, self.swap.get(rel)
            if (old or "").replace("\r\n", "\n") != new:
                self.show(f"{SNAP}/{rel}", old, new)

    def section(self):
        docs = self.a.docs or ("docs/" if (self.root / "docs").is_dir() else "README.md")
        text = (SKILL / "assets/AGENTS.section.md").read_text(encoding="utf-8").strip("\n")
        for old, new in {
            "begin v<版號>": f"begin v{self.version}",
            "<owner/name>": self.repo or "待補",
            "<稱呼或角色>": self.a.owner,
            "<連結；沒有就寫「無」>": self.a.plan,
            "<repo 內路徑，例如 docs/>": docs,
            "<資料禁區>": self.a.data,
            "<例如 push main、權限、登入、付費操作、上線>": self.a.human_only,
            "<沒有就寫「無」>": "無",
        }.items():
            if old not in text:
                raise Stop(f"範本裡找不到「{old}」，skill 可能不完整。")
            text = text.replace(old, new)
        return text

    def agents(self):
        rel, old = "AGENTS.md", self.read("AGENTS.md")
        if old is False:
            return
        want = self.section()
        if old is None:
            return self.write(rel, None, want + "\n", "新建，內容是協作區塊")
        text = old.replace("\r\n", "\n")
        marks = MARK.findall(text)
        if not marks:
            sep = "" if not text else "\n" if text.endswith("\n") else "\n\n"
            return self.write(rel, old, text + sep + want + "\n", "在檔尾附加協作區塊，原內容不動")
        found = BLOCK.search(text)
        if marks != ["begin", "end"] or not found:
            return self.add(CONFLICT, rel, "協作區塊的標記不完整或重複，請人工整理")
        now, had = found.group(0), found.group(1)
        if nums(had) > nums(self.version):
            return self.add(CONFLICT, rel, f"區塊是 v{had}，比 skill {self.version} 新；請先更新 skill")
        mine, new = split_block(now), split_block(want)
        if mine:
            keys = {key(l) for l in mine[1].splitlines()}
            settings = [mine[1]] + [l for l in new[1].splitlines() if key(l) not in keys]
            settings = "\n".join(settings)
            if self.repo:
                settings = settings.replace("GitHub repo：待補", f"GitHub repo：{self.repo}")
            want = want.replace(new[1], settings, 1)
            head, tail = want.rsplit(EXCEPTIONS + "\n", 1)
            want = head + EXCEPTIONS + "\n" + (mine[2] or new[2]) + "\n<!-- dual-agent-workflow:end -->"
        if "GitHub repo：待補" in want:
            self.add(NOTE, rel, "GitHub repo 還是「待補」，設定 remote 或加 --repo 後重跑")
        if now == want or mine and mine[0] == new[0] and mine[1] == settings.strip("\n"):  # 流程只寫在 skill，版號不同不必更新
            return self.add(OK, rel, f"協作區塊 v{had}")
        known = [split_block(t.strip("\n").replace("\r\n", "\n")) for t in [(SKILL / "assets/AGENTS.section.md").read_text(encoding="utf-8")] + history("assets/AGENTS.section.md")]
        same = mine and mine[0] in [k[0] for k in known if k]
        if same and mine[0] != new[0] and self.pinned and not self.swap and f"{SNAP}/SKILL.md" in mine[0]:  # 沒有要求升級，只補設定，不換共用規則
            if mine[1] == settings.strip("\n"):
                return self.add(OK, rel, f"協作區塊 v{had}")
            head, tail = now.split(SETTINGS + "\n", 1)
            rest = tail.lstrip("\n")
            want = head + SETTINGS + "\n" + tail[:len(tail) - len(rest)] + settings.strip("\n") + ("" if mine[1] else "\n\n") + rest[len(mine[1]):]
            return self.write(rel, old, text.replace(now, want, 1), "補上協作區塊的專案設定")
        if not same:
            if not mine:
                self.show(rel, now, want)
                return self.add(CONFLICT, rel, f"區塊 v{had} 的結構看不懂，分不出專案設定與例外，沒有覆蓋；請人工整理")
            if not self.a.replace_block:
                self.show(rel, now, want)
                return self.add(CONFLICT, rel, f"區塊 v{had} 的共用規則被改過，或不是已知版本，沒有覆蓋。加 --replace-block 會更新，並把專案自己加或改的文字移到「專案例外」")
            shared = {l for k in known if k for l in k[0].splitlines()}
            own = [l for l in mine[0].splitlines() if l.strip() and l not in shared]
            if own:
                head, tail = want.rsplit(EXCEPTIONS + "\n", 1)
                want = head + EXCEPTIONS + "\n" + "\n".join(own + ([] if mine[2] in ("", "- 無") else [mine[2]])) + "\n<!-- dual-agent-workflow:end -->"
                self.add(NOTE, rel, f"專案自己加或改的 {len(own)} 行會移到「專案例外」，請確認還需要哪些")
        if mine and mine[0] == new[0]:
            return self.write(rel, old, text.replace(now, want, 1), "補上協作區塊的專案設定")
        self.write(rel, old, text.replace(now, want, 1), f"區塊 v{had} 更新為 v{self.version}，保留專案設定與例外")

    def claude(self):
        rel, p = "CLAUDE.md", self.root / "CLAUDE.md"
        if p.is_symlink() and p.resolve() == (self.root / "AGENTS.md").resolve():
            return self.add(OK, rel, "是指向 AGENTS.md 的 symlink")
        old = self.read(rel)
        if old is False:
            return
        if old is None:
            return self.write(rel, None, (SKILL / "assets/CLAUDE.md").read_text(encoding="utf-8"), "新建，引用 AGENTS.md")
        text, new = old.replace("\r\n", "\n"), (SKILL / "assets/CLAUDE.md").read_text(encoding="utf-8")
        if text != new and (self.swap or not self.pinned) and text in history("assets/CLAUDE.md"):
            return self.write(rel, old, new, "是舊版範本原文，更新為目前版本")
        lines = references(text)
        if len(lines) > 1:
            return self.add(CONFLICT, rel, f"重複引用 AGENTS.md（第 {'、'.join(map(str, lines))} 行），沒有修改；請人工留下一個")
        if lines:
            return self.add(OK, rel, "已引用 AGENTS.md")
        self.write(rel, old, "@AGENTS.md\n\n" + old, "在第一行加上 @AGENTS.md，原內容不動")

    def template(self, rel, src, others=()):
        new = self.source(src)
        if new is None:
            return
        for d, pattern in others:
            base = self.root / d
            for p in sorted(base.iterdir()) if base.is_dir() else []:
                if re.fullmatch(pattern, p.name, re.I) and str(p.relative_to(self.root)) != rel:
                    return self.add(NOTE, str(p.relative_to(self.root)), "專案已有自己的 PR 範本，保留不動")
        old = self.read(rel)
        if old is False:
            return
        if old is None:
            return self.write(rel, None, new, "新建範本")
        text = old.replace("\r\n", "\n")
        if text == new:
            return self.add(OK, rel, "和目前範本相同")
        if text in history(src):
            return self.write(rel, old, new, "是舊版範本原文，更新為目前版本")
        heads = lambda t: re.findall(r"^## .+$", t, re.M)
        lack = [h[3:] for h in heads(new) if h not in heads(text)]
        self.add(NOTE, rel, "專案有自己的範本，保留不動" + (f"；沒有這些段落：{'、'.join(lack)}" if lack else ""))

    def github(self):
        if self.a.no_github:
            return self.add(UNKNOWN, "GitHub 標籤", "指定了 --no-github；之後重跑即可補齊")
        if not self.repo:
            return self.add(UNKNOWN, "GitHub 標籤", self.why + "；補好後重跑")
        code, out, err = run("gh", "repo", "view", self.repo, "--json", "visibility", "--jq", ".visibility")
        if code == 0:
            if out.strip() != "PRIVATE":
                self.add(NOTE, "GitHub repo", f"{self.repo} 不是私人 repo（{out.strip()}），Issue 內容別人看得到")
            code, out, err = run("gh", "label", "list", "--repo", self.repo, "--limit", "1000", "--json", "name", "--jq", ".[].name")
        if code:
            return self.add(UNKNOWN, "GitHub 標籤", f"讀不到 {self.repo}（{self.reason(err)}）；恢復後重跑即可補齊。repo 判斷錯時用 --repo 指定")
        have = {l.strip().lower() for l in out.splitlines()}
        self.labels = [l for l in LABELS if l not in have]
        if self.labels:
            self.add(TODO, "GitHub 標籤", f"在 {self.repo} 建立：{'、'.join(self.labels)}")
        else:
            self.add(OK, "GitHub 標籤", "5 個都有")

    @staticmethod
    def reason(err):
        lines = [l.strip() for l in err.splitlines() if l.strip()]
        return lines[0][:120] if lines else "沒有錯誤訊息"

    def old_rules(self):
        files = {"AGENTS.md", "CLAUDE.md"}
        for f in run("git", "ls-files", "-z", "-co", "--exclude-standard", "--", "*.md", cwd=self.root)[1].split("\0"):
            if re.search(r"workflow|contributing|協作|流程", Path(f).name, re.I):
                files.add(f)
        for f in sorted(files):
            p = self.root / f
            if not p.is_file():
                continue
            text = p.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            text = BLOCK.sub(lambda m: "\n" * m.group(0).count("\n"), text)
            for n, line in enumerate(text.split("\n"), 1):
                reasons = [w for r, w in OLD_RULES if r.search(line)]
                for part in re.split(r"[。；;]", line):
                    if not NEGATED.search(part):
                        reasons += [w for words, w in OLD_FLOWS if all(re.search(x, part, re.I) for x in words)]
                for why in dict.fromkeys(reasons):
                    self.add(NOTE, f"{f}:{n}", why + "，請人工確認")

    def entries(self):
        """兩個 Agent 的 skill 入口是不是同一版。"""
        seen = {}
        for who, d in (("Claude Code", ".claude"), ("Codex", ".agents")):
            p = Path.home() / d / "skills/dual-agent-workflow"
            v = version(p) if (p / "SKILL.md").is_file() else None
            seen[who] = (v, p.resolve())
            self.add(OK if v else UNKNOWN, f"{who} 的 skill", v or f"~/{d}/skills 裡找不到，可能沒安裝或裝在別處")
        (a, pa), (b, pb) = seen.values()
        if a and b and a != b:
            if self.pinned:
                self.add(NOTE, "skill 版本", "兩個 Agent 安裝的版本不同；這個專案以專案的快照為準")
            else:
                self.add(CONFLICT, "skill 版本", "兩個 Agent 讀到不同版本")
        elif a and b and pa != pb:
            self.add(NOTE, "skill 來源", "版本相同，但不是同一份檔案，之後可能不一致")
        elif a and a != self.version:
            self.add(NOTE, "skill 版本", f"這支腳本屬於 {self.version}，和安裝的版本不同")

    # ---- 執行 ----
    def plan(self):
        self.snapshot()
        self.agents()
        self.claude()
        self.template(".github/ISSUE_TEMPLATE/task.md", "templates/issue.md")
        pr = r"pull_request_template(\.md|\.txt)?"
        self.template(".github/pull_request_template.md", "templates/pr.md", [(".github", pr), (".", pr), ("docs", pr)])
        if (self.swap or self.writes) and self.unreleased():
            self.add(CONFLICT, "安裝的 skill", self.unreleased() + "，沒有寫入")
        stop = (SNAP, "AGENTS.md", "安裝的 skill") + (("CLAUDE.md",) if self.swap else ())
        if any(s == CONFLICT and name in stop for s, name, _ in self.items):  # 規則、入口和範本要同一版，缺一個就都不寫
            self.swap, self.writes = None, {}
            self.items = [(NOTE, n, "有衝突，這次先不寫入") if s == TODO else (s, n, t) for s, n, t in self.items]
        self.github()
        self.old_rules()

    @staticmethod
    def show(rel, old, new):
        a, b = ((t or "").replace("\r\n", "\n").splitlines() for t in (old, new))
        print("\n".join(difflib.unified_diff(a, b, f"目前 {rel}" if old is not None else "（不存在）", f"之後 {rel}", lineterm="")) + "\n")

    def report(self):
        for state in (OK, TODO, CONFLICT, UNKNOWN, NOTE):
            for s, name, text in self.items:
                if s == state:
                    print(f"[{s}] {name}：{text}")

    def code(self):
        states = {s for s, _, _ in self.items}
        return 1 if states & {TODO, CONFLICT} else 3 if UNKNOWN in states else 0

    def apply(self):
        """先備份再寫檔；寫到一半失敗就全部還原。標籤逐個建立，失敗的留給下次重跑。"""
        existing = {r: o for r, (o, _) in self.writes.items() if o is not None}
        backup = None
        if existing or self.swap and self.pinned:
            where = run("git", "rev-parse", "--git-path", "dual-agent-workflow-backup", cwd=self.root)[1].strip()
            backup = self.root / where / time.strftime("%Y%m%d-%H%M%S")
            try:
                backup.mkdir(parents=True)
            except OSError:  # 例如沙箱裡 .git 唯讀，或同一秒重跑
                backup = Path(tempfile.mkdtemp(prefix="dual-agent-workflow-"))
            for rel in existing:
                (backup / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.root / rel, backup / rel)
            if self.swap and self.pinned:
                shutil.copytree(self.root / SNAP, backup / SNAP)
        done, made, fresh, away, place = [], [], None, None, self.root / SNAP
        whole = set()  # 已經寫完的新檔案
        signal.signal(signal.SIGTERM, signal.default_int_handler)  # 被終止時也照 Ctrl+C 還原
        try:
            if self.swap:  # 先在旁邊備妥整個資料夾，核對後才換上
                fresh = Path(tempfile.mkdtemp(prefix=f"{SNAP}.", dir=self.root))
                fresh.chmod(0o755)
                for rel, text in self.swap.items():
                    (fresh / rel).parent.mkdir(parents=True, exist_ok=True)
                    (fresh / rel).write_bytes(text.encode())
                    if digest((fresh / rel).read_bytes()) != digest(text):
                        raise OSError(f"{SNAP}/{rel} 寫入後內容不符")
            for rel, (old, new) in self.writes.items():
                p = self.root / rel
                current = p.read_bytes() if p.exists() else None
                if current != (old.encode() if old is not None else None):
                    raise OSError(f"{rel} 在預覽後被改過，請重跑")
                for d in [d for d in reversed(p.parents) if not d.exists()]:
                    d.mkdir()
                    made.append(d)
                if old is None:
                    with open(p, "xb") as f:  # 排他建立：同名檔案已存在就失敗，不覆蓋
                        done.append(rel)  # 先記下再寫，中斷時才知道要還原
                        f.write(new.encode())
                    whole.add(rel)
                    continue
                fd, tmp = tempfile.mkstemp(prefix=f".{p.name}.", dir=p.parent)  # 唯一檔名，不會撞到既有檔案
                try:
                    with os.fdopen(fd, "wb") as f:
                        f.write(new.encode())
                    shutil.copymode(p, tmp)
                    done.append(rel)
                    os.replace(tmp, p)
                    tmp = None
                finally:
                    if tmp and os.path.exists(tmp):
                        os.unlink(tmp)
            if self.swap:
                if self.on_disk() != self.before:
                    raise OSError(f"{SNAP} 在預覽後被改過，請重跑")
                done.append(SNAP)
                if place.exists():
                    made.append(Path(tempfile.mkdtemp(prefix=f"{SNAP}.", dir=self.root)))
                    away = made[-1] / "old"
                    os.rename(place, away)
                os.rename(fresh, place)
        except (OSError, KeyboardInterrupt) as e:
            for sig in (signal.SIGINT, signal.SIGTERM):  # 還原到一半不再被打斷
                signal.signal(sig, signal.SIG_IGN)
            e, left = str(e) or "執行被中斷", []
            if SNAP in done:
                try:
                    if place.exists() and self.on_disk() == {k: digest(t) for k, t in self.swap.items()}:
                        shutil.rmtree(place)
                    if away and away.exists():
                        if place.exists():
                            raise OSError
                        os.rename(away, place)
                    elif place.exists() and self.on_disk() != self.before:
                        raise OSError
                except OSError:
                    left.append(SNAP + (f"（原本的在 {away}）" if away and away.exists() else ""))
            if fresh:
                shutil.rmtree(fresh, True)
            for rel in [r for r in done if r != SNAP]:
                p, (old, new) = self.root / rel, self.writes[rel]
                try:
                    now = p.read_bytes() if p.exists() else None
                    if now == (old.encode() if old is not None else None):
                        continue
                    if old is None and (now == new.encode() or rel not in whole and now is not None and new.encode().startswith(now)):  # 還沒寫完的，只會有前半段
                        p.unlink()
                    elif old is not None and now == new.encode():
                        p.write_bytes(old.encode())
                    else:
                        left.append(f"{rel}（期間被別人改過，保留現況）")
                except OSError:
                    left.append(rel)
            for d in reversed(made):
                try:
                    d.rmdir()
                except OSError:  # 裡面有別人的檔案就留著
                    pass
            if left:
                raise Stop(f"寫入失敗，而且這些檔案沒有還原：{'、'.join(left)}。備份在 {backup or '（都是新建的檔案，沒有備份）'}：{e}")
            raise Stop(f"寫入失敗，檔案已全部還原，GitHub 沒有變更：{e}")
        if away:
            shutil.rmtree(away.parent, True)
        failed = []
        for name in self.labels:
            color, text = LABELS[name]
            code, _, err = run("gh", "label", "create", name, "--repo", self.repo, "--color", color, "--description", text)
            if code and "already exists" not in err:
                failed.append(f"{name}（{self.reason(err)}）")
        print(f"已寫入 {len(done)} 個檔案" + (f"：{'、'.join(done)}" if done else "") + f"；已建立 {len(self.labels) - len(failed)} 個標籤。")
        if failed:
            print("還沒建立的標籤：" + "、".join(failed) + "。排除原因後重跑即可。")
        if backup:
            print(f"修改前的檔案備份在：{backup}")
        if done:
            print("還沒有 commit。請看過 git diff，再照專案規則提交。")
        return bool(failed)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["init", "check"])
    p.add_argument("--apply", action="store_true", help="實際寫入；沒加就只預覽")
    p.add_argument("--dir", default=".", help="要設定的 repo，預設是目前目錄")
    p.add_argument("--repo", help="GitHub repo，寫成 owner/name；預設從 remote 判斷")
    p.add_argument("--no-github", action="store_true", help="不連 GitHub，只處理本機檔案")
    p.add_argument("--upgrade", metavar="X.Y.Z", help="把專案固定的 skill 換成這一版；也可以指定較舊的版本")
    p.add_argument("--replace-block", action="store_true", help="區塊的共用規則被改過時仍更新；專案自己的文字移到「專案例外」")
    g = p.add_argument_group("新建協作區塊時的專案設定")
    g.add_argument("--owner", default="repo 擁有者", help="專案負責人的稱呼或角色")
    g.add_argument("--plan", default="無", help="長期規劃文件的連結")
    g.add_argument("--docs", help="技術文件的位置")
    g.add_argument("--data", default="個資、憑證、客戶資料、郵件資料、持股資料", help="資料禁區")
    g.add_argument("--human-only", default="push main、權限、登入、付費操作、上線", help="只有人能做的事")
    a = p.parse_args()
    if a.command == "check" and (a.apply or a.replace_block or a.upgrade):
        p.error("check 是唯讀檢查，不能加 --apply、--upgrade 或 --replace-block")
    a.upgrade = a.upgrade and a.upgrade.removeprefix("v")
    if a.upgrade and not re.fullmatch(r"\d+\.\d+\.\d+", a.upgrade):
        p.error("--upgrade 要寫成 X.Y.Z")
    if any("\n" in v or "<!--" in v for v in (a.owner, a.plan, a.docs or "", a.data, a.human_only)):
        p.error("專案設定只能是一行文字")
    if a.repo and not re.fullmatch(r"([\w.-]+/)?[\w.-]+/[\w.-]+", a.repo):
        p.error("--repo 要寫成 owner/name")
    if not Path(a.dir).is_dir():
        p.error("--dir 不是資料夾")
    try:
        t = Project(a)
        if not t.version:
            raise Stop("讀不到 skill 版號，skill 可能不完整。")
        branch = run("git", "branch", "--show-current", cwd=t.root)[1].strip() or "（沒有在分支上）"
        print(f"目標：{t.root.name}｜分支 {branch}｜GitHub {t.repo or '未知'}｜skill {t.version}\n")
        t.plan()
        if a.command == "check":
            t.entries()
        if a.command == "check":
            t.report()
            return t.code()
        if t.swap:
            t.show_swap()
        for rel, (old, new) in t.writes.items():
            t.show(rel, old, new)
        t.report()
        print()
        if not a.apply:
            print("以上是預覽，沒有寫入任何東西。" + ("確認後加 --apply 套用。" if t.writes or t.swap or t.labels else "沒有可以自動補的項目。"))
            return 0
        failed = t.apply()
        states = {s for s, _, _ in t.items}
        return 1 if failed or CONFLICT in states else 3 if UNKNOWN in states else 0
    except Stop as e:
        print(f"停止：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
