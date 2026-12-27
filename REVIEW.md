# 給審查者的清單

審查在**開發者開的那個 PR 上**進行，不另開審查報告 PR。逐行意見留在 PR 上；總結留言第一行寫 `review:approved` 或 `review:changes-requested`，並加同名標籤、拿掉 `review:requested`。不 merge、不關閉 PR，合併由專案負責人決定。

## 一、方向
- [ ] 符合「跨 Agent 協作協定，不是 orchestration 平台」：沒有偷偷加回鎖、lease、自動仲裁或 App 身分。
- [ ] 沒有把設計階段的規則寫進 skill，也沒有和 Notion 的交接規則重複或衝突。
- [ ] 脈絡以連結指向 Notion 與 repo 文件，沒有建立另一套記憶系統。

## 二、一致性
- [ ] `SKILL.md`、`references/protocol.md`、`assets/AGENTS.section.md`、`README.md`、`INSTALL.md` 的規則互不矛盾（標籤、審查流程、誰能 merge）。
- [ ] 文件沒有個人姓名、帳號、特定設備或個人路徑。
- [ ] 7 個標籤在各處名稱一致。
- [ ] 改到 skill 資料夾的 PR 已更新 `SKILL.md` 的版號與 `CHANGELOG.md`，升的段位符合 `references/versioning.md`。
- [ ] SKILL.md frontmatter 只有 `name`、`description`（Codex 的要求）。

## 三、可用性
- [ ] 範本是否真的省 token：照 issue 與交接範本寫，接手的 agent 只讀連結就能開工嗎？
- [ ] Codex（沙箱、沒網路）照 INSTALL.md 能完成留言、開 PR、審查嗎？
- [ ] 有沒有規則會讓一方必須等另一方。
- [ ] 本機交接的步驟會不會讓資料禁區內容進到 GitHub，或被雲端模型讀到。
- [ ] 有沒有規則會增加專案負責人要合併或回覆的次數。

## 四、範圍外，請不要做
- 不安裝、不改 `~/.codex/config.toml`、不動其他專案、不 merge。
