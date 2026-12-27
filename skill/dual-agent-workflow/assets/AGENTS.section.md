<!-- dual-agent-workflow:begin v<版號> -->
## 雙 Agent 協作

本專案用 `dual-agent-workflow` skill 協作；細節見 skill 的 references/protocol.md。沒有載入 skill 時，至少遵守以下規則。

### 本專案設定
- GitHub repo：<owner/name>；專案負責人：<稱呼或角色>
- 設計與核准（Notion）：<設計卡或專案頁的連結>
- 技術文件：<repo 內路徑，例如 docs/>
- 資料禁區（不寫進 issue、PR、留言、commit）：<資料禁區>
- 只有人能做的事：<例如 push main、權限、登入、付費操作、上線>

### 預設分工
- Codex：設計與審查。在 Notion 整理設計，核准後比對 open 母單，沒有相符的才開新單並標 `agent:claude`，依核准範圍審查 PR，合併後判斷母單是否完成並關閉。未經改派不接手實作。
- Claude Code：開發。接手母單，自行管理子單，實作、測試、開 PR 並修正；可以審查時在母單留言請 Codex 審查。不關母單。規格有歧義時在母單請 Codex 釐清。
- 專案負責人可明確改派，並決定重大取捨。

### 核心規則
1. 任務、交接、待確認問題在 GitHub Issue；成果、測試證據、審查在 PR。
2. Notion 管想法到核准，GitHub 管 Issue 到合併；GitHub 不開設計卡或設計 PR。需求 Issue 要能獨立閱讀，讀不到 Notion 也能開工。交接後的需求變更先回 Notion 重新核准。開工依序讀 issue 本文、目前標籤、最近一則交接及之後的留言，再按需要讀指定段落；衝突時以較新的決定為準。
3. 只做標了自己 `agent:` 標籤的卡；有 `needs:owner` 或 `blocked` 時只暫停受影響的部分，沒寫明範圍就整張暫停。任何人都可以開 Issue，但分派後才開工；被分派後在 issue 留下接手證據。標「僅本機」的卡，雲端 agent 不認領。認領空卡時留言「開工｜<agent>｜分支｜skill 版號」，同時認領時較早的留言者繼續。所有留言與 PR 標題都要署名。各用自己的 git worktree。
4. PR 數量要少：同一目標的修改放同一個 PR，一次只請專案負責人合併一個，只在需要專案負責人動作時通知。一張子單最多一個 PR，分支 `<agent>/<issue>-<簡述>`，附測試證據並加 `review:requested`。對母單寫 `Refs`，`Closes` 只用在子單或沒有母單的技術工作。開完 PR 就做下一張卡。
5. 另一方在同一個 PR 審查，結論第一行寫 `review:approved` 或 `review:changes-requested`，第二行寫審查者、head SHA 與 skill 版號，並加標籤；approved 之後再推 commit 要先拿掉 approved，改加 `review:requested`。修正沿用同一 PR，第三次仍不通過就加 `needs:owner`。
6. 停工或交接時在 issue 留言，10 行以內。
7. 不 merge、不推 main、不開 auto-merge、不自行移除 `needs:owner`；合併只由專案負責人手動做。
8. 本專案既有規範和這段衝突時，以既有規範為準；但合併只由專案負責人做、資料禁區是底線，只能更嚴。
9. 任務狀態以 GitHub Issue 為準。專案負責人在對話中的決定，由聽到的 agent 記到 issue。
10. 內容不能進 Git 時，用本機交接包加檔案雜湊審查，結論寫在 issue；雙方都不開啟標為禁止的路徑。

### 專案例外
- <沒有就寫「無」>
<!-- dual-agent-workflow:end -->
