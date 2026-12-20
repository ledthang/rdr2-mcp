import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import unittest
from zipfile import ZipFile

from scripts.package_windows import ARCHIVE, package


ROOT = Path(__file__).resolve().parents[1]


class SmokeTests(unittest.TestCase):
    def test_stdio_handshake_and_offline_tool(self):
        server = Path(os.environ.get("RDR2_SMOKE_ROOT", ROOT)) / "mcp_server" / "server.py"

        async def run():
            params = StdioServerParameters(command=sys.executable, args=[str(server)])
            with anyio.fail_after(15):
                async with stdio_client(params) as (read, write):
                    async with ClientSession(read, write) as session:
                        hello = await session.initialize()
                        self.assertEqual(hello.serverInfo.name, "rdr2-mcp")
                        listing = await session.list_tools()
                        tools = {tool.name: tool for tool in listing.tools}
                        self.assertIn("rdr2_player_state", tools)
                        self.assertIn("rdr2_context", tools)
                        self.assertNotIn("rdr2_send_input", tools)
                        self.assertNotIn("rdr2_set_waypoint", tools)
                        result = await session.call_tool("rdr2_encyclopedia", {"category": "satchels"})
                        self.assertFalse(result.isError)
                        self.assertTrue(json.loads(result.content[0].text)["satchels"])

        anyio.run(run)

    def test_archive_ignores_mtime_and_private_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            server = root / "mcp_server"
            server.mkdir()
            (server / "data").mkdir()
            (root / "docs").mkdir()
            asi = root / "RDR2_MCP_Bridge.asi"
            for p in (asi, root / "LICENSE", root / "README.md", root / "docs/RUNBOOK.md",
                      root / "docs/RDR2-HASHDATABASE-LICENSE.txt",
                      server / "server.py", server / "requirements.txt"):
                p.write_bytes(b"fixture")
            (server / ".env").write_text("synthetic")
            (server / "data/satchels.v1.json").write_text("dataset")
            (server / "data/horses.v1.json").write_text("horse dataset")
            (server / "data/snapshot.json").write_text("private fixture")
            (server / "data/runtime.sqlite").write_text("private database")
            first = package(root, asi, root / "first")
            os.utime(asi, (1234567890, 1234567890))
            second = package(root, asi, root / "second")
            self.assertEqual(first.read_bytes(), second.read_bytes())
            digest = hashlib.sha256(first.read_bytes()).hexdigest()
            self.assertEqual((first.parent / "SHA256SUMS.txt").read_bytes(),
                             f"{digest}  {ARCHIVE}\n".encode())
            with ZipFile(first) as archive:
                self.assertEqual(archive.namelist(), [
                    "LICENSE", "RDR2_MCP_Bridge.asi", "README.md",
                    "docs/RDR2-HASHDATABASE-LICENSE.txt", "docs/RUNBOOK.md",
                    "mcp_server/data/horses.v1.json", "mcp_server/data/satchels.v1.json",
                    "mcp_server/requirements.txt", "mcp_server/server.py",
                ])


if __name__ == "__main__":
    unittest.main()
