import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from unittest.mock import Mock, patch

from mcp_server.snapshot_cli import main
from mcp_server.snapshot_store import (
    MAX_PAYLOAD_BYTES, SnapshotRecorder, SnapshotStore, sqlite_features,
)
from mcp_server.static_data import load_satchels


class SnapshotStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "history % #.sqlite3"
        self.now = 100_000
        self.store = SnapshotStore(self.path, max_rows=3, max_age_ms=1000,
                                   clock_ms=lambda: self.now)

    def health(self, sequence=1, **extra):
        return {"state": "connected", "schema_version": 2, "producer_id": "123-456",
                "sequence": sequence, "captured_at_unix_ms": self.now, **extra}

    def test_disabled_creates_nothing(self):
        with patch.dict(os.environ, {"RDR2_RECORD_SNAPSHOTS": "0",
                                    "RDR2_SNAPSHOT_DB": str(self.path)}):
            recorder = SnapshotRecorder.from_env()
            recorder.observe(self.health(), {"player": {}})
        self.assertFalse(self.path.exists())

    def test_requires_absolute_explicit_path(self):
        with patch.dict(os.environ, {"RDR2_RECORD_SNAPSHOTS": "1", "RDR2_SNAPSHOT_DB": "relative.db"}):
            with self.assertLogs("rdr2-mcp", "WARNING"):
                self.assertIsNone(SnapshotRecorder.from_env().store)

    def test_record_dedupe_restart_and_unchanged_input(self):
        health = self.health()
        payload = {"player": {"x": 1}}
        self.assertTrue(self.store.record_telemetry(health, payload))
        self.assertFalse(self.store.record_telemetry(health, {"player": {"x": 2}}))
        self.assertFalse(self.store.record_telemetry({**health, "state": "stale"}, payload))
        self.assertTrue(self.store.record_telemetry({**health, "producer_id": "124-456"}, payload))
        rows = SnapshotStore(self.path, clock_ms=lambda: self.now).records()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["payload"]["telemetry"], payload)
        self.assertEqual(rows[0]["payload"]["sequence"], 1)
        self.assertTrue(rows[0]["historical"])
        self.assertEqual(payload, {"player": {"x": 1}})

    def test_recorder_ignores_errors_and_does_not_log_payload(self):
        store = Mock()
        store.record_telemetry.side_effect = sqlite3.OperationalError("DO NOT LOG secret")
        recorder = SnapshotRecorder(store)
        with self.assertLogs("rdr2-mcp", "WARNING") as captured:
            recorder.observe(self.health(), {"secret": "DO NOT LOG"})
            recorder.observe(self.health(2), {"secret": "DO NOT LOG"})
        self.assertNotIn("DO NOT LOG", str(captured.output))
        store.record_telemetry.assert_called_once()

    def test_retention_age_and_count(self):
        for seq in range(1, 5):
            self.assertTrue(self.store.record_telemetry(self.health(seq), {"n": seq}))
            self.now += 1
        self.assertEqual([r["payload"]["sequence"] for r in self.store.records()], [2, 3, 4])
        self.now += 1000
        self.assertEqual(self.store.records(), [])
        with self.assertRaises(ValueError):
            self.store.replay(4)
        self.store.prune()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM snapshots").fetchone()[0], 0)

    def test_redaction_on_disk_and_fixture_dedupe(self):
        token = "a" * 64
        payload = {"Authorization": f"Bearer {token}", "nested": [{"password": "hunter2",
                    "text": f"prefix {token} suffix", "message": "Bearer xyz"}], "ok": True}
        with patch.dict(os.environ, {"RDR2_BRIDGE_TOKEN": token}):
            self.assertTrue(self.store.record_fixture(payload))
            self.assertFalse(self.store.record_fixture(payload))
        stored = self.store.records()[0]
        self.assertEqual(stored["kind"], "diagnostic")
        self.assertEqual(stored["payload"]["nested"][0]["password"], "[redacted]")
        self.assertTrue(stored["payload"]["ok"])
        self.assertNotIn(token.encode(), self.path.read_bytes())
        self.assertNotIn(b"hunter2", self.path.read_bytes())
        self.assertNotIn(b"Bearer xyz", self.path.read_bytes())
        self.assertIn(token, payload["Authorization"])

    def test_size_depth_and_nonfinite_rejected(self):
        for payload in ({"large": "x" * MAX_PAYLOAD_BYTES}, {"n": float("nan")},
                        {"nested": [[[None]]]}, []):
            if payload == {"nested": [[[None]]]}:
                deep = None
                for _ in range(40):
                    deep = [deep]
                payload = {"nested": deep}
            with self.subTest(payload_type=type(payload)), self.assertRaises(ValueError):
                self.store.record_fixture(payload)
        self.assertFalse(self.path.exists())

    def test_offline_replay_and_structural_diff(self):
        self.store.record_fixture({"x/y~": 1, "del": None, "a": [True]})
        self.store.record_fixture({"x/y~": 2, "add": None, "a": [1]})
        rows = self.store.records()
        self.assertEqual(self.store.replay(rows[0]["id"]), rows[0])
        diff = self.store.diff(rows[0]["id"], rows[1]["id"])
        self.assertTrue(diff["historical"])
        self.assertEqual({c["path"]: c["op"] for c in diff["changes"]},
                         {"/x~1y~0": "replace", "/a": "replace", "/del": "remove", "/add": "add"})

    def test_refuses_unrelated_or_future_database(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("CREATE TABLE other (v TEXT)")
        with self.assertRaises(ValueError):
            self.store.record_fixture({"x": 1})
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 0)
            conn.execute("PRAGMA user_version=999")
        with self.assertRaises(ValueError):
            self.store.record_fixture({"x": 1})

    def test_cli_export_replay_diff_fixture(self):
        original = Path(self.tmp.name) / "fixture.json"
        original.write_text('{"diagnostics":{"diagnostics_schema_version":1,"probes":[]}}')
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--db", str(self.path), "import-fixture", str(original)]), 0)
        self.assertEqual(json.loads(out.getvalue()), {"inserted": True})
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--db", str(self.path), "export", "--format", "jsonl"]), 0)
        record = json.loads(out.getvalue())
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--db", str(self.path), "replay", str(record["id"])]), 0)
        self.assertEqual(json.loads(out.getvalue()), record)
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--db", str(self.path), "diff", str(record["id"]), str(record["id"])]), 0)
        self.assertEqual(json.loads(out.getvalue())["changes"], [])

    def test_sqlite_features_and_static_catalog(self):
        self.assertEqual(set(sqlite_features()), {"fts5", "rtree"})
        self.assertTrue(all(type(v) is bool for v in sqlite_features().values()))
        catalog = load_satchels()
        self.assertEqual(len(catalog), 7)
        self.assertIn("1x Perfect Wolf Pelt", catalog["legend_of_the_east"]["requirements"])


if __name__ == "__main__":
    unittest.main()
