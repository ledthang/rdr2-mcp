"""Strict comparison of known static satchel recipes against caller counts."""
import re

from static_data import load_satchels

RECIPES = frozenset(("tonics", "ingredients", "kit", "provisions", "materials", "valuables"))
MATERIAL = re.compile(r"([1-9][0-9]?)x ([A-Za-z][A-Za-z '()-]{0,79})")


def plan(satchel, chapter, counts=None):
    if type(chapter) is not int or not 2 <= chapter <= 8:
        return {"state": "chapter_required"}
    if not isinstance(satchel, str) or satchel not in RECIPES:
        return {"state": "unsupported_recipe"}
    try:
        recipe = load_satchels()[satchel]
        required = {}
        for line in recipe["requirements"]:
            parsed = MATERIAL.fullmatch(line)
            if not parsed:
                raise ValueError("unknown recipe format")
            quantity, name = parsed.groups()
            if name.casefold() in required:
                raise ValueError("duplicate material")
            required[name.casefold()] = (name, int(quantity))
        if not 1 <= len(required) <= 16:
            raise ValueError("unexpected requirement count")
    except (OSError, ValueError, KeyError):
        return {"state": "reference_unavailable"}
    if counts is None:
        counts = {}
    if not isinstance(counts, dict) or len(counts) > len(required):
        return {"state": "invalid_counts"}
    confirmed = {}
    for key, count in counts.items():
        if not isinstance(key, str) or len(key) > 80:
            return {"state": "invalid_counts"}
        key = key.strip().casefold()
        if key not in required or key in confirmed or type(count) is not int or not 0 <= count <= 9999:
            return {"state": "invalid_counts"}
        confirmed[key] = count
    materials = []
    for key, (name, need) in required.items():
        have = confirmed.get(key)
        materials.append({"item": name, "required": need, "confirmed_count": have,
                          "missing": None if have is None else max(0, need - have)})
    enough = all(x["missing"] == 0 for x in materials) if len(confirmed) == len(required) else None
    return {"state": "caller_declared_only", "recipe": recipe["name"], "materials": materials,
            "materials_sufficient": enough, "camp_requirement": recipe["camp_requirement"],
            "camp_requirement_met": None,
            "note": "No live inventory, cargo, or unlock checked. Count only materials verified as available to Pearson."}
