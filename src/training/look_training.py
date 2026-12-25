#=====================================================================
# LookTraining (which way will the pet look?)
#=====================================================================
"""
Look This Way!: the Tamagotchi GEN1's game (1996), a training for every
module (owner, 2026-12-21: "yes new minigame"; the mockup
utilities/claude/ui_rework/look_mockup.py approved as it is: "1 - ok"). Its
rules are training.look_rules: five rounds, all played; the pet looks left or
right, even odds whatever the player said; the right guesses are the grade
(5 Excellent, 4 Great, 3 Good, fewer Bad; three right is the device's heart).

The device's game (utilities/TAMAGOTCHI/mechanics_classic.md 1.6): the pet
faces the player, swaying from side to side on a tick-tock; the player
presses left or right, an arrow shows on that side and the pet turns its head
at once; a right guess is the sun beside its joy, a wrong one the cloud beside
its sulk; after the fifth round "1 VS 4", a face for the right guesses and a
heart for the others.

Here, on the Tamagotchi's background (training.look_backdrop), every pet of
the party plays the one match, turning together (a Tamagotchi in its own
poses, utils.chi_format: wait, look left, look right, its joy, its sulk; a
Digimon its side, its frame 0 to the left and the same mirrored to the
right; another device's own format its idle, mirrored to the right):

    choose   they sway, a frame a SWAY_MS beat, tick and tock in turn; the
             two buttons on the strip at the foot nudge outward in turn
             (Flashy Effects), WHICH WAY? between them. LEFT or RIGHT (or a
             click or a tap on the strip's left or right half) guesses; left
             alone for CHOOSE_MS, a side is guessed at random (ours)
    turn     the button pressed down, the other dim, I SAY LEFT; the pets
             make up their minds (a dip, Flashy Effects) for TURN_MS
    look     they look one way, a hop (Flashy Effects); the big arrow over
             them on that side, sliding out (Flashy Effects)
    verdict  at LOOK_MS: the round's egg at the top lights (gold right, blue
             wrong, a bob), the arrow gold with YES! or blue with NO! beside
             it, the pets' joy with the sun or their sulk with the cloud, the
             count on the strip ("2 VS 1"), the round's tune. From SKIP_MS
             the buttons are up again and a press goes on (LEFT or RIGHT
             guesses the next round at once, A only goes on); at VERDICT_MS
             it goes on by itself

After the fifth round the grade's banner (ui/banners/look.py) with the pets
over its band and the device's count under it; the device's count tune, then
(the training's WIN_SOUND and LOSE_SOUND) its round-right run when won, its
round-wrong pair when lost, as the device ends its game. The training's
effects are the modules' own (Training.apply_training_results;
GamePet.finish_training: a Tamagotchi's heart from Good up, its weight off
from its module's training_weight_loss). A trophy for five of five (ours).

The sounds are the device's, made from its notes (utilities/TAMAGOTCHI/
tools/make_chi_sounds.py): chi_press, chi_tick, chi_tock, chi_right,
chi_wrong, chi_count. READY is the game's own, as the mockup.

Ours: the strip and its buttons, the eggs, the arrow over the pets, YES! and
NO!, the banners, the colours, the timer, the trophy. The device's: the five
rounds, the sway, the look, the sun and the cloud, the count, the tunes, the
three right of five.

Flash safety (minigame-rework.md): nothing alternates faster than the sway's
0.41 s beat; an egg, the arrow and the words change once a round. Pi budget:
every picture is made when the training is built, at the screen's whole
scale; a frame is blits.
"""
import math

import pygame

from core import runtime_globals
from models.animation import PetFrame
from training import look_rules as rules
from training.jokenpo_training import keyed, kun_frame
from training.kun_backdrop import box
from training.look_backdrop import Print
from training.training import Training
from ui.components.minigame_banners import ease_back, render_word
from ui.fx_settings import flashy
from ui.lcd_font import lcd_text
from ui.minigames import look_art
from utils import pet_formats
from utils.sprite_utils import resize_pet_frame

