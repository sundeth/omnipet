"""
HIGHER OR LOWER's rules: the Tamagotchi GEN2's game (数字でドン!, 1997), a
training for every module beside the GEN1's Look This Way! (owner, 2026-12-22:
the name HIGHER OR LOWER kept, "go on with the coding").

The device's game, read off its running program (utilities/TAMAGOTCHI/
mechanics_classic.md 2.8, code 0x0606-0x06DD): five rounds, all played. A
round shows the current number, 1 to 9; the player says the next one is lower
or higher; the next is one of the other eight, each 1/8 (never the same, so
there is no tie), and it becomes the current number. Nothing of the pet's
counts. Three right of five make it happy (a heart). The next game starts
from the last game's last number (5 after start-up): here, for the session.

The grade is Look This Way!'s (owner, 2026-12-21: "so the rewards work for
all modules"): five right Excellent, four Great, three Good, fewer Bad. With
the best guess (lower above 5, higher below, either at 5) a round is won 7
times in 9 and a game 95 % of the time: the device's game is easy, and stays
so.
"""

import random

from training.look_rules import BAD, GOOD_AT, ROUNDS, grade

LOWER, HIGHER = "lower", "higher"
GUESSES = (LOWER, HIGHER)
LOWEST, HIGHEST = 1, 9
#: The number the first game starts from (the device's, after start-up)
START = 5

__all__ = ["BAD", "GOOD_AT", "ROUNDS", "grade", "LOWER", "HIGHER", "GUESSES", "START", "draw", "right_of",
           "last", "Match"]

_last = [START]


def last():
    """The number the next game starts from: the last game's last one."""
    return _last[0]


def remember(number):
    _last[0] = int(number)


def draw(shown, rng=None):
    """The device's draw after *shown*: r of 0-7, and if r is at or above
    *shown* counted from 0 it is r + 1; so one of the other eight numbers,
    each 1/8."""
    r = (rng or random).randrange(8)
    return r + 2 if r + 1 >= shown else r + 1


def right_of(row):
    """Whether a round (guess, shown, drawn) was guessed right."""
    guess, shown, drawn = row
    return (guess == HIGHER) == (drawn > shown)


class Match:
    """Five rounds: each the player's guess, the number shown and the one
    drawn after it."""

    def __init__(self, rng=None, first=None):
        self.rng = rng or random.Random()
        self.shown = last() if first is None else int(first)
        self.rounds = []                    # [(guess, shown, drawn)]

    @property
    def over(self):
        return len(self.rounds) >= ROUNDS

    @property
    def right(self):
        """The rounds guessed right so far."""
        return sum(1 for row in self.rounds if right_of(row))

    @property
    def wrong(self):
        return len(self.rounds) - self.right

    def play(self, guess):
        """The player's *guess* for the next number: the round as (guess,
        shown, drawn); the drawn number is shown next."""
        if self.over:
            raise RuntimeError("the match is over")
        if guess not in GUESSES:
            raise ValueError(f"not a guess: {guess!r}")
        result = (guess, self.shown, draw(self.shown, self.rng))
        self.rounds.append(result)
        self.shown = result[2]
        remember(self.shown)
        return result

    @property
    def grade(self):
        return grade(self.right)

    @property
    def won(self):
        """The training's success, as the other minigames report it: three
        right or more, the device's heart."""
        return self.grade > BAD
