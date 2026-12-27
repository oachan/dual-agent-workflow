# 變更紀錄

版號規則見 `skill/dual-agent-workflow/references/versioning.md`。最新的在最上面。

## 4.1.0

- 加入只留在本機的工作的交接與審查流程：`references/local-only.md`、`templates/local-handoff.md`。

**專案要做的事：** 需要時在 `.gitignore` 加 `/.handoff/`；其他不必改。

## 4.0.0

第一個有版號的版本。從 4 開始，是為了避開先前的稱呼：daw 時期叫 v2、v3，之後的協作協定又自稱 v1。

- 預設分工：Codex 設計與審查，Claude Code 開發。
- PR 數量要少、盡量不打擾 Guan：同一目標合成一個 PR，一次只請 Guan 合併一個。
- 加入版號、升版、升級與退版規則。
- 開工、交接與審查留言附上 skill 版號。
- `AGENTS.md` 協作區塊補上預設分工。
- 設計只在 Notion 進行與核准，GitHub 不開設計卡或設計 PR。核准後由 Codex 開可獨立閱讀的需求 Issue。
- 需求 Issue 是母單，由 Codex 判斷完成並關閉；子單由 Claude Code 自行管理，可以審查時在母單留言請 Codex 審查。
- PR 對母單寫 `Refs`；`Closes` 只用在子單或沒有母單的技術工作。
- 新增標籤 `review:requested`，表示等另一方審查。
- `needs:guan` 預設整張卡暫停；Guan 在對話中的決定要記到 issue。
- 定義審查輪數：第三次仍不通過就交給 Guan。
- issue 加「執行環境」欄；各 agent 用自己的 git worktree；任務狀態以 issue 為準。
- 合併權與資料禁區是底線，專案規範只能更嚴。資料禁區預設加入郵件與持股資料。

**專案要做的事：** 區塊標記仍是 `v1` 的專案，照 `adopt.md` 第 4 節更新區塊；建立 7 個標籤；更新 issue 與 PR 範本。
