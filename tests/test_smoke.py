import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from scripts.package_windows import ARCHIVE, package


ROOT = Path(__file__).resolve().parents[1]


class SmokeTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "bridge requires Windows")
    def test_stdio_handshake_and_offline_tool(self):
        server = Path(os.environ.get("RDR2_SMOKE_ROOT", ROOT)) / "mcp_server" / "server.py"
        messages = [
            {"id": 1, "method": "initialize", "params": {
                "protocolVersion": "2024-11-05", "capabilities": {},
                "clientInfo": {"name": "rdr2-ci", "version": "1"},
            }},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/list"},
            {"id": 3, "method": "tools/call", "params": {
                "name": "rdr2_encyclopedia", "arguments": {"category": "satchels"},
            }},
        ]
        result = subprocess.run(
            [sys.executable, str(server)], timeout=15,
            input="".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages),
            text=True, encoding="utf-8", capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        replies = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([reply["id"] for reply in replies], [1, 2, 3])
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "rdr2-mcp")
        self.assertIn("rdr2_encyclopedia", {t["name"] for t in replies[1]["result"]["tools"]})
        response = replies[2]["result"]["content"][0]
        self.assertEqual(response["type"], "text")
        self.assertTrue(json.loads(response["text"])["satchels"])

    def test_archive_ignores_mtime_and_private_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            server = root / "mcp_server"
            server.mkdir()
            asi = root / "RDR2_MCP_Bridge.asi"
            for p in (asi, root / "LICENSE", root / "README.md",
                      server / "server.py", server / "requirements.txt"):
                p.write_bytes(b"fixture")
            (server / ".env").write_text("synthetic")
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
                    "mcp_server/requirements.txt", "mcp_server/server.py",
                ])


if __name__ == "__main__":
    unittest.main()
