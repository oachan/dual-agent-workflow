<!-- dual-agent-workflow:begin v2 -->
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
2. 開工先 `daw inbox` 再 `daw claim`；工作中定期 `daw heartbeat`；收工用 `daw complete` 或 `daw release` 加交接說明。
3. 一張卡一個負責人（`agent:` 標籤）；不改別人的卡，只留言或開新卡。
4. <主線> 的卡不能被 <支線> 的卡擋住；遇到就 `daw escalate`。
5. Review 是選配、不擋完成；退回超過 2 輪自動交給仲裁者。
6. `status:needs-human` 只有仲裁者能解除；agent 不能動這些卡。
7. 本專案既有規範和這段衝突時，以既有規範為準。

### 專案例外
- <沒有就寫「無」>
<!-- dual-agent-workflow:end -->