SIDES = rules.SIDES
#: The steps (ms; the mockup's): a sway's beat while choosing; the pets
#: making up their minds; their look before the verdict; the verdict, which
#: a press skips from SKIP_MS
SWAY_MS = 410
TURN_MS = 300
LOOK_MS = 500
VERDICT_MS = 2000
SKIP_MS = 450
#: Left alone this long, a side is guessed (ours)
CHOOSE_MS = 8000
#: A pose's frame at the verdict and on the result
POSE_MS = 500
#: Motion with Flashy Effects (1x px; ms): the dip as they decide, the hop
#: as they look, the arrow's slide out, the egg's bob, the buttons' nudge
DIP, DIP_PART = 2, 0.6
HOP, HOP_MS = 6, 200
SLIDE, SLIDE_MS = 14, 200
BOB, BOB_MS = 5, 300
NUDGE = 2
WORD_DROP, WORD_MS = 6, 150

#: The layout, 1x in the play's 240 square (training.kun_backdrop.box)
EGG_X, EGG_STEP, EGG_TOP = 74, 20, 8
STRIP_TOP = 168
BUTTONS = (("left", 46), ("right", 194))
BUTTON_TOP = 18                 # from the strip's top
ARROW_ABOVE, ARROW_TOP = 34, 28
#: The result: the pets' feet over the band, the count's place
RESULT_FEET = 86
SCORE_AT = (40, 160)


def pet_places(n):
    """Where *n* pets stand (1x, the play's square): [(centre x, feet y,
    size)]: one at 80, two at 64, more at 48 in a row, three a row from five
    on (four from seven)."""
    if n <= 0:
        return []
    if n == 1:
        return [(120, 160, 80)]
    if n == 2:
        return [(84, 158, 64), (156, 158, 64)]
    per = n if n <= 4 else 3 if n <= 6 else 4
    rows = [list(range(i, min(n, i + per))) for i in range(0, n, per)]
    out, step = [], 52
    for r, row in enumerate(rows):
        feet = 152 if len(rows) == 1 else 118 + r * 50
        for c in range(len(row)):
            out.append((int(120 + (c - (len(row) - 1) / 2) * step), feet, 48))
    return out


def look_frames(pet, size):
    """*pet*'s pictures for the game at *size* px: {"wait", "left",
    "right", "happy", "angry", "idle": [...]}. A Tamagotchi's own poses
    (utils.chi_format; the joy and the sulk first, as the device shows
    them); another device's own format its idle; a Digimon its frames."""
    flip = lambda f: pygame.transform.flip(f, True, False)  # noqa: E731
    out = {}
    own = pet_formats.own_set(pet)
    if own:
        fmt, full = own

        def play(name):
            return [kun_frame(f, size) for f in fmt.play(full, name)]
        idle = play("idle")
        if "look left" in fmt.poses:
            out["wait"], out["left"], out["right"] = play("wait"), play("look left"), play("look right")
            out["happy"], out["angry"] = play("happy")[::-1], play("angry")[::-1]
        else:
            first = idle[0] if idle else None
            out["wait"] = idle
            out["left"] = [first] if first else []
            out["right"] = [flip(first)] if first else []
            out["happy"], out["angry"] = play("happy"), play("angry")
        out["idle"] = idle
    else:
        frames = runtime_globals.pet_sprites.get(pet) or []

        def frame(enum):
            if enum.value < len(frames) and frames[enum.value] is not None:
                return resize_pet_frame(frames[enum.value], size)
            return None
        f0, f1 = frame(PetFrame.IDLE1), frame(PetFrame.IDLE2)
        f1 = f1 or f0
        happy, angry = frame(PetFrame.HAPPY), frame(PetFrame.ANGRY)
        out["idle"] = [f for f in (f0, f1) if f is not None]
        out["wait"] = [f0, flip(f1)] if f0 is not None else []
        out["left"] = [f0] if f0 is not None else []
        out["right"] = [flip(f0)] if f0 is not None else []
        out["happy"] = [f for f in (happy, f0) if f is not None]
        out["angry"] = [f for f in (angry, f0) if f is not None]
    for pose in ("wait", "left", "right", "happy", "angry"):
        out[pose] = out.get(pose) or out.get("idle") or []
    return out


