# 導入專案

原則：**只附加、先提案、人同意才寫。** 不覆蓋或刪改既有的 `AGENTS.md`、`CLAUDE.md`、`TASKS.md`、`SPEC.md` 或安全規範。

## 1. 先問人的設定

| 設定 | 預設 |
|---|---|
| GitHub repo | 問人 |
| 長期規劃文件的連結（選填） | 問人；沒有就寫「無」 |
| 技術文件位置 | 沿用 repo 既有（例如 `docs/`） |
| 資料禁區 | 個資、憑證、客戶資料、郵件資料、持股資料 |
| 只有人能做的事 | push main、權限、登入、付費操作、上線 |

## 2. GitHub 準備（由人做，或人同意後做）

1. 確認 repo 是私人的，issue 不放資料禁區的內容。
2. 建立 7 個標籤：`agent:claude`、`agent:codex`、`needs:owner`、`blocked`、`review:requested`、`review:approved`、`review:changes-requested`。
3. 範本：目標是 `.github/ISSUE_TEMPLATE/task.md`（來源 `templates/issue.md`，已含 GitHub 範本需要的 frontmatter）與 `.github/pull_request_template.md`（來源 `templates/pr.md`）。
   - 先檢查兩個目的檔是否已存在。不存在才複製。
   - 已存在時不覆蓋：只提出要補的段落（用 diff 給人看），保留原本的驗收、資安等清單與專案例外。
   - 再次導入時，已經有的段落不重複插入。

## 3. 專案檔案

- `AGENTS.md`：檔尾附加 `assets/AGENTS.section.md` 填好的區塊，原內容不動。沒有就新建。
- `CLAUDE.md`：沒有就新建（`assets/CLAUDE.md`）；有的話只在第一行加 `@AGENTS.md`。
- `.gitignore`：需要本機交接包時，加一行 `/.handoff/`。
- 既有任務清單（例如 TASKS.md）：保留原檔。列出要轉成 issue 的項目，人同意後才建立。之後狀態以 issue 為準；TASKS.md 裡的狀態欄怎麼處理，也用 diff 提案。
- 既有的工作流程文件：列出和本協定不同的地方（例如另開設計卡，或要先在其他平台核准），用 diff 提案改成一致。

全部用 diff 給人看，同意後才寫入。

## 4. 更新專案區塊

區塊在 `<!-- dual-agent-workflow:begin v<版號> -->` 與 `<!-- dual-agent-workflow:end -->` 之間。導入時把 `<版號>` 換成 `SKILL.md` 標題下的版號；早期區塊寫的是 `v1`，視為舊版。skill 升版時連同版號替換這兩個標記之間的內容，保留專案設定與例外，用 diff 給人看，同意後才寫入。
