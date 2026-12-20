import base64
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from mcp.types import ImageContent
from PIL import Image

SERVER = Path(os.environ.get("RDR2_SMOKE_ROOT", Path(__file__).resolve().parents[1])) / "mcp_server"
sys.path.insert(0, str(SERVER))
import server
import window_capture as capture


class CaptureTests(unittest.IsolatedAsyncioTestCase):
    def test_blank_and_bounded_png(self):
        frame = Image.new("RGB", (2560, 1080))
        self.assertIsNone(capture.encode_png(frame))
        frame.paste("red", (0, 0, 440, 500))
        png = capture.encode_png(frame)
        self.assertLessEqual(len(png), capture.MAX_PNG_BYTES)
        with Image.open(BytesIO(png)) as result:
            self.assertEqual(result.size, (1280, 540))
            self.assertEqual(result.format, "PNG")

    def test_minimized_or_wrong_target_never_reaches_render(self):
        u, k, g = Mock(), Mock(), Mock()
        u.GetForegroundWindow.return_value = 11
        u.IsWindowVisible.return_value = True
        u.IsIconic.return_value = True
        with patch.object(capture.C, "WinDLL", side_effect=[u, k, g], create=True):
            with self.assertRaises(SystemExit) as error:
                capture._capture(1234)
            self.assertEqual(error.exception.code, 2)
        u.GetWindowThreadProcessId.assert_not_called()
        u.PrintWindow.assert_not_called()
        k.OpenProcess.assert_not_called()

        u.IsIconic.return_value = False
        def wrong_owner(_hwnd, out):
            out._obj.value = 9999
            return 100
        u.GetWindowThreadProcessId.side_effect = wrong_owner
        with patch.object(capture.C, "WinDLL", side_effect=[u, k, g], create=True):
            with self.assertRaises(SystemExit) as error:
                capture._capture(1234)
            self.assertEqual(error.exception.code, 2)
        u.PrintWindow.assert_not_called()
        k.OpenProcess.assert_not_called()

    def test_timeout_and_large_response_do_not_return_image(self):
        with patch.object(capture.subprocess, "CREATE_NO_WINDOW", 0, create=True), patch(
            "window_capture.subprocess.run", side_effect=[
                subprocess.TimeoutExpired("fixture", 4),
                SimpleNamespace(returncode=0, stdout=capture.PNG_SIGNATURE + bytes(capture.MAX_PNG_BYTES)),
            ]
        ):
            self.assertIsNone(capture.capture_png(1234))
            self.assertIsNone(capture.capture_png(1234))

    def test_verify_matching_nonempty_story_envelope(self):
        box = {"schema_version": 2, "producer_id": "1234-1", "sequence": 3,
               "captured_at_unix_ms": time.time_ns() // 1_000_000, "telemetry": {"player": {}}}
        with patch("window_capture.fetch_status", side_effect=[box, box, {**box, "telemetry": None}]):
            self.assertEqual(capture.story_producer(28999, 1234), "1234-1")
            self.assertIsNone(capture.story_producer(28999, 5678))
            self.assertIsNone(capture.story_producer(28999, 1234))

    async def test_opt_in_confirmation_and_wire_result(self):
        with patch.object(server.sys, "platform", "win32"), patch.dict(os.environ, {"RDR2_ENABLE_SCREENSHOTS": "0"}):
            self.assertNotIn("rdr2_screenshot", [t.name for t in await server.build_server(local=True, port=8765).list_tools()])
        with patch.object(server.sys, "platform", "win32"), patch.dict(os.environ, {"RDR2_ENABLE_SCREENSHOTS": "1"}):
            local = server.build_server(local=True, port=8765)
            offline = server.build_server(local=False, port=8765)
        self.assertEqual([t.name for t in await offline.list_tools()], ["rdr2_encyclopedia"])
        bridge = Mock(port=28999)
        bridge.find_game_process.return_value = {"pid": 1234}
        frame = Image.new("RGB", (8, 8))
        frame.putpixel((0, 0), (255, 0, 0))
        png = capture.encode_png(frame)
        with (patch.dict(sys.modules, {"local_tools": SimpleNamespace(bridge=bridge)}),
              patch("window_capture.capture_diagnostic", return_value=(png, "ok")) as capture_png,
              patch("window_capture.story_producer", side_effect=[None, "1234-1", None, "1234-1", "1234-1"])):
            refused = await local.call_tool("rdr2_screenshot", {})
            self.assertEqual(json.loads(refused[0].text)["state"], "confirmation_required")
            unverified = await local.call_tool("rdr2_screenshot", {"confirm": True})
            self.assertEqual(json.loads(unverified[0].text)["state"], "story_mode_not_verified")
            capture_png.assert_not_called()
            changed = await local.call_tool("rdr2_screenshot", {"confirm": True})
            self.assertEqual(json.loads(changed[0].text)["state"], "capture_unavailable")
            result = await local.call_tool("rdr2_screenshot", {"confirm": True})
            self.assertIsInstance(result[0], ImageContent)
            self.assertEqual(result[0].mimeType, "image/png")
            self.assertEqual(base64.b64decode(result[0].data), png)
