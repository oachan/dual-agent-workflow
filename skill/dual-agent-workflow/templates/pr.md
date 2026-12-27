<!-- PR 範本。一張子單最多一個 PR，同一目標的子單可以共用一個；修正沿用同一個 PR。標題前加 [claude] 或 [codex]。 -->
Refs #<母單編號>
Closes #<子單編號>
<!-- 母單只用 Refs，由 Codex 關閉。Closes 只用在完成的子單或沒有母單的技術工作，每張各寫一行；沒有就刪掉。有母單時，母單完成後在母單請審一次，不在 PR 重複通知；沒有母單才加 review:requested。 -->

<!-- 專案負責人改派時依實際角色調整，作者不得自審。 -->
- 開發者：claude
- 審查者：codex

## 變更摘要
<這個 PR 做了什麼，三行以內>

## 依據
- 需求：#<母單>，決議日期 <日期>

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
專案負責人合併時以版本等於目前 head SHA 的結論為準。agent 不 merge、不開 auto-merge。
-->
