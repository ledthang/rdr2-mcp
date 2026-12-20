# Location candidates and calibration

The shipped version-1 JSON dataset replaces the hardcoded bridge landmarks without asserting their accuracy. It records each candidate's stable ID, aliases, category, point/area semantics, chapter metadata, and the exact legacy repository revision as provenance. Duplicate aliases and the old synthetic clear/off coordinate are not separate POIs. Existing Z estimates are intentionally discarded: neither legacy XY nor any imported map estimate is GPS-ready. Chapter metadata describes a spoiler filter, not verified access or unlock state. Hunting candidates are areas, not spawn predictions.

## Live tools (Story Mode)

An authenticated live connection can use `rdr2_get_current_location`. It returns the current native XYZ, heading, raw/resolved zone names (existing provisional hash tables), snapshot producer, sequence, capture time and age, plus estimated distances to up to 20 locations. Optional `category`, `radius_m`, `limit`, `chapter`, and `allow_spoilers` narrow the candidates. No telemetry is returned if the player snapshot is unavailable or stale. Distances are straight-line XY in game units, not route length.

To calibrate an external map marker, first locate its actual marker center in Story Mode. Use `rdr2_capture_location_anchor` with the user-confirmed marker ID, source Git commit SHA, exact source map x/y, and `standing_at` (`marker_center`, `entrance`, or `other`). Set `role` to `train` or `holdout`, decide these roles before fitting, and explicitly confirm the call. Copy the returned `sample` JSON to a local anchors array. This call never stores data, continuously tracks, invokes another native, or changes the GPS. Only marker-center controls participate in calibration; entrances and uncertain observations are diagnostic-only.

## Source investigation and import

- [RDOMap at audited commit](https://github.com/jeanropke/RDOMap/tree/edae49df624b98dcaf957d1b0b965005e2174d94) has an [Unlicense](https://github.com/jeanropke/RDOMap/blob/edae49df624b98dcaf957d1b0b965005e2174d94/LICENSE). Its [shops](https://github.com/jeanropke/RDOMap/blob/edae49df624b98dcaf957d1b0b965005e2174d94/data/shops.json) contain Online-only records; the [singleplayer](https://github.com/jeanropke/RDOMap/blob/edae49df624b98dcaf957d1b0b965005e2174d94/data/singleplayer.json) file includes spoiler-sensitive collectibles. Source JavaScript passes x/y into Leaflet lat/lng markers, not game XYZ. Thus source coordinates stay separate from native coordinates. Import requires curated Story Mode identity evidence for every marker and rejects known MP IDs/categories; the allowlist alone does not prove a shop exists in Story Mode.
- [RDR2CollectorsMap](https://github.com/jeanropke/RDR2CollectorsMap/tree/6862adf48bc5ac3b070c0a9409c1db5b633a2b4f) also has an Unlicense and a native-coordinate file, but its stated scope is Online collector items. It is not an admissible Story Mode dataset or a validated cross-map control set here.
- [RDR2-Progress-Map](https://github.com/mcallist3r/RDR2-Progress-Map/tree/e58275a259b43de3aa2648bd22e42caa69cbe87b) had no declared repository license in the inspected revision. Do not import its data or map assets without separate permission.

No external datasets, map tiles, icons, or text are vendored. The importer accepts only the audited RDOMap JSON blob for its kind; save it unchanged (including line endings). Curate records locally using source IDs. The source license does not confer rights over third-party assets; only marker facts are processed.

Example curation format (synthetic IDs and notes; replace with actual verified identifiers):

```json
[
  {
    "marker_id": "shop_fixture_fence",
    "name": "Example fence",
    "story_mode_confirmed": true,
    "evidence": "User verified this marker corresponds to the Story Mode location.",
    "semantics": "point",
    "chapter_min": null,
    "spoiler_sensitive": false,
    "aliases": [],
    "region": null
  }
]
```

Run from repository checkout:

```powershell
python scripts/import_locations.py --kind shops --source shops.json --curated curated.json --out candidates.json
python scripts/import_locations.py --kind shops --source shops.json --curated curated.json --anchors anchors.json --max-error-m 20 --out calibrated-candidates.json
```

The first output has map-space rows only. The second fits independent swapped axes (game X from map Y, game Y from map X) using at least four distinct training markers and two separate in-coverage holdouts. All samples must match the source revision and actual marker coordinates. A maximum residual over **both** sets above the chosen threshold (at most 25 game units) rejects the fit. Points outside the training axis bounding rectangle remain map-only. The residual metric is measured on supplied points only, not an error bound throughout the region. Choose geographically distributed controls and independent interior holdouts. No calibration estimates Z. Neither command overwrites the shipped dataset or an existing candidate file.

The candidate dataset requires human review before inclusion; the legacy dataset remains active for now. The preliminary six-shop fit recorded in issue #50 is not shipped or treated as ground truth because the anchors were unverified and errors were high.

## Validation debt

- Capture actual paired marker-center map/native readings in game, including multiple distributed training and untouched holdout controls.
- Validate reverse-axis assumptions, residuals, outliers, and marker semantics. If the fit fails, investigate projection/rotation or region-specific effects rather than relaxing gates.
- Verify Story Mode existence and chapter restrictions for curated shop entries. Validate zones separately (#48).
- Terrain or route Z resolution and safe navigation are separate work; never invent Z or silently route to a legacy estimate.

The existing confirmed GPS tool is unchanged and should only receive coordinates independently validated for that destination.
