# Story Mode weapon ammo subtypes

The existing per-weapon `ammo` values and deduplicated `ammo_pools` remain
unchanged. Equal observed pool IDs refer to the same sampled pool, not separate
inventory totals. The new `player.active_weapon_ammo_subtypes` field samples at
most five subtype counts in a single family of the observed equipped weapon.
A known native-reported type chooses the family: revolver, pistol, repeater,
rifle, or shotgun. An unsupported or missing type returns null **without**
subtype reads. Bow continues to have its existing separate arrow field.

`reported_type_hash` is the raw native result; it is not asserted to identify
the cartridge currently loaded in the chamber. Counts are shared ped-level
observations, not per-weapon magazine counts, ownership, availability of
crafting recipes, or a full ammo inventory. A native zero is retained; a missing
native result or negative sentinel becomes null. No game writes are involved.

Native evidence: [GET_PED_AMMO_TYPE_FROM_WEAPON](https://www.rdr2mods.com/nativedb/index/_namespace83/get_ped_ammo_type_from_weapon/)
is `Hash(Ped, Hash)` (0x7FEAD38B326B9F74);
[GET_PED_AMMO_BY_TYPE](https://www.rdr2mods.com/nativedb/index/_namespace83/get_ped_ammo_by_type/)
is `int(Ped, Hash)` (0x39D22031557946C1). Both are already used by this bridge
and independently indexed by [NativeDB](https://github.com/alloc8or/rdr3-nativedb-data/tree/df1faf3c35d7f3104cf86175cdbb8a92fa1643ab).
Rockstar's [PC manual](https://media-rockstargames-com.akamaized.net/rockstargames-newsite/img/manuals/en_us/RDR2-PC-MANUAL-EN.pdf)
lists the Story Mode ammunition variants. The small selected identifier hashes
are individually corroborated by the community
[ammo type reference](https://github.com/femga/rdr3_discoveries/blob/02ee7945b9e357f75b79bd6e568c5a30b3d78a01/weapons/ammo_types.lua);
only numeric game identifiers are used, no reference code copied.
The unlicensed jonas-lundahl trainer was checked for evidence of a broader ammo
reader; it provides no additional suitable implementation reference.

**Pending real-game checks:** with two owned revolvers, compare the active
family's regular and alternative subtype UI counts, switch subtype, fire once,
observe only the corresponding shared pool change, compare shotgun types, and
verify no extra data with the bow or unarmed. Also compare existing degradation
and supported barrel bits before/after cleaning or changing a barrel. Wider
component coverage and exact round-in-chamber semantics remain unknown.
