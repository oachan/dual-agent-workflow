# 協作規則

這份是唯一的完整版。SKILL.md、AGENTS 區塊與 README 只放摘要；說法不同時以這份為準，並修正摘要。

**原則：先建立協作協定，再依實際遇到的問題補機制。** 每條規則都靠 agent 自己遵守；GitHub 只負責讓狀態看得到。

## 1. 角色

| 角色 | 做什麼 | 不做什麼 |
|---|---|---|
| Guan | 在 Notion 核准設計、派工、回答 `needs:guan`、決定合併 | — |
| Codex（設計與審查） | 在 Notion 整理需求與設計，核准後開母單、釐清規格、依核准範圍審查開發 PR、判斷母單是否完成並關閉 | 未經改派接手開發、審自己的 PR、把未核准的設計寫成 Issue |
| Claude Code（開發） | 接手母單，自行管理子單與排程；實作、測試、開 PR、附證據、修正 | 自行變更需求、審自己的 PR、關閉母單 |
| 審查者（另一方） | 在同一個 PR 上審查並給結論 | 改開發者的分支（除非開發者在 PR 上請你改） |
| ChatGPT | 規劃、討論、起草 issue 內容 | 直接寫 GitHub（見第 6 節） |

### 少打擾 Guan

Guan 要親自合併每個 PR，所以 PR 數量和通知都要少。

- **預設合在一起：** 同一個目標、會一起發布的修改放同一個 PR；同一目標的幾張子單也可以合成一個 PR。PR 內用 commit 分段，方便審查。
- **只有這些情況才分開：** 需要不同時間定案（例如要先試跑）；必須能單獨退回；彼此無關。分開時在 PR 寫一句理由。
- **一次只請 Guan 合併一個。** 有先後相依的 PR，後面的先留草稿，前一個合併後才標為可審查。
- **設計不開 PR：** 設計在 Notion 核准（見第 3 節）。只有影響產品行為、資料權限或難以回頭的設計才需要 Guan 審查，並集中一次問。其他由 agent 決定並留紀錄。
- **拆步驟不等於拆 PR：** Claude Code 可以把需求拆成多個步驟或子單（見第 3 節「母單與子單」），同一目標仍盡量放同一個 PR。
- **只在需要 Guan 動作時找 Guan：** 審查通過等合併、`needs:guan`，或有資料與權限風險。審查往返、進度與 CI 修正不通知。範圍內可復原的決定自己做，記在 PR。

這不放寬其他規則：仍由另一方審查，合併只由 Guan 做。

## 2. 標籤（7 個）

| 標籤 | 用在 | 意思 |
|---|---|---|
| `agent:claude`、`agent:codex` | issue | 負責人，一張卡一個 |
| `needs:guan` | issue 或 PR | 等 Guan 決定 |
| `blocked` | issue | 外部原因卡住，寫明在等什麼 |
| `review:requested` | PR | 開發者交出，等另一方審查 |
| `review:approved` | PR | 審查者通過，等 Guan 合併 |
| `review:changes-requested` | PR | 審查者要求修改 |

其他狀態不另設標籤：issue 開著、沒有連到 PR 是待辦；有連到 PR 是進行中；issue 關閉是完成或不做；子單在 PR 合併時由 `Closes #N` 關閉，母單由 Codex 關閉。

**repo 還沒建標籤時：** 審查結論以留言第一行為準；需要 Guan 決定時，在 issue 標題前加 `[needs:guan]`，並在對話中告訴 Guan。

**`needs:guan` 的效力：** 預設整張卡暫停。留言寫明「不受影響的部分」時，那部分可以繼續。

**任務狀態以 GitHub Issue 為準。** 專案另有 TASKS.md 時，裡面只留不能公開的細節與 issue 編號，不寫狀態。既有 TASKS.md 的改法見 `adopt.md`。

## 3. 任務與認領

### 從設計到 Issue

**分界：Notion 管想法到核准，本 skill 管 Issue 到合併。** 兩邊說法不同時，各以自己的範圍為準；同一條規則只在一邊維護，另一邊放連結。設計卡的階段只用在 Notion，GitHub 不開設計卡或設計 PR。

1. Codex 在 Notion 整理設計，Guan 在那裡或對話中核准。沒有回覆不算核准。不需要 Guan 審查的設計（見第 1 節「少打擾 Guan」），由 Codex 在 Notion 記下決定與理由後交接。
2. 核准後，Codex 先搜尋既有 Issue（含已關閉的）。有相同需求就補上核准範圍，沒有才新增，並標 `agent:claude`。完成後把 Issue 連結回填 Notion。
3. 需求 Issue 要能**獨立閱讀**，用 `templates/issue.md` 寫明：要做與不做的事、限制、驗收情境、相依性、核准日期與版本、來源連結。讀不到 Notion 也要能開工。討論過程留在 Notion。
4. Claude Code 接手後自行拆步驟、排程與管理 Backlog。不影響需求的實作選擇自己決定。
5. 遇到產品行為或驗收歧義，在原 Issue 寫明情境、影響與建議，由 Codex 回 Notion 釐清，再把結論補回原 Issue；重大取捨加 `needs:guan`。不另開設計單。等回覆時做其他不受影響的卡。
6. 交接後若需求會改變產品行為，Codex 在 Notion 另開關聯設計卡。重新核准前，Issue 維持原範圍；核准後才更新 Issue。只有文字澄清時，直接在 Issue 留言補充並標日期。

