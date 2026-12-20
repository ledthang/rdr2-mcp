import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from inventory_changes import InventoryChanges
from spoiler_policy import encyclopedia_lookup, trinket_reference
from camp_upgrades import format_camp_upgrades
from trinkets import format_trinkets
import server


class CompanionTests(unittest.IsolatedAsyncioTestCase):
    def test_inventory_baseline_changes_and_reset(self):
        tracker = InventoryChanges()
        h = {"state": "connected", "producer_id": "1-1", "sequence": 1, "captured_at_unix_ms": 1000}
        p = {"inventory_id": 1, "inventory": {"apple": 2, "hay": 5}}
        self.assertEqual(tracker.observe(h, p)["state"], "baseline")
        h = {**h, "sequence": 2, "captured_at_unix_ms": 1200}
        p = {**p, "inventory": {"apple": 5, "hay": 4}}
        diff = tracker.observe(h, p)
        self.assertEqual([c["delta"] for c in diff["changes"]], [3, -1])
        self.assertEqual(tracker.observe(h, p), diff)
        for override in ({"producer_id": "2-1"}, {"captured_at_unix_ms": 5000}, {"reconnected": True}):
            h = {**h, "sequence": h["sequence"] + 1, "captured_at_unix_ms": h["captured_at_unix_ms"] + 100, **override}
            self.assertEqual(tracker.observe(h, p)["state"], "baseline")
        self.assertEqual(tracker.observe(h, {**p, "inventory": {"apple": -1}})["state"], "unavailable")

    def test_spoiler_and_unavailable_counts(self):
        self.assertEqual(encyclopedia_lookup("animals", "")["state"], "chapter_required")
        self.assertNotIn("state", encyclopedia_lookup("animals", "", chapter=2))
        self.assertNotIn("state", encyclopedia_lookup("animals", "", allow_spoilers=True))
        self.assertIn("error", encyclopedia_lookup("animals", "", chapter=9))
        source = {"items": {"x": {"source": "secret", "rare_ingredients_status": {"thing": 1}}}}
        self.assertNotIn("source", trinket_reference(source)["items"]["x"])
        self.assertEqual(trinket_reference(source, allow_spoilers=True), source)
        self.assertFalse(format_camp_upgrades({"available": True})["available"])
        self.assertFalse(format_trinkets({"owned": {}, "ingredients": {}})["trinkets_available"])

    def test_spoiler_aliases_fail_closed(self):
        for category in ("legendary", "animal", "animals", "trinket", "talisman",
                         "camp", "ledger", "upgrade", "upgrades"):
            for alias in (category, category.upper(), " " + category + " "):
                with self.subTest(alias=alias):
                    for chapter in (None, 1):
                        self.assertEqual(encyclopedia_lookup(alias, "", chapter=chapter)["state"],
                                         "chapter_required")
                    self.assertNotIn("state", encyclopedia_lookup(alias, "", chapter=2))
                    self.assertNotIn("state", encyclopedia_lookup(alias, "", allow_spoilers=True))

    def test_private_http_hosts(self):
        self.assertEqual(server.private_http_hosts("127.0.0.1", [], 8765), ())
        self.assertEqual(server.private_http_hosts("0.0.0.0", ["10.6.10.106"], 8765),
                         ("10.6.10.106:8765",))
        for host, allowed in (("0.0.0.0", []), ("8.8.8.8", ["10.0.0.1"]),
                              ("0.0.0.0", ["*"]), ("0.0.0.0", ["8.8.8.8"]),
                              ("127.0.0.1", ["10.0.0.1"])):
            with self.assertRaises(ValueError):
                server.private_http_hosts(host, allowed, 8765)

    async def test_live_http_registry(self):
        with patch.object(server.sys, "platform", "win32"), patch.dict(os.environ, {
            "RDR2_ENABLE_SCREENSHOTS": "1", "RDR2_ENABLE_WAYPOINTS": "1", "RDR2_WAYPOINT_TOKEN": "a" * 64,
        }):
            off = server.build_server(local=False, port=8765)
            live = server.build_server(local=False, port=8765, live_http=True)
            capture = server.build_server(local=False, port=8765, live_http=True, http_screenshots=True)
        names = lambda tools: {t.name for t in tools}
        self.assertEqual(names(await off.list_tools()), {"rdr2_encyclopedia"})
        expected = {"rdr2_encyclopedia", "rdr2_status", "rdr2_context", "rdr2_player_state", "rdr2_horse_state",
                    "rdr2_world_info", "rdr2_challenges", "rdr2_camp_upgrades", "rdr2_trinkets",
                    "rdr2_inventory_changes", "rdr2_mission_state",
                    "rdr2_get_current_location", "rdr2_capture_location_anchor",
                    "rdr2_plan_activity", "rdr2_plan_satchel_materials"}
        self.assertEqual(names(await live.list_tools()), expected)
        self.assertEqual(names(await capture.list_tools()), expected | {"rdr2_screenshot"})

    async def test_http_waypoints_explicit_opt_in(self):
        import waypoint_control
        with patch.object(server.sys, "platform", "win32"), patch.object(waypoint_control, "token", return_value="a" * 64):
            off = server.build_server(local=False, port=8765, live_http=True)
            on = server.build_server(local=False, port=8765, live_http=True, http_waypoints=True)
            offline = server.build_server(local=False, port=8765, http_waypoints=True)
        names = lambda tools: {t.name for t in tools}
        gps = {"rdr2_waypoint_session", "rdr2_waypoint_submit", "rdr2_waypoint_status"}
        self.assertFalse(names(await off.list_tools()) & gps)
        self.assertFalse(names(await offline.list_tools()) & gps)
        self.assertEqual(names(await on.list_tools()) - names(await off.list_tools()), gps)

    def test_capture_diagnostic_worker_failures(self):
        import subprocess
        import window_capture as wc
        with patch.object(wc.subprocess, "CREATE_NO_WINDOW", 0, create=True):
            for code, reason in ((2, "foreground_or_window_invalid"), (3, "render_failed"),
                                 (4, "frame_rejected"), (1, "worker_failed")):
                with patch.object(wc.subprocess, "run", return_value=subprocess.CompletedProcess([], code, b"")):
                    self.assertEqual(wc.capture_diagnostic(123), (None, reason))
            with patch.object(wc.subprocess, "run", side_effect=subprocess.TimeoutExpired([], 4)):
                self.assertEqual(wc.capture_diagnostic(123), (None, "timeout"))
            with patch.object(wc.subprocess, "run", side_effect=OSError):
                self.assertEqual(wc.capture_diagnostic(123), (None, "worker_start_failed"))
