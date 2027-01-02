<!-- dual-agent-workflow:begin v<版號> -->
## 雙 Agent 協作

分工與流程以 `dual-agent-workflow` skill 為準，這裡不重寫。開工、交接、開 PR、驗收，或需要專案負責人決定前，先讀公開 `main` 上的最新版並照做，它引用的檔案在同一個資料夾：
https://raw.githubusercontent.com/oachan/dual-agent-workflow/main/skill/dual-agent-workflow/SKILL.md

不能上網時，用本機安裝的 skill（通常在 `~/.agents/skills/` 或 `~/.claude/skills/`）。兩者都讀不到，才告訴專案負責人，只做唯讀的工作。這個區塊標記上的版號只供設定腳本比對，不是要讀的版本。

本專案的設定、例外與其他規範和 skill 不同時，以本專案為準；下面兩條底線除外。

底線：agent 不合併也不推 `main`；不把資料禁區寫進 GitHub。

### 本專案設定
- GitHub repo：<owner/name>；專案負責人：<稱呼或角色>
- 長期規劃文件（選填）：<連結；沒有就寫「無」>
- 技術文件：<repo 內路徑，例如 docs/>
- 資料禁區（不寫進 issue、PR、留言、commit）：<資料禁區>
- 只有人能做的事：<例如 push main、權限、登入、付費操作、上線>

### 專案例外
- <沒有就寫「無」>
<!-- dual-agent-workflow:end -->
