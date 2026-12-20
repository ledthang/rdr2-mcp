from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from session_summary import summarize


def record(seq, **player):
    return {"format_version": 1, "historical": True, "kind": "telemetry", "payload": {
        "schema_version": 2, "producer_id": "42-1700000000000", "sequence": seq,
        "captured_at_unix_ms": 1700000000000 + 100 * seq, "telemetry": {"player": player},
    }}


class SessionSummaryTests(unittest.TestCase):
    def test_net_change_and_opt_in_warnings(self):
        old = record(1, cash_cents=100, bounty_raw=5, stamina_core=100)
        new = record(3, cash_cents=200, bounty_raw=7, stamina_core=20, health_core=0)
        quiet = summarize(old, new)
        self.assertTrue(quiet["historical"])
        self.assertEqual(quiet["elapsed_ms"], 200)
        self.assertEqual(quiet["net_changes"]["cash_cents"]["delta"], 100)
        self.assertEqual(quiet["warnings"], [])
        warned = summarize(old, new, include_warnings=True)
        self.assertEqual([w["kind"] for w in warned["warnings"]],
                         ["low_observed_core", "bounty_raw_increased"])
        self.assertEqual(warned["cargo_state"], "unavailable")

    def test_incomplete_and_malformed_values_are_not_zero(self):
        result = summarize(record(1, cash_cents=5, stamina_core=True),
                           record(2, stamina_core=101))
        self.assertIsNone(result["net_changes"]["cash_cents"]["delta"])
        self.assertIsNone(result["net_changes"]["stamina_core"]["before"])
        self.assertIsNone(result["net_changes"]["stamina_core"]["after"])

    def test_rejects_wrong_order_and_other_producer(self):
        first, second = record(1), record(2)
        with self.assertRaises(ValueError):
            summarize(second, first)
        second["payload"]["producer_id"] = "new"
        with self.assertRaises(ValueError):
            summarize(first, second)
        first["historical"] = False
        with self.assertRaises(ValueError):
            summarize(first, record(2))
