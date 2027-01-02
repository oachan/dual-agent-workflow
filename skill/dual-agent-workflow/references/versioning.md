# 版號、升版與退版

## 版號寫在哪裡

| 位置 | 用途 |
|---|---|
| `SKILL.md` 標題下的「版本：X.Y.Z」 | 唯一來源，兩邊載入時都會讀到 |
| Git tag `vX.Y.Z` | 對應確切的 commit，可以比對差異或退回 |
| repo 根目錄的 `CHANGELOG.md` | 每版改了什麼、專案要不要跟著改 |
| 專案 `AGENTS.md` 的 `dual-agent-workflow:begin vX.Y.Z` | 區塊的文字來自哪一版 |
| 專案 `.dual-agent-workflow/lock.json` | 該專案固定用哪一版、來源 commit 與檔案雜湊 |

不寫進 `SKILL.md` 的 frontmatter；那裡只放 `name` 與 `description`。其他文件要指目前的規則時寫「現行版」，不寫號碼。

PR 裡直接寫合併後的正式版號，合併後不必再開 PR 改版號。合併進 `main` 不會影響已固定版本的專案，各專案升級時才換。

## 何時升版

| 升哪一段 | 條件 | 例子 |
|---|---|---|
| 主版號 X | 照舊規則做會出錯，專案必須跟著改 | 改變分工、標籤改名 |
| 次版號 Y | 新增規則或範本，舊做法仍可用 | 加一種交接方式 |
| 修訂號 Z | 只改文字，不改做法 | 修錯字、補說明 |

改到 skill 資料夾的 PR，要在同一個 PR 更新版號與 `CHANGELOG.md`，到 `main` 的 PR 要列出「加 tag、更新安裝目錄」。專案負責人合併後，在 `main` 的合併 commit 加 tag，再更新安裝目錄；不在其他分支加 tag。已推送的 tag 不移動、不重用。

## 看目前是哪一版

```sh
git -C <安裝目錄> describe --tags --always --dirty
```

- `v4.0.0`：正式版，沒有被改過。
- 結尾有 `-dirty`：有未提交的修改，不算正式版，告訴專案負責人。
- `v4.0.0-2-g…`：比 4.0.0 多 2 個 commit，還沒標新版。

## 升級與退版

1. 安裝目錄切到新的 tag，再用上面的指令確認。步驟見 repo 的 `INSTALL.md` 第 7 節。
2. Claude Code 和 Codex 都開新的對話，避免繼續用已載入的舊內容。
3. 專案固定的版本不會跟著變。要升級時，專案負責人同意後才執行 `scripts/project.py init --upgrade <版本>`（見 `adopt.md`），agent 不自行更新。
4. 新版有問題時，還原該專案的升級 PR，就回到原本的版本。還沒有快照的專案讀的是安裝目錄或公開 `main`（見它的 `AGENTS.md`），要分別切回舊 tag 或還原 `main`。
