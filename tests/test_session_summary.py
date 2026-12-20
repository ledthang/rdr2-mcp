from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from session_summary import build_checkpoint, summarize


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

    def test_cargo_is_partial_and_missing_does_not_mean_item_loss(self):
        first, second = record(1), record(2)
        one = {"slot": 5, "state": "observed", "model_hash": "0x12345678",
               "carry_config_hash": "0x00000001", "skinning_quality": "high"}
        two = {"slot": 6, "state": "observed", "model_hash": "0x87654321",
               "carry_config_hash": "0x00000001", "skinning_quality": "medium"}
        def horse(row, slots):
            row["payload"]["telemetry"]["horse"] = {"active": True, "cargo": {
                "state": "partial", "coverage": "attachments_only", "slots": slots}}
        horse(first, [one, two])
        horse(second, [{"slot": 5, "state": "unavailable"}, {**two, "skinning_quality": "low"}])
        quiet = summarize(first, second)
        self.assertEqual(quiet["cargo_state"], "partial")
        self.assertEqual(quiet["warnings"], [])
        self.assertEqual([c["state"] for c in quiet["cargo_observation_changes"]],
                         ["not_observed_after", "observation_changed"])
        alerts = summarize(first, second, include_warnings=True)["warnings"]
        self.assertEqual([w["kind"] for w in alerts], ["cargo_observation_missing"])
        self.assertIn("does not establish item loss", alerts[0]["note"])
        horse(first, [one, one])
        horse(second, [two, two])
        bad = summarize(first, second, include_warnings=True)
        self.assertEqual(bad["cargo_state"], "unavailable")
        self.assertEqual(bad["cargo_observation_changes"], [])

    def test_checkpoint_is_summary_only_and_comparable(self):
        first = record(1, cash_cents=100, coords={"x": 7}, name="private payload")
        second = record(2, cash_cents=150)
        checkpoint = build_checkpoint(first, "Start of run")
        self.assertEqual(checkpoint["checkpoint"]["label"], "Start of run")
        self.assertEqual(checkpoint["payload"]["telemetry"]["player"], {"cash_cents": 100})
        comparison = summarize(checkpoint, second)
        self.assertEqual(comparison["net_changes"]["cash_cents"]["delta"], 50)
        self.assertEqual(comparison["checkpoint_labels"], {"before": "Start of run", "after": None})
        with self.assertRaises(ValueError):
            build_checkpoint(first, "/invalid/path")
        first["historical"] = False
        with self.assertRaises(ValueError):
            build_checkpoint(first, "Fresh samples are not checkpoints")
