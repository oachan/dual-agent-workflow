# dual-agent-workflow

一套**跨 Agent 協作協定**，讓 Claude Code、Codex 與 ChatGPT 各自用原生介面，透過 GitHub Issue、PR 和一份共用 Skill 長期分工。目標是減少人工轉述、重複解釋與 token 消耗。

這不是 multi-agent orchestration 平台：不鎖任務、不自動仲裁，由專案負責人派工並做最終決定。原則是**先建立協作協定，再依實際遇到的問題補機制**。

版號寫在 `SKILL.md` 標題下，每版的差異見 `CHANGELOG.md`。

## 流程

| 大小 | 開工前 | 專案負責人審 |
|---|---|---|
| 小改動 | 不開母單，跟 Claude Code 說就開工 | 最後的 PR |
| 一般（預設） | Codex 開一頁以內的母單 | 母單、最後的 PR |
| 高風險或難以回頭 | Claude Code 在母單補 10 行以內的計畫 | 母單連同計畫、最後的 PR |

有母單的，全部完成後由 Codex 驗收一次。`main` 只由專案負責人合併，合併就是發布。完整規則見 `skill/dual-agent-workflow/SKILL.md`。

## 目錄

```
skill/dual-agent-workflow/        ← 兩邊共用的 skill（symlink 的目標）
  SKILL.md                        ← 規則
  references/protocol.md          ← 格式與指令
  references/adopt.md             ← 導入既有專案
  references/extensions.md        ← 什麼問題出現時加回什麼機制
  references/local-only.md        ← 只留在本機的工作怎麼做
  references/versioning.md        ← 版號、升版與退版
  scripts/project.py              ← 預覽、補齊、檢查專案設定
  scripts/notify_claude.py        ← 選用：Codex 直接通知 Claude Code
  templates/issue.md, pr.md, handoff.md
  assets/AGENTS.section.md, CLAUDE.md
docs/future/github-app-design.md  ← 將來選配
INSTALL.md / REVIEW.md / CHANGELOG.md
```

## 刻意不做的事

任務鎖、lease、fencing、寫入排隊、GitHub App 身分、自動仲裁。完整的 daw v3 實作保留在分支 `claude/daw-v3-mutex-pr-flow`，加回的條件見 `references/extensions.md`。
