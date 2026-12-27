---
name: dual-agent-workflow
description: 跨 Agent 協作協定。Claude Code、Codex（以及 ChatGPT）在同一個 GitHub repo 分工時使用：用 GitHub Issue 交接任務與脈絡，用 PR 交付成果與交叉審查，長期脈絡以連結指向 Notion 與 repo 內的 Markdown。開工、交接、開 PR、審查、需要人決定時載入。
---

# 跨 Agent 協作協定

版本：4.1.0

目標：減少人工轉述、重複解釋與 token 消耗。這不是 orchestration 平台：不鎖任務、不自動仲裁，人（專案負責人）派工並做最終決定。本頁是摘要；完整規則以 `references/protocol.md` 為準。

## 少打擾專案負責人

- **PR 數量要少。** 同一個目標、會一起發布的修改放同一個 PR。需要不同時間定案，或必須能單獨退回時才分開。
- **一次只請專案負責人合併一個 PR。** 有先後相依的，後面的先留草稿。
- **只在需要專案負責人動作時找專案負責人：** 等合併、`needs:owner`，或有資料與權限風險。審查往返由兩個 agent 自己完成，範圍內可復原的決定自己做並記在 PR。

## 預設分工

- **Codex 負責設計與審查**：在 Notion 整理需求、架構、範圍與驗收情境，經核准後開需求 Issue，再依核准範圍審查 Claude Code 的 PR。
- **Claude Code 負責開發**：接手需求 Issue，自行拆步驟與管理 Backlog，實作、測試、開 PR、附驗證證據並修正審查意見。
- 專案負責人可明確改派。未改派時，Codex 不接手實作，Claude Code 遇到規格缺口時交回 Codex 釐清。重大取捨由專案負責人決定。

## 脈絡放哪裡

| 內容 | 放哪裡 | issue／PR 裡怎麼寫 |
|---|---|---|
| 想法、設計、架構取捨、核准紀錄 | Notion | 需求 Issue 寫入開工所需內容，並附來源連結 |
| 隨程式維護的技術文件 | repo 內 Markdown，和程式放同一個 PR | 放檔案路徑與段落 |
| 任務、交接、進度、待確認問題 | GitHub Issue | 用 `templates/issue.md`、`templates/handoff.md` |
| 實作成果、測試證據、審查 | GitHub PR | 用 `templates/pr.md` |

讀不到某個 Notion 頁面時，在 issue 留言請人補上，或請寫的人在連結旁補 3–5 行摘要。

## 開工

1. 依序讀：issue 本文、目前標籤、最近一則交接留言，以及它之後的留言（專案負責人的決定可能改了範圍）。再按需要讀其中指定的文件段落與相關程式、測試；不要從頭讀整個 repo 或整份 Notion。
2. 本文和後來的留言衝突時，以較新的決定為準；看不出來就加 `needs:owner` 問。
3. 專案 AGENTS.md 有協作區塊時，比對區塊與本 skill 的主版號；不同就先告訴專案負責人，不自行更新（見 `references/versioning.md`）。
4. 有 `needs:owner` 或 `blocked` 時，只暫停受影響的部分；留言沒寫明影響範圍就整張暫停。
5. 看 issue 的「執行環境」。標「僅本機」而你在雲端，就不要認領。
6. 只做標了自己 `agent:` 標籤的 issue。未指派的 issue 只認領已授權、且符合目前角色的。認領時，加自己的標籤，留言「開工｜<agent>｜分支 `<名稱>`｜skill `<版號>`」，再重讀標籤和留言。這段期間另一方也留了開工留言時，較早的留言者繼續，較晚的只拿掉自己的標籤並留言退出。專案負責人已改派就照新指派。
7. 用自己的 git worktree 工作；不在對方的工作目錄切換分支或留下修改。
8. 審查者開工時，先看有 `review:requested` 的 PR。

## 設計交接

**Notion 管想法到核准，本 skill 管 Issue 到合併。** 衝突時各以自己的範圍為準。GitHub 不開設計卡或設計 PR。

1. 只有影響產品行為、資料權限或難以回頭的設計，才請專案負責人審查，集中一次問。沒有回覆不算核准。
2. 核准後，Codex 只比對 open 的母單；範圍相同就沿用，沒有或只有已關閉的才開新單，並標 `agent:claude`。
3. Issue 要能獨立閱讀，讀不到 Notion 也能開工。寫明做與不做、限制、驗收情境、相依性、核准日期與版本、來源連結。
4. Codex 為需求開的 Issue 是**母單**，由 Codex 判斷是否完成並關閉。Claude Code 自行決定要不要開**子單**，小工作在母單用勾選清單即可；技術設計寫在母單留言或子單。Claude Code 不關母單。
5. 產品行為或驗收有歧義時，在原 Issue 寫情境、影響與建議，由 Codex 回 Notion 釐清，不另開設計單。範圍外的新問題先搜尋重複，沒有才另開 Issue。
6. 交接後的需求變更先回 Notion 重新核准，核准前以 Issue 原範圍為準。
7. 任何人都可以自行開 Issue，不必經過 Codex 或掛母單。開 Issue 不等於授權實作，分派後才開工。
8. 被分派後，在 issue 簡短留言，或留下關聯的子單、commit 或 PR，讓人查得到已接手。