不改變產品行為的技術工作（修錯、重構、測試），Claude Code 可以直接開 Issue。Guan 也可以直接開 Issue 或在對話中派工，視為核准所寫的範圍。

### 母單與子單

Codex 開的需求 Issue 是**母單**，由 Codex 管理並判斷是否完成。**子單**由 Claude Code 自行管理：要不要開、怎麼拆都由 Claude Code 決定。

1. **拆工：** 小工作在母單留言用勾選清單即可，不必開子單。開子單時寫明「母單 #N」，並在母單留言列出子單。不改 Codex 寫的範圍與驗收情境。
2. **技術設計與取捨**寫在母單留言或子單，Codex 審 PR 時一起看。不為設計另開單或開 PR。
3. **請 Codex 審查：** 子單（或整張小工作）可以審查時，Claude Code 在母單留言「待審｜claude｜子單 #N｜PR #N｜版本 `<head SHA>`｜skill `<版號>`」，附測試結果，並在 PR 加 `review:requested`。沒有子單就省略該欄。
4. **審查與合併：** Codex 在 PR 審查，通過後由 Guan 合併。
5. **關閉：** 子單在 PR 合併時由 `Closes` 關閉。Codex 在合併後對照母單的驗收情境，全部符合才關閉母單；還有缺就在母單留言列出。**Claude Code 不關母單。**

PR 數量照樣要少：多張子單可以共用一個 PR。

**範圍外的新問題**先搜尋有沒有重複，沒有才另開 Issue，不順手做進目前的 PR。會改變產品行為的，寫明後交 Codex 回 Notion 評估，核准前不開工。進度用現有標籤表示，不另建看板。

### 認領

- 標了 `agent:` 的卡只由該 agent 做。
- 預設由 Claude Code 開發，Codex 審查。Guan 可明確改派。
- `agent:codex` 只用在 Guan 明確派給 Codex 執行的 GitHub 工作，不用來標設計。
- 沒標的卡只認領符合目前角色的工作，認領步驟：
  1. 確認沒有 `needs:guan`、`blocked`。
  2. 加自己的 `agent:` 標籤，留言「開工｜<agent>｜分支 `<名稱>`｜skill `<版號>`」。
  3. 重讀標籤和留言。若這張卡在未指派期間另一方也留了開工留言，**較早的留言者繼續**；較晚的一方只拿掉自己的標籤，留言「退出｜<agent>」。
  4. Guan 已經改派時，照新指派，不比留言順序。
- issue 的「執行環境」標「僅本機」時，雲端的 agent 不認領；檔案只在 Mac mini 上，雲端讀不到。
- 在同一台電腦上，每個 agent 用自己的 git worktree，不在對方的工作目錄切換分支或留下修改。
- 兩個 agent 共用 Guan 的帳號，GitHub 上的作者都一樣，所以**所有 agent 寫的留言、PR 標題都要署名**（見第 5 節）。
- 現行版沒有鎖或逾時。一方停擺時，由 Guan 改標籤改派。

### 開工前讀什麼

依序讀：issue 本文 → 目前標籤 → 最近一則交接留言 → 它之後的所有留言（Guan 的決定可能改了範圍或改指另一份規格）→ 按需要讀指定的文件段落與相關程式、測試。本文和後來的留言衝突時，以較新的決定為準；判斷不了就加 `needs:guan`。

## 4. 交接：用連結，不貼全文

| 寫 | 不寫 |
|---|---|
| Notion 頁面、repo 文件路徑與段落、相關 issue/PR 的連結 | 這些文件的全文或討論過程 |
| 一行說明「為什麼要讀這個連結」 | 已在 commit、PR、diff 看得到的細節 |
| 現況、下一步、卡住的地方、待確認問題 | 過程與嘗試紀錄（除非影響下一步） |

需求 Issue 例外：開工需要的內容要直接寫在 Issue 裡（見第 3 節），不能只放 Notion 連結。其他連結若讀者可能讀不到，旁邊補 3–5 行摘要。

## 5. 開發與審查：一張子單最多一個 PR

```
issue（agent:X）→ X 開分支 → 開 PR（附測試證據，加 review:requested）→ X 接下一張卡
                                   │
                 另一方在同一個 PR 審查
                 ├── review:changes-requested → X 在同一分支修正 → 再審（第三次仍不通過 → needs:guan）
                 └── review:approved → Guan 決定是否合併
```

**`Closes` 與 `Refs`：** 對母單一律寫 `Refs #N`，即使 PR 已完成全部工作。`Closes #N` 只用在這個 PR 完成的子單，或沒有母單的技術工作 Issue，每張各寫一行。

**輪數：** 每次 `review:changes-requested` 算一輪。第三次仍不能通過時，不再退回，改加 `needs:guan` 並整理分歧。

