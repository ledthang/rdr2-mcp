import unittest
from copy import deepcopy

from mcp_server.context_snapshot import build_context


def status():
    return {"running": True, "telemetry_health": {
        "state": "connected", "schema_version": 2, "asi_api_version": "2.1",
        "producer_id": "123-456", "sequence": 6, "captured_at_unix_ms": 12345,
        "age_ms": 100, "reconnected": False},
        "telemetry": {"player": {"inventory_id": 2, "inventory": {"tobacco": 3}},
                      "horse": {"active": False, "health": 0},
                      "world": {"mission_flag": False},
                      "camp_upgrades": {"available": False},
                      "challenges": {"horseman": {"rank": 0}}},
        "inventory_changes": {"state": "unavailable", "changes": []}}


class ContextTests(unittest.TestCase):
    def test_observed_partial_inactive_and_unknown(self):
        original = status()
        copy = deepcopy(original)
        result = build_context(original)
        self.assertEqual(result["source"], "live")
        self.assertEqual(result["sample"]["sequence"], 6)
        self.assertEqual(result["asi_api_version"], "2.1")
        self.assertEqual(result["sections"]["inventory"]["data"], {"tobacco": 3})
        self.assertEqual(result["capabilities"]["inventory"], "partial")
        self.assertEqual(result["sections"]["horse"]["data"], {"active": False})
        self.assertEqual(result["capabilities"]["camp_upgrades"], "unavailable")
        self.assertEqual(result["sections"]["mission"]["data"]["mission_flag"], False)
        self.assertEqual(result["sections"]["trinkets"]["state"], "unavailable")
        self.assertNotIn("inventory", result["sections"]["player"]["data"])
        self.assertEqual(original, copy)

    def test_no_stale_or_unverified_payload(self):
        for state in ("disconnected", "stale", "unverified_mode", "invalid", "incompatible"):
            with self.subTest(state=state):
                sample = status()
                sample["telemetry_health"]["state"] = state
                result = build_context(sample)
                self.assertEqual(result["source"], "unavailable")
                self.assertIsNone(result["sample"])
                self.assertTrue(all(s["data"] is None for s in result["sections"].values()))

    def test_invalid_clock_or_missing_metadata(self):
        for changes in ({"age_ms": 2000}, {"age_ms": True}, {"sequence": 0},
                        {"producer_id": "bad"}, {"captured_at_unix_ms": 0}):
            sample = status()
            sample["telemetry_health"].update(changes)
            self.assertEqual(build_context(sample)["source"], "unavailable")

    def test_story_progress_is_partial_and_never_infers_chapter(self):
        sample = status()
        sample["telemetry"]["story_progress"] = {
            "state": "partial", "required_missions_completed_raw": 0,
            "total_completion_percent_raw": 12.0, "chapter": None,
            "source": "story_pause_menu_stats",
        }
        result = build_context(sample)
        self.assertEqual(result["capabilities"]["story_progress"], "partial")
        self.assertEqual(result["sections"]["story_progress"]["data"]["required_missions_completed_raw"], 0)
        self.assertIsNone(result["sections"]["story_progress"]["data"]["chapter"])
        sample["telemetry"]["story_progress"] = None
        self.assertEqual(build_context(sample)["capabilities"]["story_progress"], "unavailable")

    def test_legacy_asi_and_empty_catalog(self):
        sample = status()
        del sample["telemetry_health"]["asi_api_version"]
        sample["telemetry"]["player"]["inventory"] = {}
        sample["telemetry"]["player"]["inventory_id"] = 0
        result = build_context(sample)
        self.assertEqual(result["source"], "live")
        self.assertIsNone(result["asi_api_version"])
        self.assertEqual(result["sections"]["inventory"]["state"], "unavailable")

    def test_native_version_is_optional_and_preserved_only_for_fresh_sample(self):
        from mcp_server.telemetry_state import TelemetryReader
        box = {"schema_version": 2, "asi_api_version": "2.1", "producer_id": "123-456",
               "sequence": 6, "captured_at_unix_ms": 12345, "telemetry": {"player": {}}}
        now = [12345]
        reader = TelemetryReader(lambda: box, monotonic=lambda: now[0] / 1000,
                                 unix_ms=lambda: now[0])
        self.assertEqual(reader.read()[0]["asi_api_version"], "2.1")
        now[0] += 2001
        self.assertNotIn("asi_api_version", reader.read()[0])

    def test_nested_cargo_and_explicit_inventory_coverage(self):
        sample = status()
        sample["telemetry"]["horse"] = {"active": True, "cargo": {"state": "partial", "slots": []}}
        sample["telemetry"]["player"]["inventory_coverage"] = {"state": "unavailable", "coverage": "catalog_only"}
        result = build_context(sample)
        self.assertEqual(result["sections"]["horse_cargo"]["state"], "partial")
        self.assertNotIn("cargo", result["sections"]["horse"]["data"])
        self.assertIsNone(result["sections"]["inventory"]["data"])


class AuxiliaryContextTests(unittest.TestCase):
    def test_configured_does_not_change_offline_sample(self):
        normal = build_context({"running": False})
        configured = build_context({"running": False}, diagnostics_registered=True,
                                   recording_configured=True)
        self.assertEqual(normal["auxiliary_capabilities"], {
            "native_diagnostics": "not_exposed",
            "live_snapshot_recording": "disabled",
            "historical_replay": "offline_cli",
        })
        self.assertEqual(configured["auxiliary_capabilities"], {
            "native_diagnostics": "registered",
            "live_snapshot_recording": "configured",
            "historical_replay": "offline_cli",
        })
        self.assertEqual(configured["source"], "unavailable")
        self.assertIsNone(configured["sample"])
        self.assertEqual(normal["sections"], configured["sections"])
