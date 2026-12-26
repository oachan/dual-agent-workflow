# 安裝與試跑

以下都在 Mac mini 上進行。安裝前請先讓 Codex 依 REVIEW.md 審查，並由你合併到 main。

需求：git 2.31 以上、Python 3.9 以上、GitHub CLI（`gh`）、Claude Code、Codex。

## 1. 放好正本並跑測試

```sh
mkdir -p ~/Workspaces
git clone https://github.com/oachan/dual-agent-workflow.git ~/Workspaces/dual-agent-workflow
cd ~/Workspaces/dual-agent-workflow
python3 -m unittest discover -s tests     # 應該顯示 OK
```

## 2. 建立 symlink（只維護一份）

```sh
SKILL=~/Workspaces/dual-agent-workflow/skill/dual-agent-workflow
mkdir -p ~/.claude/skills ~/.agents/skills ~/.local/bin
ln -s "$SKILL" ~/.claude/skills/dual-agent-workflow    # Claude Code 個人 skill
ln -s "$SKILL" ~/.agents/skills/dual-agent-workflow    # Codex 個人 skill
ln -s "$SKILL/scripts/daw.py" ~/.local/bin/daw
chmod +x "$SKILL/scripts/daw.py"
```

依據（官方文件）：Claude Code 個人 skill 在 `~/.claude/skills/<名稱>/SKILL.md`，Codex 在 `~/.agents/skills/<名稱>/SKILL.md`，兩邊都支援 symlink。

## 3. GitHub 身分與標籤

v1 兩個 agent 都用 Mac mini 上 `gh` 登入的帳號（目前就是你的帳號），**不需要建機器人帳號**。代價：

- GitHub 分不出是你還是 agent 拿掉 `status:needs-human`，所以「只有你能解除」是規則約束。
- 不能對自己開的 PR 正式 Approve，審查結果改用 PR 標籤加留言。

之後要身分保證，再做 protocol.md 第 6 節 B，設計見 `docs/github-app-design.md`。

在 repo 建立這些標籤（手機或網頁都可以）：

`agent:claude`、`agent:codex`、`status:claimed`、`status:review`、`status:blocked`、`status:needs-human`、`review:approved`、`review:changes-requested`

v1 不升級 GitHub Pro，也不靠 branch protection（私人 repo 的 branch protection 需要付費方案）。「agent 不 merge、不推 main」由 skill 規則約束，不是 GitHub 強制。

## 4. Codex 沙箱設定（兩項，請你自己決定）

依 Codex 官方文件，workspace-write 沙箱預設：只能寫目前目錄和暫存目錄、`.git` 唯讀、**不能上網**。

```toml
# ~/.codex/config.toml
[sandbox_workspace_write]
writable_roots = ["/Users/<你的帳號>/.local/state/dual-agent-workflow"]   # 必要：讓 daw 寫本機狀態
# network_access = true                                                   # 選配：讓 Codex 直接同步 GitHub
```

- 只加 `writable_roots`：Codex 能認領、交接，GitHub 寫入排隊，由 Claude 下次執行 daw 時順便送出。延遲是「到 Claude 下一次執行 daw」為止。
- 再開 `network_access`：Codex 自己就能同步，但沙箱內的所有指令都能上網。

Codex 實測（PR #1 審查時）：

- worktree 的 git 目錄在沙箱外，Codex 在 worktree 裡 `git commit` 會失敗（無法建立 `index.lock`）。做法：commit 那一步向你要求核准在沙箱外執行，或改在 Claude 那一側 commit。
- 沒網路又沒有本機快取時，`daw claim` 無法驗證卡片存在而失敗。先由能連線的一方跑一次 `daw sync`，之後 Codex 才能離線認領。

## 5. 確認安裝

```sh
daw --help
```
Claude Code 輸入 `/` 應看到 `dual-agent-workflow`；Codex 輸入 `/skills` 應看到它。

## 6. 試跑

**第 1 天：在一個私人測試 repo 驗證 daw 本身。** 建 4 個 issue（各給 claude、codex、一個被另一個擋住、一個不指定），然後：

1. 兩邊同時 `daw claim` 同一張，確認只有一方成功，另一方拿不到代號。
2. 用 `--lease 1h` 初始化，讓 Codex 的卡過期，確認 Claude 能接手；Codex 再用舊代號 `daw complete`，確認被拒絕、GitHub 上沒有被覆寫。
3. Claude 開一個 PR，`daw submit --pr N`，確認鎖釋放、Claude 能認領下一張；Codex `daw review N changes`，確認 PR 出現 `review:changes-requested`，Claude 在同一分支修正再 submit；第三次 changes 確認變成 `status:needs-human`。
4. `daw escalate` 一張，確認持有者的鎖被撤銷、兩邊的 daw 都不能動它；你在手機上移除標籤後解鎖。
5. 關掉 Codex 的網路，確認它的認領會排隊，Claude 執行 daw 後出現在 GitHub。

**第 2 天起：Gmail Smart Organizer。** 照 skill 的 references/adopt.md：

```sh
cd ~/Workspaces/SideProjects/gmail-smart-organizer
daw init --repo <owner/name> --human <你的 GitHub 帳號>   # --human 目前只用來在留言中 @ 你
daw sync && daw doctor
```

- 既有 TASKS.md 保留不動；要轉成 issue 的項目先列給你看。
- 先確認 repo 是私人的，issue 裡不寫寄件地址、主旨等郵件資料（AGENTS.md 已有這條）。

## 本機狀態與備份

| 項目 | 位置 | 進 git？ |
|---|---|---|
| 協調資料（鎖、lease、排隊中的寫入、交接紀錄） | `~/.local/state/dual-agent-workflow/<專案>-<雜湊>/coord.sqlite3` | 不進 |
| 備份 | `daw backup` 或 `daw backup --to <目錄>` | 不進 |

任務本身在 GitHub，本機檔案遺失時只會失去鎖和尚未送出的寫入；重新 `daw init` 再 `daw sync` 即可，需要時在 GitHub 拿掉殘留的 `status:claimed`。修正輪數存在 issue 留言裡，不會因此歸零。

## 移除

```sh
rm ~/.claude/skills/dual-agent-workflow ~/.agents/skills/dual-agent-workflow ~/.local/bin/daw
```
