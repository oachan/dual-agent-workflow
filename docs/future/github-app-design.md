# GitHub App 身分設計（將來選配，尚未實作）

狀態：**只有設計，不在現行版。** 只有在「需要證明決定是專案負責人做的」或「需要正式 Approve」真的成為問題時才考慮。原本是配合 daw v3 寫的，daw 的實作留在分支 `claude/daw-v3-mutex-pr-flow`。

現行版的 PR 不經另一方審查。下面的「正式審查」只有在決定恢復 PR 審查時才適用。

## 1. 要解決的問題

現行版的兩個 agent 都用專案負責人的帳號寫 GitHub，造成三個缺口：

| 缺口 | 現行版的狀況 |
|---|---|
| 誰移除了 `needs:owner` | GitHub 分不出是專案負責人還是 agent，只能靠規則 |
| 審核結果 | 分不出母單審核是哪個 agent 留的，只能靠留言署名 |
| 稽核 | issue、PR、留言上看不出是哪個 agent 做的 |

## 2. 架構

```
專案負責人（個人帳號，只在 GitHub 網頁或 app）── 仲裁、合併
        │
GitHub repo（只安裝這兩個 App）
   ├── <owner>-claude[bot]   ← Claude 側的 daw 用它寫 GitHub
   └── <owner>-codex[bot]    ← Codex 的寫入用它送出
        ▲
本機：daw
   1. 從 macOS Keychain 讀對應 App 的私鑰
   2. 簽 JWT → POST /app/installations/{id}/access_tokens
      （body 只帶這個 repo，permissions 縮到需要的範圍）
   3. 拿到 installation token（1 小時過期），只放在記憶體，交給 gh 當 GH_TOKEN
```

## 3. 決定

| 項目 | 設計 | 理由 |
|---|---|---|
| App 數量 | 兩個，各代表一個 agent | GitHub 上能分辨是誰做的；Codex 可以正式審 Claude 的 PR，反之亦然 |
| 安裝範圍 | 只裝在目標 repo | 外洩時影響最小 |
| App 權限 | Metadata 讀；Issues 讀寫；Pull requests 讀寫；Contents 讀寫（push 分支需要） | 最小可用集合 |
| 每次取 token | 用 `repositories` 只指定這個 repo，用 `permissions` 再縮小（例如 flush issue 寫入時不帶 Contents） | token 不超過該次需要 |
| 私鑰 | 存 macOS Keychain，**不進 repo、skill、狀態目錄或環境變數檔** | skill 會被 symlink 共用，repo 會被推上 GitHub |
| installation token | 只在記憶體；不寫進 SQLite、outbox、log | 1 小時過期，但仍是可用憑證 |
| outbox 送出 | 依每筆寫入的 `actor` 選對應 App 的 token | Codex 沙箱沒網路，它的寫入由 Claude 側送出時仍要以 codex 身分送 |
| 仲裁驗證 | 讀 issue events：`needs:owner` 的 `unlabeled` actor 必須是專案負責人的帳號 ID（數字 ID，不比對名稱）；否則加回並通知 | 從規則約束升級為身分保證 |
| 正式審查 | 審查者用自己的 App 身分送 PR review（APPROVE／REQUEST_CHANGES），`review:` 標籤保留作篩選 | 兩個身分不同，GitHub 允許 |

## 4. 已知限制與取捨

- **沒有 GitHub Pro，合併權限仍是規則約束。** 依 GitHub 官方文件，私人 repo 的 protected branches 要 GitHub Pro、Team 或 Enterprise。App 有 Contents 寫入權就能透過 API merge，所以「agent 不 merge、不推 main」在現行版和 B 都靠 skill 規則；B 只讓違規在 GitHub 上看得出是哪個 agent。
- **本機程式可信度：** 私鑰在本機上，任何能讀 Keychain 的本機程式都能冒用 App。若要防範，需要獨立的受信任服務代簽 token，不在這次範圍。
- **JWT 簽章：** 需要 RS256。Python 標準函式庫沒有 RSA，推論可改用 macOS 內建的 `openssl` 指令簽章，維持「只用標準函式庫與 gh」；未驗證。
- **Codex 沙箱：** Codex 拿不到網路也讀不到 Keychain 是預期行為；它只排隊，由能連線的一方用 codex App 身分送出。
- **現行版的 git push：** 目前 push 走本機既有的 git 憑證（專案負責人的身分）。改由 App token push 是 B 的第二步，可以分開做。

## 5. 導入順序（之後）

1. 先確認現行協定實際用起來確實需要身分保證；需要時再把 daw（分支 `claude/daw-v3-mutex-pr-flow`）或更簡單的工具加回來。
2. 建兩個 App，只裝在測試 repo，私鑰放 Keychain（由專案負責人操作）。
3. daw 加 `auth` 模組與 actor→App 對應；先只用於 issue 寫入，再加仲裁驗證。
4. 審查改用正式 PR review。
5. 視需要把 git push 也改成 App token。

## 依據

- GitHub 官方文件：installation access token 1 小時過期，可用 `repositories`、`permissions` 縮小範圍，不能超過 App 本身的權限。
- GitHub 官方文件：私人 repo 的 protected branches 需要 GitHub Pro、Team、Enterprise Cloud 或 Enterprise Server。
- 推論（未驗證）：JWT 最長 10 分鐘、`openssl` 簽章可行，實作前要查證。
