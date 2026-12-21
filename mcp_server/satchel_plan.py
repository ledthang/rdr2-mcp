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


def attach_live_context(result, satchel, status):
    """Attach a bounded, opt-in observation; never credit material to Pearson."""
    from camp_upgrades import format_camp_upgrades
    from context_snapshot import build_context

    if result.get("state") != "caller_declared_only":
        return result
    context = build_context(status)
    if context["source"] != "live":
        return {**result, "live_context": {"state": "unavailable", "sample": None}}
    sections = context["sections"]
    inventory = sections["inventory"]
    counts = inventory.get("data")
    rabbit = counts.get("rabbit_pelt_perfect") if (
        inventory["state"] == "partial" and isinstance(counts, dict)
    ) else None
    if type(rabbit) is not int or not 0 <= rabbit <= 2**31 - 1:
        rabbit = None
    # Current catalog contains exactly this relevant item. The observed inventory
    # is not Pearson's donated crafting stock; no other material is imputed.
    materials = [
        {**row, "player_catalog_count": rabbit if row["item"] == "Perfect Rabbit Pelt" else None}
        for row in result["materials"]
    ]
    raw_camp = sections["camp_upgrades"].get("data")
    camp = format_camp_upgrades(raw_camp) if isinstance(raw_camp, dict) else {"available": False}
    ledger = {"state": "unavailable", "leather_working_tools_observed": None,
              "provisions_wagon_level_observed": None, "recipe_requirement_from_ledger": None}
    if camp["available"]:
        leather = camp["leather_working_tools_unlocked"]
        provisions = camp["upgrades"]["provisions"]["level"]
        ledger.update(state="observed_experimental", layout_build=camp["layout_build"],
                      leather_working_tools_observed=leather,
                      provisions_wagon_level_observed=provisions)
        if satchel == "tonics":
            ledger["recipe_requirement_from_ledger"] = leather
        elif satchel == "provisions":
            ledger["recipe_requirement_from_ledger"] = provisions >= 2

    cargo = sections["horse_cargo"]
    cargo_summary = {"state": cargo["state"], "pelt_stack_observed_count": None,
                     "pelt_stack_at_capacity": None, "pelt_stack_capacity": None}
    raw_cargo = cargo.get("data")
    pile = raw_cargo.get("pelt_stack") if isinstance(raw_cargo, dict) else None
    if isinstance(pile, dict) and pile.get("state") == "observed":
        count, cap, at_cap = (pile.get(key) for key in ("observed_count", "capacity", "at_capacity"))
        if (type(count) is int and type(cap) is int and cap == 3 and 0 <= count <= cap
                and type(at_cap) is bool and at_cap == (count == cap)):
            cargo_summary.update(pelt_stack_observed_count=count, pelt_stack_at_capacity=at_cap,
                                 pelt_stack_capacity=cap)
    return {**result, "materials": materials,
            "note": "Missing quantities still use player-confirmed Pearson counts only.",
            "live_context": {
        "state": "partial", "sample": context["sample"], "player_inventory_coverage": inventory["coverage"],
        "camp_ledger": ledger, "horse_cargo": cargo_summary,
        "note": ("Observations are from one accepted Story Mode sample; camp data is experimental "
                 "and may be cached. Player catalog counts and horse capacity observations are not "
                 "Pearson stock. Recipe unlock and missing counts remain caller-confirmed only."),
    }}
