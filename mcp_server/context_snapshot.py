"""One bounded, versioned context view from a single authenticated status read."""
import copy
import re

CONTEXT_VERSION = 1
SERVER_API_VERSION = "1.0"
_SECTIONS = ("player", "horse", "world", "challenges", "camp_upgrades",
             "trinkets", "horse_cargo", "nearby_animals", "compendium", "story_progress")
_UNAVAILABLE = {"state": "unavailable", "data": None}


def _section(data):
    if not isinstance(data, dict) or not data or data.get("available") is False:
        return dict(_UNAVAILABLE)
    state = data.get("state")
    if state in ("unavailable", "unknown", "unsupported"):
        return dict(_UNAVAILABLE)
    return {"state": "partial" if state == "partial" else "observed", "data": copy.deepcopy(data)}


def build_context(status, *, diagnostics_registered=False, recording_configured=False):
    """Never substitute cached/offline data. 'observed' is not UI-verified."""
    health = status.get("telemetry_health")
    health = health if isinstance(health, dict) else {}
    raw = status.get("telemetry")
    live = (status.get("running") is True and health.get("state") == "connected"
            and isinstance(raw, dict) and type(health.get("age_ms")) is int
            and 0 <= health["age_ms"] < 2000
            and isinstance(health.get("producer_id"), str)
            and re.fullmatch(r"[0-9]{1,10}-[0-9]{1,20}", health["producer_id"]) is not None
            and type(health.get("sequence")) is int and health["sequence"] > 0
            and type(health.get("captured_at_unix_ms")) is int and health["captured_at_unix_ms"] > 0)
    data = raw if live else {}
    sections = {name: _section(data.get(name)) for name in _SECTIONS}
    horse = data.get("horse")
    if isinstance(horse, dict) and isinstance(horse.get("cargo"), dict):
        sections["horse_cargo"] = _section(horse["cargo"])
        if sections["horse"]["data"] is not None:
            sections["horse"]["data"].pop("cargo", None)
    if isinstance(horse, dict) and horse.get("active") is False:
        # Legacy ASI emits placeholder coordinate/stat zeros for absent horses.
        sections["horse"] = {"state": "inactive", "data": {"active": False}}
        sections["horse_cargo"] = {"state": "inactive", "data": None}
    player = data.get("player")
    if isinstance(player, dict):
        inventory = player.get("inventory")
        valid_id = type(player.get("inventory_id")) is int and player["inventory_id"] > 0
        coverage = player.get("inventory_coverage")
        coverage = coverage if isinstance(coverage, dict) else {}
        sections["inventory"] = (
            {"state": "partial", "coverage": "catalog_only",
             "data": copy.deepcopy(inventory)}
            if valid_id and isinstance(inventory, dict) and inventory
            and coverage.get("state") != "unavailable"
            else {**_UNAVAILABLE, "coverage": "unknown"}
        )
        if coverage:
            sections["inventory"]["coverage_detail"] = copy.deepcopy(coverage)
        # Preserve one copy: the section is the authoritative context view.
        if sections["player"]["data"] is not None:
            sections["player"]["data"].pop("inventory", None)
            sections["player"]["data"].pop("inventory_coverage", None)
    else:
        sections["inventory"] = {**_UNAVAILABLE, "coverage": "unknown"}
    world = data.get("world")
    mission_flag = world.get("mission_flag") if isinstance(world, dict) else None
    sections["mission"] = (
        {"state": "partial", "data": {"mission_flag": mission_flag,
                                       "mission_title": None, "objective": None}}
        if type(mission_flag) is bool else dict(_UNAVAILABLE)
    )
    changes = status.get("inventory_changes")
    sections["inventory_changes"] = _section(changes if live else None)
    if isinstance(changes, dict) and changes.get("state") == "unavailable":
        sections["inventory_changes"] = dict(_UNAVAILABLE)
    asi_version = health.get("asi_api_version") if live else None
    if not isinstance(asi_version, str) or not re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}", asi_version):
        asi_version = None
    return {
        "context_schema_version": CONTEXT_VERSION,
        "server_api_version": SERVER_API_VERSION,
        "asi_api_version": asi_version,
        "expected_native_schema_version": health.get("schema_version"),
        "source": "live" if live else "unavailable",
        "running": status.get("running") is True,
        "telemetry_state": health.get("state", "unavailable"),
        "sample": {key: health[key] for key in ("producer_id", "sequence",
                   "captured_at_unix_ms", "age_ms", "reconnected") if key in health} if live else None,
        "sections": sections,
        "capabilities": {name: item["state"] for name, item in sections.items()},
        "auxiliary_capabilities": {
            "native_diagnostics": "registered" if diagnostics_registered else "not_exposed",
            "live_snapshot_recording": "configured" if recording_configured else "disabled",
            "historical_replay": "offline_cli",
        },
        "notes": [
            "One accepted native snapshot; slower readers (challenges/camp/trinkets) may be cached within it.",
            "Observed means present in the bridge sample, not independently verified in the game UI.",
            "Diagnostic registration does not prove native probe availability; recording configuration does not prove a write.",
            "Diagnostic probes and offline replay are separate opt-in operations; never mixed into live context.",
        ],
    }
