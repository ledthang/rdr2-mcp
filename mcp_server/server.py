#!/usr/bin/env python3
"""FastMCP entry point for local RDR2 tools and authenticated HTTP tools."""

import argparse
import hmac
import ipaddress
import json
import os
import re
import sys
import threading
from typing import Literal

from pydantic import StrictBool, StrictInt

import uvicorn
from mcp.server.fastmcp import FastMCP, Image
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse


Category = Literal["satchels", "animals", "camp", "hunting"]
Challenge = Literal["all", "bandit", "explorer", "gambler", "herbalist", "horseman",
                    "master_hunter", "sharpshooter", "survivalist", "weapons_expert"]
Trinket = Literal["all", "owned", "missing", "talismans", "trinkets"]


def _text(result: dict) -> str:
    return json.dumps(result, indent=2)


def build_server(*, local: bool, port: int, live_http: bool = False, http_screenshots: bool = False,
                 host: str = "127.0.0.1", allowed_hosts: tuple[str, ...] = (), http_waypoints: bool = False,
                 http_diagnostics: bool = False) -> FastMCP:
    server = FastMCP(
        "rdr2-mcp", host=host, port=port, streamable_http_path="/mcp",
        stateless_http=True, json_response=True, max_request_body_size=16384,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=[f"127.0.0.1:{port}", *allowed_hosts],
            allowed_origins=[],
        ),
    )

    @server.tool(structured_output=False)
    def rdr2_encyclopedia(category: Category, query: str = "", chapter: int | None = None, allow_spoilers: bool = False) -> str:
        """Search the offline satchels, animals, camp or hunting reference."""
        from spoiler_policy import encyclopedia_lookup
        return _text(encyclopedia_lookup(category, query, chapter, allow_spoilers))

    if not local and not live_http:
        return server

    @server.tool(structured_output=False)
    def rdr2_plan_satchel_materials(
        satchel: Literal["tonics", "ingredients", "kit", "provisions", "materials", "valuables"],
        chapter: StrictInt,
        confirmed_counts: dict[str, StrictInt] | None = None,
        include_live_context: StrictBool = False,
    ) -> str:
        """Compare Pearson satchel materials; optionally report distinct live observations, never substitute counts."""
        from satchel_plan import plan
        result = plan(satchel, chapter, confirmed_counts)
        if include_live_context is True and result["state"] == "caller_declared_only":
            return call("rdr2_plan_satchel_live", satchel=satchel, result=result)
        return _text(result)

    call_lock = threading.Lock()
    diagnostics_registered = not local and live_http and http_diagnostics

    def call(name: str, **arguments) -> str:
        # Defer importing Win32 handlers until a local client needs them.
        from local_tools import handle_tool_call
        with call_lock:
            return _text(handle_tool_call(name, arguments))

    @server.tool(structured_output=False)
    def rdr2_status() -> str:
        """Get the game and local bridge connection status."""
        return call("rdr2_status")

    @server.tool(structured_output=False)
    def rdr2_context() -> str:
        """Get one coherent live context with sample identity and section availability."""
        return call("rdr2_context", diagnostics_registered=diagnostics_registered)

    @server.tool(structured_output=False)
    def rdr2_player_state() -> str:
        """Get the current player state."""
        return call("rdr2_player_state")

    @server.tool(structured_output=False)
    def rdr2_get_current_location(category: str = "all", radius_m: float = 20000, limit: int = 5,
                                  chapter: int | None = None, allow_spoilers: bool = False) -> str:
        """Read current native player XYZ, heading, zones, freshness and nearby static location candidates."""
        return call("rdr2_get_current_location", category=category, radius_m=radius_m, limit=limit,
                    chapter=chapter, allow_spoilers=allow_spoilers)

    @server.tool(structured_output=False)
    def rdr2_capture_location_anchor(marker_id: str, source_revision: str, map_x: float, map_y: float,
                                    standing_at: Literal["marker_center", "entrance", "other"],
                                    role: Literal["train", "holdout"] = "train", confirm: bool = False) -> str:
        """With explicit player confirmation, return one portable calibration sample. No automatic GPS or storage."""
        if confirm is not True:
            return _text({"state": "confirmation_required"})
        return call("rdr2_capture_location_anchor", marker_id=marker_id, source_revision=source_revision,
                    map_x=map_x, map_y=map_y, standing_at=standing_at, role=role, confirm=confirm)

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
    def rdr2_trinkets(filter: Trinket = "all", chapter: int | None = None, allow_spoilers: bool = False) -> str:
        """Get trinket and talisman ownership and ingredients."""
        return call("rdr2_trinkets", filter=filter, chapter=chapter, allow_spoilers=allow_spoilers)

    @server.tool(structured_output=False)
    def rdr2_inventory_changes() -> str:
        """Return observed net count changes, not confirmed pickups, for the tracked satchel catalog."""
        return call("rdr2_inventory_changes")

    @server.tool(structured_output=False)
    def rdr2_mission_state() -> str:
        """Return the advisory mission flag; title and objective are unavailable."""
        return call("rdr2_mission_state")

    if diagnostics_registered:
        from diagnostics import DiagnosticReader
        reader = DiagnosticReader()

        @server.tool(structured_output=False)
        def rdr2_diagnostics(confirm: bool = False) -> str:
            """With explicit confirmation, read a bounded opt-in native diagnostic snapshot.
            Raw values are not verified gameplay progress or item counts."""
            if confirm is not True:
                return _text({"state": "confirmation_required"})
            from local_tools import bridge
            with call_lock:
                process = bridge.find_game_process()
                return _text(reader.read(process["pid"] if process else None))

    if local or live_http:
        register_planning(server, call, permit_bookmarks=local)

    if local and os.environ.get("RDR2_ENABLE_MCP_HISTORY") == "1":
        register_history_summary(server)

    if local and os.environ.get("RDR2_ENABLE_MCP_CHECKPOINTS") == "1":
        from snapshot_store import SnapshotRecorder
        if SnapshotRecorder.from_env().store is not None:
            @server.tool(structured_output=False)
            def rdr2_capture_checkpoint(label: str, confirm: StrictBool = False) -> str:
                """Capture one accepted Story Mode sample; return its stored ID and portable label."""
                if confirm is not True:
                    return _text({"state": "confirmation_required"})
                return call("rdr2_capture_checkpoint", label=label, confirm=confirm)

    if local or (live_http and http_waypoints and sys.platform == "win32"):
        register_waypoints(server)

    if sys.platform == "win32" and os.environ.get("RDR2_ENABLE_SCREENSHOTS") == "1" and (local or http_screenshots):
        register_screenshot(server)

    return server


