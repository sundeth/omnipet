"""Jokenpo's rules (training/jokenpo_rules.py; owner D10, 2026-12-17): five
rounds against the pet, graded by the pet's wins: 3+ Excellent, 2 Great, 1
Good, 0 Bad; a draw helps neither; the pet mostly picks rock."""
import random
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from training import jokenpo_rules as J  # noqa: E402


class Rules(unittest.TestCase):
    def test_who_wins_a_round(self):
        self.assertEqual(J.outcome(J.SCISSORS, J.ROCK), "pet")
        self.assertEqual(J.outcome(J.ROCK, J.SCISSORS), "player")
        self.assertEqual(J.outcome(J.PAPER, J.PAPER), "draw")
        self.assertEqual(J.outcome(J.ROCK, J.PAPER), "pet")
        with self.assertRaises(ValueError):
            J.outcome("lizard", J.ROCK)

    def test_the_grade_counts_the_pets_wins(self):
        self.assertEqual([J.grade(n) for n in range(6)], [0, 1, 2, 3, 3, 3])

    def test_the_pet_mostly_picks_rock(self):
        rng = random.Random(7)
        picks = Counter(J.pet_pick(rng) for _ in range(4000))
        self.assertGreater(picks[J.ROCK], picks[J.PAPER] + 400)
        self.assertGreater(picks[J.ROCK], picks[J.SCISSORS] + 400)

    def test_a_match_plays_five_rounds(self):
        match = J.Match(random.Random(1))
        for _ in range(J.ROUNDS):
            player, pet, result = match.play(J.SCISSORS)
            self.assertEqual(result, J.outcome(player, pet))
        self.assertTrue(match.over)
        with self.assertRaises(RuntimeError):
            match.play(J.ROCK)
        wins = sum(1 for *_, r in match.rounds if r == "pet")
        self.assertEqual((match.pet_wins, match.grade, match.won), (wins, J.grade(wins), wins > 0))


if __name__ == "__main__":
    unittest.main()
