#!/usr/bin/env python3
"""FastMCP entry point for local RDR2 tools and isolated offline HTTP tools."""

import argparse
import hmac
import json
import os
import re
import sys
from typing import Literal

import uvicorn
from mcp.server.fastmcp import FastMCP, Image
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse

from encyclopedia import query_encyclopedia

Category = Literal["satchels", "animals", "camp", "hunting"]
Challenge = Literal["all", "bandit", "explorer", "gambler", "herbalist", "horseman",
                    "master_hunter", "sharpshooter", "survivalist", "weapons_expert"]
Trinket = Literal["all", "owned", "missing", "talismans", "trinkets"]


def _text(result: dict) -> str:
    return json.dumps(result, indent=2)


def build_server(*, local: bool, port: int, live_http: bool = False) -> FastMCP:
    server = FastMCP(
        "rdr2-mcp", host="127.0.0.1", port=port, streamable_http_path="/mcp",
        stateless_http=True, json_response=True, max_request_body_size=16384,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=[f"127.0.0.1:{port}"],
            allowed_origins=[],
        ),
    )

    @server.tool(structured_output=False)
    def rdr2_encyclopedia(category: Category, query: str = "") -> str:
        """Search the offline satchels, animals, camp or hunting reference."""
        return _text(query_encyclopedia(category, query))

    if not local and not live_http:
        return server

    def call(name: str, **arguments) -> str:
        # Defer importing Win32 handlers until a local client needs them.
        from local_tools import handle_tool_call
        return _text(handle_tool_call(name, arguments))

    @server.tool(structured_output=False)
    def rdr2_status() -> str:
        """Get the game and local bridge connection status."""
        return call("rdr2_status")

    @server.tool(structured_output=False)
    def rdr2_player_state() -> str:
        """Get the current player state."""
        return call("rdr2_player_state")

    @server.tool(structured_output=False)
    def rdr2_horse_state() -> str:
        """Get active horse telemetry."""
        return call("rdr2_horse_state")

    @server.tool(structured_output=False)
    def rdr2_world_info() -> str:
        """Get world, clock and environment telemetry."""
        return call("rdr2_world_info")

    @server.tool(structured_output=False)
    def rdr2_challenges(category: Challenge = "all") -> str:
        """Get Story Mode challenge progress."""
        return call("rdr2_challenges", category=category)

    @server.tool(structured_output=False)
    def rdr2_camp_upgrades() -> str:
        """Get the current Story Mode camp ledger upgrades."""
        return call("rdr2_camp_upgrades")

    @server.tool(structured_output=False)
    def rdr2_trinkets(filter: Trinket = "all") -> str:
        """Get trinket and talisman ownership and ingredients."""
        return call("rdr2_trinkets", filter=filter)

    if not local:
        return server

    from waypoint_control import exchange, token as waypoint_token

    if waypoint_token():
        def waypoint_exchange(op: int, **kwargs) -> str:
            from local_tools import bridge
            process = bridge.find_game_process()
            return _text(exchange(process["pid"] if process else None, op, **kwargs))

        @server.tool(structured_output=False)
        def rdr2_waypoint_session() -> str:
            """Get the session epoch and last request ID for opt-in Story Mode GPS routes."""
            return waypoint_exchange(0)

        @server.tool(structured_output=False)
        def rdr2_waypoint_submit(epoch: str, request_id: int, x: float, y: float,
                                 z: float, confirm: bool = False) -> str:
            """With player confirmation, request a Story Mode GPS route to x,y,z, not a map pin.
            Use an ID above last_id; never replay ambiguous results. Query status instead.
            """
            if confirm is not True:
                return _text({"state": "confirmation_required"})
            return waypoint_exchange(1, epoch=epoch, request_id=request_id, xyz=(x, y, z))

        @server.tool(structured_output=False)
        def rdr2_waypoint_status(epoch: str, request_id: int) -> str:
            """Poll the latest route request; dispatched does not confirm the map effect."""
            return waypoint_exchange(2, epoch=epoch, request_id=request_id)

    if sys.platform == "win32" and os.environ.get("RDR2_ENABLE_SCREENSHOTS") == "1":
        @server.tool(structured_output=False)
        def rdr2_screenshot(confirm: bool = False) -> Image | str:
            """With player confirmation, return one screenshot of the foreground Story Mode game window."""
            if confirm is not True:
                return _text({"state": "confirmation_required"})
            from local_tools import bridge
            from window_capture import capture_png, story_producer
            process = bridge.find_game_process()
            if not process:
                return _text({"state": "capture_unavailable"})
            pid = process["pid"]
            producer = story_producer(bridge.port, pid)
            if producer is None:
                return _text({"state": "story_mode_not_verified"})
            png = capture_png(pid)
            if png is not None and story_producer(bridge.port, pid) == producer:
                return Image(data=png, format="png")
            return _text({"state": "capture_unavailable",
                          "hint": "Keep the game visible and in the foreground in Story Mode."})
    return server


class RequireLocalBearer:
    def __init__(self, app, token: str):
        self.app = app
        self.expected = b"Bearer " + token.encode("ascii")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            auth = [v for k, v in scope.get("headers", []) if k == b"authorization"]
            if (len(auth) != 1 or len(auth[0]) != len(self.expected)
                    or not hmac.compare_digest(auth[0], self.expected)):
                response = JSONResponse(
                    {"error": "Authentication required"}, status_code=401,
                    headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=("stdio", "streamable-http"), default="stdio")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--live-http", action="store_true", help="Opt in to read-only live telemetry over authenticated loopback HTTP")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")
    local = args.transport == "stdio"
    if local:
        build_server(local=True, port=args.port).run(transport="stdio")
    else:
        token = os.environ.get("RDR2_MCP_HTTP_TOKEN", "")
        if re.fullmatch(r"[0-9a-f]{64}", token) is None:
            parser.error("HTTP requires RDR2_MCP_HTTP_TOKEN (64 lowercase hex characters)")
        if token == os.environ.get("RDR2_BRIDGE_TOKEN"):
            parser.error("Use different bearer tokens for the MCP server and native bridge")
        server = build_server(local=False, port=args.port, live_http=args.live_http)
        uvicorn.run(
            RequireLocalBearer(server.streamable_http_app(), token),
            host="127.0.0.1", port=args.port, proxy_headers=False, access_log=False,
        )


if __name__ == "__main__":
    main()
