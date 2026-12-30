# dual-agent-workflow

一套**跨 Agent 協作協定**，讓 Claude Code、Codex 與 ChatGPT 各自用原生介面，透過 GitHub Issue、PR 和一份共用 Skill 長期分工。目標是減少人工轉述、重複解釋與 token 消耗。

這不是 multi-agent orchestration 平台：不鎖任務、不自動仲裁，由專案負責人派工並做最終決定。原則是**先建立協作協定，再依實際遇到的問題補機制**。

```
母單 Issue：提案 → 討論 → 決議 → 開發 → 驗收（Codex 管理）
   └─ 子單／勾選清單：Claude Code 自行處理
GitHub PR：進 main 的成果、測試證據與驗收結論，由專案負責人合併
              ▲
Shared Skill：怎麼交接、怎麼驗收、何時找專案負責人
   Claude Code ─┘ └─ Codex          ChatGPT：規劃與起草（GitHub 只能讀）
```

版號寫在 `SKILL.md` 標題下，每版的差異見 `CHANGELOG.md`。

## 流程與分工

1. **開工前：** Codex 開母單，寫目標、範圍與驗收情境；Claude Code 補實作計畫；專案負責人一次審完。
2. **開發中：** Claude Code 自行管理子單、分支、小 PR、測試與檢查，不找 Codex。
3. **全部完成後：** Codex 對照母單驗收一次；沒通過時，補件後只複查缺漏的部分。
4. **驗收通過後：** 專案負責人審查並合併進 `main` 的 PR，合併就是發布。

給使用者閱讀的文件由 Codex 負責，架構與開發文件由 Claude Code 負責。小事由兩個 agent 依情況調整；專案負責人可明確改派，重大取捨由專案負責人決定。

## 核心規則

- 需求從提案到驗收都在同一張母單 Issue，不另開設計單，也不需要其他平台。
- 每張母單從 `main` 開一條分支，各自送一個進 `main` 的 PR。
- 重要的改動由沒有參與實作的 Claude 對話檢查。
- Codex 額度用完時，由另一個 Claude 對話先審，PR 標明「Codex 未審」，專案負責人決定合併或等待。
- 脈絡用連結，不貼全文；交接 10 行以內。只在需要專案負責人動作時通知。
- agent 不合併也不推 `main`、不從其他分支發布、不自行移除 `needs:owner`。現行版不用 branch protection，這些都是規則約束。

## 目錄

```
skill/dual-agent-workflow/        ← 兩邊共用的 skill（symlink 的目標）
  SKILL.md                        ← 一頁版規則
  references/protocol.md          ← 完整規則
  references/adopt.md             ← 導入既有專案
  references/extensions.md        ← 什麼問題出現時加回什麼機制
  references/local-only.md        ← 只留在本機的工作怎麼做
  references/versioning.md        ← 版號、升版與退版
  scripts/project.py              ← 預覽、補齊、檢查專案設定
  templates/issue.md, pr.md, handoff.md
  assets/AGENTS.section.md, CLAUDE.md
docs/future/github-app-design.md  ← 將來選配
INSTALL.md / REVIEW.md / CHANGELOG.md
```

## 刻意不做的事

任務鎖、lease、fencing、寫入排隊、GitHub App 身分、自動仲裁。完整的 daw v3 實作保留在分支 `claude/daw-v3-mutex-pr-flow`，加回的條件見 `references/extensions.md`。
