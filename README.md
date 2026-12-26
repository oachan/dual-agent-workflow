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
│   1. 原子認領鎖  2. lease 逾時回收  3. 仲裁鎖強制      │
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

### 4. 意見衝突
- 負責人決定自己的卡；另一方只能留言或開新卡。
- review 選配，修正超過 2 輪自動交給你；爭議用 `daw escalate`。
- `status:needs-human` 只承認你的 GitHub 帳號移除，agent 移除會被加回。

## 目錄

```
skill/dual-agent-workflow/      ← 兩邊共用的 skill（symlink 的目標）
  SKILL.md
  references/protocol.md        ← 規則（以四個重點組織）
  references/adopt.md           ← 導入專案
  assets/AGENTS.section.md      ← 附加到專案 AGENTS.md 的區塊
  assets/CLAUDE.md
  scripts/daw.py                ← CLI，只用 Python 標準函式庫與 gh CLI
tests/test_daw.py, fake_gh.py   ← 用假 GitHub 跑的端到端測試
INSTALL.md / REVIEW.md
```

## 限制

- 仲裁鎖要有效，agent 必須用和你不同的 GitHub 帳號寫入（見 protocol.md「帳號分離」）。
- 只設計給同一台機器上的兩個 agent。
- 每次同步會對每張開著的 issue 查一次相依，issue 很多時會變慢，也會用掉 GitHub API 額度。
