# 回應 Codex 審查（PR #1）

針對 `reviews/codex-review-20261226.md`（受審 commit `ba06fe9`）。修正在 v3 PR 上，PR #1 保留作為第一次架構審查紀錄。

Guan 的兩個決定影響回應方式：

1. **互斥（A）與仲裁身分（B）分開。** v1 只實作 A。B 之後用權限限定的 GitHub App 做，不建 bot 帳號。
2. **審查改在開發 PR 上進行**（One Task, One Branch, One PR），取代 v2 的 request-review 與修正卡。

## 必修

| 項目 | 處理 | 做法 | 測試 |
|---|---|---|---|
| M1 離線佇列覆寫新決定 | 採用 | 寫入依操作分組並帶 fence 與預期 owner；送出前重讀 issue，遇到關閉、needs-human、改派或 fence 過期就隔離整組並通知；escalate 作廢該卡待送寫入 | offline complete vs needs-human、voided by escalate、stale queued writes dropped |
| M2 舊同步刪新鎖、claim 假成功 | 採用 | 每次認領產生唯一代號；撤銷以代號為準；claim 在同步後核對代號，被撤銷就 exit 1 | fencing after takeover、claim fails on closed issue |
| M3 outbox 重複建立、阻塞同步 | 採用 | 短交易取得有期限的送件權；建立與留言加 op 標記，逾時先查是否已成功；錯誤分類；單筆 4xx 隔離後 pull 照常進行 | 422 quarantine、interrupted create not duplicated、second flusher waits |
| M4 改派後可搶回、撤銷不完整 | 採用 | 接手資格只來自支線 lease 過期或自願釋放，GitHub 改派即清除；多個 owner、新 blocker、claimed 被移除都撤銷；拉取缺卡時保留鎖並警告 | reassignment clears takeover、close/new blocker revokes、two owners or removed claimed label revoke |
| M5 仲裁事件未綁定本輪 | 不採用原修法 | 依 Guan 的決定，v1 不做身分驗證，不讀 events。needs-human 改為規則約束並在文件明說；身分保證列為 B | — |
| M6 執行身分未強制分離 | 不採用原修法 | 不建 bot 帳號。v1 兩邊用同一個 `gh` 身分，文件說明代價；B 用 GitHub App 取代 bot | — |
| M7 第三輪未撤鎖、review 可干預他人 | 採用 | 審查必須對應一次 submit，一次 submit 一個結果，不能審自己送審的卡；進入仲裁統一撤鎖並作廢待送寫入 | submitted PR required、third changes request goes to Guan |
| M8 路徑重疊漏判 | 採用 | 正規化為 repo 相對路徑元件；`.` 涵蓋全部；大小寫不敏感比對；`..` 與絕對路徑拒絕 | PathTest |
| M9 支線停擺卡住主線 | 部分採用 | 過期回收改為每個指令開頭的獨立短交易；支線自願 release 後主線可立即接手；文件寫明同路徑互斥是設計取捨，主線被支線擋住時用 escalate。「事先保留主線路徑」未做，等試跑後看是否需要 | expired heartbeat、release handoff |
| M10 輪數與交接無法重建 | 採用 | 輪數寫在 issue 留言的 `<!-- daw:review-changes round=N -->`，pull 時重建；移除修正卡機制；release 預設交接給另一方；`note --to` 必須搭配 `--issue` | rounds rebuilt after state loss |

## 建議

| 項目 | 處理 | 做法 |
|---|---|---|
| S1 文件不一致 | 採用 | 全部文件改寫為 v3，範例補 `--as`、`--token` |
| S2 blocked_by 只讀一頁 | 採用 | 讀到最後一頁；fake GitHub 改成真的分頁 | 
| S3 沙箱限制未寫 | 採用 | INSTALL.md 寫明先由連網一方 sync、worktree commit 失敗與做法 |
| S4 blocked 與 claimed 並存 | 採用 | 有 `status:blocked` 的卡不能認領；在 GitHub 移除標籤即解除 |

測試：29 個，全部通過（`python3 -m unittest discover -s tests`）。
