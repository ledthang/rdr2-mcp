"""Versioned location candidates, not confirmed destinations or spawn predictions."""

import json
import math
from pathlib import Path
import re

MAX_RESULTS = 20
MAX_LOCATIONS = 5000
MAX_DATASET_BYTES = 2_000_000
WORLD_LIMIT = 20000
DATASET_PATH = Path(__file__).with_name("locations.json")


def finite_number(value, limit=WORLD_LIMIT):
    return (type(value) in (int, float) and -limit <= value <= limit
            and math.isfinite(value))


def read_dataset(path=DATASET_PATH):
    # Only operator-installed datasets are read, never an MCP-supplied path.
    with Path(path).open("rb") as fp:
        data = fp.read(MAX_DATASET_BYTES + 1)
    if len(data) > MAX_DATASET_BYTES:
        raise ValueError("location dataset exceeds byte limit")
    return validate_dataset(json.loads(data))


def validate_dataset(data):
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != 1 or not isinstance(data.get("dataset_id"), str)
            or not isinstance(data.get("source"), dict)
            or not isinstance(data.get("locations"), list) or len(data["locations"]) > MAX_LOCATIONS):
        raise ValueError("invalid location dataset")
    if any(not isinstance(data["source"].get(k), str) or not data["source"][k]
           for k in ("repository", "revision", "path", "license")):
        raise ValueError("missing source provenance")
    seen = set()
    for item in data["locations"]:
        if (not isinstance(item, dict) or any(not isinstance(item.get(k), str) or not item[k]
                for k in ("id", "name", "category", "source_marker_id", "coordinate_state"))
                or "coordinates" not in item or "uncertainty_m" not in item
                or item["id"] in seen or item.get("semantics") not in ("point", "area")
                or type(item.get("spoiler_sensitive")) is not bool
                or not isinstance(item.get("aliases"), list)
                or not all(isinstance(a, str) for a in item["aliases"])):
            raise ValueError("invalid or duplicate location")
        seen.add(item["id"])
        chapter = item.get("chapter_min")
        if chapter is not None and (type(chapter) is not int or not 1 <= chapter <= 8):
            raise ValueError("invalid chapter metadata")
        coords = item.get("coordinates")
        state = item["coordinate_state"]
        uncertainty = item.get("uncertainty_m")
        if state not in ("legacy_unverified", "calibrated_estimate", "map_only"):
            raise ValueError("invalid coordinate state")
        if state == "map_only":
            if coords is not None:
                raise ValueError("map-only records must not contain game coordinates")
        elif (not isinstance(coords, dict) or not all(finite_number(coords.get(k)) for k in ("x", "y"))
                or coords.get("z") is not None):
            raise ValueError("invalid candidate coordinates; Z must be unavailable")
        if state == "calibrated_estimate":
            if not finite_number(uncertainty) or uncertainty < 0:
                raise ValueError("invalid calibration uncertainty")
        elif uncertainty is not None:
            raise ValueError("unmeasured uncertainty must be null")
    return data


def nearest_locations(x, y, *, category="all", radius_m=20000, limit=5,
                      chapter=None, allow_spoilers=False, dataset=None, query=""):
    """Return bounded XY straight-line candidate distances, never road distance."""
    if not all(finite_number(v) for v in (x, y, radius_m)) or radius_m < 0:
        raise ValueError("invalid game coordinates or radius")
    if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
        raise ValueError("limit must be 1 through 20")
    if chapter is not None and (type(chapter) is not int or not 1 <= chapter <= 8):
        raise ValueError("chapter must be 1 through 8")
    if not isinstance(category, str) or len(category) > 100:
        raise ValueError("invalid category")
    category = category.strip().lower()
    if not isinstance(query, str) or len(query) > 100:
        raise ValueError("invalid location query")
    query = query.strip().casefold()
    data = read_dataset() if dataset is None else validate_dataset(dataset)
    results = []
    for item in data["locations"]:
        if category != "all" and item["category"] != category:
            continue
        if not allow_spoilers:
            minimum = item.get("chapter_min")
            if minimum is not None and (chapter is None or chapter < minimum):
                continue
            if item["spoiler_sensitive"] and (minimum is None or chapter is None):
                continue
        # Exact name/ID/alias matches only; never reveal filtered records.
        if query and query not in {value.casefold() for value in
                                    (item["id"], item["name"], *item["aliases"])}:
            continue
        coords = item["coordinates"]
        if coords is None:
            continue
        distance = math.hypot(x - coords["x"], y - coords["y"])
        if distance > radius_m:
            continue
        results.append((distance, item["id"], {
            "key": item["id"], "name": item["name"], "category": item["category"],
            "region": item.get("region"), "semantics": item["semantics"],
            "distance_m": round(distance, 1), "coordinate_state": item["coordinate_state"],
            "uncertainty_m": item["uncertainty_m"],
            "uncertainty_basis": ("observed_control_residual_only"
                                  if item["coordinate_state"] == "calibrated_estimate" else "unmeasured"),
            "chapter_min": item.get("chapter_min"),
            "source_marker_id": item["source_marker_id"], "source": data["source"],
            "dataset_id": data["dataset_id"], "gps_ready": False,
        }))
    return [item for _, _, item in sorted(results)[:limit]]


