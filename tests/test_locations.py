from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from locations import capture_anchor, current_location, nearest_locations, read_dataset, validate_dataset
from scripts.import_locations import REVISION, fit_calibration, import_dataset, source_markers


def status():
    return {
        "running": True, "telemetry_health": {
            "state": "connected", "schema_version": 2, "producer_id": "123-1",
            "sequence": 1, "captured_at_unix_ms": 1000, "age_ms": 10,
        }, "telemetry": {
            "player": {"coords": {"x": -180.0, "y": 600.0, "z": 110.0}, "heading": 88.0},
            "world": {"state_hash": "0xB32957A3", "state": "New Hanover",
                      "town": "Valentine", "town_hash": "0x1B6880B3"},
        },
    }


def source_fixture():
    coords = [(0, 0), (100, 0), (0, 100), (100, 100), (20, 30), (60, 70), (120, 80)]
    locations = [{"text": f"shop_fixture_{i}", "x": x, "y": y} for i, (x, y) in enumerate(coords)]
    groups = [{"key": "fence", "locations": locations + [
        {"text": "shop_fixture_mp", "x": 0, "y": 0}]}]
    samples = [
        {"marker_id": r["text"], "source_revision": REVISION, "map": {"x": r["x"], "y": r["y"]},
         "native": {"x": r["y"] * 3 + 20, "y": r["x"] * 4 - 70, "z": 80},
         "standing_at": "marker_center", "identity": "user_confirmed",
         "role": "train" if i < 4 else "holdout"} for i, r in enumerate(locations[:6])
    ]
    curated = [{"marker_id": locations[i]["text"], "name": f"Fixture {i}", "story_mode_confirmed": True,
                "evidence": "Synthetic fixture, not a real POI", "semantics": "point",
                "chapter_min": None, "spoiler_sensitive": False} for i in (4, 6)]
    return groups, samples, curated


class LocationsTests(unittest.TestCase):
    def test_versioned_candidates_and_filter(self):
        data = read_dataset()
        self.assertEqual(data["schema_version"], 1)
        self.assertFalse(any(item["id"] in {"panther", "beaver", "off", "clear"} for item in data["locations"]))
        rows = nearest_locations(-180, 600, category="town", limit=1, radius_m=1)
        self.assertEqual(rows[0]["name"], "Valentine")
        self.assertEqual(rows[0]["distance_m"], 0)
        self.assertTrue(rows[0]["source"]["revision"])
        self.assertIsNone(rows[0]["uncertainty_m"])
        self.assertFalse(rows[0]["gps_ready"])
        self.assertEqual(nearest_locations(0, 0, category="hunting_area"), [])
        self.assertTrue(nearest_locations(0, 0, category="hunting_area", chapter=2))
        self.assertEqual(nearest_locations(0, 0, category="hunting_area", query="beaver"), [])
        results = nearest_locations(0, 0, category="hunting_area", chapter=2, query=" BEAVER ")
        self.assertEqual([item["name"] for item in results], ["Lake Owanjila"])
        self.assertEqual(nearest_locations(0, 0, category="hunting_area", chapter=2, query="bea"), [])
        for args in ({"limit": 21}, {"limit": True}, {"radius_m": -1}, {"chapter": 9}):
            with self.assertRaises(ValueError):
                nearest_locations(0, 0, **args)

    def test_location_requires_fresh_connected_snapshot(self):
        result = current_location(status(), category="town")
        self.assertEqual(result["state"], "observed")
        self.assertEqual(result["coordinates"]["z"], 110)
        self.assertEqual(result["heading"], 88)
        self.assertEqual(result["zones"]["town_hash"], "0x1B6880B3")
        self.assertEqual(result["nearby_candidates"][0]["name"], "Valentine")
        for health in ({"state": "stale"}, {"age_ms": 2000}, {"producer_id": None}):
            value = status()
            value["telemetry_health"].update(health)
            result = current_location(value)
            self.assertEqual(result["state"], "unavailable")
            self.assertNotIn("coordinates", result)
        value = status()
        value["telemetry"]["player"]["coords"]["x"] = float("nan")
        self.assertEqual(current_location(value)["state"], "unavailable")

    def test_anchor_confirmation_and_export(self):
        args = {"marker_id": "shop_fixture_0", "source_revision": REVISION,
                "map_x": 2.0, "map_y": 4.0, "standing_at": "entrance"}
        self.assertEqual(capture_anchor({}, **args)["state"], "confirmation_required")
        sample = capture_anchor(status(), confirm=True, **args)["sample"]
        self.assertEqual(sample["native"]["z"], 110)
        self.assertEqual(sample["standing_at"], "entrance")
        self.assertEqual(sample["identity"], "user_confirmed")
        self.assertEqual(sample["telemetry_health"]["sequence"], 1)
        with self.assertRaises(ValueError):
            capture_anchor(status(), confirm=True, **{**args, "source_revision": "master"})

    def test_import_gated_notransform_then_calibrated(self):
        groups, samples, curated = source_fixture()
        data = import_dataset(groups, curated, kind="shops")
        self.assertEqual(data["locations"][0]["coordinate_state"], "map_only")
        self.assertEqual(nearest_locations(0, 0, dataset=data), [])
        data = import_dataset(groups, curated, kind="shops", samples=samples)
        estimate, outside = data["locations"]
        self.assertEqual(estimate["coordinate_state"], "calibrated_estimate")
        self.assertEqual(estimate["coordinates"], {"x": 110.0, "y": 10.0, "z": None})
        self.assertEqual(outside["coordinate_state"], "map_only")
        self.assertFalse(nearest_locations(110, 10, dataset=data)[0]["gps_ready"])
        self.assertNotIn("shop_fixture_mp", source_markers(groups, "shops"))
        with self.assertRaises(ValueError):
            import_dataset(groups, [{**curated[0], "story_mode_confirmed": False}], kind="shops")

    def test_bad_holdouts_and_duplicate_controls(self):
        groups, samples, _ = source_fixture()
        markers = source_markers(groups, "shops")
        for mutate in (
            lambda s: s[-1]["native"].update(x=9999),
            lambda s: s[-1].update(role="train"),
            lambda s: s[-1].update(marker_id=s[0]["marker_id"]),
            lambda s: s[-1].update(standing_at="entrance"),
            lambda s: s[-1]["map"].update(x=999),
        ):
            bad = deepcopy(samples)
            mutate(bad)
            with self.assertRaises(ValueError):
                fit_calibration(bad, markers, REVISION)

    def test_dataset_rejects_unverified_z_duplicate(self):
        data = read_dataset()
        data["locations"][0]["coordinates"]["z"] = 100
        with self.assertRaises(ValueError):
            validate_dataset(data)
        data = read_dataset()
        data["locations"].append(data["locations"][0])
        with self.assertRaises(ValueError):
            validate_dataset(data)


if __name__ == "__main__":
    unittest.main()