**署名：** PR 標題前加 `[claude]` 或 `[codex]`，PR 內文填開發者欄位；所有 agent 留言第一行或第二行寫自己是誰。開工、交接與審查結論另附 skill 版號，看得出雙方是否用同一版。

**審查結論綁定版本：**
- 總結留言第一行寫 `review:approved` 或 `review:changes-requested`；第二行寫「審查者：<agent>｜版本：`<head SHA>`｜skill `<版號>`」；接著列驗證了什麼、沒驗證什麼、風險。審查用一般留言或 COMMENT 類型的 review。
- 審查者發表前再比對 PR 目前的 head SHA；不一致就先看新 commit。
- 開發者在 `review:approved` 之後還要推 commit：先拿掉 `review:approved`，推完改加 `review:requested`，留言「新版 `<SHA>` 待複審」。修正 `review:changes-requested` 後也一樣。
- 一個 PR 同時只掛一個 `review:` 標籤；審查者給結論時換掉 `review:requested`。repo 還沒建標籤時，以總結第一行文字為準。
- **Guan 合併時，以「版本等於目前 head SHA」的那則結論為準。** 版本不符就是待複審，不沿用舊結論。
- `review:approved` 只代表技術上通過，是否合併由 Guan 決定。

兩個 agent 目前都用 Guan 的 GitHub 帳號，GitHub 不允許對自己的 PR 正式 Approve，所以用標籤加留言代替。
- 現行版不用 GitHub Pro 或 branch protection；「agent 不 merge、不推 main」是規則約束。

## 6. 三方怎麼接入

| 誰 | 讀 | 寫 |
|---|---|---|
| Claude Code（Mac mini） | 本 skill；`gh issue view`、`gh pr view` | 用 `gh` 留言、加標籤、開 PR、審查 |
| Claude Code（雲端） | repo 與 GitHub；讀不到 Mac mini 上未進 Git 的檔案 | 可以推分支、開 PR、留言；不接「僅本機」的卡 |
| Codex CLI（Mac mini） | 同一份 skill（symlink 共用） | 同上。workspace-write 沙箱預設不能上網，`gh` 需要 Guan 核准，或由 Guan 決定開放網路 |
| Codex（雲端，ChatGPT 裡的 Codex） | repo | 依 OpenAI 說明可以推程式碼、開 PR；能否寫 issue 留言未查證 |
| ChatGPT app | 依 OpenAI 說明，GitHub app 只能讀 repo、分析與搜尋程式碼 | 不能直接寫 GitHub：起草 issue 或交接內容，由 Guan 貼上或交給 Codex／Claude 建立 |
| Guan（手機） | GitHub app | 開 issue、回答 `needs:guan`、合併 |

### 連不上 GitHub 或缺權限時

沙箱沒網路、`gh` 沒被核准、或 repo 還沒建標籤時：

- 有權限的連接器（例如已授權的 GitHub connector）能讀就用它讀。
- 要寫的東西做成**署名草稿**，加一份「待補動作」清單（例如「在 PR #3 留下列結論」「加 `review:approved`」），交給 Guan 或另一方代送，並明說哪些尚未送出。
- 不必為此開放整個沙箱的網路；其他不受影響的工作照常做。

## 7. 需要人決定

- 架構或規格分歧、第三次審查仍不通過、超出範圍的變更、資料或權限相關：加 `needs:guan`。
- 寫法：問題一句、選項（各一行，含代價）、建議與理由。
- `needs:guan` 由 Guan 移除，代表已決定；agent 不自行移除。Guan 在對話中明確要求時，agent 可以代為移除，並在 issue 留言記下決定與日期。
- Guan 在對話中做的決定，GitHub 上看不到；由聽到的 agent 在 issue 留言記下結論與日期。
- 長期有效的決定記進 Notion 決策紀錄或 repo 的 decisions 文件，issue 只貼連結。

## 8. 權限與資料

- **合併只由 Guan 手動做。** agent 不 merge、不代為核准、不開 auto-merge、不加 merge queue、不直接推目標分支。CI 通過或 `needs:guan` 被移除都不等於授權合併。合併後由 Claude Code 確認子單有被 `Closes #N` 自動關閉，由 Codex 確認母單是否完成。
- 推送、留言、開 PR 等對外動作，遵守各自環境既有的授權（例如 Codex 沙箱需要核准、各專案 AGENTS.md 的限制）。
- agent 不改 repo 設定或權限。
- 資料禁區至少包含個資、憑證、客戶資料、郵件資料、持股資料；各專案的 AGENTS.md 可以再加。不寫進 issue、PR、留言、commit、分支名稱、測試輸出、截圖或附件。
- 本協定和專案既有規範衝突時，以專案規範為準。**合併只由 Guan 做、資料禁區這兩項是底線，專案規範只能更嚴。**

## 9. 只留在本機的工作

沒有推到 GitHub 的分支、被忽略的腳本，以及不能進 Git 的內容，交接與審查見 `references/local-only.md`。

## 10. 版號

版號、升版條件、升級與退版見 `references/versioning.md`。

## 11. 擴充

現行版刻意不做的機制，以及什麼問題出現時才加回，見 `references/extensions.md`。
