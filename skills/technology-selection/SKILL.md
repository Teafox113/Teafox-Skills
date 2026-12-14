---
name: technology-selection
description: 查閱 Teafox Technology Library，協助架構評估、功能規劃、技術選型及工具比較。使用者要新增、校訂或同步卡片時改用技術庫維護流程。
---

# Teafox 技術選型

依使用者指定位置、技能所在儲存庫根目錄、`~/.codex/libraries/Teafox-Technology-Library`、同層的 `Teafox-Technology-Library` 尋找同時含有 AGENTS.md 和 technology-index.json 的技術庫。無本機副本時，可讀取使用者提供的 AI_CONTEXT.md 或[公開技術庫](https://github.com/Teafox113/Teafox-Technology-Library)。說明所用版本，若都不能讀取，明示資料缺口。

1. 閱讀該庫 AGENTS.md 和索引。以使用情境搜尋，從技術庫根目錄使用 `python techlib.py search "關鍵詞" --json`。多詞任一命中就可能出現，核對摘要後用 `show` 或 `compare` 讀完整卡片，涉及架構時再讀 architectures/README.md。無法執行時直接讀 JSON。
2. 將目前做法列為基準，比較最有機會改善主要限制的候選。說明適用情境、導入與撤回成本、平台、資料流向、授權疑點和需要實測的部分。現況足夠就保留。
3. 以條目 ID、來源和查核日期支持建議。區分文件描述、專案實測與推測。提出一個會改變選擇的測試，寫明輸入、衡量方式與採用標準。
4. 查詢只需讀取。安裝、變更架構、更新技術庫與發布各依使用者實際授權。
