import json
from unittest import TestCase
from unittest.mock import patch

from mcp_server import horse_catalog
from scripts.import_horse_catalog import build_catalog, joaat


class HorseCatalogTests(TestCase):
    def test_repeatable_pinned_subset_and_online_decoy(self):
        bundled = json.loads(horse_catalog.DATA.read_bytes())
        fixture = {}
        for row in bundled["rows"]:
            unsigned = joaat(row["model"])
            signed = unsigned if unsigned < 0x80000000 else unsigned - 0x100000000
            fixture[str(signed)] = row["model"]
        fixture["1496579364"] = "A_C_HORSE_ARABIAN_REDCHESTNUT"
        self.assertEqual(build_catalog(fixture), bundled)
        self.assertEqual(len(bundled["rows"]), 12)
        fixture["705691988"] = "MISMATCH"
        with self.assertRaisesRegex(ValueError, "mismatched"):
            build_catalog(fixture)

    def test_fill_known_observed_model_only(self):
        horse = {"active": True, "model_hash": "0x2a0a2eb4", "custom_name": None}
        row = next(r for r in horse_catalog.catalog().values() if r["coat"] == "Perlino")
        horse["model_hash"] = row["hash"].lower()
        horse_catalog.enrich_horse(horse)
        self.assertEqual((horse["breed"], horse["coat"]), ("Andalusian", "Perlino"))
        self.assertIsNone(horse["custom_name"])
        self.assertEqual(horse["model_catalog"]["scope"], "story_pc_2019")
        for bad in ({"active": False, "model_hash": row["hash"]},
                    {"active": True, "model_hash": f"0x{1496579364:08X}"},
                    {"active": True, "model_hash": 705691988}):
            horse_catalog.enrich_horse(bad)
            self.assertNotIn("coat", bad)
        observed = {"active": True, "model_hash": row["hash"], "coat": "Observed"}
        horse_catalog.enrich_horse(observed)
        self.assertEqual(observed["coat"], "Observed")

    def test_missing_package_data_fails_closed(self):
        horse_catalog.catalog.cache_clear()
        self.addCleanup(horse_catalog.catalog.cache_clear)
        with patch.object(horse_catalog, "DATA", horse_catalog.DATA.with_name("not-bundled.json")):
            self.assertEqual(horse_catalog.catalog(), {})
