"""HIGHER OR LOWER's rules (training.higher_lower_rules; the Tamagotchi GEN2's
game, a training for every module, owner 2026-12-22), as its program plays it
(utilities/TAMAGOTCHI/mechanics_classic.md 2.8):

* the next number is one of the other eight, each 1/8: the device's draw (r
  of 0-7, r + 1 at or above the number shown counted from 0), never the same,
  so no tie;
* five rounds, all played, each from the number the last one drew; the next
  game from the last game's last number, 5 at start-up;
* the grade is Look This Way!'s: 5 right Excellent, 4 Great, 3 Good, fewer
  Bad; won is three right, the device's heart;
* the best guess wins a round shown d max(d-1, 9-d)/8 of the time and a game
  95.3 % in the long run (measured on the device: 95.8 % of 1100 games).
"""
import os
import random
import sys
import unittest
from collections import Counter
from fractions import Fraction
from itertools import product

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

from training import higher_lower_rules as rules  # noqa: E402
from training import look_rules  # noqa: E402


class Fixed:
    def __init__(self, r):
        self.r = r

    def randrange(self, n):
        return self.r


class DrawTests(unittest.TestCase):
    def test_each_of_the_other_eight_once_for_the_eight_rolls(self):
        for shown in range(1, 10):
            with self.subTest(shown=shown):
                drawn = [rules.draw(shown, Fixed(r)) for r in range(8)]
                self.assertEqual(sorted(drawn), [n for n in range(1, 10) if n != shown])

    def test_the_devices_rule(self):
        # r at or above the number shown counted from 0 is r + 1
        self.assertEqual([rules.draw(5, Fixed(r)) for r in range(8)], [1, 2, 3, 4, 6, 7, 8, 9])
        self.assertEqual([rules.draw(1, Fixed(r)) for r in range(8)], [2, 3, 4, 5, 6, 7, 8, 9])
        self.assertEqual([rules.draw(9, Fixed(r)) for r in range(8)], [1, 2, 3, 4, 5, 6, 7, 8])

    def test_never_a_tie(self):
        rng = random.Random(4)
        shown = 5
        for _ in range(2000):
            drawn = rules.draw(shown, rng)
            self.assertNotEqual(drawn, shown)
            self.assertTrue(1 <= drawn <= 9)
            shown = drawn


class MatchTests(unittest.TestCase):
    def setUp(self):
        rules.remember(rules.START)
        self.addCleanup(rules.remember, rules.START)

    def test_five_rounds_each_from_the_last_drawn(self):
        match = rules.Match(random.Random(2))
        self.assertEqual(match.shown, 5, "5 at start-up")
        for _ in range(5):
            shown = match.shown
            guess, was, drawn = match.play(rules.HIGHER)
            self.assertEqual((guess, was), (rules.HIGHER, shown))
            self.assertEqual(match.shown, drawn)
        self.assertTrue(match.over)
        with self.assertRaises(RuntimeError):
            match.play(rules.LOWER)
        self.assertEqual(rules.last(), match.shown, "the next game starts from it")
        self.assertEqual(rules.Match(random.Random(3)).shown, match.shown)

    def test_a_guess_must_be_one(self):
        with self.assertRaises(ValueError):
            rules.Match(random.Random(1)).play("left")

    def test_right_wrong_grade_and_won(self):
        for right in range(6):
            match = rules.Match(random.Random(1))
            match.rounds = [(rules.HIGHER, 2, 7)] * right + [(rules.HIGHER, 7, 2)] * (5 - right)
            self.assertEqual((match.right, match.wrong), (right, 5 - right))
            self.assertEqual(match.grade, look_rules.grade(right))
            self.assertEqual(match.won, right >= 3)
        self.assertTrue(rules.right_of((rules.LOWER, 9, 1)))
        self.assertFalse(rules.right_of((rules.LOWER, 1, 9)))


class OddsTests(unittest.TestCase):
    """The device's game is easy, and stays so."""

    @staticmethod
    def best(shown):
        return rules.LOWER if shown > 5 else rules.HIGHER

    def test_a_round_with_the_best_guess(self):
        for shown in range(1, 10):
            wins = sum(rules.right_of((self.best(shown), shown, rules.draw(shown, Fixed(r)))) for r in range(8))
            self.assertEqual(Fraction(wins, 8), Fraction(max(shown - 1, 9 - shown), 8), shown)

    def test_a_game_with_the_best_guess(self):
        """Every one of the 8^5 draws: three right or more 90.3 % of games
        from 5 (the first round is even), 95.3 % in the long run, where a game
        starts from any number alike (the draw is symmetric: every number
        comes up as often as the others)."""
        def won_from(start):
            won = 0
            for rolls in product(range(8), repeat=5):
                shown, right = start, 0
                for r in rolls:
                    drawn = rules.draw(shown, Fixed(r))
                    right += rules.right_of((self.best(shown), shown, drawn))
                    shown = drawn
                won += right >= 3
            return won / 8 ** 5
        odds = [won_from(start) for start in range(1, 10)]
        self.assertAlmostEqual(odds[4], 0.903, delta=0.001)
        self.assertAlmostEqual(sum(odds) / 9, 0.954, delta=0.002)

if __name__ == "__main__":
    unittest.main()
