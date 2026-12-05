"""Unit tests for the comment reply bot's answer matching and line picking.

  python -m unittest tests.test_reply_comments
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import reply_comments as r  # noqa: E402
from reply_lines import REPLIES  # noqa: E402

PUZZLE = {"kind": "puzzle", "answer": ["6"]}
DOUBLE = {"kind": "puzzle", "answer": ["2", "4"]}
GRID = {"kind": "puzzle", "answer": ["d2"]}
RACE = {"kind": "race", "win": ["veg"], "lose": ["non-veg", "non veg"]}
MERGE = {"kind": "merge", "win": ["🦕", "dinosaur", "dino"]}


class Verdict(unittest.TestCase):
    def check(self, answer, cases):
        for text, want in cases:
            with self.subTest(text=text):
                self.assertEqual(r.verdict(answer, text), want)

    def test_puzzle_numbers(self):
        self.check(PUZZLE, [("6", "correct"), ("cup 6!", "correct"), ("six", "correct"), ("6️⃣", "correct"),
                            ("3", "wrong"), ("wow", "nudge"), ("", "nudge")])

    def test_puzzle_multiple(self):
        self.check(DOUBLE, [("2 and 4", "correct"), ("4,2", "correct"), ("2", "wrong"), ("2 4 5", "wrong")])

    def test_puzzle_grid(self):
        self.check(GRID, [("D2", "correct"), ("d 2", "correct"), ("d-2", "correct"), ("d3", "wrong")])

    def test_race_runner_up_never_counts_as_winner(self):
        self.check(RACE, [("veg", "correct"), ("non veg", "wrong"), ("Non-Veg all the way", "wrong"), ("gym", "wrong")])

    def test_merge_words_and_emoji(self):
        self.check(MERGE, [("🦕", "correct"), ("dinosaur!!", "correct"), ("elephant", "wrong")])


class Lines(unittest.TestCase):
    def test_every_kind_has_lines(self):
        for kind in ("puzzle", "merge", "race", "survive"):
            for verdict in ("correct", "wrong"):
                self.assertGreaterEqual(len(REPLIES[kind][verdict]), 5, f"{kind}/{verdict}")
        self.assertTrue(REPLIES["puzzle"]["nudge"])

    def test_no_duplicate_lines(self):
        for kind, verdicts in REPLIES.items():
            for verdict, lines in verdicts.items():
                self.assertEqual(len(lines), len(set(lines)), f"{kind}/{verdict}")

    def test_pick_avoids_repeats_until_exhausted(self):
        lines, used = REPLIES["merge"]["correct"], set()
        picked = [r.pick(lines, used) for _ in lines]
        self.assertEqual(sorted(picked), sorted(lines))
        self.assertIn(r.pick(lines, used), lines)  # then reuse is allowed

    def test_line_of_strips_mention(self):
        self.assertEqual(r.line_of("@some.user_1 Nice try!"), "Nice try!")


if __name__ == "__main__":
    unittest.main()
