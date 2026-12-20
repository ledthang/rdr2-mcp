import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from mcp.server.fastmcp.exceptions import ToolError

from history_summary import compare_selected_history
from server import build_server
from snapshot_store import SnapshotStore


class HistorySummaryTests(unittest.IsolatedAsyncioTestCase):
    def test_refuses_unconfirmed_or_malformed_ids_without_replay(self):
        store = Mock()
        self.assertEqual(compare_selected_history(store, 1, 2)["state"], "confirmation_required")
        for pair in ((0, 2), (1, 1), (True, 2), (1, 2**53)):
            self.assertEqual(compare_selected_history(store, *pair, confirm=True)["state"], "invalid_selection")
        store.replay.assert_not_called()

    async def test_local_opt_in_reads_two_rows_without_writes_or_raw_export(self):
        with TemporaryDirectory() as d:
            db = Path(d) / "snapshots.sqlite"
            store = SnapshotStore(db)
            for index in (1, 2):
                self.assertTrue(store.record_telemetry(
                    {"state": "connected", "producer_id": "20-100", "sequence": index,
                     "captured_at_unix_ms": 100 * index, "schema_version": 2},
                    {"player": {"cash_cents": index * 10, "coords": {"x": 9, "y": 2, "z": 1}}},
                ))
            original = db.read_bytes()
            flags = {"RDR2_RECORD_SNAPSHOTS": "1", "RDR2_SNAPSHOT_DB": str(db),
                     "RDR2_ENABLE_MCP_HISTORY": "1"}
            with patch.dict(os.environ, flags):
                local = build_server(local=True, port=8765)
                for live in (False, True):
                    http = build_server(local=False, live_http=live, port=8765)
                    self.assertNotIn("rdr2_compare_history", {t.name for t in await http.list_tools()})
            result = await local.call_tool("rdr2_compare_history", {"before_id": 1, "after_id": 2, "confirm": True})
            report = json.loads(result[0].text)
            self.assertEqual(report["state"], "historical_summary")
            self.assertTrue(report["historical"])
            self.assertEqual(report["snapshot_ids"], [1, 2])
            self.assertEqual(report["net_changes"]["cash_cents"]["delta"], 10)
            for sensitive in ("coords", str(db), "20-100"):
                self.assertNotIn(sensitive, result[0].text)
            self.assertEqual(db.read_bytes(), original)

    async def test_registration_requires_both_opt_ins_and_never_creates_db(self):
        with TemporaryDirectory() as d:
            db = Path(d) / "missing.sqlite"
            flags = {"RDR2_RECORD_SNAPSHOTS": "1", "RDR2_SNAPSHOT_DB": str(db),
                     "RDR2_ENABLE_MCP_HISTORY": "1"}
            for disabled in ("RDR2_RECORD_SNAPSHOTS", "RDR2_ENABLE_MCP_HISTORY"):
                with patch.dict(os.environ, {**flags, disabled: "0"}):
                    server = build_server(local=True, port=8765)
                    self.assertNotIn("rdr2_compare_history", {t.name for t in await server.list_tools()})
            with patch.dict(os.environ, flags):
                server = build_server(local=True, port=8765)
                result = await server.call_tool("rdr2_compare_history", {"before_id": 1, "after_id": 2, "confirm": True})
                self.assertEqual(json.loads(result[0].text)["state"], "history_unavailable")
            self.assertFalse(db.exists())

    async def test_string_confirmation_cannot_trigger_replay(self):
        store = Mock()
        with (patch.dict(os.environ, {"RDR2_ENABLE_MCP_HISTORY": "1"}),
              patch("snapshot_store.SnapshotRecorder.from_env", return_value=Mock(store=store))):
            server = build_server(local=True, port=8765)
        for misleading in ("true", "yes", 1):
            with self.assertRaises(ToolError):
                await server.call_tool("rdr2_compare_history",
                                       {"before_id": 1, "after_id": 2, "confirm": misleading})
        store.replay.assert_not_called()