## 開發

1. **一張子單最多一個分支、一個 PR。** 同一目標的幾張子單可以共用一個 PR。分支 `<agent>/<issue 編號>-<簡述>`。
2. 開 PR，標題前加 `[<agent>]`，內文用 `templates/pr.md`，附測試證據。對母單寫 `Refs #<編號>`；`Closes #<編號>` 只用在完成的子單，或沒有母單的技術工作。開好後加 `review:requested`，並在母單留言請 Codex 審查，附子單、PR、head SHA 與測試結果。
3. 開完 PR 就可以做下一張卡，不用等審查。
4. 已經有 `review:approved` 又要推新 commit 時，先拿掉 `review:approved`，推完改加 `review:requested`，並在 PR 留言「新版 `<SHA>` 待複審」。修正審查意見後也一樣。

## 審查（另一方）

1. 在**同一個 PR** 上審查，逐行意見留在 PR 上。
2. 發表前再確認 PR 的 head SHA 和你審查的版本一致；不一致就重看新的 commit。
3. 總結留言第一行寫 `review:approved` 或 `review:changes-requested`，第二行寫「審查者：<agent>｜版本：`<SHA>`｜skill `<版號>`」，接著列驗證了什麼、沒驗證什麼、風險。有標籤就加同名標籤，並拿掉 `review:requested`；repo 還沒建標籤時以第一行文字為準。
4. 要求修改時，開發者在同一分支、同一 PR 修正。每次 `review:changes-requested` 算一輪；第三次仍不能通過時，改加 `needs:owner`。
5. 不能審查自己開的 PR（看標題前綴與 PR 內的開發者欄位）。預設由 Codex 審查 Claude Code 的開發 PR。若專案負責人改派由 Codex 開發，就由 Claude Code 審查。
6. `review:approved` 只代表技術上通過，不代表可以合併。
7. 專案負責人合併後，Codex 對照母單的驗收情境，全部符合才關閉母單。

## 只留在本機的工作

內容沒有推到 GitHub 時，先分清楚是程式還是資料不能進 Git。程式可以進就走 PR；真的不能進，用本機交接包加檔案雜湊審查，結論寫在 issue。照 `references/local-only.md` 做。

## 交接與停工

- 中途停下（額度快用完、卡住、交給對方）：在 issue 留言，用 `templates/handoff.md`，10 行以內。
- 不必寫已經在 PR、commit 或連結裡的內容。
- 連不上 GitHub、沒有權限或缺標籤時：把要送的留言寫成署名草稿，列出還沒做的動作（例如「加 `review:approved`」），交給專案負責人或另一方代送，並明說哪些尚未送出。其他不受影響的工作照常做。

## 需要人決定

- 加 `needs:owner`，在 issue 寫：問題、選項、你的建議與理由。一次只問一個最重要的問題。repo 還沒有這個標籤時，在 issue 標題前加 `[needs:owner]`，並在對話中告訴專案負責人。
- 專案負責人在對話中做的決定，由聽到的 agent 在 issue 留言記下結論與日期。
- 不要等；去做其他不受影響的卡。
- 人的決定如果長期有效，記進 Notion 決策紀錄（或 repo 的 decisions 文件），issue 貼連結。

## 修改這份 skill

Claude Code 和 Codex 共用同一份，改了就同時生效。所以不直接改安裝目錄；在另一個 clone 或 worktree 修改並開 PR，同時更新版號與 CHANGELOG。做法見 `references/versioning.md`。

## 絕對不要

- 不 merge、不直接推 main、不開 auto-merge、不加 merge queue、不關閉別人的 issue 或 PR。合併只由專案負責人手動做；CI 通過或 `needs:owner` 被移除都不等於可以合併。
- 推送、留言等對外動作照各自環境既有的授權（例如 Codex 沙箱要核准）。
- 不自行移除 `needs:owner`；那是人的決定。專案負責人在對話中明確要求時，agent 可以代為移除，並在 issue 留言記下決定與日期。
- 不把資料禁區（個資、憑證、客戶資料、郵件資料、持股資料，以及專案另訂的項目）寫進 issue、PR、留言、commit、分支名稱、測試輸出、截圖或附件。
- 合併只由專案負責人做、資料禁區，這兩項是底線，高於專案規範；專案規範高於本 skill。
