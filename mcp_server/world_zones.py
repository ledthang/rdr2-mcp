"""Story Mode zone display helpers. Native hash values are never rewritten."""
import re
from typing import Dict

STATE_NAMES: Dict[int, str] = {
    0xF2D2E4A4: "Ambarino",
    0x00A55D60: "Lemoyne",
    0xB32957A3: "New Hanover",
    0x4A4BFEE7: "West Elizabeth",
    0xB5AA074D: "Upper West Elizabeth",
    0x8A606F74: "Lower West Elizabeth",
    0x79E6A26B: "New Austin",
}

TOWN_NAMES: Dict[int, str] = {
    0x1B6880B3: "Valentine",
    0x197DEE02: "Strawberry",
    0xE3CDCF62: "Emerald Ranch",
    0x79FF6291: "Rhodes",
    0xD25EC74F: "Saint Denis",
    0x00704B67: "Annesburg",
    0x7EBD16BD: "Van Horn",
    0x3EC4B1F5: "Blackwater",
    0xCBFCD82E: "Wallace Station",
    0xD39FE932: "Armadillo",
    0xA51AF855: "Tumbleweed",
    0x183CA5FA: "Lagras",
    0x632572AF: "Wapiti",
    0x91A7512E: "Cornwall Kerosene & Tar",
}

DISTRICT_NAMES: Dict[int, str] = {
    0x07D4FF5F: "The Heartlands",
    0x3108C492: "Big Valley",
    0x6D67801E: "Cumberland Forest",
    0x62162401: "Grizzlies West",
    0xF8D68DC1: "Grizzlies East",
    0xCC7C3314: "Scarlett Meadows",
    0x78BFE1AC: "Bayou Nwa",
    0x4DFA0B50: "Bluewater Marsh",
    0x0AA5F25D: "Roanoke Ridge",
    0x6467EF09: "Tall Trees",
    0x1C68EA97: "Great Plains",
    0xF9831C72: "Cholla Springs",
    0x84D7AD0E: "Gaptooth Ridge",
    0x35390B10: "Hennigan’s Stead",
    0x8016C23F: "Rio Bravo",
}


# Only supported, unambiguous district assignments. Do not infer jurisdiction
# by nearest coordinates or use this approximation to assign bounties.
DISTRICT_STATE = {
    0x07D4FF5F: "New Hanover", 0x0AA5F25D: "New Hanover",
    0x3108C492: "West Elizabeth", 0x6467EF09: "West Elizabeth",
    0x1C68EA97: "West Elizabeth",
    0x62162401: "Ambarino", 0xF8D68DC1: "Ambarino",
    0xCC7C3314: "Lemoyne", 0x78BFE1AC: "Lemoyne", 0x4DFA0B50: "Lemoyne",
    0xF9831C72: "New Austin", 0x84D7AD0E: "New Austin",
    0x35390B10: "New Austin", 0x8016C23F: "New Austin",
}


def _hash(value):
    if type(value) is int and 0 <= value <= 0xFFFFFFFF:
        return value
    if type(value) is str and re.fullmatch(r"(?:0[xX])?[0-9A-Fa-f]{1,8}", value):
        return int(value, 16)
    return None


def _display(value, names):
    return names.get(value, f"0x{value:08X}") if value else None


def resolve_world_zones(world):
    district, state, town = (_hash(world.get(f"{key}_hash")) for key in
                             ("district", "state", "town"))
    state_name = _display(state, STATE_NAMES)
    state_source = "native" if state else "unavailable"
    if not state and district in DISTRICT_STATE:
        state_name, state_source = DISTRICT_STATE[district], "district_inferred"
    town_status = "unavailable"
    if town:
        town_status = "matched" if town in TOWN_NAMES else "unmapped"
    elif town == 0 and world.get("town_zone_read") is True:
        town_status = "outside_town_zone"
    return {"state": state_name, "state_source": state_source,
            "town": _display(town, TOWN_NAMES), "town_status": town_status,
            "district": _display(district, DISTRICT_NAMES)}
