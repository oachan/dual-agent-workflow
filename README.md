# dual-agent-workflow

一套**跨 Agent 協作協定**，讓 Claude Code、Codex 與 ChatGPT 各自用原生介面，透過 GitHub Issue、PR 和一份共用 Skill 長期分工。目標是減少人工轉述、重複解釋與 token 消耗。

這不是 multi-agent orchestration 平台：不鎖任務、不自動仲裁，由專案負責人派工並做最終決定。原則是**先建立協作協定，再依實際遇到的問題補機制**。

```
母單 Issue：提案 → 討論 → 決議 → 開發 → 驗收（Codex 管理）
   └─ 子單／勾選清單：Claude Code 自行處理
GitHub PR：實作成果、測試證據、自行檢查與審核結果；母單分支由 Claude Code 合併，main 由專案負責人合併
              ▲
Shared Skill：怎麼交接、怎麼審核母單、何時找專案負責人
   Claude Code ─┘ └─ Codex          ChatGPT：規劃與起草（GitHub 只能讀）
```

版號寫在 `SKILL.md` 標題下，每版的差異見 `CHANGELOG.md`。

## 預設分工

- **Codex 負責設計與審核**：建立並維護母單，審重要的 PR，功能都完成後對照驗收情境審核母單，專案負責人合併進 `main` 後才關閉。
- **Claude Code 負責開發**：接手母單，自行處理子單，實作、測試並自行檢查；重要的改動開 PR 進母單分支請 Codex 審，小改動直接進母單分支。
- **專案負責人把關最前面和最後面**：開工前審母單的目標、範圍與驗收情境；Codex 審核通過後，審查進 `main` 的 PR 並自己合併，合併就是發布。
- 專案負責人可明確改派。未改派時，Codex 不接手實作，Claude Code 遇到規格缺口時交回 Codex 釐清。重大取捨由專案負責人決定。

## 核心規則

- 需求從提案到驗收都在同一張母單 Issue，不另開設計單，也不需要其他平台。
- 其他脈絡用連結，不貼全文；交接 10 行以內。
- PR 數量要少，盡量不打擾專案負責人：同一目標的修改放同一個 PR，專案負責人只合併進 `main` 的 PR，一次一個。
- 子單由 Claude Code 自行處理；全部完成並滿足母單後，才請 Codex 審核母單一次。
- 每張母單從 `main` 開一條分支，驗收通過就各自送一個進 `main` 的 PR。一張子單最多一個 PR。等審核或合併時先做不相依的卡。
- 四層審查：專案負責人審母單 → Codex 審進母單分支的重要 PR → Codex 審核母單 → 專案負責人審查並合併進 `main`。PR 或母單第三次審核仍不通過就交給專案負責人。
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
