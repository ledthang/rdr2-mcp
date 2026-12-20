import unittest
from unittest.mock import Mock

from mcp_server.telemetry_state import VERSION, TelemetryReader


class TestTelemetryReader(unittest.TestCase):
    def setUp(self):
        self.monotonic = 100.0
        self.epoch = 1_700_000_000_000
        self.fetch = Mock()
        self.reader = TelemetryReader(self.fetch, monotonic=lambda: self.monotonic,
                                      unix_ms=lambda: self.epoch)

    def tick(self, ms):
        self.monotonic += ms / 1000
        self.epoch += ms

    def sample(self, seq=1, producer="99-1234567", **changes):
        sample = {"schema_version": VERSION, "producer_id": producer, "sequence": seq,
                  "captured_at_unix_ms": self.epoch, "telemetry": {"n": seq}}
        return {**sample, **changes}

    def test_throttles_polling_and_does_not_mutate_cache(self):
        self.fetch.return_value = self.sample()
        health, body = self.reader.read()
        self.assertEqual(health["state"], "connected")
        body["n"] = -1
        self.tick(200)
        self.assertEqual(self.reader.read()[1], {"n": 1})
        self.fetch.assert_called_once()
        self.tick(60)
        self.reader.read()
        self.assertEqual(self.fetch.call_count, 2)

    def test_reports_stale_without_cached_payload(self):
        self.fetch.return_value = self.sample()
        self.reader.read()
        self.tick(2001)
        self.assertEqual(self.reader.read(), ({"state": "stale", "schema_version": VERSION,
                                               "reconnected": False}, None))

    def test_uses_monotonic_clock_when_wall_clock_does_not_advance(self):
        self.fetch.return_value = self.sample()
        self.reader.read()
        self.monotonic += 2.1
        self.assertEqual(self.reader.read()[0]["state"], "stale")

    def test_disconnect_requires_new_sample_before_reconnecting(self):
        old = self.sample(seq=10)
        self.fetch.return_value = old
        self.reader.read()
        self.tick(300)
        self.fetch.return_value = None
        self.assertEqual(self.reader.read()[0]["state"], "disconnected")
        self.tick(300)
        self.fetch.return_value = old
        self.assertEqual(self.reader.read()[0]["state"], "stale")
        self.tick(300)
        self.fetch.return_value = self.sample(seq=11)
        health, data = self.reader.read()
        self.assertTrue(health["reconnected"])
        self.assertEqual(data, {"n": 11})

    def test_restart_can_start_sequence_over(self):
        self.fetch.return_value = self.sample(seq=90)
        self.reader.read()
        self.tick(300)
        self.fetch.return_value = self.sample(seq=1, producer="98-1234568")
        health, data = self.reader.read()
        self.assertTrue(health["reconnected"])
        self.assertEqual(health["sequence"], 1)
        self.assertEqual(data, {"n": 1})

    def test_rejects_old_schema_invalid_sequence_and_old_clock(self):
        cases = [
            ({}, "incompatible"),
            (self.sample(schema_version=True), "incompatible"),
            (self.sample(sequence=True), "invalid"),
            (self.sample(captured_at_unix_ms=self.epoch + 1001), "invalid"),
            (self.sample(captured_at_unix_ms=self.epoch - 2000), "stale"),
            (self.sample(sequence=0, captured_at_unix_ms=0, telemetry=None), "starting"),
        ]
        for box, state in cases:
            with self.subTest(state=state):
                self.reader.disconnected()
                self.fetch.return_value = box
                health, data = self.reader.read()
                self.assertEqual(health["state"], state)
                self.assertIsNone(data)

    def test_unknown_story_mode_clears_live_payload(self):
        old = self.sample()
        self.fetch.return_value = old
        self.assertEqual(self.reader.read()[1], {"n": 1})
        self.tick(300)
        denial = self.sample(seq=2, telemetry=None)
        self.fetch.return_value = denial
        health, data = self.reader.read()
        self.assertEqual(health["state"], "unverified_mode")
        self.assertIsNone(data)
        self.tick(300)
        self.fetch.return_value = old
        self.assertIsNone(self.reader.read()[1])
        self.tick(300)
        self.fetch.return_value = {**denial, "telemetry": {"n": 2}}
        self.assertIsNone(self.reader.read()[1])
        self.tick(300)
        self.fetch.return_value = self.sample(seq=3)
        self.assertEqual(self.reader.read()[1], {"n": 3})

    def test_rejects_reordered_sequence_and_changed_timestamp(self):
        self.fetch.return_value = self.sample(seq=8)
        self.reader.read()
        self.tick(300)
        self.fetch.return_value = self.sample(seq=8)
        self.assertEqual(self.reader.read()[0]["state"], "invalid")
        self.tick(300)
        self.fetch.return_value = self.sample(seq=7)
        self.assertEqual(self.reader.read()[0]["state"], "invalid")
