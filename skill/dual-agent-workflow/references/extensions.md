# 擴充：遇到什麼問題才加回什麼

現行版刻意不做鎖、逾時、自動仲裁與獨立身分。下表是「實際問題 → 先用規則 → 還不夠才加機制」。加回前，先在 issue 記錄實際發生的案例。

| 實際遇到的問題 | 先試的規則 | 還不夠時加回的機制 | 參考 |
|---|---|---|---|
| 兩邊同時做了同一張卡 | 開工前加 `agent:` 標籤並留言「開工」 | 原子認領鎖（本機 SQLite） | 分支 `claude/daw-v3-mutex-pr-flow` 的 `daw claim` |
| 一方停擺，卡片一直卡著 | Guan 改派；或「N 天沒更新可接手」 | lease 逾時回收 | 同上，lease／heartbeat |
| 停擺的一方恢復後覆寫了新結果 | 恢復後先讀 issue 最新留言再動作 | fencing token | 同上，fence 與送出前核對 |
| Codex 沒網路，交接送不出去 | Guan 核准 `gh`，或由 Claude 代貼 | 寫入排隊（outbox） | 同上 |
| 需要證明決定是 Guan 做的，或要正式 Approve | 規則：agent 不自行移除 `needs:guan` | 兩個 GitHub App 身分 | `docs/future/github-app-design.md` |
| 交接寫太長、格式不一 | 範本與 10 行上限 | 產生交接文字的小腳本 | — |
| 需要跨 repo 看全部進度 | 各 repo 用 label 篩選 | GitHub Projects | — |

分支 `claude/daw-v3-mutex-pr-flow` 保留了完整的 daw v3（認領代號、fence、lease、outbox 與 29 個測試）。Codex 對 v2 的審查紀錄在 PR #1（已關閉，分支 `review/codex-20261226`）。
