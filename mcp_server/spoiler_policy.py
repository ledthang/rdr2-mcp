"""Conservative reference filtering. Chapter is caller-declared, not save detection."""
from copy import deepcopy
from encyclopedia import query_encyclopedia

# Only curated static categories; no mission names or story outcomes here.
def encyclopedia_lookup(category, query, chapter=None, allow_spoilers=False):
    if chapter is not None and not 1 <= chapter <= 8:
        return {"error": "chapter must be 1 through 8 (7/8 = epilogue)"}
    category = category.lower().strip()
    gated = {"legendary", "animal", "animals", "trinket", "talisman", "camp", "ledger", "upgrade", "upgrades"}
    if not allow_spoilers and category in gated and (chapter is None or chapter < 2):
        return {"state": "chapter_required", "note": "Supply your current chapter to see this reference."}
    return query_encyclopedia(category, query)


def trinket_reference(data, chapter=None, allow_spoilers=False):
    if chapter is not None and not 1 <= chapter <= 8:
        return {"error": "chapter must be 1 through 8 (7/8 = epilogue)"}
    if allow_spoilers:
        return data
    out = deepcopy(data)
    # Keep owned/effect tracking but hide all acquisition text and unowned
    # ingredient hints: even a current-chapter mission may not have been played.
    for item in out.get("items", {}).values():
        item.pop("source", None)
        item.pop("rare_ingredients_status", None)
    for ingredient in out.get("rare_ingredients_in_satchel", {}).values():
        ingredient.pop("label", None)
    out["spoiler_policy"] = "Acquisition details hidden; explicitly opt in to reveal them."
    return out
