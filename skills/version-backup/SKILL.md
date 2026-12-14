---
name: version-backup
description: 為單一專案建立本機增量備份、列出還原點、比對版本、驗證資料或將指定版本還原到新資料夾。適用於修改前備份、保留穩定版、比較兩版、復原舊版，也支援未使用 Git 的專案。
---

# Teafox 專案還原點

確認單一專案根目錄與專案規則。先儲存編輯器內的變更，暫停建置及資料庫寫入。若要求「修改前備份」，先建立並驗證還原點，失敗時保留現況。使用 Python 3.12 以上，腳本路徑相對於本技能目錄。

```text
python scripts/backup.py --project "<project>" preview --paths --exclude "private/*"
python scripts/backup.py --project "<project>" save --label "修改前" --exclude "private/*"
python scripts/backup.py --project "<project>" list
python scripts/backup.py --project "<project>" diff 1 2
python scripts/backup.py --project "<project>" verify latest
python scripts/backup.py --project "<project>" restore 1 --to "<new-folder>"
```

- 預設位置是專案同層的 `.teafox-backups/<專案名稱>/snapshots.sqlite3`。若只允許寫在特定範圍，選擇獲准且位於來源外的獨立位置。在子命令前加入 `--store "<folder>"`，後續沿用。還原時沿用原專案路徑，即使原目錄已遺失。
- 依資料敏感度預覽範圍，必要時重複指定 `--exclude`。比對相對路徑，使用斜線，星號可跨目錄。預覽的排除規則必須同樣傳給每次 save。執行前確認上一版自訂排除項目。省略 --paths 可只看統計。
- 在含 .git 的專案根目錄，使用 git ls-files 取得受追蹤與未被忽略的未追蹤檔，讀取磁碟上實際內容。其他目錄採檔案掃描。預設跳過版本庫、巢狀 Git 專案、連結、常見快取、依賴目錄與部分金鑰、.env；詳見腳本 SKIP、SUFFIXES 和 inventory。一般 build、dist、私人素材與自訂憑證仍可能被收錄。備份沒有加密，勿上傳、打包或提交。
- 每次 save 產生獨立編號、UTC 時間、標籤與異動統計。穩定性依測試證據判斷。diff 顯示檔案層級變化，排除範圍不同也會造成差異。沒有執行 Git commit 或修改 App 版本號。
- restore 僅可寫入專案與備份外尚不存在的新目錄，父目錄須存在。先核對指定版本，驗證成功後才交付新路徑。中途失敗可能殘留不完整目錄，重試時另選新目錄。不要覆寫原檔。
- 回報版本 ID、標籤、路徑、納入數、排除範圍與校驗結果。SHA-256 檢查檔案位元組，未涵蓋空目錄、時間戳、ACL、執行中的資料庫一致性或 App 可執行性。同磁碟還原點無法抵禦磁碟故障。
