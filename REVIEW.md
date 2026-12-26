# 給 Codex 的審查清單

請在安裝前審查。只讀、不改檔；有意見請列出檔案、行號、問題、建議修法。

## 一、規則是否一致
- [ ] `SKILL.md`、`references/protocol.md`、`assets/AGENTS.section.md` 有沒有互相矛盾。
- [ ] 「GitHub 為準、daw 只管鎖、lease、仲裁鎖」的分工在三處說法一致。
- [ ] 有沒有任何規則會讓 Claude 必須等 Codex 才能前進（包括 review 與排隊中的寫入）。

## 二、daw 的正確性（scripts/daw.py）
- [ ] 認領在 `BEGIN IMMEDIATE` 內完成，成功後才排入 GitHub 寫入。
- [ ] 網路呼叫時不持有 SQLite 寫入交易（`try_sync` 在交易外）。
- [ ] `reconcile`：issue 關閉、負責人標籤改變、`status:claimed` 被移除時放掉本機鎖；排隊中尚未送出的認領不被誤放。
- [ ] `status:needs-human` 被移除時，只有 `unlabeled` 事件的 actor 是仲裁者帳號（或仲裁者關閉 issue）才解鎖，否則加回。
- [ ] 被擋住的 issue（blocked_by 有開著的）不能認領；主線被支線擋住會提示 escalate。
- [ ] review 修正輪數超過 2 輪改為 needs-human。
- [ ] outbox：連不上時保留、下次依序送出；刪除不存在的標籤（404）不當成失敗。

## 三、兩邊的相容性
- [ ] SKILL.md frontmatter 只有 `name`、`description`，符合 Codex 要求。
- [ ] Codex 沙箱只加 writable_roots、不開網路時，daw 的行為符合 INSTALL.md 的描述。
- [ ] Codex 在 worktree 裡能否 commit；若不能，建議做法。

## 四、GitHub 端
- [ ] 用到的 REST 端點：issues 列表、建立、PATCH、labels 新增與刪除、comments、events、`dependencies/blocked_by`。
- [ ] 帳號分離的建議是否可行、有沒有更簡單的做法。

## 五、要跑的驗證
```sh
python3 -m unittest discover -s tests
```

## 六、範圍外，請不要做
- 不安裝、不改 `~/.codex/config.toml`、不動任何專案、不建 GitHub repo 或 issue。

## 七、審查結果怎麼交
- 不直接改 main。
- 審查結果寫成一份 `reviews/codex-review-YYYYMMDD.md`，放在新分支 `review/codex-YYYYMMDD` 並開 PR；或每個需要修改的問題開一個 issue，標題以 `[review]` 開頭。
- 每個問題寫：嚴重度（必修／建議）、檔案與行號、問題、建議修法、你怎麼驗證的。
