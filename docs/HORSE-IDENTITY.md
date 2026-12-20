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
