# 變更紀錄

版號規則見 `skill/dual-agent-workflow/references/versioning.md`。最新的在最上面。

## 4.2.1

修正 `scripts/project.py`：

- **`init --apply` 會覆蓋並刪除既有的 `<檔名>.daw-tmp`。** 改用唯一的暫存檔，只清理自己建立的檔案。
- 提示「Codex 審每個 PR」和「先在其他平台核准」這兩類舊規則，附檔案與行號，不改原文。
- `CLAUDE.md` 重複引用 `AGENTS.md` 時列為衝突；程式碼範例與註解裡的不算。

**專案要做的事：** 用 4.2.0 執行過 `init --apply`、而且專案裡原本有 `.daw-tmp` 檔案的，請確認檔案還在。其他不必改。

## 4.2.0

- 加入 `scripts/project.py`：在要用的 repo 裡預覽、補齊與檢查專案設定。預覽不寫入；套用時保留既有內容，有衝突就列出，不覆蓋。
- 專案負責人同意要做的 Issue，由 Claude Code 自行判斷分工並開工，不等 Codex 分派。Codex 仍在全部完成後審核母單。

**專案要做的事：** 在專案裡執行 `project.py init` 看預覽，專案負責人同意後加 `--apply` 更新 `AGENTS.md` 區塊。舊區塊仍寫「分派後才開工」。

## 4.1.0

- 加入只留在本機的工作怎麼做：Claude Code 用假資料自行測試，在母單寫明結果與檔案雜湊，由 Codex 審核母單。見 `references/local-only.md`。

**專案要做的事：** 不必改；要讓沒載入 skill 的 agent 也知道，再更新 `AGENTS.md` 區塊。

## 4.0.0

第一個有版號的版本。從 4 開始，是為了避開先前的稱呼：daw 時期叫 v2、v3，之後的協作協定又自稱 v1。

- 預設分工：Codex 設計與審核母單，Claude Code 開發。
- PR 數量要少、盡量不打擾專案負責人：同一目標合成一個 PR，一次只請專案負責人合併一個。
- 加入版號、升版、升級與退版規則。
- 開工、交接與母單審核留言附上 skill 版號。
- `AGENTS.md` 協作區塊補上預設分工。
- 需求從提案、討論、決議、分派到驗收都在同一張母單 Issue，不另開設計單，也不需要其他平台。
- 子單由 Claude Code 自行處理與關閉；全部合併並滿足母單後，才請 Codex 審核母單一次，由 Codex 關閉。
- PR 對母單寫 `Refs`；`Closes` 只用在子單或沒有母單的技術工作。
- PR 不經 Codex 審核：開發者自行測試與檢查並寫在 PR，由專案負責人合併。
- 標籤 `review:requested` 只用在母單，表示工作都已合併、等 Codex 審核；不再使用 `review:approved` 與 `review:changes-requested`。
- 人工決策標籤統一為 `needs:owner`。它和 `blocked` 都只暫停受影響的部分，沒寫明範圍才整張暫停；專案負責人在對話中的決定要記到 issue。
- 任何人都可以自行開 Issue；開單不等於授權實作。Codex 只比對 open 母單，已關閉的不重開。
- 分派與接手分開記錄，不用有無 PR 判斷進度。
- 去識別化：文件不寫個人姓名、帳號、特定設備或個人路徑。
- 母單第三次審核仍不通過就交給專案負責人。
- issue 加「執行環境」欄；各 agent 用自己的 git worktree；任務狀態以 issue 為準。
- 優先序：底線（合併權、資料禁區）高於專案規範，專案規範高於本協定。資料禁區預設加入郵件與持股資料。

**專案要做的事：** 區塊標記仍是 `v1` 的專案，照 `adopt.md` 第 4 節更新區塊；建立 5 個標籤（舊的 `needs:<姓名>` 改為 `needs:owner`）；更新 issue 與 PR 範本。