class LookTraining(Training):
    """Look This Way! (see the module docstring)."""

    BANNERS = "look"
    BACKDROP_PHASES = ("charge", "result")
    #: The device's ending: its round-right run when won, its pair when lost
    WIN_SOUND = "chi_right"
    LOSE_SOUND = "chi_wrong"
    #: The device's tunes: one at a time, a new one cuts the last short
    TUNES = ("chi_tick", "chi_tock", "chi_right", "chi_wrong", "chi_count")

    def __init__(self, ui_manager, rng=None):
        super().__init__(ui_manager)
        self.match = rules.Match(rng)
        self.guess = None
        self.looked = None
        self.step = "choose"
        self.step_started = pygame.time.get_ticks()
        self.beat = -1
        self._banner_started = False
        self._layout_key = None
        self.make_backdrop()
        self.prepare()

    def make_backdrop(self):
        stage = self.__dict__.get("_stage")
        if stage is None:
            stage = self._stage = Print().prepare()
        return stage

    # ------------------------------------------------------------ pictures
    def prepare(self):
        """Every picture at the screen's scale, once a screen size."""
        key = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, tuple(self.pets))
        if key == self._layout_key:
            return
        self._layout_key = key
        s = self.s = max(1, int(runtime_globals.UI_SCALE))
        w, h = -(-runtime_globals.SCREEN_WIDTH // s), -(-runtime_globals.SCREEN_HEIGHT // s)
        self.bx, self.by, _side = box(w, h)
        self.art = {
            "strip": keyed(look_art.strip(w), s),
            "eggs": {state: keyed(look_art.egg_lamp(state), s) for state in (None, True, False)},
            "buttons": {(side, state): keyed(look_art.button(side, state), s)
                        for side in SIDES for state in ("up", "down", "dim")},
            "arrows": {(side, state): keyed(look_art.big_arrow(side, state), s)
                       for side in SIDES for state in ("plain", "right", "wrong")},
            "yes": keyed(render_word("YES!", 2, *look_art.GOLD), s),
            "no": keyed(render_word("NO!", 2, *look_art.BLUE), s),
        }
        self.words = {}
        for text in ("WHICH", "WAY?", "I SAY", "LEFT", "RIGHT"):
            self.word(text)
        # The pets, their shadows and their marks
        self.places = pet_places(len(self.pets))
        self.poses = [look_frames(pet, size * s) for pet, (_x, _f, size) in zip(self.pets, self.places)]
        self.shadows, self.marks = {}, {}
        for _cx, _feet, size in self.places:
            if size not in self.shadows:
                shade = pygame.Surface((size * 5 // 8, max(4, size // 10)))
                shade.fill(look_art.KEY)
                pygame.draw.ellipse(shade, look_art.SHADE, shade.get_rect())
                self.shadows[size] = keyed(shade, s)
                k = max(2, size // 16 - (1 if size == 80 else 0))
                self.marks[size] = {name: keyed(look_art.mark(name, k), s) for name in ("sun", "cloud", "puff")}
        # The result: the pets over the band, the count under it
        size = 64 if self.places and self.places[0][2] == 80 else 48
        self.result_size = size
        self.result_poses = [look_frames(pet, size * s) for pet in self.pets[:4]]
        self.scores = {}

    def word(self, text):
        """*text* on the strip (the banners' letters, 2 px a block)."""
        found = self.words.get(text)
        if found is None:
            found = self.words[text] = keyed(render_word(text, 2, *look_art.STRIP_INK), self.s)
        return found

    def score(self):
        """The device's count picture for the match as it stands."""
        right, wrong = self.match.right, self.match.wrong
        found = self.scores.get((right, wrong))
        if found is None:
            def text(words, dot):
                return lcd_text(words, dot=dot, ink=(255, 255, 255))
            found = self.scores[(right, wrong)] = keyed(look_art.score(right, wrong, text), self.s)
        return found

    # ------------------------------------------------------------ steps
    def set_step(self, step):
        self.step = step
        self.step_started = pygame.time.get_ticks()
        self.beat = -1

    def elapsed(self):
        return pygame.time.get_ticks() - self.step_started

    def tune(self, name):
        """Play *name*, one of the device's tunes cut short for it."""
        sound = runtime_globals.game_sound
        for other in self.TUNES:
            sound.stop(other)
        sound.play(name)

    def _finish_alert_phase(self):
        super()._finish_alert_phase()
        self.set_step("choose")

    def update_charge_phase(self):
        ms = self.elapsed()
        if self.step == "choose":
            beat = ms // SWAY_MS
            if beat != self.beat:
                self.beat = beat
                self.tune("chi_tock" if beat % 2 else "chi_tick")
            if ms >= CHOOSE_MS:
                self.press(self.match.rng.choice(SIDES))
        elif self.step == "turn":
            if ms >= TURN_MS:
                self.looked = self.match.play(self.guess)[1]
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
        if not self.match.rounds:
            return False
        guess, looked = self.match.rounds[-1]
        return guess == looked

    def next_round(self):
        """On from a round's verdict: the next guess, or the result."""
        if self.match.over:
            self.phase = "result"
            self.frame_counter = 0
            self.tune("chi_count")
        else:
            self.set_step("choose")

    def press(self, side):
        """The player says *side* (LEFT or RIGHT, or the strip's half): a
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
            self.guess = side
            runtime_globals.game_sound.play("chi_press")
            self.set_step("turn")

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        """LEFT and RIGHT guess (or go on after a verdict and guess); a click
        or a tap on the strip's left or right half does the same; A goes on
        after a verdict, and so does a click or a tap above the strip
        (2026-12-21: the pointer's A, as in every minigame)."""
        if self.phase != "charge":
            return
        kind, data = event
        if kind in ("LEFT", "RIGHT"):
            self.press(kind.lower())
            return
        if kind == "A":
            self.go_on()
            return
        if kind in ("LCLICK", "DRAG_END"):
            pos = data.get("pos") if isinstance(data, dict) else None
            side = self.side_at(pos) if pos else None
            if side is not None:
                self.press(side)
            else:
                self.go_on()

    def go_on(self):
        """A: on from a verdict that has shown SKIP_MS."""
        if self.step == "verdict" and self.elapsed() >= SKIP_MS:
            runtime_globals.game_sound.play("chi_press")
            self.next_round()

    def side_at(self, pos):
        """The strip's half at screen point *pos* ("left", "right"), or
        None above the strip."""
        s = self.s
        x, y = pos
        if y < (self.by + STRIP_TOP) * s:
            return None
        return "left" if x < (self.bx + 120) * s else "right"

    # ------------------------------------------------------------ drawing
    def shown_rounds(self):
        """The rounds the eggs show: a round's from its verdict."""
        rounds = self.match.rounds
        if self.phase == "charge" and self.step == "look":
            rounds = rounds[:-1]
        return rounds

    def pose(self):
        """(pose, frame number, a hop in 1x px) the pets show now."""
        ms = self.elapsed()
        flair = flashy()
        if self.step == "choose":
            return "wait", ms // SWAY_MS, 0
        if self.step == "turn":                 # they make up their minds: down, then up
            return "wait", 0, -DIP if flair and ms < TURN_MS * DIP_PART else 0
        if self.step == "look":
            hop = int(HOP * math.sin(min(1.0, ms / HOP_MS) * math.pi)) if flair else 0
            return self.looked, 0, hop
        return ("happy" if self.round_right() else "angry"), ms // POSE_MS, 0

    def draw_eggs(self, surface):
        s = self.s
        rounds = self.shown_rounds()
        for k in range(rules.ROUNDS):
            state = None
            if k < len(rounds):
                state = rounds[k][0] == rounds[k][1]
            y = self.by + EGG_TOP
            if flashy() and self.step == "verdict" and k == len(rounds) - 1:
                y -= int(BOB * math.sin(min(1.0, self.elapsed() / BOB_MS) * math.pi))
            surface.blit(self.art["eggs"][state], ((self.bx + EGG_X + k * EGG_STEP) * s, y * s))

    def draw_pets(self, surface):
        s = self.s
        pose, n, hop = self.pose()
        for (cx, feet, size), frames in zip(self.places, self.poses):
            shade = self.shadows[size]
            x0, f0 = self.bx + cx, self.by + feet
            surface.blit(shade, (x0 * s - shade.get_width() // 2, f0 * s - shade.get_height() // 2))
            pictures = frames.get(pose) or []
            if not pictures:
                continue
            picture = pictures[n % len(pictures)]
            x = x0 * s - picture.get_width() // 2
            y = (f0 - hop) * s - picture.get_height()
            surface.blit(picture, (x, y))
            if self.step == "verdict":
                if self.round_right():
                    mark = self.marks[size]["sun"] if n % 2 == 0 else None
                else:
                    mark = self.marks[size]["cloud" if n % 2 == 0 else "puff"]
                if mark is not None:
                    k = mark.get_width() // 8
                    mx = min((self.bx + 236) * s - mark.get_width(), x + picture.get_width() - 4 * k)
                    surface.blit(mark, (mx, y))

    def draw_over(self, surface):
        """Over the pets: where they looked, and YES! or NO!"""
        if self.step not in ("look", "verdict") or self.looked is None:
            return
        s = self.s
        ms = self.elapsed()
        top = min((feet - size for _cx, feet, size in self.places), default=120)
        state = "plain" if self.step == "look" else ("right" if self.round_right() else "wrong")
        arrow = self.art["arrows"][(self.looked, state)]
        aw, ah = arrow.get_width() // s, arrow.get_height() // s
        y = self.by + max(ARROW_TOP, top - ARROW_ABOVE)
        if self.step == "look":
            slide = int(SLIDE * min(1.0, ms / SLIDE_MS)) if flashy() else SLIDE
            x = self.bx + 120 - aw // 2 + (slide if self.looked == "right" else -slide)
        else:
            word = self.art["yes" if self.round_right() else "no"]
            ww, wh = word.get_width() // s, word.get_height() // s
            # the word on the side it did not look to
            wx = self.bx + (120 - ww - 4 if self.looked == "right" else 124)
            x = self.bx + (128 if self.looked == "right" else 112 - aw)
            drop = int(-WORD_DROP * (1 - ease_back(ms / WORD_MS))) if flashy() else 0
            surface.blit(word, (wx * s, (y + (ah - wh) // 2 + drop) * s))
        surface.blit(arrow, (x * s, y * s))

    def draw_strip(self, surface):
        s = self.s
        ms = self.elapsed()
        y0 = self.by + STRIP_TOP
        surface.blit(self.art["strip"], (0, y0 * s))
        for side, cx in BUTTONS:
            state = "up"
            if self.step in ("turn", "look"):
                state = "down" if self.guess == side else "dim"
            elif self.step == "verdict" and ms < SKIP_MS:
                state = "down" if self.guess == side else "dim"
            dx = 0
            if self.step == "choose" and flashy():   # they nudge outward in turn, on the tick-tock
                mine = ((ms // SWAY_MS) % 2 == 0) == (side == "left")
                dx = (-NUDGE if side == "left" else NUDGE) if mine else 0
            picture = self.art["buttons"][(side, state)]
            surface.blit(picture, ((self.bx + cx - look_art.BUTTON_W // 2 + dx) * s, (y0 + BUTTON_TOP) * s))
        if self.step == "choose":
            lines = ("WHICH", "WAY?")
        elif self.step in ("turn", "look"):
            lines = ("I SAY", (self.guess or "left").upper())
        else:
            lines = (f"{self.match.right} VS {self.match.wrong}",)   # the device's count
        for k, line in enumerate(lines):
            text = self.word(line)
            y = y0 + (20 if len(lines) == 2 else 31) + k * 22
            surface.blit(text, ((self.bx + 120) * s - text.get_width() // 2, y * s))

    def draw_play(self, surface):
        self.prepare()
        self.draw_eggs(surface)
        self.draw_pets(surface)
        self.draw_over(surface)
        self.draw_strip(surface)

    def draw_charge(self, surface):
        self.draw_play(surface)

    def draw_result(self, surface):
        """The grade's banner, the pets over its band (happy from three
        right, idle with one or two, sulking with none) and the device's
        count under it; the trophy for five of five."""
        self.prepare()
        if not self._banner_started:
            self._banner_started = True
            self.play_grade_banner(self.get_attack_count())
            self._result_started = pygame.time.get_ticks()
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(surface)
        s = self.s
        right = self.match.right
        pose = "happy" if right >= rules.GOOD_AT else "idle" if right else "angry"
        n = (pygame.time.get_ticks() - getattr(self, "_result_started", 0)) // POSE_MS
        size = self.result_size
        shown = self.result_poses
        for i, frames in enumerate(shown):
            pictures = frames.get(pose) or []
            if not pictures:
                continue
            picture = pictures[n % len(pictures)]
            cx = self.bx + int(120 + (i - (len(shown) - 1) / 2) * (size + 4))
            surface.blit(picture, (cx * s - picture.get_width() // 2,
                                   (self.by + RESULT_FEET) * s - picture.get_height()))
        score = self.score()
        surface.blit(score, ((self.bx + SCORE_AT[0]) * s, (self.by + SCORE_AT[1]) * s))
        if self.perfect():
            self.draw_trophy_notification(surface)

    # ------------------------------------------------------------ the outcome
    def perfect(self):
        return self.match.over and self.match.right == rules.ROUNDS

    def get_attack_count(self):
        return self.match.grade

    def check_victory(self):
        return self.match.won

    def check_and_award_trophies(self):
        """A trophy for five right of five (ours)."""
        if self.perfect():
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Look This Way!: five of five! Trophy awarded.")
