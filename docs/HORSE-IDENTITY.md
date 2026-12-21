# Horse identity and stamina

Selection is ridden, registered active, registered owned, then last ridden.
Legacy active means a selected horse is spawned. Stamina is a nullable 0–1
ratio from [NativeDB](https://github.com/alloc8or/rdr3-nativedb-data).

Python may enrich an observed model hash with breed/coat and provenance from
a versioned, bounded 12-model Story Mode catalog. It preserves known native
labels and never guesses missing IDs, personal names, or stable inventory.
The existing five recognized models are retained; seven additions are
explicitly named in the [Rockstar PC Story Mode notes](https://www.rockstargames.com/newswire/article/398a45525ka319/Red-Dead-Redemption-2-For-PC-Now-Available-to-Pre-Purchase-via-the-Roc).
Red Chestnut maps only to the PC variant, not its otherwise ambiguous sibling.

The repository-wide [MIT attribution](RDR2-HASHDATABASE-LICENSE.txt) covers
model IDs from [Peds.json at the pinned revision](https://github.com/Sarbatore/RDR2-HashDatabase/blob/8ed25bec94a0c166733f7250a55b6d21284e7e2f/Peds.json).
That broad catalog contains Online and unique models: the importer iterates
only reviewed entries and validates their hashes; it does not import unknown
prefix matches. To reproduce, obtain that exact Peds.json and run
`python scripts/import_horse_catalog.py Peds.json --output mcp_server/data/horses.v1.json`.
Live debt: compare one added coat and an unlisted model; verify no name
invention, check sprint/refill, dismount and switch horses.

## Raw bonding observations

The selected live ped's own attribute index 7 is sampled via the two fixed,
read-only NativeDB calls `GET_ATTRIBUTE_RANK(Ped, int)` (0xA4C8E23E29040DE0)
and `GET_ATTRIBUTE_POINTS(Ped, int)` (0x219DA04BAA9CB065).
The [NativeDB entries and PA_BONDING enum](https://github.com/alloc8or/rdr3-nativedb-data/blob/df1faf3c35d7f3104cf86175cdbb8a92fa1643ab/natives.json)
give the int signatures and index. The [trainer's read-only horse sampling reference](https://github.com/jonas-lundahl/rdr2-trainer/blob/b6ccd9b49dafe975fca0eb191e9dede1d2459116/src/mods/horse/horse.cpp)
corroborates the points getter on a live Story Mode horse. No code or global
layout is imported from that unlicensed repository, and none of its setters
are used.

`bonding_rank` is now nullable (valid raw rank 0–4); `bonding_points_raw` is
a nullable nonnegative signed-int native observation. A missing horse, null
native result, negative value or out-of-range rank is not fabricated as zero.
Points do not imply a UI percentage or points-to-next-level and may differ
for a different selected ped. The default Story Mode checks still apply.

Custom name stays null: NativeDB's generic character-name override getter
is not documented as a stable horse-name getter, and the named trainer does
not provide such a read. Do not dereference an unverified native string
pointer or read saved horse records. Horse breed/coat beyond the approved
catalog remains unsupported.

Live debt (#59): compare rank and points within one chosen horse's sample
before/after feeding or grooming, compare a rank transition, then switch
mounts and verify observations follow the selection. Test a session without
a selected spawned mount, and confirm both bonding fields are null. Raw
points need not equal a UI percentage.
