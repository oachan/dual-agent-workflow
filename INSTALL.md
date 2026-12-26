# 安裝與試跑

以下都在 Mac mini 上進行。安裝前請先讓 Codex 依 REVIEW.md 審查。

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

## 3. GitHub 帳號分離

仲裁鎖靠「是誰移除了 `status:needs-human`」判斷。agent 必須用另一個帳號寫 GitHub：

- 建一個機器人帳號（GitHub 允許一個人有一個機器帳號），加為 repo 協作者。
- 在 Mac mini 上讓 daw 用這個帳號：設定環境變數 `DAW_GH_TOKEN` 為它的 token（daw 會把它交給 `gh`），或讓 Mac mini 上的 `gh` 登入這個帳號。
- 你自己的帳號只在手機或網頁上用。

token 用 classic personal access token，只勾 `repo`（私人 repo 需要），期限設 90 天。依 GitHub 官方文件，fine-grained token 目前不支援以協作者身分存取別人的 repo。classic token 能存取機器人帳號被加入的所有 repo（包括寫程式碼），所以只把它加進需要的 repo。

建議把 token 存在 macOS Keychain，而不是寫進檔案：

```sh
security add-generic-password -a "$USER" -s daw-gh-token -w      # 會提示你貼上 token
echo 'export DAW_GH_TOKEN="$(security find-generic-password -s daw-gh-token -w 2>/dev/null)"' >> ~/.zshrc
```

只要 Claude 的環境拿得到這個 token 就夠；Codex 沙箱預設不能上網，它的寫入本來就會排隊給 Claude 送出。

沒有分離也能跑，但「只有你能解除」就無法強制，只剩規則約束。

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

推論，尚未驗證：worktree 的 git 目錄對 Codex 唯讀，Codex 在 worktree 裡 `git commit` 可能需要核准。

## 5. 確認安裝

```sh
daw --help
```
Claude Code 輸入 `/` 應看到 `dual-agent-workflow`；Codex 輸入 `/skills` 應看到它。

## 6. 試跑

**第 1 天：在一個私人測試 repo 驗證 daw 本身。** 建 4 個 issue（各給 claude、codex、一個被另一個擋住、一個不指定），然後：

1. 兩邊同時 `daw claim` 同一張，確認只有一方成功。
2. 用 `--lease 1h` 初始化，讓 Codex 的卡過期，確認 Claude 能接手。
3. `daw escalate` 一張，用機器人帳號移除 `status:needs-human`，確認被加回；再用你的手機移除，確認解鎖。
4. 關掉 Codex 的網路，確認它的認領會排隊，Claude 執行 daw 後出現在 GitHub。

**第 2 天起：Gmail Smart Organizer。** 照 skill 的 references/adopt.md：

```sh
cd ~/Workspaces/SideProjects/gmail-smart-organizer
daw init --repo <owner/name> --human <你的 GitHub 帳號>
daw sync && daw doctor
```

- 既有 TASKS.md 保留不動；要轉成 issue 的項目先列給你看。
- 先確認 repo 是私人的，issue 裡不寫寄件地址、主旨等郵件資料（AGENTS.md 已有這條）。

## 本機狀態與備份

| 項目 | 位置 | 進 git？ |
|---|---|---|
| 協調資料（鎖、lease、排隊中的寫入、交接紀錄） | `~/.local/state/dual-agent-workflow/<專案>-<雜湊>/coord.sqlite3` | 不進 |
| 備份 | `daw backup` 或 `daw backup --to <目錄>` | 不進 |

任務本身在 GitHub，本機檔案遺失時只會失去鎖和尚未送出的寫入；重新 `daw init` 再 `daw sync` 即可，需要時在 GitHub 拿掉殘留的 `status:claimed`。

## 移除

```sh
rm ~/.claude/skills/dual-agent-workflow ~/.agents/skills/dual-agent-workflow ~/.local/bin/daw
```
