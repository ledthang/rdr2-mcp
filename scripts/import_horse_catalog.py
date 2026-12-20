"""Regenerate the bounded Story Mode model catalog from the pinned MIT Peds.json.

Usage: python scripts/import_horse_catalog.py /path/to/Peds.json --output mcp_server/data/horses.v1.json
No network, native calls, or inference from model-name prefixes.
"""
import argparse
import json
from pathlib import Path

SOURCE_REVISION = "8ed25bec94a0c166733f7250a55b6d21284e7e2f"
# Scope reviewed against the official PC Story Mode announcement and legacy scope.
APPROVED = (
    ("ARDENNES_IRONGREYROAN", "Ardennes", "Iron Grey Roan", "legacy_story"),
    ("ARABIAN_BLACK", "Arabian", "Black", "legacy_story"),
    ("ARABIAN_WHITE", "Arabian", "White", "legacy_story"),
    ("TENNESSEEWALKER_MAHOGANYBAY", "Tennessee Walker", "Mahogany Bay", "legacy_story"),
    ("SHIRE_RAVENBLACK", "Shire", "Raven Black", "legacy_story"),
    ("ANDALUSIAN_PERLINO", "Andalusian", "Perlino", "story_pc_2019"),
    ("APPALOOSA_FEWSPOTTED_PC", "Appaloosa", "Few Spot", "story_pc_2019"),
    ("ARABIAN_REDCHESTNUT_PC", "Arabian", "Red Chestnut", "story_pc_2019"),
    ("ARABIAN_WARPEDBRINDLE_PC", "Arabian", "Warped Brindle", "story_pc_2019"),
    ("KENTUCKYSADDLE_BUTTERMILKBUCKSKIN_PC", "Kentucky Saddler", "Buttermilk Buckskin", "story_pc_2019"),
    ("MORGAN_LIVERCHESTNUT_PC", "Morgan", "Liver Chestnut", "story_pc_2019"),
    ("TENNESSEEWALKER_GOLDPALOMINO_PC", "Tennessee Walker", "Gold Palomino", "story_pc_2019"),
)


def joaat(value: str) -> int:
    number = 0
    for byte in value.lower().encode("ascii"):
        number = (number + byte) & 0xFFFFFFFF
        number = (number + (number << 10)) & 0xFFFFFFFF
        number ^= number >> 6
    number = (number + (number << 3)) & 0xFFFFFFFF
    number ^= number >> 11
    return (number + (number << 15)) & 0xFFFFFFFF


def build_catalog(source: dict) -> dict:
    if not isinstance(source, dict) or len(source) > 10000:
        raise ValueError("Expected the pinned Peds.json hash-to-model object")
    rows = []
    for suffix, breed, coat, scope in APPROVED:
        model = "A_C_HORSE_" + suffix
        unsigned = joaat(model)
        signed = unsigned if unsigned < 0x80000000 else unsigned - 0x100000000
        if source.get(str(signed)) != model:
            raise ValueError(f"Missing or mismatched source hash for {model}")
        rows.append(dict(hash=f"0x{unsigned:08X}", model=model, breed=breed, coat=coat, scope=scope))
    return dict(schema=1, source_revision=SOURCE_REVISION, rows=sorted(rows, key=lambda row: row["hash"]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with args.source.open("rb") as stream:
        raw = stream.read(262145)
    if len(raw) > 262144:
        parser.error("Peds.json exceeds the accepted size")
    args.output.write_text(json.dumps(build_catalog(json.loads(raw)), indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
