import unittest

from mcp_server.weather import describe_weather, describe_status_effects


class WeatherTests(unittest.TestCase):
    def test_known_weather_endpoints_and_transition(self):
        result = describe_weather({"from_hash": "0x614A1F91",
                                   "to_hash": "0x54A69840", "blend_to": 0.4})
        self.assertEqual(result, {"state": "observed", "from_name": "SUNNY",
                                  "to_name": "RAIN", "blend_to": 0.4})

    def test_unknown_hash_is_not_guessed(self):
        result = describe_weather({"from_hash": "0x00000001",
                                   "to_hash": "0xEFB6EFF6", "blend_to": 1.0})
        self.assertEqual(result["state"], "partial")
        self.assertIsNone(result["from_name"])
        self.assertEqual(result["to_name"], "SNOW")

    def test_legacy_and_malformed_weather(self):
        raw = {"from_hash": "0x614A1F91", "to_hash": "0x54A69840", "blend_to": 0.0}
        for changes in ({"blend_to": True}, {"blend_to": float("nan")},
                        {"blend_to": float("inf")}, {"blend_to": -1},
                        {"from_hash": "0x00000000"}, {"to_hash": 0x54A69840}):
            self.assertEqual(describe_weather({**raw, **changes}), {"state": "unavailable"})
        self.assertEqual(describe_weather(None), {"state": "unavailable"})

    def test_unknown_status_is_not_false(self):
        self.assertEqual(describe_status_effects({})["state"], "unavailable")
        result = describe_status_effects({"player_drunk": False, "player_on_fire": 1})
        self.assertEqual(result["state"], "partial")
        self.assertIs(result["drunk"], False)
        self.assertIsNone(result["on_fire"])
        self.assertIs(describe_status_effects({"player_on_fire": True})["on_fire"], True)
