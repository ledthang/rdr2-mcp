from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from satchel_plan import RECIPES, attach_live_context, plan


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


def live_status():
    from camp_upgrades import CAMP_UPGRADE_CATALOG
    camp = {"available": True, "layout_build": "1.0.1491.50",
            **{key: {"raw": 1} for key in CAMP_UPGRADE_CATALOG}}
    camp["provisions"]["raw"] = 3
    camp["leather_working_tools"]["raw"] = 2
    return {
        "running": True,
        "telemetry_health": {"state": "connected", "producer_id": "8-1", "sequence": 2,
                             "age_ms": 150, "captured_at_unix_ms": 1000},
        "telemetry": {
            "player": {"inventory_id": 1, "inventory": {"rabbit_pelt_perfect": 4}},
            "horse": {"active": True, "cargo": {
                "state": "partial", "coverage": "attachments_only",
                "pelt_stack": {"state": "observed", "observed_count": 3,
                               "capacity": 3, "at_capacity": True},
            }},
            "camp_upgrades": camp,
        },
    }


class SatchelLiveTests(unittest.TestCase):
    def test_live_counts_do_not_change_confirmed_requirements(self):
        value = plan("valuables", 2, {"Perfect Rabbit Pelt": 0})
        result = attach_live_context(value, "valuables", live_status())
        rows = {row["item"]: row for row in result["materials"]}
        self.assertEqual(rows["Perfect Rabbit Pelt"]["player_catalog_count"], 4)
        self.assertEqual(rows["Perfect Rabbit Pelt"]["missing"], 1)
        self.assertIsNone(rows["Perfect Beaver Pelt"]["player_catalog_count"])
        self.assertIsNone(result["materials_sufficient"])
        self.assertIsNone(result["camp_requirement_met"])
        self.assertEqual(result["live_context"]["sample"]["sequence"], 2)
        self.assertEqual(result["live_context"]["horse_cargo"]["pelt_stack_observed_count"], 3)
        self.assertTrue(result["live_context"]["horse_cargo"]["pelt_stack_at_capacity"])
        self.assertIsNone(result["live_context"]["camp_ledger"]["recipe_requirement_from_ledger"])

    def test_relevant_ledger_observation_and_build_gate(self):
        for satchel in ("tonics", "provisions"):
            with self.subTest(satchel=satchel):
                status = live_status()
                value = plan(satchel, 2)
                result = attach_live_context(value, satchel, status)
                self.assertTrue(result["live_context"]["camp_ledger"]["recipe_requirement_from_ledger"])
                self.assertIsNone(result["camp_requirement_met"])
                status["telemetry"]["camp_upgrades"]["layout_build"] = "wrong-build"
                bad = attach_live_context(value, satchel, status)
                self.assertIsNone(bad["live_context"]["camp_ledger"]["recipe_requirement_from_ledger"])

    def test_stale_and_unavailable_never_add_live_counts(self):
        s = live_status()
        s["telemetry_health"]["age_ms"] = 2000
        value = plan("valuables", 2)
        result = attach_live_context(value, "valuables", s)
        self.assertEqual(result["live_context"]["state"], "unavailable")
        self.assertEqual(result["materials"], value["materials"])
        s = live_status()
        s["telemetry"]["player"]["inventory_id"] = 0
        s["telemetry"]["horse"]["cargo"]["pelt_stack"]["at_capacity"] = False
        result = attach_live_context(value, "valuables", s)
        self.assertTrue(all(row["player_catalog_count"] is None for row in result["materials"]))
        self.assertIsNone(result["live_context"]["horse_cargo"]["pelt_stack_observed_count"])
        self.assertEqual(attach_live_context({"state": "chapter_required"}, "valuables", s),
                         {"state": "chapter_required"})

    def test_explicit_zeros_observed_but_not_credited(self):
        s = live_status()
        s["telemetry"]["player"]["inventory"]["rabbit_pelt_perfect"] = 0
        s["telemetry"]["horse"]["cargo"]["pelt_stack"].update(observed_count=0, at_capacity=False)
        result = attach_live_context(plan("valuables", 2), "valuables", s)
        rabbit = next(row for row in result["materials"] if row["item"] == "Perfect Rabbit Pelt")
        self.assertEqual(rabbit["player_catalog_count"], 0)
        self.assertIsNone(rabbit["missing"])
        self.assertEqual(result["live_context"]["horse_cargo"]["pelt_stack_observed_count"], 0)


class SatchelLiveRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def test_explicit_live_context_only_for_valid_recipe(self):
        from types import SimpleNamespace
        from unittest.mock import patch, Mock
        from server import build_server
        import json
        server = build_server(local=True, port=8765)
        handler = Mock(return_value={"state": "observed_fixture"})
        with patch.dict(sys.modules, {"local_tools": SimpleNamespace(handle_tool_call=handler)}):
            for kwargs in ({"satchel": "valuables", "chapter": 2},
                           {"satchel": "valuables", "chapter": 1, "include_live_context": True}):
                await server.call_tool("rdr2_plan_satchel_materials", kwargs)
            handler.assert_not_called()
            await server.call_tool("rdr2_plan_satchel_materials", {
                "satchel": "valuables", "chapter": 2, "include_live_context": True})
            handler.assert_called_once()
            self.assertEqual(handler.call_args.args[0], "rdr2_plan_satchel_live")
