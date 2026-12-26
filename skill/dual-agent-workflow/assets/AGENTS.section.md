<!-- dual-agent-workflow:begin v3 -->
## 雙 Agent 協作

本專案用 `dual-agent-workflow` skill 與 `daw` CLI 分工；細節見 skill 的 references/protocol.md。沒有載入 skill 時，至少遵守以下規則。

### 本專案設定
- GitHub repo：<owner/name>；仲裁者：<人的 GitHub 帳號>
- 主線：<主線>；支線：<支線>
- 只有人能做的事：<只有人能做的事>
- 資料禁區（不寫進 issue、留言、commit）：<資料禁區>
- 工作目錄：每張卡一個 git worktree，分支 <agent>/<issue 編號>-<簡述>

### 核心規則
1. 任務與狀態以 GitHub Issues 為準，但只透過 `daw` 改狀態；不直接改 label、指派或關閉 issue。
2. 開工先 `daw inbox` 再 `daw claim`，記下認領代號；之後的 heartbeat、submit、complete、release 都要加 `--token`。代號失效就停手。
3. 一張卡一個負責人（`agent:` 標籤）；不改別人的卡，只留言或開新卡。
4. <主線> 的卡不能被 <支線> 的卡擋住；遇到就 `daw escalate`。
5. One Task, One Branch, One PR：開發完 push、開 PR（`Closes #<issue>`），`daw submit --pr <PR>` 後就接下一張卡，不等審查。
6. 另一方在同一個 PR 上審查，用 `daw review approve|changes` 記錄結果（v1 用 PR 標籤代替 GitHub 正式 Approve）。修正沿用同一分支與 PR，超過 2 輪自動交給仲裁者。
7. Agent 不 merge、不關閉 PR、不直接推 main；合併只由仲裁者做。
8. `status:needs-human` 只有仲裁者能解除；agent 不能用 daw 動這些卡，也絕對不能自己去 GitHub 拿掉標籤（v1 沒有身分驗證）。
9. 本專案既有規範和這段衝突時，以既有規範為準。

### 專案例外
- <沒有就寫「無」>
<!-- dual-agent-workflow:end -->
