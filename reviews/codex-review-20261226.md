# Codex 審查｜2026-12-26

受審版本為 oachan/dual-agent-workflow 的 main，commit `ba06fe90d16d2c136430a7e7bbd2c2ea1c33dd70`。**建議暫緩正式採用**。同機共用資料庫的認領交易成立，但同步後可能已無鎖仍回報成功，離線操作也能覆寫仲裁。先修 M1–M8 再做雙人試跑。

## REVIEW.md 逐項結論

| 項目 | 結果與證據 |
|---|---|
| 一、三份規則、唯一來源 | SKILL.md 10–24、references/protocol.md 3、21–26、46–53、assets/AGENTS.section.md 13–20 的主要方向一致。仲裁例外、交接及本機獨有狀態有落差，見 M7、M10、S1。 |
| 一、Claude 是否需要等 Codex | 一般 review 不需回覆就能 complete，原測試 160–170 通過。仍會因範圍鎖、支線相依、強制升級或共用佇列受阻，見 M3、M7、M9。 |
| 二、認領交易、網路 | daw.py 356–373、417–460 在同一 BEGIN IMMEDIATE 內檢查、插鎖、排入 outbox，失敗回滾。提交後才呼叫 try_sync。原測試 99–105 六個程序搶同卡只有一個成功。限同一 SQLite，分開 clone 或不同 DAW_HOME 不共鎖。同步競態見 M2。 |
| 二、reconcile | 一般關閉、改成單一其他 owner、移除 claimed 且沒有 review 會放鎖。尚待送出的認領碰到單純缺 claimed 仍保留。其他分支見 M1、M2、M4。 |
| 二、仲裁 | 一般人類解除、機器人移除後補回通過。補回需再送一次 outbox，原測試 145–159 呼叫兩次 sync。無法保證只有本人能解除，見 M5–M7。 |
| 二、相依與輪數 | 已快取的開啟中 blocker 會拒絕，主線碰支線有 escalate 提示。一般修正鏈第 3 次升級通過。新增 blocker、重複 review 和復原見 M4、M7、M10。 |
| 二、outbox | 單一送件者依 id 送出，離線保留，缺 label 的 DELETE 404 可繼續。重送、錯誤分類見 M3。 |
| 三、相容性 | SKILL.md 1–4 只有 name、description。已同步的假卡在 workspace-write 可離線認領，worktree commit 失敗，詳見實測。 |
| 四、GitHub | 方法和路徑符合下列官方文件，沒有對真實 issue 寫入或使用真實仲裁者測試。分頁與帳號風險見 M5、M6、S2。 |
| 五至七、交付 | 13/13 通過。只交付報告，不安裝、不修改設定或其他專案、不建立 issue。 |

## 必修

位置簡寫以 `skill/dual-agent-workflow/` 為根目錄，`daw.py` 指 `scripts/daw.py`。README、INSTALL 與 tests 在 repo 根目錄。下列「重現」使用原始 CLI、記憶體 SQLite 與假 GitHub，交錯測試用 mock 控制順序。「推演」表示依程式流程判讀。

### M1 必修｜離線佇列能覆寫較新的 GitHub 決定

- **位置** daw.py 217–230、253–270、343–353、455–458、493–506。
- **問題與驗證** 離線 claim、complete 後以 mock 記錄呼叫，依序是 add_labels、comment、兩次 remove_label、comment、close，最後才 pull。若人在斷線期間改派、加仲裁或關為 not_planned，舊動作會先改標籤或送出 completed。事後 pull 無法還原人的決定。
- **修法** 保存操作所依據的遠端版本及認領代號。補送前先查目標卡，按同一次操作分組，遇到更新、改派、相依或仲裁衝突就隔離整組，通知原持有者。保留本機未送出意圖與遠端快照的區別。補送後再核對，明示 REST 跨請求仍有競態。

### M2 必修｜舊同步能刪掉新鎖，claim 也可能假成功

- **位置** daw.py 232–239、274–299、320–328、356–371、460、745–749。
- **問題與驗證** 在 reconcile 已判斷沒有 pending、尚未放鎖時插入 release 和重新 claim，新鎖數從 1 變 0，因為 DELETE 只看卡號。另一測試讓 claim 後的 pull 回傳 closed，CLI 顯示已認領且退出 0，實際鎖數為 0。
- **修法** 網路讀取留在交易外。每次認領生成唯一代號，短交易內比對快照版本、代號及 pending 再更新快取和鎖，拒絕較舊結果。回傳前核對本次代號，已撤銷時回傳非零，區分暫時離線與確認成功。

### M3 必修｜共用 outbox 可能重複建立卡片或阻塞 Claude 同步

- **位置** daw.py 94–110、253–270、343–353。
- **問題與驗證** 在第一次 apply 尚未標 done 時插入第二輪 flush，一筆留言觸發兩次 apply。建立卡片也走同一路徑。模擬第一筆 HTTP 422，pull 執行 0 次，後續卡也送不出。所有非零錯誤都被當離線，DELETE 只靠 stderr 含 404 就略過，無法區分目標錯誤與缺少標籤。
- **修法** 以短交易取得有期限的送件權，網路期間不持 SQLite 寫鎖。為建立和留言加操作識別碼，逾時先查是否已成功。區分可重試、權限、驗證與真正缺標籤的錯誤。保留同卡順序，隔離壞資料，仍拉取遠端並處理無關卡。

