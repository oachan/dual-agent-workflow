<!-- PR 範本。一張卡最多一個 PR，同一目標的小卡可以合成一個；修正沿用同一個 PR。標題前加 [claude] 或 [codex]。 -->
Closes #<issue 編號>
<!-- 沒有完成整張卡時，把 Closes 改成 Refs；完成多張卡時每張各寫一行。開好後加 review:requested。 -->

<!-- 設計文件 PR 或 Guan 改派時依實際角色調整，作者不得自審。 -->
- 開發者：claude
- 審查者：codex

## 變更摘要
<這個 PR 做了什麼，三行以內>

## 依據
- 規格／設計：`<repo 路徑>#<段落>` 或 Notion 連結

## 測試證據
```
<實際跑的指令>
<結果摘要，例如 29 passed>
```

## 風險與未做
- <沒有就寫「無」>

## 審查
<!--
審查者在本 PR 留總結留言：
  第一行：review:approved 或 review:changes-requested
  第二行：審查者：<agent>｜版本：<head SHA>｜skill <版號>
  接著：驗證了什麼、沒驗證什麼、風險
開發者在 approved 之後再推 commit，先拿掉 review:approved，推完改加 review:requested 並留言「新版 <SHA> 待複審」。
Guan 合併時以版本等於目前 head SHA 的結論為準。agent 不 merge、不開 auto-merge。
-->
