"""Regression fixtures for #35, independent of any installed game or MCP dependencies."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from challenges import CHALLENGE_CATALOG, format_challenges


RABBIT_GOAL = "ACW_HORSE_RANK_01_RABBITS"


def rank_sample(completed, goals=()):
    return {
        "rank_state": "observed",
        "max_ranks": 10,
        "ranks_completed": completed,
        "active_rank": completed + 1 if completed < 10 else 0,
        "goals": list(goals),
    }


def goal_sample(goal_id, value=None, state="unavailable", active=True, complete=None):
    return {
        "id": goal_id, "progress_state": state, "progress": value,
        "complete": complete, "active": active,
    }


class ChallengeTests(unittest.TestCase):
    def test_live_repro_and_legacy_zero_are_not_claimed_as_progress(self):
        legacy = {"horseman": {
            "ranks_completed": 0, "max_ranks": 10, "active_rank": 1,
            "goals": [{"id": RABBIT_GOAL, "progress": 0, "complete": False, "active": True}],
        }}
        result = format_challenges(legacy, "horseman")
        self.assertEqual(result["rank_summary_state"], "unavailable")
        self.assertIsNone(result["challenges"]["horseman"]["ranks_completed"])
        self.assertIsNone(result["total_ranks_completed"])

        # Even with valid observed rank metadata, unqualified old objective
        # numbers are not exposed as progress (UI had 1/5, native had 0/5).
        raw = {"horseman": rank_sample(0, legacy["horseman"]["goals"])}
        horse = format_challenges(raw)["challenges"]["horseman"]
        self.assertEqual(horse["current_rank"], 1)
        self.assertEqual(horse["ranks_completed"], 0)
        self.assertEqual(horse["target"], 5)
        self.assertIsNone(horse["progress"])
        self.assertIsNone(horse["goal"]["complete"])
        self.assertNotIn("progress_text", horse)
        self.assertEqual(horse["progress_state"], "unavailable")

    def test_only_explicit_observed_progress_can_be_zero_or_nonzero(self):
        for value in (0, 1, 4):
            with self.subTest(value=value):
                raw = {"horseman": rank_sample(0, [goal_sample(RABBIT_GOAL, value, "observed")])}
                horse = format_challenges(raw)["challenges"]["horseman"]
                self.assertEqual(horse["progress"], value)
                self.assertEqual(horse["progress_text"], f"{value} / 5")
                self.assertEqual(horse["progress_state"], "observed")
        for value in (None, False, -1, 1.5, "1"):
            with self.subTest(value=value):
                raw = {"horseman": rank_sample(0, [goal_sample(RABBIT_GOAL, value, "observed")])}
                horse = format_challenges(raw)["challenges"]["horseman"]
                self.assertIsNone(horse["progress"])
                self.assertEqual(horse["progress_state"], "unavailable")

    def test_rank_transition_rejects_old_goal_and_never_infers_from_target(self):
        horse = format_challenges({
            "horseman": rank_sample(0, [goal_sample(RABBIT_GOAL, 5, "observed")])
        })["challenges"]["horseman"]
        self.assertEqual(horse["current_rank"], 1)
        next_goal = "ACW_HORSE_RANK_02_OBSTACLES"
        horse = format_challenges({"horseman": rank_sample(1, [
            goal_sample(RABBIT_GOAL, 5, "observed"),
            goal_sample(next_goal, 0, "observed"),
        ])})["challenges"]["horseman"]
        self.assertEqual(horse["current_rank"], 2)
        self.assertEqual(horse["goal"]["id"], next_goal)
        self.assertEqual(horse["progress"], 0)
        horse = format_challenges({"horseman": rank_sample(10)})["challenges"]["horseman"]
        self.assertIsNone(horse["current_rank"])
        self.assertTrue(horse["completed"])
        self.assertEqual(horse["progress_state"], "not_applicable")

    def test_partial_ranks_and_multi_goal_counts_are_not_false_zero(self):
        g = "ACW_GAMB_RANK_04_POKER_"
        raw = {"gambler": rank_sample(3, [
            goal_sample(g + "FNS", 1, "observed", False, True),
            goal_sample(g + "SDN", active=False),
            goal_sample(g + "VAL", active=None),
        ])}
        result = format_challenges(raw, "gambler")
        self.assertEqual(result["categories_observed"], 1)
        self.assertEqual(result["observed_ranks_completed"], 3)
        self.assertIsNone(result["total_ranks_completed"])
        self.assertIsNone(result["percent_complete"])
        gambler = result["challenges"]["gambler"]
        self.assertEqual(gambler["progress_state"], "partial")
        self.assertEqual(gambler["subgoals_total"], 3)
        self.assertIsNone(gambler["subgoals_completed"])
        self.assertIsNone(gambler["subgoals"][1]["complete"])
        self.assertFalse(gambler["subgoals"][1]["active"])
        self.assertIsNone(gambler["subgoals"][2]["active"])
        self.assertEqual(list(result["challenges"]), ["gambler"])

    def test_invalid_rank_samples_fail_closed_and_full_summary_is_exact(self):
        for patch in ({"max_ranks": 0}, {"ranks_completed": -1}, {"ranks_completed": True},
                      {"active_rank": 8}, {"rank_state": "unavailable"}, {"ranks_completed": 12}):
            raw = {"horseman": {**rank_sample(0), **patch}}
            horse = format_challenges(raw)["challenges"]["horseman"]
            self.assertEqual(horse["rank_state"], "unavailable")
            self.assertIsNone(horse["ranks_completed"])
            self.assertIsNone(horse["current_objective"])
        result = format_challenges({k: rank_sample(10) for k in CHALLENGE_CATALOG})
        self.assertEqual(result["total_ranks_completed"], 90)
        self.assertEqual(result["percent_complete"], 100)
        self.assertEqual(result["rank_summary_state"], "observed")
        self.assertEqual(len(result["categories_completed"]), 9)

    def test_default_native_reader_has_no_achievement_counter_calls(self):
        source = (Path(__file__).resolve().parents[1] / "mod_asi" / "src" / "main.cpp").read_text()
        reader = source.split("static bool TryBuildChallengesJson(", 1)[1].split(
            "static const char* LookupWeaponName", 1
        )[0]
        for native in ("0x808712E428F697B8", "0x77B97A827739D434"):
            self.assertNotIn(native, reader)
        for native in ("0x58CB53DB63F84DE9", "0x58CB53DB63F84DEA", "0x04DAC3929796EB87"):
            self.assertIn(native, reader)


if __name__ == "__main__":
    unittest.main()
