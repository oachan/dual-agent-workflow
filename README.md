# dual-agent-workflow

一套**跨 Agent 協作協定**，讓 Claude Code、Codex 與 ChatGPT 各自用原生介面，透過 GitHub Issue、PR 和一份共用 Skill 長期分工。目標是減少人工轉述、重複解釋與 token 消耗。

這不是 multi-agent orchestration 平台：不鎖任務、不自動仲裁，由 Guan 派工並做最終決定。原則是**先建立協作協定，再依實際遇到的問題補機制**。

```
Notion（長期規劃、需求、架構、決策）   repo Markdown（技術設計、實作規格）
              ▲ 連結                              ▲ 連結
              └──────────────┬───────────────────┘
GitHub Issue：任務、交接脈絡、進度、待 Guan 確認（needs:guan）
GitHub PR：實作成果、測試證據、交叉審查（review:requested / approved / changes-requested）
              ▲
Shared Skill：怎麼讀脈絡、怎麼交接、怎麼審查、何時找 Guan
   Claude Code ─┘ └─ Codex          ChatGPT：規劃與起草（GitHub 只能讀）
```

版號寫在 `SKILL.md` 標題下，每版的差異見 `CHANGELOG.md`。

## 預設分工

- **Codex 負責設計與審查**，釐清需求、架構、介面、範圍、驗收條件與測試情境，交付規格後依規格審查 Claude Code 的 PR。
- **Claude Code 負責開發**，依規格實作、撰寫與執行測試、開 PR、附驗證證據並修正審查意見。
- Guan 可明確改派。未改派時，Codex 不接手實作，Claude Code 遇到規格缺口時交回 Codex 釐清。重大取捨由 Guan 決定。

## 核心規則

- 脈絡用連結指向 Notion 與 repo 文件，不貼全文；交接 10 行以內。
- PR 數量要少，盡量不打擾 Guan：同一目標的修改放同一個 PR，一次只請 Guan 合併一個。
- 一張卡最多一個 PR。開發者開完 PR 就做下一張卡。
- 另一方在同一個 PR 審查；修正沿用同一個分支與 PR；第三次仍不通過就交給 Guan。
- agent 不 merge、不推 main、不自行移除 `needs:guan`。現行版不用 branch protection，這些都是規則約束。

## 目錄

```
skill/dual-agent-workflow/        ← 兩邊共用的 skill（symlink 的目標）
  SKILL.md                        ← 一頁版規則
  references/protocol.md          ← 完整規則
  references/adopt.md             ← 導入既有專案
  references/extensions.md        ← 什麼問題出現時加回什麼機制
  references/local-only.md        ← 只留在本機的工作怎麼交接與審查
  references/versioning.md        ← 版號、升版與退版
  templates/issue.md, pr.md, handoff.md, local-handoff.md
  assets/AGENTS.section.md, CLAUDE.md
docs/future/github-app-design.md  ← 將來選配
INSTALL.md / REVIEW.md / CHANGELOG.md
```

## 刻意不做的事

任務鎖、lease、fencing、寫入排隊、GitHub App 身分、自動仲裁。完整的 daw v3 實作保留在分支 `claude/daw-v3-mutex-pr-flow`，加回的條件見 `references/extensions.md`。