### M4 必修｜改派後可立即搶回，遠端撤銷不完整

- **位置** daw.py 211–215、232–239、274–294、322–340、434–444。
- **問題與驗證** Claude 持有時改派 Codex，下一次 Claude claim 仍回傳 0，因為所有放鎖都寫入 released。另以假快照分別移除 owner、留下兩個 owner、拿掉 claimed 但保留 review、新增 blocker，原鎖都還在。完整清單缺卡時 seen 沒被使用，舊卡仍 open 且持鎖。
- **修法** 只准同一指派版本下的支線自願釋放或逾時觸發接手。清除過期資格。owner 不唯一、撤銷 claimed、新增相依時停止工作並通知。完整拉取缺卡先個別核對，區分轉移、權限與分頁失敗，不要誤刪未送出的新認領。

### M5 必修｜仲裁事件沒有綁定本輪，關閉與分頁判斷不完整

- **位置** daw.py 127–128、297–319、331–335。tests/fake_gh.py 52–55。
- **問題與驗證** 建立新仲裁鎖後僅回傳 2001 年的本人移標事件，鎖數變 0。本人關閉但仍有 needs-human 時，鎖數仍為 1。events 只取第一頁，假 API 卻回傳全部，漏掉後續事件可能誤認舊決定。若標籤在兩次同步之間被加上又移除，本機沒有 human_locks 時不查事件。
- **修法** 記住本輪 labeled 事件 ID，完整讀取後續事件，依序處理關閉、重開與移標，使用穩定 actor ID。關閉判斷要獨立於標籤是否殘留。無法驗證時保留鎖並報警；加測跨頁、重新開啟及漏看整輪的情境。

### M6 必修｜執行身分沒有強制分離

- **位置** daw.py 94–103、190–196、311–312、381–387。INSTALL.md 29–48。
- **問題與驗證** 靜態追蹤可見 init 只檢查三個名字不同，--as 是自報角色。未設定 DAW_GH_TOKEN 就繼承 gh 身分，也未驗證實際送件者。若沿用仲裁者登入，該帳號的移標事件無法區分人與 agent。可寫 SQLite 的兩方也不能構成防惡意竄改的安全邊界。
- **修法** 兩個 agent 共用一個與人分離的 bot 即可。線上同步先核對指定 bot ID 與仲裁者 ID，缺憑證或身分不符只保留佇列。更小權限可選只安裝在目標 repo、授予 Issues 讀寫的 GitHub App，另處理短效 token。避免全域 shell 匯出廣權限 token。若要抵抗不受信任的本機程序，改由獨立受信任服務驗證決定。

### M7 必修｜第三輪仲裁未撤銷原鎖，review 可干預他人

- **位置** daw.py 463–467、493–506、521–546、568–576。references/protocol.md 46–53。
- **問題與驗證** 離線 Claude claim 後，Codex 對同一張卡連送三次 changes，不需要 request-review 或實際修正。此時 human_locks 與 locks 各一筆，Claude 仍可 complete，退出 0，狀態 closed。另測 Codex 對 Claude 持有卡 escalate 會立即撤鎖，符合爭議例外，卻與「只有持有者能改狀態」未明確區分。
- **修法** 統一進入仲裁的交易，撤鎖、作廢衝突待送操作，所有改狀態指令都先查仲裁鎖。以不同修正提交或 review 請求識別輪次，重送不加次數。沒有請求的意見可留言或另開卡。明訂跨負責人 escalate 的例外與通知。

### M8 必修｜路徑重疊檢查會漏判

- **位置** daw.py 79–85、445–451、665–669。
- **問題與驗證** 直接呼叫 overlaps，`.` 與 `src/a`、`src` 與 `other/../src/a` 都回 False，`.github` 與 `github` 卻回 True。大小寫不敏感磁碟上 SRC 與 src 也有風險。doctor 共用相同判斷。
- **修法** 先正規化成 repo 相對路徑元件，明訂根目錄涵蓋全部，保留隱藏檔名稱，拒絕越界路徑，處理符號連結與檔案系統大小寫。認領和 doctor 共用測試。

### M9 必修｜支線停擺仍可卡住主線

- **位置** README.md 3、28–29。daw.py 241–248、360–369、434–453、470–479、654–695。
- **問題與驗證** 原測試 107–125 證實重疊 scope 會被拒，過期才能接手。Codex 停擺時，Claude 若必須改該路徑，預設可等 24h；從未認領的支線 blocker 沒有 lease 可回收，需人介入。模擬過期後 heartbeat 失敗，回滾後過期鎖仍有一筆。doctor、snapshot 也沒有 sweep。
- **修法** 事先保留主線必要路徑，禁止建立主線依賴支線的排程，衝突時顯示到期時間、可改做的卡及人工改派流程。回收使用獨立短交易或縮小「每個指令」承諾。避免無條件搶走有效鎖。明確區分「不等 review」和「同一路徑仍需排他」。

