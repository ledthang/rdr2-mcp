import unittest
from mcp_server.context_snapshot import build_context


class CompendiumContextTests(unittest.TestCase):
    def test_discovery_counts_only_when_live(self):
        partial = {"state": "partial", "coverage": "category_discovery_counts",
                   "categories": {
                       "animals": {"discovered": 0, "story_completion_goal": 50},
                       "gangs": {"discovered": None, "story_completion_goal": None},
                   }}
        status = {"running": True, "telemetry_health": {
            "state": "connected", "schema_version": 2, "producer_id": "123-456",
            "sequence": 1, "captured_at_unix_ms": 12345, "age_ms": 100,
        }, "telemetry": {"compendium": partial}}
        context = build_context(status)
        self.assertEqual(context["sections"]["compendium"], {"state": "partial", "data": partial})
        status["telemetry_health"]["state"] = "unverified_mode"
        self.assertEqual(build_context(status)["sections"]["compendium"],
                         {"state": "unavailable", "data": None})

    def test_disabled_or_unsupported_stays_unknown(self):
        status = {"running": True, "telemetry_health": {
            "state": "connected", "schema_version": 2, "producer_id": "123-456",
            "sequence": 1, "captured_at_unix_ms": 12345, "age_ms": 100,
        }, "telemetry": {}}
        self.assertEqual(build_context(status)["capabilities"]["compendium"], "unavailable")
        status["telemetry"]["compendium"] = {"state": "unavailable"}
        self.assertEqual(build_context(status)["capabilities"]["compendium"], "unavailable")
