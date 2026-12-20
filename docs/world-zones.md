# Story Mode zone telemetry

The existing game-thread zone native takes XYZ and an explicit zone type:
[community native data](https://github.com/alloc8or/rdr3-nativedb-data/blob/master/natives.json)
and [observed zone references](https://github.com/femga/rdr3_discoveries/tree/master/zones).
District selection (type 10) is also shown in the zone research; the
[radar experiment](https://github.com/femga/rdr3_discoveries/blob/master/graphics/minimap/radar/radar_configs.lua)
uses town type 1 and notes that these zones can differ from the game's exact volumes.
No new native or scan is added.

* Native state wins whenever a nonzero hash is returned. Known district-to-state
  assignments may provide an explicitly labeled `district_inferred` display
  fallback (not a bounty jurisdiction). Unmapped districts do not infer state.
* `town_status=outside_town_zone` means the type-1 query produced a zero slot,
  not that the player is outside a legal or populated boundary. Old snapshots
  without the Boolean `town_zone_read` cannot distinguish zero from no response.
* Unknown nonzero IDs remain raw; transport, authentication and spoiler gates
  are unchanged. This does not infer town from a nearby candidate or alter GPS.

Real-game debt: at an interior point in Valentine, the open Heartlands,
and a nearby district/state crossing, compare names and fresh native hashes
with the Story UI, including a town-edge crossing. Menu/disconnect must not
return prior location.
