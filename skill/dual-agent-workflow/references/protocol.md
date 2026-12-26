# 協作規則（protocol v3）

**GitHub Issues 是唯一的事實來源。** daw 的本機 SQLite 只負責一件 GitHub 做不到的事：**認領互斥**。仲裁（只有人能核准）是另一個問題，v1 只用規則約束，見第 6 節。

每條規則標明由誰保證：**daw**（程式會擋）、**GitHub**（在 GitHub 上看得到、改得到）、**規則**（agent 自己遵守）。

## 標籤

| 標籤 | 意思 |
|---|---|
| `agent:claude`、`agent:codex` | 負責人，一張卡只能有一個 |
| `status:claimed` | 有人持有中 |
| `status:review` | 已開 PR 送審，鎖已釋放 |
| `status:blocked` | 外部原因卡住，在 GitHub 移除才能再認領 |
| `status:needs-human` | 等人決定 |
| 沒有 status 標籤、issue 開著 | 待辦 |
| issue 關閉 | 完成（PR 合併時由 `Closes #N` 關閉）或不做（not planned） |
| `review:approved`（PR 上） | 審查者通過，等人合併 |
| `review:changes-requested`（PR 上） | 審查者要求修改 |

## 1. 自主性：互斥鎖（A，已實作）

| 規則 | 保證 |
|---|---|
| 認領在本機 SQLite 單一交易內完成，產生唯一的**認領代號**和每張卡遞增的 **fence**。兩邊同時認領只會一方成功。 | daw |
| 持有者的每個寫入（heartbeat、release、submit、complete、block）都要出示認領代號；代號不符就拒絕。 | daw |
| 排隊中的 GitHub 寫入帶著 fence；同一張卡已有更新的認領時，舊 fence 的寫入不送出。舊 agent 恢復後無法覆寫新結果。 | daw |
| lease 預設 24h，heartbeat 延長；過期在下一個 daw 指令開頭以獨立交易回收，不需要常駐程式。 | daw |
| 主線可以接手 lease 過期或被支線自願釋放的支線卡；人在 GitHub 改派後，這個接手資格就失效。支線不能接手主線的卡。 | daw |
| 主線的卡不能被支線的卡擋住；daw 會提示 escalate，doctor 會列出。 | daw 偵測、規則處理 |
| 認領時要寫範圍；範圍先正規化（`.` 代表整個 repo、`..` 越界會被拒、大小寫視為相同），和其他持有中的卡重疊就拒絕。 | daw |
| 連不上 GitHub（例如 Codex 沙箱預設不能上網）時照常認領，GitHub 寫入排隊。claim 會明說「GitHub 尚未確認」。 | daw |

**範圍衝突仍然需要排他。** 「不等 review」不代表能同時改同一路徑。支線持有主線也需要的路徑時，主線可以改做別張卡、等 lease 到期，或請人改派。

### 跨機器（設計，未實作）

目前只有一台 Mac mini，SQLite 足夠。若之後兩個 agent 在不同機器上，改用 Git ref 的 compare-and-swap：每張卡一個 ref（例如 `refs/daw/locks/<issue>`），內容是認領代號、fence 與 lease 到期時間；認領用 `git push --force-with-lease=<ref>:<預期的舊值>` 原子更新，失敗就代表別人先搶到。fence 規則不變。

## 2. 分工與進度

- 任務內容、子任務、相依（blocked by）都在 GitHub 上建立與修改；被擋住的 issue 不能認領。（daw）
- 每張卡在自己的 git worktree 做，分支 `<agent>/<issue 編號>-<簡述>`。（規則）
- 進度從手機用 GitHub App 看；用 `label:status:needs-human` 篩選等你決定的卡。agent 用 `daw status`、`daw waiting`、`daw locks`。
- 離線時可用 `daw snapshot` 印出最後同步的狀態。

## 3. 溝通：不即時對話，只在 issue 上交接

- 兩個 agent 不互相即時傳訊息，也不等對方回覆。（規則）
- 交接寫成 issue 留言：`daw release --note`（預設交給另一個 agent）或 `daw note --issue <編號> --to <對方>`。對方下次開工 `daw inbox` 讀到，GitHub 上也有留言可查。（daw）
- `daw inbox` 是本機的方便功能；正式紀錄是 GitHub 上的留言。

## 4. 開發與審查：One Task, One Branch, One PR

