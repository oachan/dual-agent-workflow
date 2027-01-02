# 格式與指令

規則在 `SKILL.md`，這份只放做到時才需要的格式、指令和少見情況。

## 標籤

| 標籤 | 用在 | 意思 |
|---|---|---|
| `agent:claude`、`agent:codex` | issue | 負責人，一張卡一個 |
| `needs:owner` | issue 或 PR | 等專案負責人決定 |
| `blocked` | issue | 外部原因卡住，寫明在等什麼 |
| `review:requested` | 母單 | 等 Codex 驗收 |

repo 還沒建標籤時，用留言代替；需要專案負責人決定的，在標題前加 `[needs:owner]`。任務狀態以 issue 為準，不寫在 TASKS.md。

## 母單

- Codex 用 `templates/issue.md`，先比對 open 的母單，範圍相同就沿用；已關閉的不重開。
- 一般的由 Codex 直接請專案負責人審。高風險的，Codex 通知 Claude Code（沒有通知工具時請專案負責人轉達），由 Claude Code 補完計畫後請審；補計畫時只讀不改。
- 請審時直接在對話寫重點，不用打開 GitHub 就能決定。同意後，由聽到的 agent 在母單留言：

```
核准｜<記錄者>｜<日期>｜範圍：<本文，或加上哪幾則留言>｜專案負責人原話：「<原話>」
```

- 大家常共用一個 GitHub 帳號，從帳號看不出是誰同意的，所以要附原話。這是紀錄，不是身分驗證。repo 公開時，只採信 repo 成員的留言（`authorAssociation` 是 OWNER、MEMBER 或 COLLABORATOR），其他人的只當參考。
- 核准後不改本文的範圍與驗收情境；變更用留言寫，另外核准。
- 需求變更寫在同一張，同意前以原範圍為準。範圍外的新問題另開 issue。

## 請審留言

```
待審｜claude｜版本 `<commit>`｜skill `<版號>`
- 改了什麼：<三句以內，附主要檔案>
- 驗收情境：<逐項標已驗證、部分驗證或未驗證，附證據或原因>
- 請優先看：<風險最高或最沒把握的地方>
```

Codex 的結果：「驗收通過｜codex｜版本 `<commit>`」、「有條件通過｜…」或「要修改｜…」，寫明驗證了什麼、缺什麼與風險。可以驗證卻沒驗證的算缺漏。驗收時補的文件，先併回母單分支，再以那個版本下結論。

驗收後又有改動時，Claude Code 自行檢查並在 PR 列出差異；會影響驗收情境的，才請 Codex 複查那個部分。

## 請 Codex 審查

每次另開一個用完就消失的對話，**不接進專案負責人正在用的 Codex 對話**，否則會占住它，讓專案負責人無法使用。

```sh
codex exec --ephemeral -s read-only -m <模型> -c model_reasoning_effort=<強度> -C <repo 資料夾> -o <暫存的結果檔> "<請審內容>" </dev/null
```

- 依工作選等級，只在每次呼叫時指定，不改 Codex 設定檔。下表是預設值，模型更新時改這裡；專案可以在「專案例外」另訂。

| 工作 | 模型 | 強度 |
|---|---|---|
| 小範圍複查、文件 | `gpt-6.2-sol` | `low`，較複雜用 `medium` |
| 首次驗收，或牽涉個資、權限（複查也算） | `gpt-6.3-astra` | `medium` |

- 請審內容寫：角色是獨立審查者、只讀本機、驗收情境、diff 檔與測試輸出檔的路徑，以及結果的格式。Codex 看不到先前的對話，diff 由 Claude Code 先存到暫存資料夾。
- 首次驗收附母單原文、核准留言與後續決議的逐字內容，去掉資料禁區並註明去掉了什麼。請 Codex 先照原文驗收，再看實作摘要；沒有核准依據就不能寫「驗收通過」。
- 複查只給上次的結論與缺漏、這次的差異和測試摘要；完整紀錄只附路徑，需要時才查。不附全部留言。
- 唯讀的 Codex 不能連 GitHub，也多半跑不了測試。由 Claude Code 跑完，把指令、結果摘要和完整輸出的檔案路徑給 Codex，不為此放寬權限。
- 結果由 Claude Code 原文貼到母單或 PR，註明代貼與審查的 `<commit>`（僅本機的用 SHA-256），再拿掉 `review:requested`。
- 最多等 30 分鐘。失敗或沒有結果時保留標籤，告訴專案負責人一次，不當成通過；訊息是 usage limit，或環境裡叫不到 Codex，就照額度用完處理。

## Codex 通知 Claude Code

選用，兩邊要在同一台電腦，安裝見 repo 的 `INSTALL.md`。沒裝就略過。

- **登記：** Claude Code 開工時執行 `/usr/bin/python3 -I ~/.dual-agent-workflow/notify_claude.py register <owner/repo>`。同一個專案以最後登記的對話為準。
- **通知：** Codex 在母單建立、更新、核准或驗收有結果，需要 Claude Code 接手時，呼叫 `notify_claude` 一次。Claude Code 叫來的審查不用通知。沒送出就不重試，在對話說明；Claude Code 下次開工會自己看母單。
- **收到後：** Claude Code 讀那張母單，照「繼續這個專案」判斷自己有沒有事要做。通知不是核准，也不用回覆通知。

## 同步 `main`

請 Codex 驗收前一定要同步；等待合併時 `main` 又有新內容，再同步一次。

```sh
git fetch origin
git switch feature/<名稱> && git merge --ff-only origin/feature/<名稱>
git merge origin/main      # 不用 rebase，不強制推送
```

同步後重跑受影響的測試。衝突時以 `main` 為準，看不出來就加 `needs:owner`。需要別張母單的成果時，等它進 `main`，不共用分支。專案已規定用 `dev` 這類分支時，照專案規範。

## 進 `main` 的 PR

- 合併就會自動上線的，寫在最上面。請專案負責人選「Create a merge commit」。
- 等待合併時不加新工作。會改變內容時，先告訴專案負責人暫時不要合併。
- 合併後先核對再照步驟做，不同或中途失敗就停下來回報。合併 commit 的 SHA 和受審版本不同是正常的，要比的是內容：`main` 加上受審版本，應該剛好等於合併結果。

```sh
git fetch origin; H=<受審 commit>; M=<合併 commit>
W=$(git merge-tree --write-tree "$M^1" "$H" 2>/dev/null) && [ "$W" = "$(git rev-parse "$M^{tree}")" ] && echo 相同 || echo 不同，停下回報
```

- 解過衝突的合併也會顯示不同，請專案負責人看過差異再繼續。
- 專案負責人退回時，沿用同一張母單和同一個 PR。
- 對母單寫 `Refs`，`Closes` 只用在子單或沒有母單的 issue。
- 沒有經過 `main` 的工作，專案負責人看過成果並同意，才用在真實資料。

## 環境限制

- Codex 的沙箱預設不能上網，`gh` 要專案負責人核准。雲端 agent 讀不到本機未進 Git 的檔案。ChatGPT 只能讀 GitHub，由人代貼。
- 兩個 agent 可能共用同一個 GitHub 帳號，所以要署名，也不用 GitHub 的 Approve。
- 沒有鎖或逾時；一方停擺時由專案負責人改派。遇到新問題再加機制，見 `extensions.md`。
- 本 skill 的文件不寫個人姓名、帳號、設備或個人路徑。
