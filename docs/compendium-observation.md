# Nearby animal compendium observation

This is not a compendium inventory or completion percentage. The existing opt-in nearby animal output in Story Mode may carry `compendium_observed` on a retained animal. `true`/`false` are raw observations from `COMPENDIUM_WAS_ANIMAL_OBSERVED(Ped)` and only used when `COMPENDIUM_GET_ENTRY_BY_PED_INDEX(ANIMALS, ped)` supplies a nonnegative signed index. `null` means absent, invalid, without a confirmed entry, or outside the sampler budget. No catalog entries or global progress are enumerated, no composite counters are called, and no ped handles are retained or exposed.

The two fixed signatures are documented in [RDR3 native data](https://github.com/alloc8or/rdr3-nativedb-data/blob/master/natives.json) (`0x1CFA0219D8E1CF25`, `0x23B5E9C5160BC04F`). The [trainer's build-1491 notes](https://github.com/jonas-lundahl/rdr2-trainer/blob/b6ccd9b49dafe975fca0eb191e9dede1d2459116/docs/animal-compendium-lines.md) independently use these for the current loaded animal. No trainer code is imported.

Live validation debt: compare an eligible local animal before and after study with the Story Mode compendium UI, verify unsupported/budget-limited rows stay unknown, and ensure mode loss or disabling nearby sampling removes the output. This is not proof of discoveries, tracked/killed/skinned counts, or completion.

## Optional Story Mode category discovery counts

Set `RDR2_ENABLE_COMPENDIUM_PROGRESS=1` in the **game process environment** and restart
with the matching ASI. Only a positively identified `RDR2.exe` file version
**1.0.1491.50** is supported. Other or unverified builds do not invoke these natives.
The existing Story Mode and player identity guards still apply. The authenticated
status and unified `rdr2_context` expose a `compendium` section; without it,
context explicitly reports unavailable. The section refreshes with the existing
slower Story Mode challenge/camp/trinket sample (about once per second). It is
not polled by HTTP and never invokes game writes.

Seven fixed category counts are queried: animals, equipment, fish, gangs,
horses, herbs and weapons. `discovered` is the raw observed count (zero is valid);
null means unavailable or outside the budget. The optional `story_completion_goal`
is the Progress > Total Completion threshold, **not** the full compendium entry
total or percentage. The gangs goal is a separately observed value, not guessed.
Per-entry completion, full compendium totals, undiscovered identities, and map
spoilers are not exposed. The section is explicitly partial even if all seven
counts were observed. Only up to eight native calls per refresh are attempted,
with a 5 ms between-call budget. Optional output is dropped if it cannot fit
the existing bounded snapshot.

Evidence: the [pinned 1491.50 Story Mode pause-menu script](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/pause_menu.ysc.c#L3687-L3720)
pairs the same seven hashes with completion thresholds, and the
[corresponding Progress labels](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/pause_menu.ysc.c#L4841-L4859)
identify discoveries. Its [completion formula](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/pause_menu.ysc.c#L1593-L1599)
corroborates that thresholds are for total Story Mode completion. The NativeDB
[pinned signature data](https://github.com/alloc8or/rdr3-nativedb-data/blob/df1faf3c35d7f3104cf86175cdbb8a92fa1643ab/natives.json)
reports `int(Hash category)` for both `0x729D52F61A5A9E22` and
`0x729D52461AEA9E22`; the latter is only used with GANGS in SP scripts.
The MIT-licensed [unofficial companion](https://github.com/golubaca/rdr2-unofficial-companion/blob/a9f84e4f52f776da2678925349e55cc5307494cb/plugin/src/lib.rs#L63-L74)
independently uses the category count. Native signatures and scalar facts
were researched; no third-party trainer or decompiled code was copied.

Live validation debt: compare the seven counters to Story Mode Compendium
and Progress > Total Completion before/after discovering an animal or herb;
verify thresholds are not confused with full category totals, verify restored
save and mode loss never leak stale data, and verify opt-out or unknown builds
produce unavailable rather than zero. Fixture coverage does not prove runtime accuracy.
