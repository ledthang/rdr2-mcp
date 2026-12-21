# Weather and selected player status


`world.weather_transition` retains the two raw native hashes and blend; the Python
`world.weather` companion decodes known identifiers with JOAAT, showing unknown
endpoints as null and not inferring a single dominant weather type. Identifiers
were checked against [femga's weather identifier reference](https://github.com/femga/rdr3_discoveries/blob/master/weather/weather_types.lua)
and the [community weather list](https://www.rdr2mods.com/wiki/pages/list-of-weather-types-in-rdr2-r7/).
The read signature is corroborated in [trainer environment notes](https://github.com/jonas-lundahl/rdr2-trainer/blob/b6ccd9b49dafe975fca0eb191e9dede1d2459116/docs/environment.md);
no trainer code or weather setter is incorporated. The additional fixed read
[`FIRE::IS_ENTITY_ON_FIRE(Entity)`](https://www.rdr2mods.com/nativedb/index/fire/is_entity_on_fire/)
(BOOL, `0x1BD7C371CE257C3E`) uses the current Story Mode ped and strict bool reader.
`world.status_effects` contains only selected drunk and on-fire flags; null means
unavailable, false is an observed negative, and coverage is not exhaustive.

Live debt (#59): compare normal and changing weather, drunk/not drunk and
naturally occurring fire/not on fire against the actual scene; no need to force
or change game state. Return to menu and verify no cached effects are exposed.
