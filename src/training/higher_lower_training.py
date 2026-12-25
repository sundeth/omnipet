#=====================================================================
# HigherLowerTraining (is the next number higher or lower?)
#=====================================================================
"""
HIGHER OR LOWER: the Tamagotchi GEN2's game (数字でドン!, 1997), a training for
every module beside the GEN1's Look This Way! (owner, 2026-12-22: the name kept,
"go on with the coding" on its mockup utilities/claude/ui_rework/
number_mockup.py). Its rules are training.higher_lower_rules: five rounds, all
played; a number 1-9 shown, the player says the next is lower or higher, the
next is one of the other eight, each 1/8; the right guesses are the grade (5
Excellent, 4 Great, 3 Good, fewer Bad; three right is the device's heart).

The device's game (utilities/TAMAGOTCHI/mechanics_classic.md 2.8): the
current number at the left, the pet in the middle waiting on a tick-tock; A
says lower, B higher; .4 to .7 s later the new number at the right and the pet
turned to look at it, always to the right; a right guess the sun beside its
joy, a wrong one the cloud beside its sulk; the new number is the next round's
current one; after the fifth round "3 VS 2", a face and a heart.

Here, on the GEN2's background (training.look_backdrop.PICTURE_GEN2, the owner's
Gen 2 picture), every pet of the party plays the one match (a Tamagotchi in
its own poses; a Digimon its side; Look This Way!'s look_frames):

    choose   the number shown on the card at the left, a question mark on
             the one at the right; they sway, tick and tock in turn; the two
             buttons on the strip nod in turn (Flashy Effects), HIGHER OR
             LOWER? between them. DOWN or LEFT says LOWER, UP or RIGHT HIGHER
             (or a click or a tap on the strip's left or right half); left
             alone for CHOOSE_MS, a guess is made at random (ours)
    turn     the button pressed down, the other dim, I SAY HIGHER; the pets
             make up their minds (a dip, Flashy Effects) for TURN_MS
    look     the new number turns up on the right card (a small drop, Flashy
             Effects); they look at it, to the right, with a hop
    verdict  at LOOK_MS: the round's egg lights (gold right, blue wrong), the
             card gold on a right guess, YES! or NO! between the cards, the
             pets' joy with the sun or their sulk with the cloud, the count on
             the strip, the round's tune. From SKIP_MS a press goes on (a
             guess guesses the next round at once, A only goes on); at
             VERDICT_MS it goes on by itself, from the number just shown

The next game starts from the last game's last number (the device's; 5 at
start-up). After the fifth round Look This Way!'s result: the grade's banner
(ui/banners/higher_lower.py, on the GEN2's print), the pets, the device's count;
its effects are the modules' own; a trophy for five of five (ours). The sounds
are the device's (the GEN1's program: the same tick-tock and tunes, chi_*).

Ours: the cards, the question mark, the strip and its buttons, the eggs, YES!
and NO!, the banners, the colours, the timer, the trophy. The device's: the
rounds, the draw, the digits, the look to the right, the sun and the cloud,
the count, the tunes, three of five.

Flash safety (minigame-rework.md): nothing alternates faster than the sway's
0.41 s beat; an egg, a card and the words change once a round. Pi budget:
every picture is made when the training is built, at the screen's whole
scale; a frame is blits.
"""
import math

import pygame

from core import runtime_globals
from training import higher_lower_rules as rules
from training.jokenpo_training import keyed
from training.look_backdrop import PICTURE_GEN2, Print
from training.look_training import LookTraining
from ui.components.minigame_banners import ease_back
from ui.fx_settings import flashy
from ui.minigames import higher_lower_art as art
from ui.minigames import look_art

GUESSES = rules.GUESSES
#: The steps (ms; the mockup's): a sway's beat while choosing; the pets
#: making up their minds; the reveal before the verdict (the device's .4-.7 s
#: after the press in all); the verdict, which a press skips from SKIP_MS
SWAY_MS = 410
TURN_MS = 300
LOOK_MS = 400
VERDICT_MS = 2000
SKIP_MS = 450
#: Left alone this long, a guess is made (ours; the device ends the game
#: after about 15 s without a press)
CHOOSE_MS = 8000
#: Motion with Flashy Effects (1x px; ms): the card's drop as it turns up, the
#: buttons' nod
CARD_DROP, CARD_MS = 8, 200
NOD = 2

