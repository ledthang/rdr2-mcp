import copy
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))

from diagnostics import DiagnosticReader, ROOTS, GOALS, ITEM_HASH, valid_diagnostics
from server import build_server, RequireLocalBearer
from starlette.testclient import TestClient


def probe(id_, hash_, inputs, result):
    return {"id": id_, "native_hash": hash_, "inputs": inputs,
            "raw_u32": int(result) if result is not None else None,
            "result": result, "valid": result is not None, "elapsed_ms": 0}


def fixture():
    probes = []
    for prefix, challenge_hash, goal_hash in ROOTS:
        for suffix, hash_, goal, kind in GOALS:
            inputs = {"challenge_hash": challenge_hash}
            if goal:
                inputs["goal_hash"] = goal_hash
            probes.append(probe(f"{prefix}.{suffix}", hash_, inputs, False if kind == "bool" else 0))
    probes.append(probe("inventory.id", "0x13D234A2A3F66E63", {"ped": 42}, 1))
    probes.append(probe("indian_tobacco.count", "0xE787F05DFC977BDE",
                        {"inventory_id": 1, "item_hash": ITEM_HASH, "p2": False}, 3))
    return {"diagnostics_schema_version": 1, "game_build": "1.0.1491.50", "probes": probes}


def envelope(data, *, age=0, producer="42-1"):
    return {"schema_version": 2, "producer_id": producer, "sequence": 1,
            "captured_at_unix_ms": time.time_ns() // 1_000_000 - age, "telemetry": data}


class DiagnosticsTests(unittest.TestCase):
    def test_fixture_and_invalid_fields(self):
        data = fixture()
        self.assertTrue(valid_diagnostics(data))
        for corrupt in (
            lambda d: d.update(secret="secret"),
            lambda d: d.update(game_build="C:/private/path"),
            lambda d: d["probes"][0].update(result=True),
            lambda d: d["probes"][0].update(native_hash="0x0"),
            lambda d: d["probes"][0].update(inputs={"challenge_hash": "secret"}),
            lambda d: d["probes"].append(d["probes"][0]),
            lambda d: d["probes"][11]["inputs"].update(p2=0),
        ):
            malformed = copy.deepcopy(data)
            corrupt(malformed)
            self.assertFalse(valid_diagnostics(malformed))

    def test_null_result_distinct_from_zero(self):
        data = fixture()
        data["probes"][0].update(raw_u32=4294967295, result=None, valid=False)
        data["probes"][3].update(raw_u32=2, result=None, valid=False)
        data["probes"][10].update(raw_u32=None, result=None, valid=False)
        data["probes"][11].update(raw_u32=None, result=None, valid=False)
        data["probes"][11]["inputs"]["inventory_id"] = None
        self.assertTrue(valid_diagnostics(data))
        data["probes"][11].update(raw_u32=0, result=0, valid=True)
        self.assertFalse(valid_diagnostics(data))

    def test_fresh_verified_process_only(self):
        for box, pid, expected in (
            (envelope(fixture()), 42, "observed"),
            (envelope(fixture()), None, "unavailable"),
            (envelope(fixture(), producer="43-1"), 42, "unavailable"),
            (envelope(fixture(), age=10000), 42, "unavailable"),
            (envelope(None), 42, "unavailable"),
            (envelope({"secret": "secret"}), 42, "invalid_diagnostics"),
            (None, 42, "unavailable"),
        ):
            with self.subTest(expected=expected, pid=pid):
                result = DiagnosticReader(lambda: box).read(pid)
                self.assertEqual(result["state"], expected)
                if expected != "observed":
                    self.assertNotIn("diagnostics", result)


class DiagnosticRegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_tool_opt_in(self):
        for local, live, opt, expected in (
            (False, False, True, False),
            (True, False, True, False),
            (False, True, False, False),
            (False, True, True, True),
        ):
            server = build_server(local=local, port=8765, live_http=live, http_diagnostics=opt)
            self.assertEqual("rdr2_diagnostics" in {t.name for t in await server.list_tools()}, expected)


class DiagnosticAuthenticationTests(unittest.TestCase):
    def test_http_auth_gate_and_confirmation(self):
        token = "a" * 64
        server = build_server(local=False, port=8765, live_http=True, http_diagnostics=True)
        app = RequireLocalBearer(server.streamable_http_app(), token)
        base_headers = {"Accept": "application/json, text/event-stream"}
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                           "clientInfo": {"name": "test", "version": "1"}}}
        with TestClient(app, base_url="http://127.0.0.1:8765") as client:
            self.assertEqual(client.post("/mcp", headers=base_headers, json=init).status_code, 401)
            headers = {**base_headers, "Authorization": "Bearer " + token}
            response = client.post("/mcp", headers=headers, json=init)
            self.assertEqual(response.status_code, 200)
            headers["MCP-Protocol-Version"] = response.json()["result"]["protocolVersion"]
            with patch("diagnostics.DiagnosticReader.read") as read:
                reply = client.post("/mcp", headers=headers, json={
                    "jsonrpc": "2.0", "id": 2, "method": "tools/call",
                    "params": {"name": "rdr2_diagnostics", "arguments": {}},
                })
                self.assertEqual(reply.status_code, 200)
                self.assertIn("confirmation_required", reply.json()["result"]["content"][0]["text"])
                read.assert_not_called()
