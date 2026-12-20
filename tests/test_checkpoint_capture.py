import ctypes
import importlib
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from checkpoint_capture import capture
from server import build_server
from snapshot_store import SnapshotRecorder, SnapshotStore


def health(**changes):
    return {"state": "connected", "producer_id": "20-100", "sequence": 1,
            "captured_at_unix_ms": 120, "schema_version": 2, "age_ms": 20, **changes}


class CheckpointTests(unittest.IsolatedAsyncioTestCase):
    def test_unconfirmed_or_invalid_label_never_reads_live(self):
        bridge = Mock()
        self.assertEqual(capture(bridge, label="My spot", confirm="true")["state"],
                         "confirmation_required")
        self.assertEqual(capture(bridge, label="bad\nlabel", confirm=True)["state"], "invalid_label")
        bridge.get_full_status.assert_not_called()

    def test_committed_and_existing_receipts_preserve_immutable_sample(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "history.sqlite"
            recorder = SnapshotRecorder(SnapshotStore(path))
            payload = {"player": {"cash_cents": 42, "coords": {"x": 8}}}
            first = recorder.capture_checkpoint(health(), payload)
            self.assertEqual(first, {"state": "checkpoint_recorded", "historical": True, "snapshot_id": 1})
            before = path.read_bytes()
            duplicate = recorder.capture_checkpoint(health(), payload)
            self.assertEqual(duplicate["state"], "checkpoint_already_recorded")
            self.assertEqual(duplicate["snapshot_id"], first["snapshot_id"])
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(recorder.capture_checkpoint(health(captured_at_unix_ms=125), payload)["state"],
                             "checkpoint_unavailable")
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(recorder.store.replay(1)["payload"]["telemetry"], payload)

    def test_synthetic_bridge_requires_matching_pid_and_fresh_status(self):
        if hasattr(ctypes, "windll"):
            module = importlib.import_module("bridge")
        else:
            with patch.object(ctypes, "windll", Mock(), create=True):
                module = importlib.import_module("bridge")
        with TemporaryDirectory() as d:
            path = Path(d) / "history.sqlite"
            bridge = module.RDR2Bridge()
            bridge._snapshot_recorder = SnapshotRecorder(SnapshotStore(path))
            bridge.find_game_process = Mock(return_value={"pid": 20})
            bridge.find_game_window = Mock()
            bridge._telemetry = Mock()
            payload = {"player": {"coords": {"x": 10, "y": 11, "z": 12}}}
            bridge._telemetry.disconnected.return_value = ({"state": "disconnected"}, None)
            bridge._telemetry.read.return_value = (health(producer_id="99-100"), payload)
            self.assertEqual(capture(bridge, label="Camp", confirm=True)["state"],
                             "fresh_story_snapshot_required")
            bridge._telemetry.read.return_value = (health(age_ms=2000), payload)
            self.assertEqual(capture(bridge, label="Camp", confirm=True)["state"],
                             "fresh_story_snapshot_required")
            self.assertFalse(path.exists())
            bridge._telemetry.read.return_value = (health(), payload)
            result = capture(bridge, label="Camp", confirm=True)
            self.assertEqual(result, {"state": "checkpoint_recorded", "snapshot_id": 1,
                                      "historical": True, "portable_label": "Camp", "label_saved": False})
            bridge.find_game_window.assert_not_called()
            self.assertEqual(bridge._snapshot_recorder.store.replay(1)["payload"]["telemetry"], payload)

    async def test_registry_requires_both_flags_and_never_http(self):
        with TemporaryDirectory() as d:
            db = Path(d) / "missing.sqlite"
            flags = {"RDR2_RECORD_SNAPSHOTS": "1", "RDR2_SNAPSHOT_DB": str(db),
                     "RDR2_ENABLE_MCP_CHECKPOINTS": "1"}
            async def names(**kwargs):
                return {t.name for t in await build_server(port=8765, **kwargs).list_tools()}
            with patch.dict(os.environ, flags):
                self.assertIn("rdr2_capture_checkpoint", await names(local=True))
                for live in (False, True):
                    self.assertNotIn("rdr2_capture_checkpoint", await names(local=False, live_http=live))
            for flag in ("RDR2_RECORD_SNAPSHOTS", "RDR2_ENABLE_MCP_CHECKPOINTS"):
                with patch.dict(os.environ, {**flags, flag: "0"}):
                    self.assertNotIn("rdr2_capture_checkpoint", await names(local=True))
            self.assertFalse(db.exists())
