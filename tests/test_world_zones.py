import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from world_zones import resolve_world_zones


class WorldZonesTests(unittest.TestCase):
    def test_heartlands_infers_but_native_wins(self):
        inferred = resolve_world_zones({"district_hash": "0x07D4FF5F", "state_hash": "0x00000000"})
        self.assertEqual((inferred["state"], inferred["state_source"]),
                         ("New Hanover", "district_inferred"))
        native = resolve_world_zones({"district_hash": "0x07D4FF5F", "state_hash": "0x00A55D60"})
        self.assertEqual((native["state"], native["state_source"]), ("Lemoyne", "native"))

    def test_zero_town_requires_read_marker(self):
        for value, status in ((None, "unavailable"), (False, "unavailable"), (True, "outside_town_zone")):
            self.assertEqual(resolve_world_zones({"town_hash": "0x0", "town_zone_read": value})["town_status"], status)
        self.assertEqual(resolve_world_zones({"town_hash": True, "town_zone_read": True})["town_status"], "unavailable")

    def test_known_and_unknown_town_names(self):
        for zone, name, status in ((0x1B6880B3, "Valentine", "matched"),
                                   (0x12345678, "0x12345678", "unmapped")):
            zones = resolve_world_zones({"town_hash": zone})
            self.assertEqual((zones["town"], zones["town_status"]), (name, status))
            self.assertIsNone(zones["state"])
