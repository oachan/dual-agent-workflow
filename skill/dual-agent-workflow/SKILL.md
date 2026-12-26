---
name: dual-agent-workflow
description: Claude Code 與 Codex 在同一個 repo 平行分工的流程與 daw CLI。GitHub Issues 是任務、相依、狀態的唯一來源；daw 在本機用 SQLite 做認領互斥（認領代號、fencing、lease）。在開工或收工、認領或交接 issue、請對方 review、意見衝突、或另一個 agent 停擺時使用。
---

# 雙 Agent 協作（dual-agent-workflow v3）

Claude Code 和 Codex 讀的是同一個 skill 資料夾。規則在 [references/protocol.md](references/protocol.md)，以四件事為主軸：自主性、分工與進度、溝通、意見衝突。

## 誰說了算

| 事情 | 來源 |
|---|---|
| 有哪些任務、內容、相依（blocked by）、狀態標籤、負責人、留言、關閉、修正輪數 | **GitHub Issues** |
| 誰正持有哪張卡（認領代號、fence、lease）、還沒送到 GitHub 的寫入 | **daw（本機 SQLite）** |

兩邊不一致時 GitHub 贏：daw 送出前會先讀 GitHub，GitHub 已改變就不送，並通知你。

## 最重要的規則

1. **只透過 daw 改 issue 的狀態。** 不要直接用 gh 或網頁改 label、指派或關閉 issue。
2. **認領後記住認領代號。** `daw claim` 會印出一個代號，之後 heartbeat、release、submit、complete、block 都要加 `--token`。代號失效表示你的鎖已被收回，立刻停手並看 `daw inbox`。
3. **一張卡一個負責人（`agent:` 標籤）。** 不改別人的卡，只留言或開新卡。
4. **主線的卡不能被支線的卡擋住。** 遇到就 `daw escalate`。
5. **One Task, One Branch, One PR。** 一張卡一個分支、一個 PR；修正沿用同一個分支與 PR，不另開審查報告 PR。agent 不 merge、不直接推 main，合併只由人做。
6. **`status:needs-human` 的卡只有人能決定。** daw 會擋 agent 的指令；v1 沒有身分驗證，所以 agent 絕對不能自己去 GitHub 拿掉這個標籤。

## 每次開工

```
daw inbox --as <你>                                # 讀給你的交接
daw status                                         # 同步並看進度
daw claim <issue 編號> --as <你> --scope <路徑>      # 記下印出的認領代號
```

工作中每次 commit 或至少每幾小時：`daw heartbeat <編號> --as <你> --token <代號>`。

## 開發完成：開 PR 送審，不等審查

1. 在 `<你>/<issue 編號>-<簡述>` 分支 commit 並 push，開 PR，內文寫 `Closes #<issue 編號>`。
2. `daw submit <編號> --as <你> --token <代號> --pr <PR 編號>`：釋放鎖、issue 標成待 review，接著去做下一張卡。
3. 對方要求修改時，重新 `daw claim` 這張卡，在**同一個分支與 PR** 上修正，再 `daw submit`。

不需要 PR 的工作（查資料、寫筆記）：`daw complete <編號> --as <你> --token <代號> --note "做了什麼"`，會關閉 issue。

## 每次收工或額度快用完

- 沒做完：先 commit（可 WIP），再 `daw release <編號> --as <你> --token <代號> --note "做到哪、下一步"`（交接預設給另一個 agent）
- 要交代對方：`daw note "內容" --issue <編號> --to <對方> --as <你>`

## 其他情況

| 情況 | 指令 |
|---|---|
| 審查對方送審的 PR | 在 PR 上留逐行意見，再 `daw review <issue 編號> approve` 或 `daw review <issue 編號> changes --note "問題與驗收"` |
| 外部原因卡住 | `daw block <編號> --as <你> --token <代號> --reason "..."` |
| 需要人決定 | `daw escalate <編號> --as <你> --reason "..."` |
| 新增工作 | `daw add "標題" --as <你> --owner <誰> --body "..."` |
| 連不上 GitHub | 照常操作，變更會排隊；能連線時 `daw sync` |
| 有寫入沒送出 | `daw outbox` 看原因 |

`daw` 是這個資料夾裡的 `scripts/daw.py`；沒裝到 PATH 時用 `python3 <這個資料夾>/scripts/daw.py`，Claude Code 可用 `${CLAUDE_SKILL_DIR}` 代表這個資料夾。`--as`、`--token` 也可以改用環境變數 `DAW_AS`、`DAW_TOKEN`。

## 導入專案

先讀 [references/adopt.md](references/adopt.md)：只附加、先提案、人同意才寫；不覆蓋既有的 `AGENTS.md`、`CLAUDE.md`、`TASKS.md` 或安全規範。

## 任何專案都不能做的事

- 專案既有規範和這份 skill 衝突時，以專案規範為準。
- 不 push、不改權限、不安裝東西，除非人明確說要。
- 不繞過 daw 直接改 issue 狀態或本機狀態檔。
- 不把專案的資料禁區內容寫進 issue、留言或 commit。
