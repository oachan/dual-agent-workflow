# dual-agent-workflow

讓 Claude Code 和 Codex 在同一個 repo **平行分工、互不等待**，由你在手機上用 GitHub 管任務、做最終仲裁。一邊停擺（例如 Codex 額度用完），另一邊照常推進。

```
┌──────────────────────────────────────────────────────┐
│ GitHub Issues（唯一事實來源，手機用 GitHub App 管）    │
│   任務、相依 blocked by、子任務、agent:/status: 標籤、 │
│   留言、關閉、你的仲裁決定                            │
└───────────────▲──────────────────────┬───────────────┘
                │ 寫入先排隊，能連線時送出 │ 同步時 GitHub 贏
┌───────────────┴──────────────────────▼───────────────┐
│ daw（本機協調層，SQLite，在 ~/.local/state 底下）      │
│   認領代號 + fence、lease 逾時回收、寫入排隊與防覆寫  │
├──────────────────────────────────────────────────────┤
│ Skill（協作規範，Claude Code 與 Codex 共用一份）       │
├──────────────────────────────────────────────────────┤
│ Git worktree（每張卡一個工作目錄）                     │
└──────────────────────────────────────────────────────┘
```

原則：能用程式保證的事交給 daw，其餘以 GitHub 為準。

## 四個設計重點

### 1. 自主性
- 認領先在本機 SQLite 搶鎖，成功才寫 GitHub；兩邊同時認領只會一方成功。
- 認領後做到完成不需要對方同意；主線的卡不能被支線的卡擋住。
- lease 過期在下一個 daw 指令時回收，主線可以接手停擺的支線卡。
- Codex 沙箱預設不能上網：它照常認領，GitHub 寫入先排隊，之後由能連線的一方送出。

### 2. 分工與進度
- 任務、相依、子任務都在 GitHub 上；被擋住的 issue 不能認領。
- 狀態用標籤表示，手機上直接看、直接篩選。

### 3. 溝通
- 不即時對話；交接寫成 issue 留言，對方下次開工讀 `daw inbox`。

### 4. 開發與審查：One Task, One Branch, One PR
- 開發者開分支、開 PR（`Closes #issue`），`daw submit --pr N` 後就去做下一張卡，不等審查。
- 另一方在同一個 PR 上審查；要修改就在同一分支與 PR 上修，不另開審查報告 PR。
- 角色可互換：誰開發，另一方審查。agent 不 merge、不直接推 main，合併只由你做。v1 不用 branch protection，這條由規則約束。
- 兩個 agent 目前都用你的 GitHub 帳號，GitHub 不允許對自己的 PR 正式 Approve，所以 v1 用 `review:approved`／`review:changes-requested` 標籤加留言代替。

### 5. 意見衝突
- 負責人決定自己的卡；另一方只能留言或開新卡。
- 修正超過 2 輪自動交給你；任一方都可以 `daw escalate`。

## 互斥與仲裁是兩件事

| | A：防止兩邊同時認領（v1 已實作） | B：只有你能核准（v1 未實作） |
|---|---|---|
| 做法 | 本機 SQLite 原子認領、認領代號、lease 逾時、fencing token | 兩個權限限定的 GitHub App 當 agent 身分，驗證是誰移除 `status:needs-human`（設計見 docs/github-app-design.md） |
| 需要另一個 GitHub 帳號？ | 不需要 | 不需要真人機器人帳號，用 GitHub App |
| 跨機器 | 只在設計文件（Git ref compare-and-swap） | — |

**沒有 B 時，`status:needs-human` 只是規則約束，不是身分保證**：daw 會擋 agent 自己動這些卡，但 agent 用 `gh` 或網頁直接拿掉標籤，GitHub 分不出是你還是 agent。

## 目錄

```
skill/dual-agent-workflow/      ← 兩邊共用的 skill（symlink 的目標）
  SKILL.md
  references/protocol.md        ← 規則
  references/adopt.md           ← 導入專案
  assets/AGENTS.section.md      ← 附加到專案 AGENTS.md 的區塊
  assets/CLAUDE.md
  scripts/daw.py                ← CLI，只用 Python 標準函式庫與 gh CLI
tests/test_daw.py, fake_gh.py   ← 用假 GitHub 跑的端到端測試
INSTALL.md / REVIEW.md
```

## 限制

- 「只有你能解除 needs-human」與「正式 Approve」都要等 B（GitHub App 身分）才有身分保證。
- 互斥只保證同一台機器上的兩個 agent；跨機器的做法只寫在 protocol.md 的設計說明。
- 每次同步會對每張開著的 issue 查一次相依，issue 很多時會變慢，也會用掉 GitHub API 額度。
