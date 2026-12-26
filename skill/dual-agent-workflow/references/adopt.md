# 導入專案

原則：**只附加、先提案、人同意才寫。** 不覆蓋或刪改既有的 `AGENTS.md`、`CLAUDE.md`、`TASKS.md`、`SPEC.md` 或安全規範。

## 1. 先問人的設定

| 設定 | 預設 | daw init 參數 |
|---|---|---|
| GitHub repo | 問人 | `--repo owner/name` |
| 仲裁者的 GitHub 帳號 | 問人（v1 只用來在留言中 @ 提及） | `--human` |
| 主線／支線 | claude／codex | `--main`、`--support` |
| lease 長度 | 24h | `--lease` |
| 只有人能做的事 | push、權限、登入、付費操作、上線 | 寫進 AGENTS.md 區塊 |
| 資料禁區 | 個資、憑證、客戶資料 | 寫進 AGENTS.md 區塊 |

## 2. GitHub 準備（由人做或人同意後做）

1. 確認 repo 是私人的，issue 不放資料禁區的內容。
2. 建立標籤：`agent:<主線>`、`agent:<支線>`、`status:claimed`、`status:review`、`status:blocked`、`status:needs-human`、`review:approved`、`review:changes-requested`。
3. 決定是否需要仲裁的身分保證（protocol.md 第 6 節 B）。v1 不需要另外的帳號。

## 3. 專案檔案

- `AGENTS.md`：檔尾附加 `assets/AGENTS.section.md` 填好的區塊，原內容不動。沒有就新建。
- `CLAUDE.md`：沒有就新建（`assets/CLAUDE.md`）；有的話只在第一行加 `@AGENTS.md`。
- 既有任務清單（例如 TASKS.md）：保留原檔。列出要轉成 issue 的項目，人同意後在 GitHub 建立（或用 `daw add`）。

用 diff 給人看，同意後才寫入。最後由能連網的一方執行 `daw init`、`daw sync`、`daw doctor`，把結果給人看。

## 4. 更新專案區塊

區塊在 `<!-- dual-agent-workflow:begin v3 -->` 與 `<!-- dual-agent-workflow:end -->` 之間。skill 升版時只替換這兩個標記之間的內容，保留專案設定與例外，用 diff 給人看，同意後才寫入。
