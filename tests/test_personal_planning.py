from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from personal_planning import create_bookmark, plan_activity


def status(age=25):
    return {"running": True, "telemetry_health": {"state": "connected", "schema_version": 2,
                 "producer_id": "10-10000", "sequence": 1, "captured_at_unix_ms": 10000, "age_ms": age},
            "telemetry": {"player": {"coords": {"x": 1, "y": 2, "z": 3}}}}


class PlanningTests(unittest.TestCase):
    def test_stale_does_not_plan_or_bookmark(self):
        self.assertEqual(plan_activity(status(2000), category="town")["state"], "unavailable")
        self.assertEqual(create_bookmark(status(2000), label="Test", confirm=True)["state"], "unavailable")

    def test_hints_never_ask_for_spoilers_and_omit_coordinates(self):
        candidate = {"name": "Sample", "distance_m": 120, "coordinate_state": "legacy_unverified",
                     "coordinates": {"x": 100, "y": 100}, "gps_ready": True}
        with patch("locations.nearest_locations", return_value=[candidate]) as nearest:
            result = plan_activity(status(), category="town", chapter=2)
        self.assertEqual(result["state"], "advisory_only")
        self.assertFalse(nearest.call_args.kwargs["allow_spoilers"])
        self.assertFalse(result["candidates"][0]["gps_ready"])
        self.assertNotIn("coordinates", result["candidates"][0])
        self.assertEqual(plan_activity(status(), category="town", radius_m=float("inf"))["state"], "invalid_options")

    def test_shop_and_camp_queries_remain_advisory_and_chapter_safe(self):
        result = plan_activity(status(), category="gunsmith", query="Rhodes Gunsmith")
        self.assertEqual(result["state"], "advisory_only")
        candidate = result["candidates"][0]
        self.assertEqual(candidate["dataset_id"], "legacy-v1")
        self.assertEqual(candidate["coordinate_state"], "legacy_unverified")
        self.assertIsNone(candidate["uncertainty_m"])
        self.assertFalse(candidate["gps_ready"])
        self.assertNotIn("coordinates", candidate)
        self.assertEqual(plan_activity(status(), category="camp")["state"], "no_reference_in_range")
        self.assertEqual(plan_activity(status(), category="camp", chapter=2)["state"], "advisory_only")
        self.assertEqual(plan_activity(status(), category="hunting_area", query="panther")["state"], "no_reference_in_range")
        self.assertEqual(plan_activity(status(), category="hunting_area", chapter=2, query="PANTHER")["state"], "advisory_only")

    def test_bookmark_requires_confirmation_and_is_not_persisted(self):
        self.assertEqual(create_bookmark(status(), label="My Spot")["state"], "confirmation_required")
        self.assertEqual(create_bookmark(status(), label="bad\nname", confirm=True)["state"], "invalid_label")
        data = create_bookmark(status(), label="My Spot", confirm=True)
        self.assertFalse(data["saved"])
        self.assertFalse(data["gps_ready"])
        self.assertEqual(data["bookmark"]["coordinates"], {"x": 1, "y": 2, "z": 3})


class PlanningRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def test_live_planning_preserves_offline_and_bookmark_gates(self):
        import os
        from server import build_server
        async def names(**kwargs):
            return {tool.name for tool in await build_server(port=8765, **kwargs).list_tools()}
        with patch.dict(os.environ, {"RDR2_ENABLE_BOOKMARKS": "0"}):
            local = await names(local=True)
            self.assertIn("rdr2_plan_activity", local)
            self.assertNotIn("rdr2_create_bookmark", local)
        with patch.dict(os.environ, {"RDR2_ENABLE_BOOKMARKS": "1"}):
            self.assertIn("rdr2_create_bookmark", await names(local=True))
            self.assertFalse({"rdr2_plan_activity", "rdr2_create_bookmark"}
                             & await names(local=False, live_http=False))
            live = await names(local=False, live_http=True)
            self.assertIn("rdr2_plan_activity", live)
            self.assertNotIn("rdr2_create_bookmark", live)
