---
name: dual-agent-workflow
description: 跨 Agent 協作協定。Claude Code、Codex（以及 ChatGPT）在同一個 GitHub repo 分工時使用：用 GitHub Issue 交接任務與脈絡，用 PR 交付成果與交叉審查，長期脈絡以連結指向 Notion 與 repo 內的 Markdown。開工、交接、開 PR、審查、需要人決定時載入。
---

# 跨 Agent 協作協定

目標：減少人工轉述、重複解釋與 token 消耗。這不是 orchestration 平台：不鎖任務、不自動仲裁，人（Guan）派工並做最終決定。完整規則見 `references/protocol.md`。

## 脈絡放哪裡

| 內容 | 放哪裡 | issue／PR 裡怎麼寫 |
|---|---|---|
| 長期規劃、需求、架構、決策 | Notion | 放連結加一行摘要，不貼全文 |
| 技術設計、實作規格 | repo 內 Markdown | 放檔案路徑與段落 |
| 任務、交接、進度、待確認問題 | GitHub Issue | 用 `templates/issue.md`、`templates/handoff.md` |
| 實作成果、測試證據、審查 | GitHub PR | 用 `templates/pr.md` |

讀不到某個 Notion 頁面時，在 issue 留言請人補上，或請寫的人在連結旁補 3–5 行摘要。

## 開工

1. 只讀 issue 裡列出的連結；不要從頭讀整個 repo 或整份 Notion。
2. 只做標了自己 `agent:` 標籤的 issue。沒有負責人的 issue：先加自己的標籤並留言「開工」與分支名；如果另一方已經標了，你退出。
3. 有 `needs:guan` 或 `blocked` 的 issue 不要開工。

## 開發

1. **One Task, One Branch, One PR。** 分支 `<agent>/<issue 編號>-<簡述>`。
2. 開 PR，內文用 `templates/pr.md`，寫 `Closes #<issue 編號>`，附測試證據。
3. 開完 PR 就可以做下一張卡，不用等審查。

## 審查（另一方）

1. 在**同一個 PR** 上審查，逐行意見留在 PR 上。
2. 總結留言第一行寫 `review:approved` 或 `review:changes-requested`，並加上同名標籤。
3. 要求修改時，開發者在同一分支、同一 PR 修正。超過 2 輪就加 `needs:guan`。
4. 不能審查自己開的 PR。角色可互換：誰開發，另一方審查。

## 交接與停工

- 中途停下（額度快用完、卡住、交給對方）：在 issue 留言，用 `templates/handoff.md`，10 行以內。
- 不必寫已經在 PR、commit 或連結裡的內容。

## 需要人決定

- 加 `needs:guan`，在 issue 寫：問題、選項、你的建議與理由。一次只問一個最重要的問題。
- 不要等；去做其他不受影響的卡。
- 人的決定如果長期有效，記進 Notion 決策紀錄（或 repo 的 decisions 文件），issue 貼連結。

## 絕對不要

- 不 merge、不直接推 main、不關閉別人的 issue 或 PR。合併只由人做。
- 不移除 `needs:guan`；那是人的決定。
- 不把資料禁區（個資、憑證、客戶或郵件資料）寫進 issue、PR、留言或 commit。
