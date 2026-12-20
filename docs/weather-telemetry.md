# Weather and status telemetry

Story Mode `world.weather_transition` reports raw `from_hash` and `to_hash` and a 0–1 `blend_to`; `null` means missing or invalid outputs. `world.player_drunk` is one Boolean observation or `null`, not a general effects inventory. No weather/status value is inferred from temperature or core drain.

[Native signature source](https://github.com/alloc8or/rdr3-nativedb-data/blob/master/natives.json): `GET_CURR_WEATHER_STATE` (`0x0AC679B2342F14F2`, `void(Hash*, Hash*, float*)`) and `_IS_PED_DRUNK` (`0x50F124E6EF188B22`, `BOOL(Ped)`). Existing Story Mode checks and publication cadence are preserved. Runtime debt: verify stable and changing weather endpoints against the in-game scene, normal/sober/drunk observations, and no publication outside Story Mode. The fixture/CI does not establish target-game semantics.