def current_location(status, **filters):
    """Expose only coordinates from one accepted Story Mode snapshot."""
    health = status.get("telemetry_health")
    if not isinstance(health, dict):
        return {"state": "unavailable", "reason": "missing_health"}
    capture = {k: health.get(k) for k in ("state", "schema_version", "producer_id", "sequence",
                                         "captured_at_unix_ms", "age_ms")}
    if (status.get("running") is not True or health.get("state") != "connected"
            or not isinstance(health.get("producer_id"), str)
            or re.fullmatch(r"[0-9]{1,10}-[0-9]{1,20}", health["producer_id"]) is None
            or type(health.get("sequence")) is not int or health["sequence"] <= 0
            or type(health.get("captured_at_unix_ms")) is not int or health["captured_at_unix_ms"] <= 0
            or not finite_number(health.get("age_ms")) or health["age_ms"] < 0
            or health["age_ms"] >= 2000):
        return {"state": "unavailable", "telemetry_health": capture}
    telemetry = status.get("telemetry")
    player = telemetry.get("player") if isinstance(telemetry, dict) else None
    coords = player.get("coords") if isinstance(player, dict) else None
    if not isinstance(coords, dict) or not all(finite_number(coords.get(k)) for k in ("x", "y", "z")):
        return {"state": "unavailable", "reason": "invalid_coordinates", "telemetry_health": capture}
    world = telemetry.get("world")
    world = world if isinstance(world, dict) else {}
    heading = player.get("heading")
    result = {
        "state": "observed", "coordinates": {k: coords[k] for k in ("x", "y", "z")},
        "heading": heading if finite_number(heading, 360) and heading >= 0 else None,
        "zones": {k: world.get(k) for k in ("state_hash", "state", "state_source", "district_hash",
                                            "district", "town_hash", "town", "town_status")},
        "telemetry_health": capture,
        "note": "Zone labels may be unmapped or district-inferred. Distances are XY estimates to static candidates, not navigable routes, verified unlocks, or spawn guarantees.",
    }
    try:
        result["nearby_candidates"] = nearest_locations(coords["x"], coords["y"], **filters)
        result["location_dataset_state"] = "available"
    except (OSError, ValueError) as exc:
        result.update(nearby_candidates=[], location_dataset_state="unavailable",
                      location_dataset_reason=type(exc).__name__)
    return result


def capture_anchor(status, *, confirm=False, marker_id, source_revision, map_x, map_y,
                   standing_at, role="train"):
    """Return a portable sample only after explicit user confirmation. No storage."""
    if confirm is not True:
        return {"state": "confirmation_required"}
    if (not isinstance(marker_id, str) or re.fullmatch(r"[a-zA-Z0-9_-]{1,120}", marker_id) is None
            or not isinstance(source_revision, str) or re.fullmatch(r"[a-f0-9]{40}", source_revision) is None
            or not all(finite_number(v, 1000) for v in (map_x, map_y))
            or standing_at not in ("marker_center", "entrance", "other")
            or role not in ("train", "holdout")):
        raise ValueError("invalid anchor metadata")
    location = current_location(status, limit=1)
    if location["state"] != "observed":
        return location
    return {"state": "captured", "sample": {
        "marker_id": marker_id, "source_revision": source_revision,
        "map": {"x": map_x, "y": map_y}, "native": location["coordinates"],
        "standing_at": standing_at, "role": role, "telemetry_health": location["telemetry_health"],
        "identity": "user_confirmed",
    }, "note": "Save sample JSON locally. Confirmation is not proof of marker alignment. Entrance/other samples cannot fit a center transform."}
