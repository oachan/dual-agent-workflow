# 安裝

以下在本機進行，**等專案負責人合併這個 repo 的 PR 之後**再做。不必安裝套件，只有 symlink 與 GitHub 設定。

需求：git、GitHub CLI（`gh`，已登入）、Python 3.9 以上（專案設定腳本用）、Claude Code、Codex。

## 1. 放好正本

```sh
git clone https://github.com/<owner>/dual-agent-workflow.git <安裝目錄>
```

## 2. 建立 symlink（只維護一份）

```sh
SKILL=<安裝目錄>/skill/dual-agent-workflow      # 用絕對路徑
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s "$SKILL" ~/.claude/skills/dual-agent-workflow    # Claude Code 個人 skill
ln -s "$SKILL" ~/.agents/skills/dual-agent-workflow    # Codex 個人 skill
```

依官方文件：Claude Code 個人 skill 在 `~/.claude/skills/<名稱>/SKILL.md`，Codex 在 `~/.agents/skills/<名稱>/SKILL.md`，兩邊都支援 symlink。確認方式：Claude Code 輸入 `/` 應看到 `dual-agent-workflow`；Codex 輸入 `/skills` 應看到它。

如果用 daw 時已經建過 `~/.local/bin/daw`，可以刪掉：`rm ~/.local/bin/daw`。

## 3. 每個要用的 repo

安裝只做一次；每個要用的 repo 各執行一次專案設定：

```sh
cd <要設定的 repo>
P=~/.claude/skills/dual-agent-workflow/scripts/project.py
python3 $P init            # 只預覽，不寫入
python3 $P init --apply    # 專案負責人看過預覽並同意後才執行
python3 $P check           # 唯讀檢查
```

它會建立固定版本的 skill 快照 `.dual-agent-workflow/`，並補上 `AGENTS.md` 協作區塊、`CLAUDE.md` 引用、issue／PR 範本與 5 個標籤，不會 commit 或推送。細節見 `skill/dual-agent-workflow/references/adopt.md`。

## 4. 身分與權限（現行版的取捨）

- 兩個 agent 都用本機 `gh` 登入的帳號（專案負責人的帳號），不需要 bot 帳號。
- 代價：分不出是誰移除了 `needs:owner`，只能靠規則。
- 依 GitHub 官方文件，私人 repo 的 branch protection 需要 GitHub Pro 以上；現行版不升級，「agent 不合併、不推 `main`」靠規則。

## 5. Codex 沙箱

依 Codex 官方文件，workspace-write 沙箱預設不能上網，`.git` 也是唯讀。Codex 要用 `gh` 留言或開 PR，有兩種做法，由專案負責人決定：

- 每次需要時核准在沙箱外執行（預設，較安全）。
- 在 `~/.codex/config.toml` 的 `[sandbox_workspace_write]` 開 `network_access = true`（沙箱內所有指令都能上網）。

沒被核准或沒有網路時，不必開全域網路：Codex 能用已授權的 GitHub connector 讀就用它讀；要寫的內容做成署名草稿加待補動作清單，交給專案負責人或 Claude 代送。

Claude Code 請 Codex 審查時不需要這項權限：Codex 只讀本機檔案，結果由 Claude Code 代貼，見 protocol.md「請 Codex 審查」。要不要放行由專案負責人決定，agent 不自行修改 Codex 設定。

PR #1 審查時 Codex 實測：在 worktree 裡 `git commit` 會因無法建立 `index.lock` 失敗，commit 也需要核准在沙箱外執行。

### 選用：讓 Codex 直接通知 Claude Code

兩邊在同一台 macOS 或 Linux 電腦時可以裝，省去專案負責人轉達。工具只能選已登記的專案、填母單編號，送出固定的一句話。

```sh
mkdir -p -m 700 ~/.dual-agent-workflow
cp "$SKILL/scripts/notify_claude.py" ~/.dual-agent-workflow/
codex mcp add notify_claude -- /usr/bin/python3 -I ~/.dual-agent-workflow/notify_claude.py
```

- 要複製出來用，不要直接指向安裝目錄：MCP 工具在沙箱外執行，腳本和 Python 都不能放在 Codex 沙箱寫得到的地方，所以也不用專案的虛擬環境。升級 skill 後這支有改才重新複製。
- Codex 預設每次呼叫都會問。要讓這一個工具免核准，由專案負責人決定後在 `~/.codex/config.toml` 加上：

```toml
[mcp_servers.notify_claude.tools.notify_claude]
approval_mode = "approve"
```

- 重新啟動 Codex，再在負責該專案的 Claude Code 對話登記：`/usr/bin/python3 -I ~/.dual-agent-workflow/notify_claude.py register <owner/repo>`。`list` 可以看登記了哪些。
- 收件匣的訊息格式沒有正式文件，Claude Code 更新後可能失效；失效時回到由專案負責人轉達。
- 移除：`codex mcp remove notify_claude`，再刪掉 `~/.dual-agent-workflow`。

## 6. ChatGPT

依 OpenAI 說明，ChatGPT 的 GitHub app 只能讀 repo、分析與搜尋程式碼；要推程式碼請用 Codex。所以 ChatGPT 在這套協定裡負責規劃與起草 issue／交接內容，由專案負責人貼上，或交給 Codex／Claude 建立。

## 7. 升級、退版與查看版本

安裝目錄只停在已標版號的正式版，不在裡面直接修改。修改 skill 時用另一個 clone 或 worktree。

```sh
cd <安裝目錄>
git status --short                            # 要是空的；有未提交的修改就先停，問專案負責人
git fetch --tags origin
git switch --detach v<新版號>                  # 只影響還沒有快照的專案
git describe --tags --always --dirty          # 確認目前版本
```

這不會改變各專案固定的版本；專案要升級時執行 `project.py init --upgrade <版本>`。更新後，Claude Code 和 Codex 都開新的對話，才會讀到新內容。版號規則見 `skill/dual-agent-workflow/references/versioning.md`。

## 移除

```sh
rm ~/.claude/skills/dual-agent-workflow ~/.agents/skills/dual-agent-workflow
```
