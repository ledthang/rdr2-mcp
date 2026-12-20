import os
from pathlib import Path
import sys
import unittest

import httpx

SERVER = Path(os.environ.get("RDR2_SMOKE_ROOT", Path(__file__).resolve().parents[1])) / "mcp_server"
sys.path.insert(0, str(SERVER))
import server


class HttpBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_auth_and_host(self):
        token = "a" * 64
        mcp = server.build_server(local=False, port=8765, host="0.0.0.0",
                                  allowed_hosts=("10.6.10.106:8765",))
        app = server.RequireLocalBearer(mcp.streamable_http_app(), token)
        payload = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                              "clientInfo": {"name": "test", "version": "1"}}}
        headers = {"Accept": "application/json, text/event-stream"}
        async with mcp.session_manager.run():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://10.6.10.106:8765") as client:
                for auth in ({}, {"Authorization": "Bearer " + "b" * 64}):
                    response = await client.post("/mcp", json=payload, headers={**headers, **auth})
                    self.assertEqual(response.status_code, 401)
                duplicate = await client.post("/mcp", json=payload, headers=[
                    *headers.items(), ("Authorization", "Bearer " + token),
                    ("Authorization", "Bearer " + token)])
                self.assertEqual(duplicate.status_code, 401)
                good = {**headers, "Authorization": "Bearer " + token}
                bad_host = await client.post("/mcp", json=payload, headers={**good, "Host": "evil.example"})
                self.assertEqual(bad_host.status_code, 421)
                response = await client.post("/mcp", json=payload, headers=good)
                self.assertEqual(response.status_code, 200)
                self.assertIn("result", response.json())
