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
