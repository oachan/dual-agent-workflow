# 協作規則（protocol v2）

**GitHub Issues 是唯一的事實來源。** daw 的本機 SQLite 只做 GitHub 做不到的三件事：原子認領的鎖、lease 逾時回收、仲裁鎖的強制。每條規則標明由誰保證：**daw**（程式會擋）、**GitHub**（在 GitHub 上看得到、改得到）、**規則**（agent 自己遵守）。

## 標籤

| 標籤 | 意思 |
|---|---|
| `agent:claude`、`agent:codex` | 負責人 |
| `status:claimed` | 有人持有中 |
| `status:review` | 作者請對方 review，不擋 |
| `status:blocked` | 外部原因卡住 |
| `status:needs-human` | 等人決定，只有人能解除 |
| 沒有 status 標籤、issue 開著 | 待辦 |
| issue 關閉 | 完成（completed）或不做（not planned） |

## 1. 自主性：每個 agent 都能自己往前走

| 規則 | 保證 |
|---|---|
| 認領先在本機 SQLite 搶鎖，成功才寫 GitHub 的標籤與留言。兩邊同時認領只會一方成功。 | daw |
| 認領後做到完成不需要對方同意；只有持有者能 heartbeat、release、complete。 | daw |
| 主線的卡不能被支線的卡擋住；遇到就 escalate。daw doctor 會列出違規。 | daw 偵測、規則處理 |
| lease 預設 24h，用 heartbeat 延長；過期在下一個 daw 指令時回收，不需要常駐程式。 | daw |
| 主線可以接手 lease 過期或被釋放的支線卡；支線不能接手主線的卡。 | daw |
| 連不上 GitHub（例如 Codex 沙箱預設不能上網）時照常認領與操作，GitHub 的寫入先排隊，下一次能連線的 `daw sync` 送出。 | daw |

## 2. 分工與進度：GitHub 上一眼看完

- 任務內容、子任務、相依（blocked by）都在 GitHub 上建立與修改。被擋住的 issue 不能認領。（daw）
- 認領時寫範圍（路徑），和其他持有中的卡重疊就拒絕。（daw）
- 每張卡在自己的 git worktree 做，分支 `<agent>/<issue 編號>-<簡述>`。（規則）
- 進度從手機用 GitHub App 看；`label:status:needs-human` 篩選出等你決定的卡。agent 用 `daw status`、`daw waiting`。
- 不再維護 TASKS.md。離線時可用 `daw snapshot` 印出最後同步的狀態。

## 3. 溝通：不即時對話，只在 issue 上交接

- 兩個 agent 不互相即時傳訊息，也不等對方回覆。（規則）
- 交接寫成 issue 留言：`daw note --issue <編號> --to <對方>` 或 `daw release --note`。對方下次開工 `daw inbox` 讀到，也看得到 GitHub 上的留言。（daw）
- 留言要讓沒參與的人也看得懂：做到哪、下一步、注意事項；不寫資料禁區的內容。（規則）

## 4. 意見衝突：負責人決定自己的卡，人做最終仲裁

| 規則 | 保證 |
|---|---|
| 負責人對自己的卡有最終決定權。另一方不能改寫或回退，只能留言或開新卡。 | daw（只有持有者能改狀態）、規則 |
| Review 選配、不擋 complete 或 merge。要求修改會在 GitHub 開一張修正卡給原作者。 | daw |
| 同一張卡的修正超過 2 輪仍有意見，自動標成 `status:needs-human`。 | daw |
| 架構、規格、或兩邊都要改的爭議，任一方 `daw escalate`。 | 規則判斷，daw 執行 |
| `status:needs-human` 的卡 agent 不能認領或改狀態；這個標籤只承認人的 GitHub 帳號移除，其他帳號移除會被加回。 | daw |
| 人在 GitHub 上做決定：移除 `status:needs-human` 表示可以繼續；改 `agent:` 標籤換負責人；關閉表示不做或已完成。 | GitHub |
| 人在 GitHub 改了負責人、關閉 issue、或拿掉 `status:claimed`，daw 下次同步就放掉本機的鎖。 | daw（GitHub 贏） |
| 人不在時，任何一方都沒有決定權；等人決定的卡停在那裡，雙方繼續做其他卡。 | 規則與 daw |

## 帳號分離（仲裁鎖要有效的前提）

daw 靠「是誰移除了標籤」來判斷是不是人的決定。如果 agent 用的是人自己的 GitHub 帳號，就分不出來。所以：

- agent 寫 GitHub 時用另一個帳號（例如一個機器人帳號，設成 repo 協作者），透過 `DAW_GH_TOKEN` 或 Mac mini 上 `gh` 登入的帳號提供。
- 人只用自己的帳號，在手機或網頁上做決定。

## 收工時一定要做

1. commit 目前進度，不留未提交的改動。
2. `daw complete`、`daw release` 或 `daw heartbeat` 其中之一。
3. 有需要對方知道的事，用 `daw note --to`。

## 權限與資料

- 專案既有的安全規範優先。
- 不 push、不改權限、不安裝東西，除非人明確說要。
- 不繞過 daw 改 issue 狀態或本機狀態檔。
- 只有人能做的事，agent 不代做，也不標成是人做的。
