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
- 一般的由 Codex 直接請專案負責人審。高風險的，Codex 請專案負責人叫 Claude Code 看母單，由 Claude Code 補完計畫後請審；補計畫時只讀不改。
- 請審時直接在對話寫重點，不用打開 GitHub 就能決定。同意後，把決議日期和範圍的變動記在母單。
- 需求變更寫在同一張，同意前以原範圍為準。範圍外的新問題另開 issue。

## 請審留言

```
待審｜claude｜版本 `<commit>`｜skill `<版號>`
- 改了什麼：<三句以內，附主要檔案>
- 驗收情境：<逐項標已驗證、部分驗證或未驗證，附證據或原因>
- 請優先看：<風險最高或最沒把握的地方>
```

Codex 的結果：「驗收通過｜codex｜版本 `<commit>`」、「有條件通過｜…」或「要修改｜…」，寫明驗證了什麼、缺什麼與風險，並拿掉標籤。可以驗證卻沒驗證的算缺漏。驗收時補的文件，先併回母單分支，再以那個版本下結論。

驗收後又有改動時，Claude Code 自行檢查並在 PR 列出差異；會影響驗收情境的，才請 Codex 複查那個部分。

## 通知 Codex

```sh
codex queue --thread <Codex 對話 ID> --resume --message "[來自 Claude 的通知，不代表專案負責人核准] 請用 dual-agent-workflow 驗收 <owner/repo> 的母單 #<編號>，依據是最新的「待審」留言。"
```

- 對話 ID 由專案負責人指定，只記在本機，不寫進 GitHub；不知道就只加標籤。訊息不放資料內容。
- Codex 使用 `gh` 需要核准時，可以請它只讀本機的 diff 與 repo，把結果寫在最後一則回覆，由 Claude Code 代貼並註明來源。
- 每次請審只通知一次，最多等 30 分鐘，不設排程。結果在 `~/.codex/sessions/**/rollout-*-<對話 ID>.jsonl`：找到這則通知的 `turn_id`，等它的 `task_complete`，不讀其他輪。出現 `usage_limit_exceeded` 就是額度用完。
- 沒有結果就保留標籤，告訴專案負責人一次，不當成通過。看到 `Queued message` 就是已送出，不重送。
- Codex 不能叫醒 Claude Code，由專案負責人轉告。

## 同步 `main`

請 Codex 驗收前一定要同步；等待合併時 `main` 又有新內容，再同步一次。

```sh
git fetch origin
git switch feature/<名稱> && git merge --ff-only origin/feature/<名稱>
git merge origin/main      # 不用 rebase，不強制推送
```

同步後重跑受影響的測試。衝突時以 `main` 為準，看不出來就加 `needs:owner`。需要別張母單的成果時，等它進 `main`；確定一起發布的才共用分支。專案已規定用 `dev` 這類分支時，照專案規範。

## 進 `main` 的 PR

- 合併就會自動上線的，寫在最上面。請專案負責人選「Create a merge commit」。
- 等待合併時不加新工作。會改變內容時，先告訴專案負責人暫時不要合併。
- 合併後先確認版本和 PR 寫的相同，再照步驟做；版本不同或中途失敗就停下來回報。收不到合併通知時，下次開工先查。
- 專案負責人退回時，沿用同一張母單和同一個 PR。
- 對母單寫 `Refs`，`Closes` 只用在子單或沒有母單的 issue。
- 沒有經過 `main` 的工作，專案負責人看過成果並同意，才用在真實資料。

## 環境限制

- Codex 的沙箱預設不能上網，`gh` 要專案負責人核准。雲端 agent 讀不到本機未進 Git 的檔案。ChatGPT 只能讀 GitHub，由人代貼。
- 兩個 agent 可能共用同一個 GitHub 帳號，所以要署名，也不用 GitHub 的 Approve。
- 沒有鎖或逾時；一方停擺時由專案負責人改派。遇到新問題再加機制，見 `extensions.md`。
- 本 skill 的文件不寫個人姓名、帳號、設備或個人路徑。
