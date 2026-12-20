import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))

from camp_upgrades import CAMP_UPGRADE_CATALOG, format_camp_upgrades


class CampUpgradeTests(unittest.TestCase):
    def test_derive_level_from_raw_not_legacy_level(self):
        raw = {"available": True, **{
            key: {"raw": 1, "level": "not-an-int"} for key in CAMP_UPGRADE_CATALOG
        }}
        raw["lodging"]["raw"] = 3
        result = format_camp_upgrades(raw)
        self.assertTrue(result["available"])
        self.assertTrue(result["fast_travel_unlocked"])
        self.assertEqual(result["total_upgrades_purchased"], 2)
        self.assertIsNone(result["donations"])
        self.assertIsNone(result["pearson_crafting"])

    def test_incomplete_observation_never_estimates_remaining_cost(self):
        raw = {"available": True, **{
            key: {"raw": 1} for key in CAMP_UPGRADE_CATALOG
        }}
        del raw["lodging"]
        result = format_camp_upgrades(raw)
        self.assertFalse(result["available"])
        self.assertNotIn("remaining_cost_dollars", result)
