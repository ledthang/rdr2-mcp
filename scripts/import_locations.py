"""Build a candidate dataset from an audited RDOMap JSON and user-curated marker metadata.

No network access, no game/native calls, no writes to packaged locations.json by default.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from locations import finite_number, MAX_LOCATIONS, validate_dataset  # noqa: E402

REPOSITORY = "jeanropke/RDOMap"
REVISION = "edae49df624b98dcaf957d1b0b965005e2174d94"
SOURCES = {
    "shops": ("data/shops.json", "207602d3813061de563ded75f679af457fe71ae7"),
    "singleplayer": ("data/singleplayer.json", "312113d417a8824395522ca29bb463fc4c586d20"),
}
MAX_ERROR_M = 25.0
SHOP_CATEGORIES = {"barber", "butcher", "doctor", "fence", "general_store", "gunsmith",
                   "photo_studio", "post_office", "saloon", "stable", "trapper"}


def source_markers(groups, kind):
    if kind not in SOURCES or not isinstance(groups, list):
        raise ValueError("invalid source")
    markers = {}
    for group in groups:
        key = group["key"]
        if kind == "shops" and key not in SHOP_CATEGORIES:
            continue
        if kind == "singleplayer" and not key.startswith("sp_"):
            continue
        for marker in group["locations"]:
            marker_id = marker["text"]
            if kind == "shops" and (not marker_id.startswith("shop_") or "_mp" in marker_id):
                continue
            if kind == "singleplayer" and not marker_id.startswith("sp_"):
                continue
            if marker_id in markers or not all(finite_number(marker.get(k), 1000) for k in ("x", "y")):
                raise ValueError("duplicate or invalid map marker")
            markers[marker_id] = {"x": marker["x"], "y": marker["y"], "category": key}
    return markers


def fit_axis(points):
    xs, ys = zip(*points)
    xmean, ymean = sum(xs) / len(xs), sum(ys) / len(ys)
    spread = sum((x - xmean) ** 2 for x in xs)
    if spread < 1e-6:
        raise ValueError("degenerate training axis")
    slope = sum((x - xmean) * (y - ymean) for x, y in points) / spread
    if not math.isfinite(slope) or abs(slope) < 1e-6:
        raise ValueError("degenerate calibration scale")
    return slope, ymean - slope * xmean


def fit_calibration(samples, markers, revision, max_error_m=MAX_ERROR_M):
    """Axis-swapped fit with independent marker holdouts, no extrapolation allowed."""
    if (not isinstance(samples, list) or not 6 <= len(samples) <= 500
            or not finite_number(max_error_m, MAX_ERROR_M) or max_error_m <= 0):
        raise ValueError("invalid calibration samples or error limit")
    unique, map_points, native_points = set(), set(), set()
    training, holdout = [], []
    for s in samples:
        marker_id = s["marker_id"]
        marker = markers.get(marker_id)
        if (marker is None or marker_id in unique or s.get("source_revision") != revision
                or s.get("identity") != "user_confirmed" or s.get("standing_at") != "marker_center"
                or s.get("role") not in ("train", "holdout") or not isinstance(s.get("map"), dict)
                or not isinstance(s.get("native"), dict)):
            raise ValueError("ambiguous, duplicated or foreign calibration control")
        if not all(finite_number(s["map"].get(k), 1000) and s["map"][k] == marker[k] for k in ("x", "y")):
            raise ValueError("control coordinates do not match source marker")
        if not all(finite_number(s["native"].get(k)) for k in ("x", "y", "z")):
            raise ValueError("invalid native coordinates")
        mp = (marker["x"], marker["y"])
        np = (s["native"]["x"], s["native"]["y"])
        if mp in map_points or np in native_points:
            raise ValueError("control coordinates must be distinct")
        unique.add(marker_id)
        map_points.add(mp)
        native_points.add(np)
        (training if s["role"] == "train" else holdout).append((marker_id, mp, np))
    if len(training) < 4 or len(holdout) < 2:
        raise ValueError("need at least four training and two independent holdout controls")
    x_scale, x_offset = fit_axis([(mp[1], np[0]) for _, mp, np in training])
    y_scale, y_offset = fit_axis([(mp[0], np[1]) for _, mp, np in training])
    bounds = {f"{axis}_{edge}": fn(mp[i] for _, mp, _ in training)
              for i, axis in enumerate(("x", "y")) for edge, fn in (("min", min), ("max", max))}
    fit = {"kind": "swapped_independent_axes_v1", "x_scale": x_scale, "x_offset": x_offset,
           "y_scale": y_scale, "y_offset": y_offset, "training_bounds": bounds}
    def errors(controls):
        out = []
        for marker_id, mp, np in controls:
            estimated = transform(fit, *mp)
            if estimated is None:
                raise ValueError("holdout lies outside training bounds or invalid game coordinate")
            error = math.hypot(estimated["x"] - np[0], estimated["y"] - np[1])
            out.append({"marker_id": marker_id, "error_m": error})
        return out
    training_errors, holdout_errors = errors(training), errors(holdout)
    maximum = max(e["error_m"] for e in training_errors + holdout_errors)
    if maximum > max_error_m:
        raise ValueError("calibration fails residual threshold")
    return {**fit, "train_errors": training_errors, "holdout_errors": holdout_errors,
            "observed_max_error_m": maximum, "limit_m": max_error_m,
            "note": "Measured residual bound on supplied controls only; not a geographic error guarantee."}


def transform(fit, map_x, map_y):
    b = fit["training_bounds"]
    if not (b["x_min"] <= map_x <= b["x_max"] and b["y_min"] <= map_y <= b["y_max"]):
        return None
    x = fit["x_scale"] * map_y + fit["x_offset"]
    y = fit["y_scale"] * map_x + fit["y_offset"]
    if not all(finite_number(v) for v in (x, y)):
        return None
    return {"x": x, "y": y, "z": None}


def import_dataset(groups, curated, *, kind, revision=REVISION, samples=None, max_error_m=MAX_ERROR_M):
    markers = source_markers(groups, kind)
    if not isinstance(curated, list) or not 1 <= len(curated) <= MAX_LOCATIONS:
        raise ValueError("need a bounded curated marker list")
    # The same source file/revision and actual marker XY are mandatory for each sample.
    calibration = None if samples is None else fit_calibration(samples, markers, revision, max_error_m)
    path, blob = SOURCES[kind]
    out = {"schema_version": 1, "dataset_id": f"rdomap-{kind}-{revision[:12]}",
           "source": {"repository": REPOSITORY, "revision": revision, "path": path,
                      "blob_sha1": blob, "license": "Unlicense"},
           "calibration": calibration, "locations": []}
    for item in curated:
        marker_id = item["marker_id"]
        marker = markers.get(marker_id)
        if marker is None or item.get("story_mode_confirmed") is not True:
            raise ValueError("marker unavailable or Story Mode identity unconfirmed")
        if not isinstance(item.get("evidence"), str) or not item["evidence"].strip():
            raise ValueError("Story Mode curation evidence required")
        # Fail closed: explicit chapter gate and spoiler flag; unknown sensitive locations
        # require a separate spoiler opt-in. Never derive these from the Online file.
        if "chapter_min" not in item or "spoiler_sensitive" not in item:
            raise ValueError("explicit chapter and spoiler metadata required")
        if kind == "singleplayer" and item["spoiler_sensitive"] is not True:
            raise ValueError("Story Mode collectible markers must be spoiler-sensitive")
        coords = transform(calibration, marker["x"], marker["y"]) if calibration else None
        out["locations"].append({
            "id": marker_id, "name": item["name"], "category": marker["category"],
            "aliases": item.get("aliases", []), "region": item.get("region"),
            "chapter_min": item["chapter_min"], "spoiler_sensitive": item["spoiler_sensitive"],
            "semantics": item["semantics"], "source_marker_id": marker_id,
            "story_mode_evidence": item["evidence"], "map_coordinates": {"x": marker["x"], "y": marker["y"]},
            "coordinates": coords, "coordinate_state": "calibrated_estimate" if coords else "map_only",
            "uncertainty_m": calibration["observed_max_error_m"] if coords else None,
        })
    out["locations"].sort(key=lambda item: item["id"])
    return validate_dataset(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", required=True, choices=SOURCES)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--curated", required=True, type=Path)
    parser.add_argument("--anchors", type=Path)
    parser.add_argument("--max-error-m", type=float, default=MAX_ERROR_M)
    parser.add_argument("--out", required=True, type=Path, help="Candidate dataset path for review")
    args = parser.parse_args()
    raw = args.source.read_bytes()
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    if blob != SOURCES[args.kind][1]:
        parser.error("source file SHA does not match audited RDOMap revision")
    if args.out.resolve() == (Path(__file__).resolve().parents[1] / "mcp_server/locations.json").resolve():
        parser.error("refusing to overwrite packaged dataset; review the generated candidate separately")
    result = import_dataset(json.loads(raw), json.loads(args.curated.read_text(encoding="utf-8")),
                            kind=args.kind,
                            samples=json.loads(args.anchors.read_text(encoding="utf-8")) if args.anchors else None,
                            max_error_m=args.max_error_m)
    with args.out.open("x", encoding="utf-8") as fp:
        json.dump(result, fp, indent=2, allow_nan=False)
        fp.write("\n")


if __name__ == "__main__":
    main()
