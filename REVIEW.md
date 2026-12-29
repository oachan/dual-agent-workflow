# 修改這份 skill 的自行檢查清單

開 PR 的人在請審前逐項檢查，把結果寫在 PR。`main` 只由專案負責人合併；沒有同意不發布。

## 一、方向
- [ ] 符合「跨 Agent 協作協定，不是 orchestration 平台」：沒有偷偷加回鎖、lease、自動仲裁或 App 身分。
- [ ] 需求從提案到驗收只在一張母單，沒有要求其他平台，也沒有另一套記憶系統。

## 二、一致性
- [ ] `SKILL.md`、`references/protocol.md`、`assets/AGENTS.section.md`、`README.md`、`INSTALL.md` 的規則互不矛盾（標籤、四層審查、重要程度的標準、誰能合併進 `dev` 與 `main`、誰能同意發布）。
- [ ] 文件沒有個人姓名、帳號、特定設備或個人路徑。
- [ ] 5 個標籤在各處名稱一致。
- [ ] 改到 skill 資料夾的 PR 已更新 `SKILL.md` 的版號與 `CHANGELOG.md`，升的段位符合 `references/versioning.md`。
- [ ] SKILL.md frontmatter 只有 `name`、`description`（Codex 的要求）。

## 三、可用性
- [ ] 範本是否真的省 token：照 issue 與交接範本寫，接手的 agent 只讀連結就能開工嗎？
- [ ] Codex（沙箱、沒網路）照 INSTALL.md 能完成留言、審核母單嗎？
- [ ] 有沒有規則會讓一方必須等另一方。
- [ ] 只留在本機的做法會不會讓資料禁區內容進到 GitHub，或被雲端模型讀到。
- [ ] 有沒有規則會增加專案負責人要合併或回覆的次數。

## 四、範圍外，請不要做
- 不安裝、不改 `~/.codex/config.toml`、不動其他專案、不合併進 `main`。
