from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from satchel_plan import RECIPES, plan


class SatchelPlanTests(unittest.TestCase):
    def test_spoiler_gate(self):
        self.assertEqual(plan("tonics", 1), {"state": "chapter_required"})
        self.assertEqual(plan("tonics", True), {"state": "chapter_required"})
        self.assertEqual(plan("legend_of_the_east", 2), {"state": "unsupported_recipe"})

    def test_unknown_count_differs_from_explicit_zero(self):
        p = plan("tonics", 2, {"Perfect Deer Pelt": 0})
        rows = {r["item"]: r for r in p["materials"]}
        self.assertEqual(rows["Perfect Deer Pelt"]["missing"], 1)
        self.assertIsNone(rows["Perfect Elk Pelt"]["missing"])
        self.assertIsNone(p["materials_sufficient"])

    def test_all_standard_recipes_and_no_inferred_unlock(self):
        for satchel in RECIPES:
            with self.subTest(satchel=satchel):
                p = plan(satchel, 2)
                counts = {r["item"]: r["required"] for r in p["materials"]}
                complete = plan(satchel, 2, counts)
                self.assertTrue(complete["materials_sufficient"])
                self.assertIsNone(complete["camp_requirement_met"])

    def test_malformed_or_duplicated_counts_rejected(self):
        for counts in ({"Perfect Deer Pelt": True}, {"Perfect Deer Pelt": -1},
                       {"Perfect Deer Pelt": 1, "perfect deer pelt": 2}, {"foreign": 1}):
            self.assertEqual(plan("tonics", 2, counts), {"state": "invalid_counts"})


class SatchelRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def test_registry_only_local_and_explicit_live(self):
        from server import build_server
        for local, live, expected in ((False, False, False), (False, True, True), (True, False, True)):
            result = await build_server(local=local, live_http=live, port=8765).list_tools()
            self.assertEqual("rdr2_plan_satchel_materials" in {t.name for t in result}, expected)
