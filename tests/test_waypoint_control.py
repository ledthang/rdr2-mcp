import os
import pathlib
import socket
import struct
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "mcp_server"))
import waypoint_control as wp


class WaypointControlTests(unittest.TestCase):
    secret = "a" * 64
    epoch = "0000000000000001"

    def test_control_is_absent_from_http_and_disabled_stdio(self):
        import asyncio
        from server import build_server

        def names(local):
            return [t.name for t in asyncio.run(build_server(local=local, port=8765).list_tools())]

        with patch.object(wp, "token", return_value=None):
            self.assertFalse(any("waypoint" in name for name in names(True)))
        with patch.object(wp, "token", return_value=self.secret):
            self.assertEqual(names(False), ["rdr2_encyclopedia"])
            self.assertEqual([name for name in names(True) if "waypoint" in name],
                             ["rdr2_waypoint_session", "rdr2_waypoint_submit",
                              "rdr2_waypoint_status"])

    def test_frame_layout_and_bounds(self):
        raw = wp.encode(1, self.secret, self.epoch, 5, (1, -1, 0))
        self.assertEqual(len(raw), 97)
        self.assertEqual(struct.unpack("<4sB64sQQiii", raw),
                         (b"RWP1", 1, b"a" * 64, 1, 5, 100, -100, 0))
        with self.assertRaises(ValueError):
            wp.encode(1, self.secret, self.epoch, 5, (0, 0, float("inf")))
        with self.assertRaises(ValueError):
            wp.encode(1, self.secret, self.epoch, wp.MAX_ID + 1, (0, 0, 0))

    def test_pid_check_requires_matching_connected_tuple(self):
        row = wp.ROW.pack(5, wp.LOOPBACK, socket.htons(wp.PORT), wp.LOOPBACK,
                          socket.htons(49000), 95)
        data = struct.pack("<I", 1) + row
        self.assertTrue(wp.owned_tcp_row(data, 49000, 95))
        self.assertFalse(wp.owned_tcp_row(data, 49000, 96))
        self.assertFalse(wp.owned_tcp_row(data, 49001, 95))
        self.assertFalse(wp.owned_tcp_row(data[:-1], 49000, 95))

    @unittest.skipUnless(os.name == "nt", "Windows TCP ownership API")
    def test_windows_live_tcp_table_matches_both_ends_and_owner(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            port = listener.getsockname()[1]
            with socket.create_connection(("127.0.0.1", port)) as client:
                remote, _ = listener.accept()
                with remote, patch.object(wp, "PORT", port):
                    self.assertTrue(wp.socket_owned_by_game(client, os.getpid()))
                    self.assertFalse(wp.socket_owned_by_game(client, 0))

    def test_no_secret_is_sent_if_peer_is_not_game(self):
        with patch.object(wp, "token", return_value=self.secret), \
             patch.object(wp.socket, "create_connection") as connect, \
             patch.object(wp, "socket_owned_by_game", return_value=False):
            self.assertEqual(wp.exchange(95, 0)["state"], "unavailable")
            connect.return_value.__enter__.return_value.sendall.assert_not_called()

    def test_lost_submission_reports_unconfirmed_without_retry(self):
        with patch.object(wp, "token", return_value=self.secret), \
             patch.object(wp.socket, "create_connection") as connect, \
             patch.object(wp, "socket_owned_by_game", return_value=True):
            peer = MagicMock()
            peer.recv.return_value = b""
            connect.return_value.__enter__.return_value = peer
            answer = wp.exchange(95, 1, self.epoch, 5, (0, 0, 0))
            self.assertEqual(answer["state"], "unconfirmed")
            self.assertEqual(answer["request_id"], 5)
            peer.sendall.assert_called_once()
            connect.assert_called_once()


if __name__ == "__main__":
    unittest.main()
