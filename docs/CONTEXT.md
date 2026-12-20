# Unified context API

`rdr2_context()` returns a single bounded snapshot from the same verified status path as
`rdr2_status()`. It never calls multiple live tools or polls native diagnostics.
A disconnected/stale/unverified/incompatible sample returns no live sections.
The response includes a context schema version, server context API revision,
native API revision (null for legacy bridges), expected native wire schema,
producer ID, sequence, capture time, age and per-section availability.

State semantics:
- observed: section present, not independently verified in the game UI.
- partial: incomplete catalog/mission flag, not a full inventory or objective reader.
- inactive: the bridge reports no active horse.
- unavailable: no appropriate data. Never interpret as an empty inventory or zero.

Some native readers refresh less often than the enclosing snapshot. The enclosing
sample identity is not a claim that every read has the same native execution time.
The API revision is not a build SHA or a claim about the installed game version.
`auxiliary_capabilities` describes this server separately from live data:
- `native_diagnostics` is `registered` only for opt-in authenticated live HTTP;
  this does not imply native probes are enabled or currently available.
- `live_snapshot_recording` is `configured` only while a recorder is configured;
  this does not imply a successful write or expose the database path.
- `historical_replay` is `offline_cli` (see [runbook](RUNBOOK.md)); history never
  supplies live sections. The context call does not poll diagnostics or read history.

Live validation debt: install the matching ASI and Python package, compare
`rdr2_context` sample metadata with `rdr2_status`, verify active/inactive horse,
then return to the main menu and verify context no longer shows player data.

## Optional nearby wildlife (#38)

Set `RDR2_ENABLE_NEARBY_ANIMALS=1` in the game's environment before launch.
This read-only Story Mode sampler accepts only the optional ScriptHookRDR2
SDK export `worldGetAllPeds(int*, int)`; an older hook without it keeps core
telemetry working. It does not call the undocumented buffer-layout native,
perform memory scanning, or mutate entities. The SDK call gets 32 slots;
we inspect candidates only within a best-effort 5 ms budget, at most once
per two seconds, and emit at most 8 closest observed valid wildlife records
within 100 m. The SDK call and any individual native call cannot be preempted.

The context section is explicitly partial even when empty: this is a capped
view of loaded peds, not an animal census, visibility check, or spawn forecast.
Species uses the observed native animal type hash. Quality is the observed raw
0–2 result or null, not a verified UI/star label. Bad coordinates, humans,
horses, dead entities and invalid handles are excluded. Sample distance and
position are from the reported sample age, not continuously updated. A disabled
or unverified sample is unavailable; optional data never truncates core telemetry.

Sources checked: the owner-provided [ScriptHook SDK notes](https://github.com/jonas-lundahl/rdr2-trainer/blob/b6ccd9b49dafe975fca0eb191e9dede1d2459116/docs/forcefield-sdk.md)
and [read-only enumeration example](https://github.com/jonas-lundahl/rdr2-trainer/blob/b6ccd9b49dafe975fca0eb191e9dede1d2459116/src/mods/animal_compendium_lines/animal_compendium_lines.cpp)
describe the bounded SDK API and animal type getter. The [independent import table](https://github.com/codeByAlexff/garrys-redemption/blob/4ada8a12a85d6f30e2c6485970792cc1b837c6ac/rdr2/scripthook_imports.def)
corroborates the x64 symbol; the [RDR2 native database](https://www.rdr2mods.com/nativedb/index/ped/page/20/)
lists the read-only quality getter. No third-party code or assets are included.

Real-game debt: use matching ASI/Python packages, compare a known live animal's
species and quality with Story Mode using the cap/radius caveats, verify no
horses or humans are reported, confirm disabled/missing-export behavior, and
confirm returning to the menu removes the section.
