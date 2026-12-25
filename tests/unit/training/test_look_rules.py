"""Look This Way!'s rules (training.look_rules; the Tamagotchi GEN1's game, a
training for every module, owner 2026-12-21).

* five rounds, all played; a round is the guess and the way the pet looked;
* the look is even odds whatever was guessed (owner: "keep even then"), for
  every pet: the guess never changes it;
* the grade (owner: "excellent be 5 of 5, then great 4 of 5, good 3 of 5 ...
  so the rewards work for all modules"): 5 right Excellent, 4 Great, 3 Good,
  0-2 Bad; won is three right or more, the device's heart.
"""
import os
import random
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

from training import look_rules as rules  # noqa: E402


class GradeTests(unittest.TestCase):
    def test_the_owners_grades(self):
        self.assertEqual([rules.grade(n) for n in range(6)],
                         [rules.BAD, rules.BAD, rules.BAD, rules.GOOD, rules.GREAT, rules.EXCELLENT])

    def test_won_is_three_right_or_more(self):
        for right in range(6):
            match = rules.Match(random.Random(1))
            match.rounds = [("left", "left")] * right + [("left", "right")] * (5 - right)
            with self.subTest(right=right):
                self.assertEqual(match.right, right)
                self.assertEqual(match.wrong, 5 - right)
                self.assertEqual(match.won, right >= 3)
                self.assertEqual(match.won, match.grade > rules.BAD)


class MatchTests(unittest.TestCase):
    def test_five_rounds_then_over(self):
        match = rules.Match(random.Random(2))
        for n in range(rules.ROUNDS):
            self.assertFalse(match.over)
            guess, looked = match.play("left" if n % 2 else "right")
            self.assertIn(looked, rules.SIDES)
        self.assertTrue(match.over)
        self.assertEqual(len(match.rounds), 5)
        with self.assertRaises(RuntimeError):
            match.play("left")

    def test_a_guess_is_a_side(self):
        with self.assertRaises(ValueError):
            rules.Match(random.Random(2)).play("up")

    def test_the_guess_never_changes_the_look(self):
        """The same luck, whatever is guessed: the looks are the rng's alone."""
        looks = []
        for guess in ("left", "right"):
            match = rules.Match(random.Random(5))
            for _ in range(rules.ROUNDS):
                match.play(guess)
            looks.append([looked for _guess, looked in match.rounds])
        self.assertEqual(looks[0], looks[1])

    def test_even_odds(self):
        rng = random.Random(11)
        n = 20000
        lefts = sum(1 for _ in range(n) if rules.look(rng) == "left")
        self.assertAlmostEqual(lefts / n, 0.5, delta=0.02)

    def test_the_match_asks_look_for_each_round(self):
        """``look`` is the one place the luck comes from (the game's tests fix it)."""
        from unittest import mock
        with mock.patch.object(rules, "look", side_effect=["right", "left", "left", "right", "left"]):
            match = rules.Match(random.Random(1))
            for _ in range(5):
                match.play("left")
        self.assertEqual(match.right, 3)
        self.assertEqual(match.grade, rules.GOOD)


if __name__ == "__main__":
    unittest.main()