def register_history_summary(server: FastMCP):
    from snapshot_store import SnapshotRecorder
    from history_summary import compare_selected_history

    # Config-only: constructing the recorder does not open or create its DB.
    store = SnapshotRecorder.from_env().store
    if store is None:
        return

    @server.tool(structured_output=False)
    def rdr2_compare_history(before_id: StrictInt, after_id: StrictInt, warnings: bool = False,
                            confirm: StrictBool = False) -> str:
        """Compare two explicitly selected historical telemetry IDs. Never reads the current game or records data."""
        return _text(compare_selected_history(store, before_id, after_id,
                                              warnings=warnings, confirm=confirm))


def register_planning(server: FastMCP, call, *, permit_bookmarks: bool):
    @server.tool(structured_output=False)
    def rdr2_plan_activity(
        category: Literal["town", "landmark", "trapper", "fence", "hunting_area", "camp", "gunsmith"],
        chapter: int | None = None, radius_m: float = 5000, limit: int = 3, query: str = "",
    ) -> str:
        """Advisory nearby static references, optionally exact name or alias. No routes, guaranteed destinations or spawns."""
        return call("rdr2_plan_activity", category=category, chapter=chapter,
                    radius_m=radius_m, limit=limit, query=query)

    if permit_bookmarks and os.environ.get("RDR2_ENABLE_BOOKMARKS") == "1":
        @server.tool(structured_output=False)
        def rdr2_create_bookmark(label: str, confirm: bool = False) -> str:
            """Return a portable bookmark of the current Story Mode position. Never writes or sets GPS."""
            if confirm is not True:
                return _text({"state": "confirmation_required"})
            return call("rdr2_create_bookmark", label=label, confirm=confirm)


def register_waypoints(server: FastMCP):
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