### M10 必修｜修正輪數與交接紀錄無法從 GitHub 重建

- **位置** daw.py 158–170、265–267、274–294、483–489、536–552、590–609。references/protocol.md 3、39、48。INSTALL.md 100。
- **問題與驗證** 本機 rounds、fixes 影響仲裁，flush 用標題關聯修正卡，pull 不重建鏈或讀留言。推演重新 init 後第三次退回會重新計數，同標題也可能誤配。實測 release --note 後有收件人的本機事件為 0，對方 inbox 看不到。note 不帶 --issue 也只存本機。
- **修法** GitHub 保存可解析的父卡 ID、修正輪次及交接目標，依穩定 ID 去重並可重建。release 明確指定收件者或預設另一方，要求交接附 issue。把快取、傳送佇列和已讀游標列為衍生狀態，補上刪除測試資料庫後從假 GitHub 還原的測試。

## 建議

| 編號與嚴重度 | 檔案與行號 | 問題與驗證 | 建議修法 |
|---|---|---|---|
| S1 建議 | SKILL.md 24、29–40、46–53，assets/AGENTS.section.md 14–19，references/protocol.md 62–66，daw.py 190–196、534–535 | 比對三份文件，備援流程略過 status，部分範例缺 --as，收工能否 heartbeat 與仲裁卡能否留言說法不同。 | 統一開工先看同步狀態，範例補角色，明訂允許補充留言與無法 commit 時的交接。 |
| S2 建議 | daw.py 115–128、284–287，tests/fake_gh.py 51–54 | 對照官方 API，blocked_by 支援分頁，程式僅讀一頁，fake 一次給完。未證實現行單卡可超過 100 筆。 | 讀至尾頁並保留跨 repo 的完整識別；假服務依 page 分頁，加入第二頁才有開啟中 blocker 的模擬測試。 |
| S3 建議 | INSTALL.md 50–64，daw.py 151–154、202–205、359–371、600–609 | 沙箱實測如下。空快取無法認領，inbox 不會送件，下一次任意 daw 不一定同步。 | 文件寫明先由連網方初始化與預熱、共用可寫目錄，離線明示 --offline，恢復連線執行 sync 並檢查積壓。 |
| S4 建議 | daw.py 430–458、557–564、612–615 | 靜態追蹤 block 會加 blocked，後續 claim 不檢查也不移除，手機可能同時看到 blocked 和 claimed。 | 明訂解除條件，提供解除操作或拒絕認領直到遠端解除，加測 block → claim。 |

## 測試與沙箱

- macOS，Python 3.9.6。先讀 README.md 和 REVIEW.md。執行 `python3 -m unittest discover -s tests`，最外層唯讀環境無可寫暫存目錄，13 項均在 setUp 失敗。允許測試建立拋棄式 fixture 後，同一命令 **13/13 OK，6.268 秒**。原測試以 fake_gh.py 操作假資料。
- 用已安裝的 codex-cli 0.175.0 執行 `codex sandbox`，僅本次指定 workspace-write、network_access=false、writable_roots 加入測試狀態目錄。使用 DawTest 已預熱的暫時 linked worktree。一般檔案寫入成功，loopback socket bind 被拒。未測試真實網路送件。
- 沙箱中 `claim 2 --as codex --scope tests/ --offline` 與 `status --offline` 均退出 0，顯示 2 筆排隊。沙箱外對假服務 sync 前只有 agent:codex，之後另有 status:claimed。這證實預熱後的認領與補送。原測試 126–133 另涵蓋假網路失敗。
- 同一暫時 worktree 的 `git commit --allow-empty` 退出 128，無法建立共用 .git/worktrees/.../index.lock。建議只核准該次指定 worktree 的 Git 操作，或由有權限者核對差異後代提交，不開放整個 .git。這次未修改 config.toml。
- 額外重現以 Python 標準庫 mock 替換 GitHub 回應、SQLite 使用 :memory:，不把測試腳本安裝進專案。M2、M3 是指定交錯順序的重現，未量測實際發生率。

## 官方介面核對

daw.py 115–140 的 [Issues 列表、建立、PATCH](https://docs.github.com/en/rest/issues/issues)、[標籤 POST 與 DELETE](https://docs.github.com/en/rest/issues/labels)、[留言 POST](https://docs.github.com/en/rest/issues/comments)、[事件 GET](https://docs.github.com/en/rest/issues/events)、[blocked_by GET](https://docs.github.com/en/rest/issues/issue-dependencies) 方法與路徑相符。列表有排除 PR，移標名稱有 URL 編碼。帳號分離可行，[GitHub 的 PAT 限制](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) 仍列出外部協作者的限制。使用 App 時應逐端點核對安裝權限。以上是介面與假服務驗證，未驗證實際 bot、權限、限流或正式倉庫事件。