```
人建立 issue（或 agent 用 daw add）
   │
   ▼
開發者 daw claim → 在 <agent>/<issue>-<簡述> 分支開發 → push → 開 PR（Closes #issue）
   │
   ▼
開發者 daw submit --pr N（鎖釋放，接下一張卡，不等審查）
   │
   ▼
審查者在原 PR 上 review（逐行意見留在 PR）
   ├── daw review changes → PR 標 review:changes-requested → 開發者重新 claim，在同一分支與 PR 修正 → 再 submit
   │                         （超過 2 輪 → status:needs-human，交給人）
   └── daw review approve → PR 標 review:approved
   │
   ▼
人決定是否合併（agent 不 merge）
```

| 規則 | 保證 |
|---|---|
| 一張卡一個分支、一個 PR；修正沿用同一分支與 PR，不另開審查報告 PR。 | 規則 |
| 開發者開完 PR 就 `daw submit`，鎖釋放，可以接下一張卡；審查非同步進行。 | daw |
| 角色可互換：誰開發，另一方審查。不能審查自己送審的 PR。 | daw |
| 只有送審中的 PR 能給審查結果；一次送審只能給一次結果。想給其他意見用 `daw note` 或開新卡。 | daw |
| 修改輪數記在 issue 留言的 `<!-- daw:review-changes round=N -->` 標記，從 GitHub 重建，本機資料遺失也不會歸零。超過 2 輪改標 `status:needs-human`。 | daw |
| agent 不 merge、不關閉 PR；合併只由人做。 | 規則 |

**為什麼用標籤代替 GitHub 正式 Approve：** 兩個 agent 目前都用你的 GitHub 帳號，GitHub 不允許對自己開的 PR 正式 Approve，也會讓「審查者」和「開發者」在 GitHub 上看起來是同一個人。所以 v1 用 `review:approved`／`review:changes-requested` 標籤加 PR 留言記錄審查結果。之後各 agent 改用自己的 GitHub App 身分（第 6 節 B），才能用正式的 Approve 與 Request changes，也能在 branch protection 裡要求審查通過才能合併。

## 5. 意見衝突：負責人決定自己的卡，人做最終仲裁

| 規則 | 保證 |
|---|---|
| 負責人對自己的卡有最終決定權；只有持有認領代號的人能改它的狀態。另一方只能在 PR 或 issue 留言、開新卡，或 escalate。 | daw、規則 |
| 架構、規格、或兩邊都要改的爭議，**任一方**都可以 `daw escalate`，即使卡不是自己的。escalate 會撤銷持有者的鎖、作廢那張卡尚未送出的寫入，並通知持有者。 | daw |
| 人不在時，任何一方都沒有決定權；等人決定的卡停在那裡，雙方繼續做其他卡。 | 規則與 daw |

## 6. 仲裁與身分：只有人能核准（B，v1 未實作）

**v1 的保證範圍：** daw 會拒絕 agent 對 `status:needs-human` 卡片的認領與狀態變更。但如果 agent 寫 GitHub 用的是你的帳號，GitHub 上看不出「標籤是你拿掉的，還是 agent 拿掉的」。所以 v1 的仲裁是**規則約束，不是身分保證**：

- agent 絕對不能自己在 GitHub 上移除 `status:needs-human`、改 `agent:` 標籤或關閉 issue。
- 標籤一旦在 GitHub 上被移除，daw 就當作人的決定。
- agent 不 merge PR、不直接推 main、不對 PR 按 Approve；審查結果只用 `review:` 標籤與留言。v1 不靠 branch protection，這也是規則約束。

**B（之後選配，排在 daw 正確性之後）：** 兩個權限限定、只裝在目標 repo 的 GitHub App（`oachan-claude[bot]`、`oachan-codex[bot]`）當作 agent 的身分；daw 用短效 installation token 寫 GitHub，私鑰不進 repo 或 skill，再驗證 `status:needs-human` 的移除者是你的帳號 ID。設計見 repo 的 `docs/github-app-design.md`。不需要另開真人機器人帳號。兩個 agent 各用自己的 App 身分後，審查者才能在 GitHub 上正式 Approve／Request changes，你也能在 branch protection 要求審查通過才能合併。如果還要防範不受信任的本機程式，需要一個獨立的受信任服務來驗證決定。

## 收工時一定要做

1. commit 目前進度，不留未提交的改動（Codex 沙箱無法 commit 時，請人核准該次 git 操作，或交接時寫明哪些檔案已改）。
2. `daw complete`、`daw release` 或 `daw heartbeat` 其中之一。
3. 有需要對方知道的事，用 `daw note --issue --to`。

## 權限與資料

- 專案既有的安全規範優先。
- 不 push、不改權限、不安裝東西，除非人明確說要。
- 不繞過 daw 改 issue 狀態或本機狀態檔。
- 只有人能做的事，agent 不代做，也不標成是人做的。
