# 協作規則（protocol v1）

**原則：先建立協作協定，再依實際遇到的問題補機制。** 每條規則都靠 agent 自己遵守；GitHub 只負責讓狀態看得到。

## 1. 角色

| 角色 | 做什麼 | 不做什麼 |
|---|---|---|
| Guan | 派工、回答 `needs:guan`、決定合併 | — |
| 開發者（Claude 或 Codex） | 開分支、開 PR、修正 | merge、推 main、審自己的 PR |
| 審查者（另一方） | 在同一個 PR 上審查並給結論 | 改開發者的分支（除非開發者在 PR 上請你改） |
| ChatGPT | 規劃、討論、起草 issue 內容 | 直接寫 GitHub（見第 6 節） |

## 2. 標籤（6 個）

| 標籤 | 用在 | 意思 |
|---|---|---|
| `agent:claude`、`agent:codex` | issue | 負責人，一張卡一個 |
| `needs:guan` | issue 或 PR | 等 Guan 決定 |
| `blocked` | issue | 外部原因卡住，寫明在等什麼 |
| `review:approved` | PR | 審查者通過，等 Guan 合併 |
| `review:changes-requested` | PR | 審查者要求修改 |

狀態不另設標籤：issue 開著、沒有連到 PR 是待辦；有連到 PR 是進行或待審；issue 關閉是完成（PR 合併時由 `Closes #N` 關閉）或不做。

## 3. 任務與認領

- Guan 用 `templates/issue.md` 開 issue（或請 agent 起草、他確認）。
- 標了 `agent:` 的卡只由該 agent 做。沒標的卡：加自己的標籤並留言「開工：分支 `<名稱>`」。兩邊同時標了，留言較晚的一方退出。
- v1 沒有鎖或逾時。一方停擺時，由 Guan 改標籤改派；接手者先讀最後一則交接留言。

## 4. 交接：用連結，不貼全文

| 寫 | 不寫 |
|---|---|
| Notion 頁面、repo 文件路徑與段落、相關 issue/PR 的連結 | 這些文件的全文或長篇摘要 |
| 一行說明「為什麼要讀這個連結」 | 已在 commit、PR、diff 看得到的細節 |
| 現況、下一步、卡住的地方、待確認問題 | 過程與嘗試紀錄（除非影響下一步） |

讀者讀不到 Notion 時（例如沒連 Notion 的 agent），連結旁補 3–5 行摘要。

## 5. 開發與審查：One Task, One Branch, One PR

```
issue（agent:X）→ X 開分支 → 開 PR（Closes #N，附測試證據）→ X 接下一張卡
                                   │
                 另一方在同一個 PR 審查
                 ├── review:changes-requested → X 在同一分支修正 → 再審（超過 2 輪 → needs:guan）
                 └── review:approved → Guan 決定是否合併
```

- 審查結論寫在 PR 總結留言的第一行，並加同名標籤。新一輪審查時，換掉舊的 `review:` 標籤。
- 兩個 agent 目前都用 Guan 的 GitHub 帳號，GitHub 不允許對自己的 PR 正式 Approve，所以用標籤加留言代替。
- v1 不用 GitHub Pro 或 branch protection；「agent 不 merge、不推 main」是規則約束。

## 6. 三方怎麼接入

| 誰 | 讀 | 寫 |
|---|---|---|
| Claude Code（Mac mini） | 本 skill；`gh issue view`、`gh pr view` | 用 `gh` 留言、加標籤、開 PR、審查 |
| Codex CLI（Mac mini） | 同一份 skill（symlink 共用） | 同上。workspace-write 沙箱預設不能上網，`gh` 需要 Guan 核准，或由 Guan 決定開放網路 |
| Codex（雲端，ChatGPT 裡的 Codex） | repo | 依 OpenAI 說明可以推程式碼、開 PR；能否寫 issue 留言未查證 |
| ChatGPT app | 依 OpenAI 說明，GitHub app 只能讀 repo、分析與搜尋程式碼 | 不能直接寫 GitHub：起草 issue 或交接內容，由 Guan 貼上或交給 Codex／Claude 建立 |
| Guan（手機） | GitHub app | 開 issue、回答 `needs:guan`、合併 |

## 7. 需要人決定

- 架構或規格分歧、超過 2 輪修改、超出範圍的變更、資料或權限相關：加 `needs:guan`。
- 寫法：問題一句、選項（各一行，含代價）、建議與理由。
- `needs:guan` 由 Guan 移除，代表已決定；agent 不移除。
- 長期有效的決定記進 Notion 決策紀錄或 repo 的 decisions 文件，issue 只貼連結。

## 8. 權限與資料

- agent 不 merge、不推 main、不改 repo 設定或權限。
- 資料禁區由各專案的 AGENTS.md 定義，不寫進 issue、PR、留言、commit。
- 本協定和專案既有規範衝突時，以專案規範為準。

## 9. 擴充

v1 刻意不做的機制，以及什麼問題出現時才加回，見 `references/extensions.md`。
