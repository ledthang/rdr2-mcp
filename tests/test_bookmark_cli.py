from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

CLI = Path(__file__).resolve().parents[1] / "mcp_server" / "bookmark_cli.py"
sys.path.insert(0, str(CLI.parent))
import bookmark_cli as bk


class BookmarkCliTests(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.db = self.root / "bookmarks.sqlite"
        self.record = self.root / "sample.json"
        self.record.write_text(json.dumps({"state": "portable_bookmark", "saved": False, "bookmark": {
            "format_version": 1, "label": "My Spot", "coordinates": {"x": 1, "y": 2, "z": 3},
            "captured_at_unix_ms": 1000,
        }}), encoding="utf-8")

    def call(self, *args):
        return subprocess.run([sys.executable, str(CLI), "--db", str(self.db), *map(str, args)],
                              text=True, capture_output=True, timeout=10)

    def test_add_list_delete_with_confirmation(self):
        self.assertNotEqual(self.call("list").returncode, 0)
        self.assertFalse(self.db.exists())
        added = self.call("add", self.record)
        self.assertEqual(added.returncode, 0, added.stderr)
        bookmark = json.loads(self.call("list").stdout)["bookmarks"][0]
        self.assertEqual(bookmark["label"], "My Spot")
        self.assertEqual(bookmark["id"], 1)
        self.assertNotEqual(self.call("delete", "1").returncode, 0)
        self.assertTrue(json.loads(self.call("delete", "1", "--confirm").stdout)["deleted"])
        self.assertEqual(json.loads(self.call("list").stdout)["bookmarks"], [])
        self.assertEqual(json.loads(self.call("add", self.record).stdout)["id"], 2)
        self.assertFalse(json.loads(self.call("delete", "1", "--confirm").stdout)["deleted"])

    def test_foreign_database_preserved(self):
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute("CREATE TABLE foreign_data (value TEXT)")
        before = self.db.read_bytes()
        self.assertNotEqual(self.call("add", self.record).returncode, 0)
        self.assertNotEqual(self.call("delete", "1", "--confirm").returncode, 0)
        self.assertEqual(self.db.read_bytes(), before)

    def test_invalid_input_creates_no_database(self):
        self.record.write_text('{"state":"portable_bookmark","saved":false,"bookmark":null}', encoding="utf-8")
        self.assertNotEqual(self.call("add", self.record).returncode, 0)
        self.assertFalse(self.db.exists())

    def test_limit_refuses_instead_of_silently_discarding(self):
        from unittest.mock import patch
        with patch.object(bk, "MAX_BOOKMARKS", 1):
            self.assertTrue(bk._run(self.db, "add", bk.read_record(self.record))["stored"])
            with self.assertRaises(ValueError):
                bk._run(self.db, "add", bk.read_record(self.record))
            self.assertEqual(len(bk._run(self.db, "list")["bookmarks"]), 1)
