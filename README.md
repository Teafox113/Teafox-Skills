# Teafox Skills

可獨立使用的 Agent Skills。每個技能包含一份 `SKILL.md`，有固定流程的工作另附本機腳本。選擇技術時可搭配 [Teafox 技術庫](https://github.com/Teafox113/Teafox-Technology-Library)。

## 技能目錄

| 技能 | 可以這樣說 | 執行條件 |
| --- | --- | --- |
| [version-backup](skills/version-backup/SKILL.md) | 修改前備份這個專案，完成後比對兩版。 | Python 3.12+，Git 專案另需 Git |

## 使用方式

先查看技能的說明和腳本，再將所需的單一技能資料夾複製到工具的技能目錄。以 Codex 為例，將 `skills/version-backup` 放到 `~/.codex/skills/version-backup`。若同名目錄已存在，先比對本機改動。開啟新對話後可用 `$version-backup` 點名。

## 試用專案備份

在本儲存庫根目錄執行。將路徑換成你要備份的單一專案，還原目的地必須是新目錄。

```sh
python skills/version-backup/scripts/backup.py --project "../demo" preview
python skills/version-backup/scripts/backup.py --project "../demo" save --label "修改前"
python skills/version-backup/scripts/backup.py --project "../demo" verify latest
python skills/version-backup/scripts/backup.py --project "../demo" restore latest --to "../demo-restored"
```

還原點預設存於專案同層的 `.teafox-backups/專案名稱/`。磁碟上有未提交的修改也能保存。每次讀取納入的檔案，SQLite 只新增缺少的 1 MiB 資料區塊。備份以明文保存在本機，預設排除部分敏感檔案，請另外檢查私人資料。詳見[備份範圍和限制](skills/version-backup/SKILL.md)。

## 驗證

使用 Python 3.12 以上與 Git，在儲存庫根目錄執行 `python -m unittest discover -s tests -v`。測試會建立暫存專案，無須上傳檔案。