#: The layout, 1x in the play's 240 square (training.kun_backdrop.box): the
#: cards left and right of the pets under the eggs; the buttons on the strip
CARD_TOP = 28
CARD_X = (8, 192)
WORD_TOP = CARD_TOP + 6
STRIP_TOP = 168
BUTTONS = ((rules.LOWER, 46), (rules.HIGHER, 194))
BUTTON_TOP = 18
#: The keys: what each says
KEYS = {"LEFT": rules.LOWER, "DOWN": rules.LOWER, "RIGHT": rules.HIGHER, "UP": rules.HIGHER}


class HigherLowerTraining(LookTraining):
    """HIGHER OR LOWER (see the module docstring)."""

    BANNERS = "higher_lower"

    def __init__(self, ui_manager, rng=None):
        super().__init__(ui_manager, rng)
        self.match = rules.Match(self.match.rng)

    def make_backdrop(self):
        stage = self.__dict__.get("_stage")
        if stage is None:
            stage = self._stage = Print(name=PICTURE_GEN2).prepare()
        return stage

    # ------------------------------------------------------------ pictures
    def prepare(self):
        """Look This Way!'s pictures, then the buttons with their arrows up
        and down, every card (1-9 and the question mark, plain and gold) and
        the words."""
        before = self._layout_key
        super().prepare()
        if self._layout_key == before and "cards" in self.art:
            return
        s = self.s
        self.art["buttons"] = {(guess, state): keyed(art.button(guess, state), s)
                               for guess in GUESSES for state in ("up", "down", "dim")}
        self.art["cards"] = {(number, lit): keyed(art.card(number, lit), s)
                             for number in [None] + list(range(rules.LOWEST, rules.HIGHEST + 1))
                             for lit in (False, True)}
        for text in ("HIGHER", "OR LOWER?", "LOWER"):
            self.word(text)

    def card(self, number, lit=False):
        key = (number, bool(lit))
        found = self.art["cards"].get(key)
        if found is None:
            found = self.art["cards"][key] = keyed(art.card(number, lit), self.s)
        return found

    # ------------------------------------------------------------ steps
    def update_charge_phase(self):
        ms = self.elapsed()
        if self.step == "choose":
            beat = ms // SWAY_MS
            if beat != self.beat:
                self.beat = beat
                self.tune("chi_tock" if beat % 2 else "chi_tick")
            if ms >= CHOOSE_MS:
                self.press(self.match.rng.choice(GUESSES))
        elif self.step == "turn":
            if ms >= TURN_MS:
                self.match.play(self.guess)
                self.looked = "right"           # the device: always to the right, at the new number
                self.set_step("look")
        elif self.step == "look":
            if ms >= LOOK_MS:
                self.set_step("verdict")
                self.tune("chi_right" if self.round_right() else "chi_wrong")
        elif self.step == "verdict":
            if ms >= VERDICT_MS:
                self.next_round()

    def round_right(self):
        """Whether the last round played was guessed right."""
        return bool(self.match.rounds) and rules.right_of(self.match.rounds[-1])

    def press(self, guess):
        """The player says *guess* (LOWER or HIGHER, or the strip's half): a
        guess while choosing; after a verdict's SKIP_MS, on to the next round
        and its guess at once."""
        if self.phase != "charge":
            return
        if self.step == "verdict":
            if self.elapsed() < SKIP_MS:
                return
            self.next_round()
            if self.phase != "charge":
                return
        if self.step == "choose":
            self.guess = guess
            runtime_globals.game_sound.play("chi_press")
            self.set_step("turn")

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        """DOWN or LEFT says lower, UP or RIGHT higher (or goes on after a
        verdict and says it); a click or a tap on the strip's left half says
        lower, on its right half higher; A goes on after a verdict, and so
        does a click or a tap above the strip."""
        if self.phase != "charge":
            return
        kind, data = event
        if kind in KEYS:
            self.press(KEYS[kind])
            return
        if kind == "A":
            self.go_on()
            return
        if kind in ("LCLICK", "DRAG_END"):
            pos = data.get("pos") if isinstance(data, dict) else None
            side = self.side_at(pos) if pos else None
            if side is not None:
                self.press(rules.LOWER if side == "left" else rules.HIGHER)
            else:
                self.go_on()

    def go_on(self):
        """A: on from a verdict that has shown SKIP_MS."""
        if self.step == "verdict" and self.elapsed() >= SKIP_MS:
            runtime_globals.game_sound.play("chi_press")
            self.next_round()

    # ------------------------------------------------------------ drawing
    def draw_eggs(self, surface):
        s = self.s
        rounds = self.shown_rounds()
        for k in range(rules.ROUNDS):
            state = rules.right_of(rounds[k]) if k < len(rounds) else None
            y = self.by + 8
            if flashy() and self.step == "verdict" and k == len(rounds) - 1:
                y -= int(5 * math.sin(min(1.0, self.elapsed() / 300) * math.pi))
            surface.blit(self.art["eggs"][state], ((self.bx + 74 + k * 20) * s, y * s))

    def numbers(self):
        """(the number on the left card, the one on the right or None)."""
        if self.phase == "charge" and self.step in ("look", "verdict") and self.match.rounds:
            _guess, shown, drawn = self.match.rounds[-1]
            return shown, drawn
        return self.match.shown, None

    def draw_cards(self, surface):
        s = self.s
        shown, drawn = self.numbers()
        surface.blit(self.card(shown), ((self.bx + CARD_X[0]) * s, (self.by + CARD_TOP) * s))
        y = CARD_TOP
        if self.step == "look" and flashy():         # it turns up: a small drop in
            y -= int(CARD_DROP * (1 - ease_back(self.elapsed() / CARD_MS)))
        lit = self.step == "verdict" and self.round_right()
        surface.blit(self.card(drawn, lit), ((self.bx + CARD_X[1]) * s, (self.by + y) * s))

    def draw_over(self, surface):
        """YES! or NO! between the cards at the verdict."""
        if self.step != "verdict" or not self.match.rounds:
            return
        s = self.s
        word = self.art["yes" if self.round_right() else "no"]
        drop = int(-6 * (1 - ease_back(self.elapsed() / 150))) if flashy() else 0
        surface.blit(word, ((self.bx + 120) * s - word.get_width() // 2, (self.by + WORD_TOP + drop) * s))

    def draw_strip(self, surface):
        s = self.s
        ms = self.elapsed()
        y0 = self.by + STRIP_TOP
        surface.blit(self.art["strip"], (0, y0 * s))
        for guess, cx in BUTTONS:
            state = "up"
            if self.step in ("turn", "look"):
                state = "down" if self.guess == guess else "dim"
            elif self.step == "verdict" and ms < SKIP_MS:
                state = "down" if self.guess == guess else "dim"
            dy = 0
            if self.step == "choose" and flashy():   # they nod in turn, on the tick-tock
                mine = ((ms // SWAY_MS) % 2 == 0) == (guess == rules.LOWER)
                dy = (NOD if guess == rules.LOWER else -NOD) if mine else 0
            picture = self.art["buttons"][(guess, state)]
            surface.blit(picture, ((self.bx + cx - look_art.BUTTON_W // 2) * s, (y0 + BUTTON_TOP + dy) * s))
        if self.step == "choose":
            lines = ("HIGHER", "OR LOWER?")
        elif self.step in ("turn", "look"):
            lines = ("I SAY", (self.guess or rules.HIGHER).upper())
        else:
            lines = (f"{self.match.right} VS {self.match.wrong}",)   # the device's count
        for k, line in enumerate(lines):
            text = self.word(line)
            y = y0 + (20 if len(lines) == 2 else 31) + k * 22
            surface.blit(text, ((self.bx + 120) * s - text.get_width() // 2, y * s))

    def draw_play(self, surface):
        self.prepare()
        self.draw_eggs(surface)
        self.draw_cards(surface)
        self.draw_pets(surface)
        self.draw_over(surface)
        self.draw_strip(surface)

    # ------------------------------------------------------------ the outcome
    def check_and_award_trophies(self):
        """A trophy for five right of five (ours)."""
        if self.perfect():
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] HIGHER OR LOWER: five of five! Trophy awarded.")
