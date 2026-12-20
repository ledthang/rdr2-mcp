# Challenge telemetry evidence and live validation debt (#35)

The game UI showed Horseman I at 1/5 after a mounted rabbit kill, but the previous
ASI reported 0/5. Master Hunter II showed 0/3 in both. Matching a zero is not proof
that an objective counter is correct.

## Evidence

- The community [STATS native reference](https://www.rdr2mods.com/nativedb/index/_namespace64/)
  documents `CHAL_GET_NUM_RANKS_COMPLETED(Hash)` (0x58CB53DB63F84DE9),
  `CHAL_GET_MAX_RANKS(Hash)` (0x58CB53DB63F84DEA), and
  `CHAL_IS_GOAL_ACTIVE(Hash, Hash)` (0x04DAC3929796EB87). The ASI uses these reads
  on the existing bounded Story Mode game-thread cadence.
- The nine challenge roots and all 139 existing goal IDs were checked against
  [femga's challenge research](https://github.com/femga/rdr3_discoveries/tree/master/Stats/Challenges)
  and [goal catalog](https://github.com/femga/rdr3_discoveries/blob/master/AI/EVENTS/challenge_goals.lua),
  including Horseman I (ACW_HORSE_RANK_01_RABBITS, 0x3F17F64C) and Master Hunter II
  (ACW_HUNT_RANK_02_RABBITS, 0x22F94AE2). No ID replacement is justified by that evidence.
- `CHAL_ACHIEVEMENT_GET_PROGRESS_INT` (0x808712E428F697B8) and
  `CHAL_ACHIEVEMENT_IS_COMPLETE` (0x77B97A827739D434) have two hash parameters,
  but the [native reference](https://www.rdr2mods.com/nativedb/index/_namespace64/page/2/)
  does not identify them as a Story Mode objective reader. Independent
  [achievement-sync source](https://github.com/rootBrz/RDR2RGLAchievementsSyncBlock/blob/da502707c958724f4aef95aeab6559e51c8cb548/samples/RDR2RGLAchievementSyncBlock/script.cpp)
  uses the pair for achievements, not ordinary challenge ranks.
- The [challenge events research](https://github.com/femga/rdr3_discoveries/blob/master/AI/EVENTS/README.md)
  documents UPDATE and COMPLETE events containing a goal hash only. These are not
  authoritative counts and cannot reconstruct progress made before attaching.

No verified read-only objective counter was found. Do not substitute lifetime
kill stats, event counts, inactive goals, achievement progress or guessed natives
for a goal's actual progress. No external code/assets were incorporated.

## Contract

- Valid rank reads are labeled `rank_state: observed`; a missing or inconsistent
  read is unavailable, not zero. The server no longer clamps old rank samples:
  an ASI without the new marker must be updated.
- The current rank and catalog objective/target may be displayed even though
  live progress and goal completion remain null. A goal's `active` flag alone
  is not its completion state.
- Whole-save aggregate counts and percentage are null unless all nine rank
  reads are valid; `observed_ranks_completed` and `categories_observed` report
  partial coverage. Multi-goal completion counts remain null if any constituent
  completion is unknown.
- Typed observed progress (future supported reader) can report zero or nonzero
  and a rank transition is driven by the new rank sample, not inferred from a
  progress threshold. No current native path asserts this state.

## Deferred runtime acceptance

After a matching ASI/server deployment in Story Mode, compare the new rank
and active goal states with the game challenge UI, including fresh rank 0,
Horseman I after a mounted rabbit kill, Master Hunter II before/after legitimate
progress, and a completed rank/next rank transition. Capture the UI values and
matching telemetry/diagnostic snapshot with producer and sequence. Repeat after
a save reload and for a multi-goal category.

The fix prevents known misleading progress display, but actual numerical
objective progress remains unsupported until a verified read-only reader is
implemented and checked against those observations; issue #35 retains this
runtime/research debt. No game test is claimed by the unit fixtures.
