import os
import unittest
from unittest.mock import patch

from mcp_server.telemetry_http import MAX_RESPONSE_BYTES, fetch_status


class TelemetryHttpTests(unittest.TestCase):
    def setUp(self):
        self.token = "a" * 64
        cfg = patch.dict(os.environ, {"RDR2_BRIDGE_TOKEN": self.token})
        cfg.start()
        self.addCleanup(cfg.stop)
        mocked = patch("mcp_server.telemetry_http.http.client.HTTPConnection")
        self.connection = mocked.start()
        self.addCleanup(mocked.stop)
        self.client = self.connection.return_value
        self.response = self.client.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.response.chunked = False
        self.response.getheader.side_effect = {
            "Content-Type": "application/json",
            "Content-Length": "2",
        }.get
        self.response.read.return_value = b"{}"

    def test_authenticated_request_is_loopback_only(self):
        self.assertEqual(fetch_status(28999), {})
        self.connection.assert_called_once_with("127.0.0.1", 28999, timeout=0.5)
        self.client.request.assert_called_once_with(
            "GET", "/status", headers={"Authorization": "Bearer " + self.token}
        )
        self.client.close.assert_called_once()

    def test_missing_token_never_connects(self):
        with patch.dict(os.environ, {"RDR2_BRIDGE_TOKEN": ""}):
            self.assertIsNone(fetch_status(28999))
        self.connection.assert_not_called()

    def test_redirect_denial_and_oversize_are_not_consumed(self):
        for status, length in [(302, "2"), (403, "2"), (200, str(MAX_RESPONSE_BYTES + 1))]:
            with self.subTest(status=status, length=length):
                self.response.status = status
                self.response.getheader.side_effect = {
                    "Content-Type": "application/json", "Content-Length": length,
                }.get
                self.assertIsNone(fetch_status(28999))
        self.response.read.assert_not_called()

    def test_incomplete_response_is_rejected(self):
        self.response.read.return_value = b"{"
        self.assertIsNone(fetch_status(28999))