def register_screenshot(server: FastMCP):
    @server.tool(structured_output=False)
    def rdr2_screenshot(confirm: bool = False) -> Image | str:
        """With player confirmation, return one screenshot of the foreground Story Mode game window."""
        if confirm is not True:
            return _text({"state": "confirmation_required"})
        from local_tools import bridge
        from window_capture import capture_diagnostic, story_producer
        process = bridge.find_game_process()
        if not process:
            return _text({"state": "capture_unavailable"})
        pid = process["pid"]
        producer = story_producer(bridge.port, pid)
        if producer is None:
            return _text({"state": "story_mode_not_verified"})
        png, reason = capture_diagnostic(pid)
        if png is not None and story_producer(bridge.port, pid) == producer:
            return Image(data=png, format="png")
        return _text({"state": "capture_unavailable",
                      "reason": reason if png is None else "story_producer_changed",
                      "hint": "Keep the game visible and in the foreground in Story Mode."})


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


def private_http_hosts(host, hosts, port):
    """Only explicit IPv4 private LAN addresses; no wildcard Host entries."""
    def private_ip(value):
        ip = ipaddress.IPv4Address(value)
        if not any(ip in ipaddress.IPv4Network(net) for net in
                   ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
            raise ValueError("expected an RFC1918 IPv4 address")
        return str(ip)
    if host == "127.0.0.1":
        if hosts:
            raise ValueError("additional hosts require a private bind")
        return ()
    if host != "0.0.0.0":
        private_ip(host)
    if not hosts:
        raise ValueError("private bind requires explicit --allowed-host")
    return tuple(f"{private_ip(value)}:{port}" for value in hosts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=("stdio", "streamable-http"), default="stdio")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind address; private LAN opt-in")
    parser.add_argument("--allowed-host", action="append", default=[], help="Explicit private IPv4 HTTP Host, without port")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--live-http", action="store_true", help="Opt in to read-only live telemetry over authenticated loopback HTTP")
    parser.add_argument("--http-waypoints", action="store_true", help="Allow confirmed Story Mode GPS requests over authenticated live HTTP")
    parser.add_argument("--http-screenshots", action="store_true", help="Allow confirmed game screenshots over live HTTP")
    parser.add_argument("--http-diagnostics", action="store_true",
                        help="Expose confirmed, opt-in native probe results over authenticated live HTTP")
    args = parser.parse_args()
    if args.http_diagnostics and not args.live_http:
        parser.error("--http-diagnostics requires --live-http")
    if args.http_waypoints and not args.live_http:
        parser.error("--http-waypoints requires --live-http")
    if args.http_screenshots and not args.live_http:
        parser.error("--http-screenshots requires --live-http")
    if args.live_http and (args.transport != "streamable-http" or sys.platform != "win32"):
        parser.error("--live-http requires Windows and streamable-http")
    if args.live_http and re.fullmatch(r"[0-9a-f]{64}", os.environ.get("RDR2_BRIDGE_TOKEN", "")) is None:
        parser.error("--live-http requires RDR2_BRIDGE_TOKEN")
    if args.http_waypoints:
        from waypoint_control import token as waypoint_token
        if not waypoint_token():
            parser.error("--http-waypoints requires enabled GPS and valid separate credentials")
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")
    local = args.transport == "stdio"
    try:
        allowed_hosts = private_http_hosts(args.host, args.allowed_host, args.port)
    except ValueError as exc:
        parser.error(str(exc))
    if local and args.host != "127.0.0.1":
        parser.error("--host requires streamable-http")
    if local:
        build_server(local=True, port=args.port).run(transport="stdio")
    else:
        token = os.environ.get("RDR2_MCP_HTTP_TOKEN", "")
        if re.fullmatch(r"[0-9a-f]{64}", token) is None:
            parser.error("HTTP requires RDR2_MCP_HTTP_TOKEN (64 lowercase hex characters)")
        if token in (os.environ.get("RDR2_BRIDGE_TOKEN"), os.environ.get("RDR2_WAYPOINT_TOKEN")):
            parser.error("Use distinct bearer tokens for MCP, native bridge and waypoint control")
        server = build_server(local=False, port=args.port, live_http=args.live_http, http_screenshots=args.http_screenshots, host=args.host, allowed_hosts=allowed_hosts, http_waypoints=args.http_waypoints, http_diagnostics=args.http_diagnostics)
        uvicorn.run(
            RequireLocalBearer(server.streamable_http_app(), token),
            host=args.host, port=args.port, proxy_headers=False, access_log=False,
        )


if __name__ == "__main__":
    main()
