# 安裝

以下在 Mac mini 上進行，**等 Guan 合併這個 repo 的 PR 之後**再做。這一版沒有程式要裝，只有 symlink 與 GitHub 設定。

需求：git、GitHub CLI（`gh`，已登入）、Claude Code、Codex。

## 1. 放好正本

```sh
mkdir -p ~/Workspaces
git clone https://github.com/oachan/dual-agent-workflow.git ~/Workspaces/dual-agent-workflow
```

## 2. 建立 symlink（只維護一份）

```sh
SKILL=~/Workspaces/dual-agent-workflow/skill/dual-agent-workflow
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s "$SKILL" ~/.claude/skills/dual-agent-workflow    # Claude Code 個人 skill
ln -s "$SKILL" ~/.agents/skills/dual-agent-workflow    # Codex 個人 skill
```

依官方文件：Claude Code 個人 skill 在 `~/.claude/skills/<名稱>/SKILL.md`，Codex 在 `~/.agents/skills/<名稱>/SKILL.md`，兩邊都支援 symlink。確認方式：Claude Code 輸入 `/` 應看到 `dual-agent-workflow`；Codex 輸入 `/skills` 應看到它。

如果用 daw 時已經建過 `~/.local/bin/daw`，可以刪掉：`rm ~/.local/bin/daw`。

## 3. 每個要用的 repo

照 `skill/dual-agent-workflow/references/adopt.md`：建 6 個標籤、複製 issue／PR 範本、在 AGENTS.md 附加協作區塊。全部先給 Guan 看 diff，同意後才寫。

## 4. 身分與權限（現行版的取捨）

- 兩個 agent 都用 Mac mini 上 `gh` 登入的帳號（Guan 的帳號），不需要 bot 帳號。
- 代價：GitHub 不允許對自己的 PR 正式 Approve，所以審查用 `review:` 標籤加留言；也分不出是誰移除了 `needs:guan`，只能靠規則。
- 依 GitHub 官方文件，私人 repo 的 branch protection 需要 GitHub Pro 以上；現行版不升級，「agent 不 merge、不推 main」靠規則。

## 5. Codex 沙箱

依 Codex 官方文件，workspace-write 沙箱預設不能上網，`.git` 也是唯讀。Codex 要用 `gh` 留言或開 PR，有兩種做法，由 Guan 決定：

- 每次需要時核准在沙箱外執行（預設，較安全）。
- 在 `~/.codex/config.toml` 的 `[sandbox_workspace_write]` 開 `network_access = true`（沙箱內所有指令都能上網）。

沒被核准或沒有網路時，不必開全域網路：Codex 能用已授權的 GitHub connector 讀就用它讀；要寫的內容做成署名草稿加待補動作清單，交給 Guan 或 Claude 代送（protocol.md 第 6 節「連不上 GitHub 或缺權限時」）。

PR #1 審查時 Codex 實測：在 worktree 裡 `git commit` 會因無法建立 `index.lock` 失敗，commit 也需要核准在沙箱外執行。

## 6. ChatGPT

依 OpenAI 說明，ChatGPT 的 GitHub app 只能讀 repo、分析與搜尋程式碼；要推程式碼請用 Codex。所以 ChatGPT 在這套協定裡負責規劃與起草 issue／交接內容，由 Guan 貼上，或交給 Codex／Claude 建立。

## 7. 升級、退版與查看版本

安裝目錄只停在已標版號的正式版，不在裡面直接修改。修改 skill 時用另一個 clone 或 worktree。

```sh
cd ~/Workspaces/dual-agent-workflow
git status --short                            # 要是空的；有未提交的修改就先停，問 Guan
git fetch --tags origin
git switch --detach v<新版號>                  # 退版時換成前一個版號
git describe --tags --always --dirty          # 確認目前版本
```

更新後，Claude Code 和 Codex 都開新的對話，才會讀到新內容。版號規則見 `skill/dual-agent-workflow/references/versioning.md`。

## 移除

```sh
rm ~/.claude/skills/dual-agent-workflow ~/.agents/skills/dual-agent-workflow
```
