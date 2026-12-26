---
name: dual-agent-workflow
description: Claude Code 與 Codex 在同一個 repo 平行分工的流程與 daw CLI。GitHub Issues 是任務、相依、狀態與仲裁的唯一來源；daw 在本機用 SQLite 做原子認領、lease 逾時回收與仲裁鎖。在開工或收工、認領或交接 issue、請對方 review、意見衝突、或另一個 agent 停擺時使用。
---

# 雙 Agent 協作（dual-agent-workflow v2）

Claude Code 和 Codex 讀的是同一個 skill 資料夾。規則在 [references/protocol.md](references/protocol.md)，以四件事為主軸：自主性、分工與進度、溝通、意見衝突。

## 誰說了算

| 事情 | 來源 |
|---|---|
| 有哪些任務、內容、相依（blocked by）、狀態、負責人、留言、關閉 | **GitHub Issues** |
| 誰正持有哪張卡、lease 到期時間、等人決定的卡不能動 | **daw（本機 SQLite）** |

兩邊不一致時，GitHub 贏。只有一個例外：`status:needs-human` 只能由人的 GitHub 帳號移除，agent 移除會被 daw 加回。

## 最重要的規則

1. **只透過 daw 改 issue 的狀態。** 不要直接用 gh 或網頁改 label、指派或關閉 issue。
2. **一張卡一個負責人（`agent:` 標籤）。** 認領後不用等對方同意就能做到完成；不改別人的卡，只留言或開新卡。
3. **主線的卡不能被支線的卡擋住。** 遇到就 `daw escalate`。
4. **`status:needs-human` 的卡只有人能動。**

## 每次開工

```
daw inbox --as <你>                          # 讀給你的交接
daw status                                   # 同步並看進度
daw claim <issue 編號> --as <你> --scope <路徑>
```

工作中每次 commit 或至少每幾小時跑一次 `daw heartbeat --as <你>`。

## 每次收工或額度快用完

- 做完：`daw complete <編號> --as <你> --note "做了什麼"`（會關閉 issue）
- 沒做完：先 commit（可 WIP），再 `daw release <編號> --as <你> --note "做到哪、下一步"`
- 要交代對方：`daw note "內容" --issue <編號> --to <對方> --as <你>`

## 其他情況

| 情況 | 指令 |
|---|---|
| 請對方看（選配，不擋） | `daw request-review <編號> --as <你>` |
| 幫對方 review | `daw review <編號> pass` 或 `daw review <編號> changes --note "問題與驗收"` |
| 外部原因卡住 | `daw block <編號> --reason "..."` |
| 需要人決定 | `daw escalate <編號> --reason "..."` |
| 新增工作 | `daw add "標題" --owner <誰> --body "..."` |
| 連不上 GitHub | 照常操作，變更會排隊；之後 `daw sync` |

`daw` 是這個資料夾裡的 `scripts/daw.py`；沒裝到 PATH 時用 `python3 <這個資料夾>/scripts/daw.py`，Claude Code 可用 `${CLAUDE_SKILL_DIR}` 代表這個資料夾。`--as` 也可以改用環境變數 `DAW_AS`。

## 導入專案

先讀 [references/adopt.md](references/adopt.md)：只附加、先提案、人同意才寫；不覆蓋既有的 `AGENTS.md`、`CLAUDE.md`、`TASKS.md` 或安全規範。

## 任何專案都不能做的事

- 專案既有規範和這份 skill 衝突時，以專案規範為準。
- 不 push、不改權限、不安裝東西，除非人明確說要。
- 不繞過 daw 直接改 issue 狀態或本機狀態檔。
- 不把專案的資料禁區內容寫進 issue、留言或 commit。
