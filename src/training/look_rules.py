"""
Look This Way!'s rules: the Tamagotchi GEN1's game (1996), a training for
every module (owner, 2026-12-21).

The device's game, read off its running program (utilities/TAMAGOTCHI/
mechanics_classic.md 1.6): five rounds, all played; in each the player says
left or right and the pet looks one way. Three right of five make it happy
(a heart). The pet's look is pure luck, even odds whatever was said, for
every pet, Tamagotchi or not (owner, 2026-12-21: "keep even then").

The grade (owner, 2026-12-21: "excellent be 5 of 5, then great 4 of 5, good
3 of 5 ... so the rewards work for all modules"): five right Excellent, four
Great, three Good, fewer Bad. Won is three or more, the device's heart.
"""

import random

LEFT, RIGHT = "left", "right"
SIDES = (LEFT, RIGHT)
ROUNDS = 5

BAD, GOOD, GREAT, EXCELLENT = 0, 1, 2, 3
#: The right guesses each grade needs: Good from three (the device's heart)
GOOD_AT = 3


def look(rng=None):
    """The way the pet looks: either, even odds (the guess plays no part)."""
    return (rng or random).choice(SIDES)


def grade(right):
    """The training's grade (0-3, Bad to Excellent) for *right* guesses of
    five: 5 Excellent, 4 Great, 3 Good, 0-2 Bad."""
    return max(BAD, min(EXCELLENT, int(right) - GOOD_AT + 1))


class Match:
    """Five rounds: each the player's guess and where the pet looked."""

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.rounds = []                    # [(guess, looked)]

    @property
    def over(self):
        return len(self.rounds) >= ROUNDS

    @property
    def right(self):
        """The rounds guessed right so far."""
        return sum(1 for guess, looked in self.rounds if guess == looked)

    @property
    def wrong(self):
        return len(self.rounds) - self.right

    def play(self, guess):
        """The player's *guess* for the next round: the round as (guess,
        looked)."""
        if self.over:
            raise RuntimeError("the match is over")
        if guess not in SIDES:
            raise ValueError(f"not a side: {guess!r}")
        result = (guess, look(self.rng))
        self.rounds.append(result)
        return result

    @property
    def grade(self):
        return grade(self.right)

    @property
    def won(self):
        """The training's success, as the other minigames report it: three
        right or more, the device's heart."""
        return self.grade > BAD
