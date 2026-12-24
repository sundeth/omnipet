"""
Jokenpo's rules (the RakuRaku DinoKun's Game, a training for every module:
owner D10 and D17, 2026-12-17). The screens are still to design (the
minigame rework's rules); these are the rules they will play.

Rock, paper, scissors against the pet, five rounds, all played. As on the
device the pet has to win: "win 3 or more of 5 and its mood improves" (the
booklet), "let Dinkie Dino win at least three times out of the five games"
(Tamenagerie). The pet's wins grade the training (owner D10): 3 or more
Excellent, 2 Great, 1 Good, none Bad. A draw helps neither (the sources
disagree on whose it is; neither gives it to the pet).

The pet "mostly picks rock" (one video's narrator, one test shown), so it
picks rock half the time and paper or scissors a quarter each (ours). The
player who wants the pet to win picks scissors.
"""

import random

ROCK, PAPER, SCISSORS = "rock", "paper", "scissors"
HANDS = (ROCK, PAPER, SCISSORS)
#: What each hand beats
BEATS = {ROCK: SCISSORS, PAPER: ROCK, SCISSORS: PAPER}
ROUNDS = 5
#: The pet's picks, by weight (ours: "mostly picks rock")
PET_WEIGHTS = {ROCK: 2, PAPER: 1, SCISSORS: 1}

BAD, GOOD, GREAT, EXCELLENT = 0, 1, 2, 3


def pet_pick(rng=None):
    """The pet's hand for a round."""
    rng = rng or random
    return rng.choices(HANDS, weights=[PET_WEIGHTS[h] for h in HANDS])[0]


def outcome(player, pet):
    """A round: "pet" when the pet's hand wins, "player" when the player's
    does, "draw"."""
    if player not in BEATS or pet not in BEATS:
        raise ValueError(f"not a hand: {player!r}, {pet!r}")
    if player == pet:
        return "draw"
    return "pet" if BEATS[pet] == player else "player"


def grade(pet_wins):
    """The training's grade (0-3, Bad to Excellent) for the pet's wins."""
    return max(BAD, min(EXCELLENT, int(pet_wins)))


class Match:
    """Five rounds: each a hand from the player, the pet's own pick."""

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.rounds = []                    # [(player, pet, outcome)]

    @property
    def over(self):
        return len(self.rounds) >= ROUNDS

    @property
    def pet_wins(self):
        return sum(1 for *_, result in self.rounds if result == "pet")

    def play(self, player):
        """The player's hand for the next round: the round as (player, pet,
        outcome)."""
        if self.over:
            raise RuntimeError("the match is over")
        pet = pet_pick(self.rng)
        result = (player, pet, outcome(player, pet))
        self.rounds.append(result)
        return result

    @property
    def grade(self):
        return grade(self.pet_wins)

    @property
    def won(self):
        """The training's success, as the other minigames report it."""
        return self.grade > BAD
