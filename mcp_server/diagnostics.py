"""Read-only diagnostic snapshots. Validate fixed typed fields; never echo unknown data."""
import re

from telemetry_http import fetch_diagnostics
from telemetry_state import TelemetryReader

SCHEMA_VERSION = 1
MAX_U32 = 2**32 - 1
MAX_I32 = 2**31 - 1


def joaat(name):
    hash_ = 0
    for c in name.lower().encode("ascii"):
        hash_ = (hash_ + c) & MAX_U32
        hash_ = (hash_ + (hash_ << 10)) & MAX_U32
        hash_ ^= hash_ >> 6
    hash_ = (hash_ + (hash_ << 3)) & MAX_U32
    hash_ ^= hash_ >> 11
    return (hash_ + (hash_ << 15)) & MAX_U32


ROOTS = (
    ("horseman_1", joaat("SP_CHAL_HORSE_ROOT"), joaat("ACW_HORSE_RANK_01_RABBITS")),
    ("master_hunter_2", joaat("SP_CHAL_HUNT_ROOT"), joaat("ACW_HUNT_RANK_02_RABBITS")),
)
GOALS = (
    ("ranks_completed", "0x58CB53DB63F84DE9", False, "int"),
    ("max_ranks", "0x58CB53DB63F84DEA", False, "int"),
    ("progress", "0x808712E428F697B8", True, "int"),
    ("complete", "0x77B97A827739D434", True, "bool"),
    ("active", "0x04DAC3929796EB87", True, "bool"),
)
ITEM_HASH = joaat("CONSUMABLE_HERB_INDIAN_TOBACCO")
PROBE_KEYS = {"id", "native_hash", "inputs", "raw_u32", "result", "valid", "elapsed_ms"}


def _uint(value, max_value=MAX_U32):
    return type(value) is int and 0 <= value <= max_value


def _typed_result(probe, kind):
    raw = probe["raw_u32"]
    if raw is not None and not _uint(raw):
        return False
    if type(probe["valid"]) is not bool or not _uint(probe["elapsed_ms"]):
        return False
    valid = raw is not None and (raw <= 1 if kind == "bool" else raw <= MAX_I32)
    if kind == "id" and raw != 1:
        valid = False
    if probe["valid"] != valid:
        return False
    result = probe["result"]
    if not valid:
        return result is None
    if kind == "bool":
        return type(result) is bool and int(result) == raw
    return type(result) is int and result == raw


def _probe(probe, identifier, hash_, inputs, kind):
    if not isinstance(probe, dict) or set(probe) != PROBE_KEYS:
        return False
    # Compare types as well as values (Python treats bool and int as equal).
    actual = probe["inputs"]
    return (probe["id"] == identifier and probe["native_hash"] == hash_
            and isinstance(actual, dict) and actual.keys() == inputs.keys()
            and all(type(actual[k]) is type(v) and actual[k] == v for k, v in inputs.items())
            and _typed_result(probe, kind))


def valid_diagnostics(data):
    if not isinstance(data, dict) or set(data) != {"diagnostics_schema_version", "game_build", "probes"}:
        return False
    if type(data["diagnostics_schema_version"]) is not int or data["diagnostics_schema_version"] != SCHEMA_VERSION:
        return False
    build = data["game_build"]
    if build is not None and (not isinstance(build, str) or not re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]{1,5}){3}", build)):
        return False
    probes = data["probes"]
    if not isinstance(probes, list) or len(probes) != 12:
        return False
    index = 0
    for prefix, challenge_hash, goal_hash in ROOTS:
        for suffix, hash_, goal, kind in GOALS:
            inputs = {"challenge_hash": challenge_hash}
            if goal:
                inputs["goal_hash"] = goal_hash
            if not _probe(probes[index], f"{prefix}.{suffix}", hash_, inputs, kind):
                return False
            index += 1
    inventory = probes[10]
    if not isinstance(inventory, dict) or not isinstance(inventory.get("inputs"), dict):
        return False
    ped = inventory["inputs"].get("ped")
    if not _uint(ped) or ped == 0 or not _probe(inventory, "inventory.id", "0x13D234A2A3F66E63",
                                              {"ped": ped}, "id"):
        return False
    inventory_id = inventory["result"]
    count = probes[11]
    if not _probe(count, "indian_tobacco.count", "0xE787F05DFC977BDE",
                  {"inventory_id": inventory_id, "item_hash": ITEM_HASH, "p2": False}, "int"):
        return False
    # No inventory ID means no count call was made.
    return inventory_id is not None or (count["raw_u32"] is None and count["elapsed_ms"] == 0)


class DiagnosticReader:
    def __init__(self, fetch=None):
        self._reader = TelemetryReader(fetch or (lambda: fetch_diagnostics(28999)))

    def read(self, pid):
        if pid is None:
            self._reader.disconnected()
            return {"state": "unavailable", "reason": "game_not_running"}
        health, data = self._reader.read()
        if data is not None and not health.get("producer_id", "").startswith(f"{pid}-"):
            self._reader.disconnected()
            return {"state": "unavailable", "reason": "producer_mismatch"}
        if data is None:
            return {"state": "unavailable", "reason": health["state"], "telemetry_health": health}
        if not valid_diagnostics(data):
            return {"state": "invalid_diagnostics"}
        return {"state": "observed", "telemetry_health": health, "diagnostics": data,
                "note": "Raw typed values only; gameplay meaning is not yet verified."}
