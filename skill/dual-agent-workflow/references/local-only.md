# 只留在本機的工作：交接與審查

內容沒有推到 GitHub 時，另一方看不到 PR。先分清楚是「程式」還是「資料」不能進 Git；多數情況只有資料不能進。

## 1. 先選做法

| 情況 | 怎麼審查 | 版本依據 |
|---|---|---|
| 分支已 commit、還沒 push，內容可以進 Git | Guan 同意後 push，走一般 PR。暫時不能 push 時，另一方在同一台電腦看 `git diff main...<分支>`，結論寫在 issue | commit SHA |
| 程式放在被忽略的資料夾，但本身不含資料禁區內容 | 把程式移到受 Git 管理的資料夾，走 PR；資料留在原處 | PR 的 head SHA |
| 內容真的不能進 Git | 用第 2 節的本機交接包 | `SHA256SUMS` 的雜湊 |

推送前先檢查程式與測試檔有沒有真實地址、名稱、識別碼或憑證。只搜尋格式不夠，要讀過內容。

## 2. 本機交接包

放在 repo 內的 `.handoff/<issue 編號>-<簡述>/`。建立前先執行 `git check-ignore -q .handoff/x`；沒有被忽略就先停，請 Guan 同意把 `/.handoff/` 加進 `.gitignore`。

| 檔案 | 內容 |
|---|---|
| `handoff.md` | 用 `templates/local-handoff.md`：目標、可開啟的檔案、禁止開啟的路徑、測試指令、預期結果 |
| `r1/` | 這一輪要審的程式與假資料副本。不放真實資料 |
| `r1.SHA256SUMS` | `r1/` 內每個檔案的雜湊 |
| `review-r1.md` | 審查細節 |

產生與核對：

```sh
cd .handoff/<issue 編號>-<簡述>
find r1 -type f | sort | while IFS= read -r f; do shasum -a 256 "$f"; done > r1.SHA256SUMS   # 開發者
shasum -a 256 r1.SHA256SUMS                  # 這個雜湊貼到 issue
shasum -a 256 -c r1.SHA256SUMS               # 審查者核對
find r1 -type f | wc -l; wc -l < r1.SHA256SUMS   # 兩個數字要相同；-c 不會發現多出來的檔案
```

## 3. 流程

1. issue 的「執行環境」填「僅本機」。
2. 開發者做好交接包，在 issue 留言：「待審｜<agent>｜本機 r1｜`<r1.SHA256SUMS 的雜湊>`｜skill `<版號>`」。不寫資料內容。
3. 審查者核對兩層雜湊，把 `r1/` 複製到暫存目錄，讀過程式後才用假資料執行。無法確定與真實資料、網路隔離時，只做靜態審查，並寫明沒有執行。
4. 審查者在 issue 寫結論，格式和 PR 一樣：第一行 `review:approved` 或 `review:changes-requested`；第二行「審查者：<agent>｜版本：本機 r1 `<雜湊>`｜skill `<版號>`」。細節若含敏感路徑或內容，只寫在 `review-r1.md`。
5. 要修改時，開發者另做 `r2/`，不覆蓋 `r1/`。輪數算法和 PR 相同。
6. 通過後由 Guan 驗收。之後子單由 Claude Code 關閉，母單由 Codex 判斷完成並關閉。用真實資料執行前，先核對正式檔案和通過的版本雜湊相同。

`review:` 標籤只用在 PR，所以本機工作以留言第一行為準。待審的本機工作，審查者從標「僅本機」且有「待審」留言的 issue 找。

## 4. 兩條限制

- **留在本機不代表沒有送上雲端。** Claude 和 Codex 讀過的內容會送到各自的模型服務。真實的資料禁區內容不能靠這個流程審查；`handoff.md` 一定要列出禁止開啟的路徑，雙方都不開啟、列舉或搜尋。
- **只對程式和假資料算雜湊。** 地址清單這類資料的雜湊可能被猜出來，不貼到 GitHub。
