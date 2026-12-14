from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPT = Path(os.environ.get("TEAFOX_TEST_SCRIPT",
    Path(__file__).resolve().parents[1] / "skills/version-backup/scripts/backup.py"))

class BackupTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "專案 A"
        self.root.mkdir()
        self.store = self.base / ".teafox-backups" / self.root.name
        self.db = self.store / "snapshots.sqlite3"
        self.src = self.root / "程式.txt"
        self.src.write_bytes(b"old")
        self.out = self.base / "復原 #1"

    def cli(self, *args, fail=False):
        p = subprocess.run([sys.executable, "-X", "utf8", SCRIPT, "--project", self.root, *args],
                           capture_output=True, encoding="utf-8")
        if fail:
            self.assertNotEqual(0, p.returncode, p.stdout)
            self.assertNotIn("Traceback", p.stderr)
            return p.stderr
        self.assertEqual(0, p.returncode, p.stderr)
        return json.loads(p.stdout)

    def save(self, **kw):
        return self.cli("save", "--label", "穩定版", **kw)

    def test_dedup_diff_and_recovery(self):
        sub = self.root / "sub"
        sub.mkdir()
        (sub / "empty").touch()
        (sub / "copy").write_bytes(b"old")
        binary = b"\xff" * (1024**2) + b"abcd"
        (sub / "large").write_bytes(binary)
        self.assertEqual(self.save()["new_chunks"], 3)
        self.assertEqual(self.save()["new_chunks"], 0)
        (sub / "large").write_bytes(binary[:-1]+b"e")
        (sub / "copy").unlink()
        (self.root / "new").write_bytes(b"old")
        self.src.write_bytes(b"new")
        self.assertEqual(self.save()["new_chunks"], 2)
        self.assertEqual([s["id"] for s in self.cli("list")], [3,2,1])
        diff = self.cli("diff","1","latest")
        self.assertEqual(diff, dict(added=["new"], removed=["sub/copy"], modified=["sub/large",self.src.name]))
        self.assertTrue(self.cli("verify","latest")["verified"])
        self.cli("restore","1","--to",self.out)
        self.assertEqual((self.out / "sub/large").read_bytes(), binary)
        self.assertEqual((self.out / "sub/empty").read_bytes(), b"")
        self.assertEqual((self.out / self.src.name).read_bytes(), b"old")
        self.assertEqual(self.src.read_bytes(), b"new")
        self.assertFalse((self.out / "new").exists())

    def test_preview_excludes_and_no_writes(self):
        for name in (".env",".env.dev","KEY.PEM","private.jpg","node_modules/x"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.touch()
        self.assertEqual(self.cli("preview","--paths","--exclude","*.jpg")["paths"], [self.src.name])
        self.assertFalse(self.store.exists())
        self.assertEqual(self.cli("save","--label","v","--exclude","*.jpg")["file_count"],1)

    @unittest.skipUnless(shutil.which("git"), "Git unavailable")
    def test_git(self):
        subprocess.run(["git","init","-q",self.root], check=True)
        subprocess.run(["git","-C",self.root,"add","--",self.src.name],check=True)
        self.src.write_bytes(b"unstaged")
        (self.root / ".gitignore").write_bytes(b"*.log\n")
        (self.root / "e.log").touch()
        (self.root / "new").touch()
        self.assertEqual(self.save()["file_count"],3)
        self.cli("restore","1","--to",self.out)
        self.assertEqual((self.out / self.src.name).read_bytes(),b"unstaged")
        self.assertFalse((self.out/"e.log").exists())
        self.assertFalse((self.out/".git").exists())

    def test_restore_boundaries(self):
        self.save()
        for target in [self.root,self.base,self.root/"child",self.store/"child",self.src]:
            self.cli("restore","1","--to",target,fail=True)
        self.cli("restore","77","--to",self.out,fail=True)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.src.read_bytes(), b"old")

    def test_bad_chunk_rollback(self):
        self.save()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE chunks SET content=x'42'")
        self.cli("verify","1",fail=True)
        self.cli("restore","1","--to",self.out,fail=True)
        self.assertFalse(self.out.exists())
        self.save(fail=True)
        self.assertEqual(len(self.cli("list")),1)

    def test_bad_manifest(self):
        self.save()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE snapshots SET body=x'42'")
        self.cli("verify","latest",fail=True)

    def test_traversal(self):
        self.save()
        with closing(sqlite3.connect(self.db)) as db, db:
            row = json.loads(db.execute("SELECT body FROM snapshots").fetchone()[0])
            row["files"]["../escaped.txt"] = row["files"].pop(self.src.name)
            data = json.dumps(row).encode()
            db.execute("UPDATE snapshots SET body=?,hash=?", (data,hashlib.sha256(data).hexdigest()))
        self.cli("restore","1","--to",self.out,fail=True)
        self.assertFalse((self.base/"escaped.txt").exists())
        self.assertFalse(self.out.exists())

    def test_alternate_storage_and_missing_source(self):
        opts = ("--store", self.base / "另一份 #100%")
        self.cli(*opts,"save","--label","before")
        self.src.unlink()
        self.root.rmdir()
        self.cli(*opts,"restore","1","--to",self.out)
        self.assertEqual((self.out/self.src.name).read_bytes(),b"old")
        self.assertFalse(self.root.exists())

    def test_no_in_project_store(self):
        self.cli("--store",self.root/"copy","save","--label","v",fail=True)
        self.assertFalse((self.root/"copy").exists())

    def test_wrong_project(self):
        self.save()
        other = self.base / "B"
        other.mkdir()
        (other/"file").touch()
        args = ("--project",other,"--store",self.store)
        for op in [("list",),("verify","1"),("diff","1","1"),("save","--label","B"),
                   ("restore","1","--to",self.root/"bad")]:
            self.assertIn("different project",self.cli(*args,*op,fail=True))
        self.assertFalse((self.root/"bad").exists())
        self.assertEqual(len(self.cli("list")),1)

if __name__ == "__main__":
    unittest.main()
