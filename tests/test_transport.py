import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from starlette.testclient import TestClient

SERVER = Path(__file__).resolve().parents[1] / "mcp_server"
sys.path.insert(0, str(SERVER))
from server import RequireLocalBearer, build_server, private_http_hosts


class HttpTransportTests(unittest.TestCase):
    def test_http_fails_closed_without_token(self):
        result = subprocess.run(
            [sys.executable, str(SERVER / "server.py"), "--transport", "streamable-http"],
            env={**os.environ, "RDR2_MCP_HTTP_TOKEN": ""}, capture_output=True,
            text=True, timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("RDR2_MCP_HTTP_TOKEN", result.stderr)

    def test_bearer_negotiation_and_read_only_offline_registry(self):
        token = "a" * 64
        server = build_server(local=False, port=8765)
        app = RequireLocalBearer(server.streamable_http_app(), token)
        accept = {"Accept": "application/json, text/event-stream"}
        valid = {**accept, "Authorization": f"Bearer {token}"}
        initialize = {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                       "clientInfo": {"name": "ci", "version": "1"}},
        }
        with TestClient(app, base_url="http://127.0.0.1:8765") as client:
            self.assertEqual(client.post("/mcp", headers=accept, json=initialize).status_code, 401)
            invalid = {**accept, "Authorization": "Bearer " + "b" * 64}
            self.assertEqual(client.post("/mcp", headers=invalid, json=initialize).status_code, 401)
            with self.subTest("unexpected host"):
                wrong_host = {**valid, "Host": "example.invalid"}
                self.assertEqual(client.post("/mcp", headers=wrong_host, json=initialize).status_code, 421)
            hello = client.post("/mcp", headers=valid, json=initialize)
            self.assertEqual(hello.status_code, 200, hello.text)
            version = hello.json()["result"]["protocolVersion"]
            valid["MCP-Protocol-Version"] = version
            result = client.post("/mcp", headers=valid, json={
                "jsonrpc": "2.0", "id": 2, "method": "tools/list",
            })
            self.assertEqual([t["name"] for t in result.json()["result"]["tools"]],
                             ["rdr2_encyclopedia"])
            reply = client.post("/mcp", headers=valid, json={
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": "rdr2_encyclopedia", "arguments": {"category": "satchels"}},
            })
            self.assertTrue(json.loads(reply.json()["result"]["content"][0]["text"])["satchels"])

    def test_private_bind_policy(self):
        self.assertEqual(private_http_hosts("127.0.0.1", [], 8765), ())
        for host, allow in (
            ("127.0.0.1", ["10.2.3.4"]), ("0.0.0.0", []),
            ("10.2.3.4", []), ("8.8.8.8", ["10.2.3.4"]),
            ("10.2.3.4", ["*"]), ("10.2.3.4", ["8.8.8.8"]),
            ("10.2.3.4", ["10.2.3.4:8765"]), ("::", ["10.2.3.4"]),
        ):
            with self.subTest(host=host, allow=allow), self.assertRaises(ValueError):
                private_http_hosts(host, allow, 8765)
        self.assertEqual(private_http_hosts("0.0.0.0", ["10.2.3.4"], 8765),
                         ("10.2.3.4:8765",))

    def test_private_host_and_bearer(self):
        token = "a" * 64
        host = "10.2.3.4"
        server = build_server(local=False, port=8765, host=host,
                              allowed_hosts=private_http_hosts(host, [host], 8765))
        app = RequireLocalBearer(server.streamable_http_app(), token)
        accept = {"Accept": "application/json, text/event-stream"}
        bearer = {"Authorization": f"Bearer {token}"}
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                           "clientInfo": {"name": "private-http-ci", "version": "1"}}}
        cases = [
            ({}, 401),
            ({"Authorization": "Bearer " + "b" * 64}, 401),
            ({**bearer, "Host": "10.2.3.5:8765"}, 421),
            ({**bearer, "Host": "10.2.3.4:9000"}, 421),
            (bearer, 200),
        ]
        with TestClient(app, base_url="http://10.2.3.4:8765") as client:
            for headers, expected in cases:
                with self.subTest(expected=expected, host=headers.get("Host")):
                    response = client.post("/mcp", headers={**accept, **headers}, json=init)
                    self.assertEqual(response.status_code, expected)
