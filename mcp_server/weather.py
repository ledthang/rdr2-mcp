"""Decode observed native weather transition IDs without adding a game call."""

import math
import re


def _joaat(name):
    result = 0
    for byte in name.lower().encode("ascii"):
        result = (result + byte) & 0xFFFFFFFF
        result = (result + (result << 10)) & 0xFFFFFFFF
        result ^= result >> 6
    result = (result + (result << 3)) & 0xFFFFFFFF
    result ^= result >> 11
    return (result + (result << 15)) & 0xFFFFFFFF


# Known weather identifiers from the SDK sample/community reference.
_NAMES = (
    "BLIZZARD", "CLEARING", "CLOUDS", "DRIZZLE", "FOG", "GROUNDBLIZZARD",
    "HAIL", "HIGHPRESSURE", "HURRICANE", "MISTY", "OVERCAST", "OVERCASTDARK",
    "RAIN", "SANDSTORM", "SHOWER", "SLEET", "SNOW", "SNOWCLEARING",
    "SNOWLIGHT", "SUNNY", "THUNDER", "THUNDERSTORM", "WHITEOUT",
)
_WEATHER = {_joaat(name): name for name in _NAMES}


def _hash(value):
    if not isinstance(value, str) or not re.fullmatch(r"0x[0-9A-Fa-f]{8}", value):
        return None
    value = int(value, 16)
    return value or None


def describe_weather(raw):
    """Return observed endpoints independently; unknown IDs stay unknown."""
    if not isinstance(raw, dict):
        return {"state": "unavailable"}
    start, end = _hash(raw.get("from_hash")), _hash(raw.get("to_hash"))
    blend = raw.get("blend_to")
    if (start is None or end is None or type(blend) not in (int, float)
            or not 0 <= blend <= 1 or not math.isfinite(blend)):
        return {"state": "unavailable"}
    a, b = _WEATHER.get(start), _WEATHER.get(end)
    return {
        "state": "observed" if a and b else "partial",
        "from_name": a,
        "to_name": b,
        "blend_to": blend,
    }


def describe_status_effects(world):
    """Selected observed flags, not a complete status-effect inventory."""
    result = {}
    for key, native_key in (("drunk", "player_drunk"), ("on_fire", "player_on_fire")):
        value = world.get(native_key)
        result[key] = value if type(value) is bool else None
    state = "partial" if any(v is not None for v in result.values()) else "unavailable"
    return {"state": state, "coverage": "selected_native_flags", **result}
