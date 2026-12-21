# Story Mode per-state bounty (experimental)

This feature is off by default. Set `RDR2_ENABLE_STATE_BOUNTY=1` in the game
process environment before starting the matching ScriptHook/ASI build. The
existing (authenticated) telemetry path exposes `player.bounty_by_state` in
player/context/status output. No new MCP tool, HTTP route, native invocation,
setter, teleport, memory scan, or background worker is added. The existing
`bounty_raw` field remains unchanged; it is not used to guess other states.

The reader performs at most seven fixed scalar reads per sample through the
existing SDK `getGlobalPtr` accessor, only on the game thread after Story Mode
and player identity validation. The existing end-of-sample Story Mode/identity
checks still gate publication. It requires positively identified RDR2.exe file
version **1.0.1491.50**, the current Post Office script's Story branch
selector (`-1`), and the expected six-record array header before reading the
five ordinary Post Office states. The sixth record is deliberately excluded
as the script excludes it from normal bounty payment sums. No value from that
record is read. A changed version, absent SDK, invalid mode/header, or no valid
values produces `{"state":"unavailable","by_state":null}`.

Available samples include `layout_build`, `source`, `unit: "cents"`, and
`by_state` (Ambarino, New Hanover, Lemoyne, West Elizabeth, New Austin; keys
are lowercase snake_case). `observed` means five values passed validation;
`partial` means at least one value is observed but another is unavailable.
A successful zero means no recorded bounty; missing slots and values outside
0–150000 cents are `null`. The schema preserves raw integral game currency
without converting it to float dollars or treating absent values as zero.

## Source evidence and limitations

The supplied [trainer bounty reader](https://github.com/jonas-lundahl/rdr2-trainer/blob/b6ccd9b49dafe975fca0eb191e9dede1d2459116/src/mods/bounty/bounty.cpp)
only reads the current jurisdiction via the single-player-argument native.
NativeDB [`LAW::GET_BOUNTY`](https://noloxoyt.github.io/RRDR2/n/law/GET_BOUNTY.html)
also takes a player, not a jurisdiction. The existing SDK scalar accessor
allows the fixed Post Office Story Mode path instead:

- Exact build [Post Office read path and mode discriminator](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_post_office.ysc.c#L40258-L40267)
  and [ordinal bounds/UI price binding](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_post_office.ysc.c#L56739-L56769).
- The [decompiler's array operator](https://github.com/jostster/RAGE-Script-Decompiler/blob/4fe8174525ccf35a95dcc5c83834f4f7b4d3c36a/RAGE%20Script%20Decompiler/Function.cs#L1197-L1207)
  and [emitted index/width](https://github.com/jostster/RAGE-Script-Decompiler/blob/4fe8174525ccf35a95dcc5c83834f4f7b4d3c36a/RAGE%20Script%20Decompiler/Stack.cs#L944-L969)
  establish that the `/*12*/` marker is the array instruction's item width.
  The independent RDR2-targeting [SC-CL compiler's constant array accessor](https://github.com/NativeFunction/SC-CL/blob/8c095a24fba4e9f6c4c84a5b47ca169a67cf48e1/Include/ClangParsing/ASTVisitorLocal.cpp#L1884-L1910)
  computes one slot for the header plus the width times the index.
  The adjacent [next field at offset 431](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_post_office.ysc.c#L97608-L97619)
  corroborates exactly 1+6×12 slots from the field at offset 358.
- Exact build [ordinal-to-state labels](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_post_office.ysc.c#L102307-L102335)
  and [ordinary payment sum exclusion](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_post_office.ysc.c#L25333-L25344).
- The Story Mode [payment path](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_post_office.ysc.c#L69206-L69225)
  compares the raw value to the [cash balance](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_post_office.ysc.c#L30347-L30350)
  and forwards it to [payment helper](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_post_office.ysc.c#L79040-L79047),
  then [cash decrement](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_post_office.ysc.c#L88085-L88098).
  [NativeDB](https://www.rdr2mods.com/nativedb/index/_namespace41/_0x0c02dabfa3b98176/)
  documents cents-based cash balance. The current build [maximum permitted stored bounty](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_post_office.ysc.c#L97664-L97683)
  is 150000; values can also be subject to lower story limits.

Only facts about the layout and contract were referenced; no trainer code,
Rockstar script source or compiler/decompiler implementation is redistributed.
File version and array header checks reduce layout risk but are **not** a
live-game accuracy guarantee, especially for hotfix binaries retaining the
same version resource. This capability is optional and experimental.

## Deferred real-game validation (#59)

On matching file-version game, compare `player.bounty_by_state` with the
Post Office list for save files containing distinct nonzero amounts and
known zeroes across jurisdictions. Compare cents exactly to the UI dollar
amount times 100; check an ordinary user-initiated bounty payment, border
crossing, save reload, return to menu, and disabled opt-in. Prefer a copy of
an existing save for tests. Never use automated gameplay commands or write
script globals. If the reader is unavailable/partial on a supported build,
record the observed state and retain the debt. Disable the opt-in if results
are inconsistent; CI fixtures cover the layout contract and fail-closed
behavior, not the game process.
