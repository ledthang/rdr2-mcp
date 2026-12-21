# Advisory planning and portable bookmarks

`rdr2_plan_activity` is registered over local stdio and existing authenticated
live HTTP (explicit `--live-http` only). Offline HTTP is unchanged. It returns bounded nearby map references
from a fresh Story Mode sample. The optional chapter is caller-declared;
spoilers stay disabled. Distances are XY references, not routes or proven
unlock/spawn locations. The response does not carry candidate coordinates.
Choose town, landmark, trapper, fence, hunting area (`hunting_area`), camp or
gunsmith. Optional `query` matches a candidate ID, exact name or known alias
(case insensitive), after category and chapter filtering. Each returned reference
retains dataset provenance and calibration uncertainty if available.

To enable `rdr2_create_bookmark`, set `RDR2_ENABLE_BOOKMARKS=1` in the Python
server process and restart the MCP client. Confirm each capture. The tool
returns a versioned portable record with your exact in-game location, so
share it only if intended. There is no disk write, database change, GPS
mutation, background collection, or HTTP exposure for bookmarks.

For material arithmetic and optional distinct live camp/cargo observations see
[SATCHEL_PLANNING.md](SATCHEL_PLANNING.md). For the explicit offline persistence
workflow see [BOOKMARKS.md](BOOKMARKS.md). Pearson stock and crafting unlocks
remain unverified, as do calibrated destinations; no automatic GPS is provided.
