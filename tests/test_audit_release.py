import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/friend-playtest-deploy/scripts"))
from audit_release import audit


class ReleaseAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name)
        self.output = self.project / "dist" / "web"
        self.output.mkdir(parents=True)
        (self.output / "index.html").write_text("<html>playtest</html>", encoding="utf-8")

    def test_clean_output_and_deterministic_hash(self):
        first = audit(self.project, self.output)
        self.assertTrue(first["passed"])
        self.assertEqual(first["treeSha256"], audit(self.project, self.output)["treeSha256"])
        (self.output / "index.html").write_text("<html>changed</html>", encoding="utf-8")
        self.assertNotEqual(first["treeSha256"], audit(self.project, self.output)["treeSha256"])

    def test_root_cannot_be_uploaded(self):
        with self.assertRaises(ValueError):
            audit(self.project, self.project)

    def test_hidden_backup_and_private_content(self):
        for name in (".teafox-backups", "private", ".config"):
            (self.output / name).mkdir()
        (self.output / "secrets.json").write_text("fixture-only")
        result = audit(self.project, self.output)
        self.assertEqual(len(result["findings"]),4)
        self.assertNotIn("fixture-only",str(result))
        with self.assertRaises(ValueError):
            audit(self.project, self.output / "private")

    def test_empty_entry(self):
        (self.output / "index.html").write_bytes(b"")
        self.assertFalse(audit(self.project, self.output)["passed"])

    def test_outside_project_is_rejected(self):
        with self.assertRaises(ValueError):
            audit(self.output, self.project)

    def test_private_files_and_apk_are_flagged_without_values(self):
        (self.output / ".env").write_text("SECRET=fixture-only", encoding="utf-8")
        (self.output / "game.apk").write_bytes(b"fixture")
        private = self.output / "recovery_archive"
        private.mkdir()
        (private / "private.txt").write_text("fixture-only", encoding="utf-8")
        result = audit(self.project, self.output)
        self.assertFalse(result["passed"])
        self.assertEqual(len(result["findings"]), 3)
        self.assertNotIn("fixture-only", str(result))


if __name__ == "__main__":
    unittest.main()
