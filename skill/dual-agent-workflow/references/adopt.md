# 導入專案

原則：**只附加、先預覽、專案負責人同意才寫。** 不覆蓋或刪改既有的 `AGENTS.md`、`CLAUDE.md`、`TASKS.md`、`SPEC.md` 或安全規範。

## 1. 先確認的設定

| 設定 | 預設 | 腳本選項 |
|---|---|---|
| GitHub repo | 從 `origin` 判斷 | `--repo` |
| 專案負責人的稱呼或角色 | repo 擁有者 | `--owner` |
| 長期規劃文件的連結 | 無 | `--plan` |
| 技術文件位置 | 有 `docs/` 就用它，否則 `README.md` | `--docs` |
| 資料禁區 | 個資、憑證、客戶資料、郵件資料、持股資料 | `--data` |
| 只有人能做的事 | push main、權限、登入、付費操作、上線 | `--human-only` |

另外兩項預設是「無」，由專案負責人決定後直接改 `AGENTS.md`：合併進 `main` 後可直接做的發布步驟、Codex 必審的項目。

選項只用在新建協作區塊；已有的設定不會被改。repo 不是私人的時，腳本會提醒，issue 不放資料禁區的內容。

## 2. 用腳本設定

在要設定的 repo 裡執行（子目錄也可以），腳本在這份 skill 的 `scripts/project.py`：

```sh
python3 <skill 目錄>/scripts/project.py init            # 預覽 diff 與 GitHub 變更，不寫入
python3 <skill 目錄>/scripts/project.py init --apply    # 專案負責人同意預覽後才執行
python3 <skill 目錄>/scripts/project.py check           # 唯讀檢查
```

| 項目 | 不存在時 | 已存在時 |
|---|---|---|
| `AGENTS.md` 協作區塊 | 附加在檔尾，沒有檔案就新建 | 舊版原文就更新，保留專案設定與例外；共用規則被改過就列為衝突 |
| `CLAUDE.md` | 新建（`assets/CLAUDE.md`） | 只在第一行加 `@AGENTS.md`；已引用就不動，重複引用列為衝突 |
| `.github/ISSUE_TEMPLATE/task.md`、`.github/pull_request_template.md` | 從 `templates/` 複製 | 舊版原文就更新；專案自己的範本保留不動，列出少了哪些段落 |
| 5 個標籤 | 建立 | 不動 |

- 結果分為：完成、要補、衝突、無法查驗、提醒。有衝突的項目不寫入，其他照常套用。
- 結束碼：0 完成；1 有缺漏或衝突；2 無法執行；3 有項目無法查驗。
- 沒有網路或 GitHub 權限時仍會處理本機檔案，恢復後重跑就會補齊標籤。
- 共用規則被改過時，先把要保留的內容移到「專案例外」，再加 `--replace-block`。
- 不會 commit、推送、改權限或全域設定。

**怎麼退回：** 有 commit 過的檔案用 `git restore <檔案>`；套用前還有未提交修改的，從腳本印出的備份位置拿回。新建的檔案直接刪除。標籤到 GitHub 刪。

不能執行腳本時，照上表人工處理：先給專案負責人看 diff，同意後才寫；區塊標記裡的 `<版號>` 換成 `SKILL.md` 標題下的版號。

## 3. 需要人判斷的

腳本只提醒，不改這些：

- 既有任務清單（例如 TASKS.md）：保留原檔。列出要轉成 issue 的項目，專案負責人同意後才建立。之後狀態以 issue 為準；原本的狀態欄怎麼處理，用 diff 提案。
- 既有的工作流程文件：腳本會列出可能不同的地方（例如寫著 Codex 不審 PR、先在其他平台核准、另開設計卡、舊標籤），它只比對字詞，要自己看過前後文，再用 diff 提案改成一致。

## 4. 建立 `dev` 分支

只有 `main` 的 repo，專案負責人同意後才建立。設定腳本不處理這一步。

1. 先查 CI 和自動部署：`dev` 要不要跑測試、推到 `dev` 會不會部署給人用。會的話先告訴專案負責人，不直接建立。
2. 從最新的 `main` 建立並推送：

   ```sh
   git fetch origin
   git ls-remote --heads origin dev               # 有輸出代表已經存在，不要重建
   git push origin origin/main:refs/heads/dev
   ```

3. GitHub 的預設分支維持 `main`。開進 `dev` 的 PR 要指定 `--base dev`。
4. 已經開著、目標是 `main` 的 PR，逐一告訴專案負責人，由專案負責人決定照舊合併或改成進 `dev`。

**怎麼退回：** 確認 `dev` 的內容都已在 `main`，專案負責人同意後再刪除 `dev`。

## 5. 更新專案區塊

區塊在 `<!-- dual-agent-workflow:begin v<版號> -->` 與 `<!-- dual-agent-workflow:end -->` 之間；早期寫的 `v1` 視為舊版。skill 升版後再執行一次第 2 節的 `init`，看過預覽再套用。
