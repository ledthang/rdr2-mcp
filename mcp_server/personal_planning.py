"""Read-only, local Story Mode planning hints and portable bookmarks."""
import math
import re

from locations import current_location


_CATEGORIES = frozenset(("town", "landmark", "trapper", "fence", "hunting_area", "camp", "gunsmith"))
_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,63}")


def plan_activity(status, *, category, chapter=None, radius_m=5000, limit=3, query=""):
    if (not isinstance(category, str) or category not in _CATEGORIES
            or (chapter is not None and (type(chapter) is not int or not 1 <= chapter <= 8))
            or type(radius_m) not in (int, float) or not 0 < radius_m <= 20000
            or not math.isfinite(radius_m) or type(limit) is not int or not 1 <= limit <= 5
            or not isinstance(query, str) or len(query) > 100):
        return {"state": "invalid_options"}
    snapshot = current_location(status, category=category, chapter=chapter, radius_m=radius_m,
                                limit=limit, allow_spoilers=False, query=query)
    if snapshot["state"] != "observed":
        return {"state": "unavailable", "reason": "fresh_story_position_required"}
    if snapshot.get("location_dataset_state") != "available":
        return {"state": "unavailable", "reason": "location_reference_unavailable"}
    fields = ("name", "category", "region", "distance_m", "coordinate_state", "semantics",
              "uncertainty_m", "uncertainty_basis", "chapter_min", "dataset_id", "source_marker_id", "source")
    candidates = [{key: item.get(key) for key in fields} | {"gps_ready": False}
                  for item in snapshot["nearby_candidates"]]
    return {"state": "advisory_only" if candidates else "no_reference_in_range",
            "candidates": candidates, "chapter_basis": "caller_declared" if chapter else "unknown",
            "note": "XY reference distances only. Verify locations on the map; not routes, unlocks, or spawn guarantees."}


def create_bookmark(status, *, label, confirm=False):
    if confirm is not True:
        return {"state": "confirmation_required"}
    if not isinstance(label, str) or not _LABEL.fullmatch(label):
        return {"state": "invalid_label"}
    snapshot = current_location(status, category="personal_bookmark")
    if snapshot["state"] != "observed":
        return {"state": "unavailable", "reason": "fresh_story_position_required"}
    return {"state": "portable_bookmark", "saved": False, "gps_ready": False,
            "bookmark": {"format_version": 1, "label": label, "coordinates": snapshot["coordinates"],
                         "captured_at_unix_ms": snapshot["telemetry_health"]["captured_at_unix_ms"]},
            "note": "Coordinates are from one current Story Mode sample. Save manually if desired."}
