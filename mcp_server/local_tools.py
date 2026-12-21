"""Windows-only local tool implementations; shared by stdio and opt-in live HTTP."""

import logging
from typing import Dict, Any

from bridge import RDR2Bridge
from camp_upgrades import format_camp_upgrades, CAMP_UPGRADE_CATALOG
from challenges import format_challenges, CHALLENGE_CATALOG
from spoiler_policy import trinket_reference
from trinkets import format_trinkets, TRINKETS_CATALOG

logger = logging.getLogger("rdr2-mcp")
bridge = RDR2Bridge()


def handle_tool_call(name: str, arguments: Dict[str, Any]) -> Any:
    """Execute tool and return structured content."""
    logger.info("Local tool call: %s", name)

    if name == "rdr2_status":
        return bridge.get_full_status()

    elif name == "rdr2_capture_checkpoint":
        from checkpoint_capture import capture
        return capture(bridge, **arguments)

    elif name == "rdr2_context":
        from context_snapshot import build_context
        return build_context(
            bridge.get_full_status(),
            diagnostics_registered=arguments.get("diagnostics_registered") is True,
            recording_configured=bridge.snapshot_recording_configured,
        )

    elif name == "rdr2_plan_activity":
        from personal_planning import plan_activity
        return plan_activity(bridge.get_full_status(), **arguments)

    elif name == "rdr2_plan_satchel_live":
        from satchel_plan import attach_live_context
        return attach_live_context(arguments["result"], arguments["satchel"], bridge.get_full_status())

    elif name == "rdr2_create_bookmark":
        from personal_planning import create_bookmark
        if arguments.get("confirm") is not True:
            return {"state": "confirmation_required"}
        return create_bookmark(bridge.get_full_status(), **arguments)

    elif name == "rdr2_get_current_location":
        from locations import current_location
        return current_location(bridge.get_full_status(), **arguments)

    elif name == "rdr2_capture_location_anchor":
        from locations import capture_anchor
        if arguments.get("confirm") is not True:
            return {"state": "confirmation_required"}
        return capture_anchor(bridge.get_full_status(), **arguments)

    elif name == "rdr2_inventory_changes":
        status = bridge.get_full_status()
        return status.get("inventory_changes", {"state": "unavailable", "changes": [], "coverage": "catalog_only"})

    elif name == "rdr2_mission_state":
        status = bridge.get_full_status()
        data = status.get("telemetry", {}).get("world", {})
        flag = data.get("mission_flag")
        return {"state": "observed" if type(flag) is bool else "unavailable",
                "mission_flag": flag if type(flag) is bool else None,
                "mission_title": None, "objective": None,
                "note": "Native flag is advisory; mission identity and objective are not detected."}

    elif name in ("rdr2_player_state", "rdr2_horse_state", "rdr2_world_info"):
        status = bridge.get_full_status()
        if not status.get("running"):
            return status

        telemetry = status.get("telemetry")
        section_map = {
            "rdr2_player_state": "player",
            "rdr2_horse_state": "horse",
            "rdr2_world_info": "world",
        }
        section = section_map[name]
        if telemetry and section in telemetry:
            data = telemetry[section]
            if name == "rdr2_player_state" and isinstance(data, dict):
                nearest = telemetry.get("world", {}).get("nearest_landmark")
                if nearest:
                    return {**data, "nearest_landmark": nearest}
            return data
        if telemetry:
            return {"state": "section_unavailable", "section": section}

        return {
            "status": "Game is running",
            "mode": status["bridge_mode"],
            "process_id": status["process"]["pid"],
            "window": status.get("window", {}),
            "note": "Native telemetry bridge not active. For full live stats, ensure RDR2_MCP_Bridge.asi is in your game root."
        }

    elif name == "rdr2_challenges":
        category = arguments.get("category", "all")
        status = bridge.get_full_status()
        if not status.get("running"):
            return status

        telemetry = status.get("telemetry")
        if isinstance(telemetry, dict) and isinstance(telemetry.get("challenges"), dict):
            return format_challenges(telemetry["challenges"], category)

        return {
            "status": "Game is running",
            "mode": status.get("bridge_mode"),
            "challenges_available": False,
            "note": (
                "Live challenge telemetry is not present in the currently loaded RDR2_MCP_Bridge.asi. "
                "Restart Red Dead Redemption 2 so the updated RDR2_MCP_Bridge.asi is loaded."
            ),
            "known_categories": list(CHALLENGE_CATALOG.keys()),
        }

    elif name == "rdr2_camp_upgrades":
        status = bridge.get_full_status()
        if not status.get("running"):
            return status

        telemetry = status.get("telemetry")
        if isinstance(telemetry, dict) and isinstance(telemetry.get("camp_upgrades"), dict):
            return format_camp_upgrades(telemetry["camp_upgrades"])

        return {
            "status": "Game is running",
            "mode": status.get("bridge_mode"),
            "camp_upgrades_available": False,
            "note": (
                "Live camp upgrade telemetry is not present in the currently loaded RDR2_MCP_Bridge.asi. "
                "Restart Red Dead Redemption 2 so the updated RDR2_MCP_Bridge.asi is loaded."
            ),
            "known_upgrades": list(CAMP_UPGRADE_CATALOG.keys()),
        }

    elif name == "rdr2_trinkets":
        filter_mode = arguments.get("filter", "all")
        status = bridge.get_full_status()
        if not status.get("running"):
            return status

        telemetry = status.get("telemetry")
        if isinstance(telemetry, dict) and isinstance(telemetry.get("trinkets"), dict):
            return trinket_reference(format_trinkets(telemetry["trinkets"], filter_mode),
                                     arguments.get("chapter"), arguments.get("allow_spoilers", False))

        return {
            "status": "Game is running",
            "mode": status.get("bridge_mode"),
            "trinkets_available": False,
            "note": (
                "Live trinkets & talismans telemetry is not present in the currently loaded RDR2_MCP_Bridge.asi. "
                "Restart Red Dead Redemption 2 so the updated RDR2_MCP_Bridge.asi is loaded."
            ),
            "total_catalog_items": len(TRINKETS_CATALOG),
        }

    raise ValueError(f"Unknown tool: {name}")
