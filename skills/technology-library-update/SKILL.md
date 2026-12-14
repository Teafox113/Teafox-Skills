---
name: technology-library-update
description: 用於新增、修訂及驗證 Teafox 技術庫條目，或將一次專案實測整理成可重複使用的技術選型資料。
---

# Teafox 技術庫維護

1. 定位使用者指定的技術庫或 `~/.codex/libraries/Teafox-Technology-Library`。核對 AGENTS.md、CONTRIBUTING.md、HANDOFF.md、工作樹與分支。分清本機修改、Git 提交與遠端公開三種範圍。
2. 用 `python techlib.py search "問題關鍵詞"` 搜尋，閱讀同類卡。能補充現有條目就保留 ID，獨立問題才新增唯一的分類編號與 knowledge 路徑。對照來源與實測，刪去個資、機器路徑及內部資料，標明尚未驗證的情境。
3. 編輯 technology-index.json 的摘要、取捨、測試方法、來源網址和同順序標題、查核日期、授權範圍，更新 updated。架構案例只改 architectures/README.md。核對版本、入口頁、條目統計、CHANGELOG.md 和 HANDOFF.md。生成檔交給同步工具處理。
4. 先核對工作樹中既有的生成檔改動，保留未合併工作。由技術庫根目錄逐一執行下列檢查，失敗時先修正來源。

```sh
python techlib.py sync
python techlib.py validate
python -O techlib.py validate
python -m unittest discover -s tests -v
git diff --check
git status --short
```

5. 用搜尋及 show 驗證新條目，核對舊 ID、來源與新增檔案。記下實測、跳過項目及限制。若另有發布要求，再按 PUBLISH.md 檢查收錄範圍、公開身分、遠端分支、提交碼、匿名讀取雜湊與 CI。發布紀錄只能記已驗證的版本。
