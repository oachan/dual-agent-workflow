# 給審查者的清單

審查在**開發者開的那個 PR 上**進行，不另開審查報告 PR。逐行意見留在 PR 上，結論用 `daw review <issue 編號> approve|changes --note "…"` 記錄（v1 用 `review:approved`／`review:changes-requested` 標籤代替 GitHub 正式 Approve，因為兩個 agent 共用同一個 GitHub 帳號）。不 merge、不關閉 PR，合併由 Guan 決定。

本 repo 還沒用 daw 管自己，所以這裡直接在 PR 留 review 留言並請 Guan 加標籤，或在留言第一行寫 `review:approved` 或 `review:changes-requested`。

## 一、規則是否一致
- [ ] `SKILL.md`、`references/protocol.md`、`assets/AGENTS.section.md`、`README.md`、`INSTALL.md` 互不矛盾。
- [ ] A（互斥）與 B（仲裁身分）分開描述；文件明說沒有 B 時 needs-human 只是規則約束。
- [ ] One Task, One Branch, One PR、開發者開 PR 後不等審查、角色可互換、只有 Guan merge，在各文件說法一致。
- [ ] 沒有任何規則讓一方必須等另一方才能前進。

## 二、daw 的正確性（scripts/daw.py）
- [ ] 認領代號與 fence：舊代號的寫入被拒；過期接手後，舊 agent 排隊中的寫入不會覆寫新結果。
- [ ] outbox：送出前重讀 issue；遇到關閉、needs-human、改派、fence 過期就隔離整組；送件者 lease 防止重複送出；建立與留言有 op 標記防重複；錯誤分類（離線／4xx／缺標籤 404）。
- [ ] reconcile：改派、多個 owner、新增 blocker、claimed 被移除都撤銷鎖；排隊中的認領不被誤放。
- [ ] escalate：任一方可用，撤銷鎖並作廢該卡尚未送出的寫入。
- [ ] submit／review：只有送審中的 PR 能給結果、一次送審一個結果、不能審自己送審的卡；changes 後同一分支修正；輪數從 issue 留言重建，超過 2 輪變 needs-human。
- [ ] 路徑正規化：`.` 涵蓋全部、大小寫、`..` 與絕對路徑被拒。

## 三、兩邊的相容性
- [ ] SKILL.md frontmatter 只有 `name`、`description`。
- [ ] INSTALL.md 的 Codex 沙箱說明（先由連網一方 sync、worktree commit 的限制）符合實測。

## 四、要跑的驗證
```sh
python3 -m unittest discover -s tests
```

## 五、範圍外，請不要做
- 不安裝、不改 `~/.codex/config.toml`、不動任何專案、不建 bot 帳號、不 merge。
