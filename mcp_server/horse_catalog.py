"""Resolve proven Story Mode breed/coat labels from a reported model hash."""
from functools import lru_cache
import json
from pathlib import Path
import re

DATA = Path(__file__).with_name("data") / "horses.v1.json"
SOURCE_REVISION = "8ed25bec94a0c166733f7250a55b6d21284e7e2f"
HASH = re.compile(r"0x[0-9a-fA-F]{8}")


@lru_cache(maxsize=1)
def catalog() -> dict:
    try:
        with DATA.open("rb") as stream:
            raw = stream.read(8193)
        if len(raw) > 8192:
            return {}
        doc = json.loads(raw)
        if (not isinstance(doc, dict) or doc.get("schema") != 1
                or doc.get("source_revision") != SOURCE_REVISION
                or not isinstance(doc.get("rows"), list) or not 0 < len(doc["rows"]) <= 32):
            return {}
        result = {}
        for row in doc["rows"]:
            if (not isinstance(row, dict) or not isinstance(row.get("hash"), str)
                    or not HASH.fullmatch(row["hash"]) or row["hash"] in result
                    or not all(isinstance(row.get(key), str) and 0 < len(row[key]) <= 64
                               for key in ("model", "breed", "coat"))
                    or row.get("scope") not in ("legacy_story", "story_pc_2019")):
                return {}
            result[row["hash"]] = row
        return result
    except (OSError, ValueError):
        return {}


def enrich_horse(horse: object) -> None:
    if not isinstance(horse, dict) or horse.get("active") is not True:
        return
    raw = horse.get("model_hash")
    if not isinstance(raw, str) or not HASH.fullmatch(raw):
        return
    row = catalog().get("0x" + raw[2:].upper())
    if row is None:
        return
    for key in ("breed", "coat"):
        if horse.get(key) is None:
            horse[key] = row[key]
    horse["model_catalog"] = {"model": row["model"], "source_revision": SOURCE_REVISION, "scope": row["scope"]}
