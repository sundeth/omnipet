# -*- coding: utf-8 -*-
"""Every minigame plays the same in every input mode (owner, 2026-12-21:
"make sure the minigames work with all input modes").

Each minigame of the Training menu and of its iC / Burst / DinoKun games
(training.training_modes TRAINING_MODES and BONUS_MODES) is played to its top
result by one strategy, written as what the player means to do ("A", "UP",
"pick hole 3", "throw high"), in each mode, through the events that mode's
device really posts, into VirtualPetGame.handle_event and the input manager:

    keyboard  KEYDOWN / KEYUP of the keys the input manager maps
    gamepad   JOYBUTTONDOWN / UP (A, B) and the D-pad as a hat (the arrows)
    gpio      GPIO_PRESS_EVENT / RELEASE (the GamePi's buttons)
    mouse     MOUSEMOTION, MOUSEBUTTONDOWN / UP: A a click on the play, the
              arrows and the choices a click on their buttons or targets
              (the pointer moving there first, as a hand does)
    touch     FINGERDOWN / UP, every other tap (the first too) sliding 6 px
              before it lifts (past the input manager's 5: a drag's end, as a
              finger often makes one; such taps were lost in the mashing
              games until 2026-12-21)

Every mode must reach the same result (grade, verdict, prize), with nothing
logged as an error; and B, or the EXIT button for a pointer, leaves each one
for the Training menu during its play.

The strategies are the outcome tests' (test_minigame_outcomes.py,
test_bonus_minigame_outcomes.py, test_classic_shuffle_outcomes.py,
test_twin_outcomes.py, test_kun_training_outcomes.py,
test_look_training_outcomes.py), with a choice made as a pick of its target
instead of a walk of the cursor to it (a finger has no cursor).
"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, HERE)

import minigame_driver as md  # noqa: E402
from test_minigame_outcomes import (ARROWS_ASKED_STAGE_3, COLOUR_MEGAHIT_SHAKES,  # noqa: E402
                                    PARTIES)

MODES = ("keyboard", "gamepad", "gpio", "mouse", "touch")
POINTERS = ("mouse", "touch")
#: The D-pad's hat values
HAT = {"UP": (0, 1), "DOWN": (0, -1), "LEFT": (-1, 0), "RIGHT": (1, 0)}
#: Pixels a sloppy finger slides before it lifts (the input manager drags past 5)
SLIDE = 6
#: The parties: the outcome tests' (their modules play each game)
IC_PARTY = ["IC", ("IC", {"version": 2}), "DMC"]
BURST_PARTY = [("IC", {"version": 3, "bp": 100}), ("IC", {"version": 1}), "DMC"]
DINOKUN = ["DINOKUN", ("DINOKUN", {"stage": 6}), "DMC"]
HIGH, LOW = 0, 1


# ====================================================================== the devices
class Device:
    """The real events of one input mode, into *game*."""

    def __init__(self, env, game, mode):
        from input import input_manager as im
        self.env, self.game, self.mode, self.im = env, game, mode, im
        self.pygame = env.pygame
        gi = env.rg.game_input
        # The dummy video driver has no mouse; a PC has one, and the window is
        # the game's size (as test_kun_training_pointer sets them)
        gi.mouse_enabled = gi.mouse_detection_done = True
        gi.display_width, gi.display_height = env.w, env.h
        self.keys = {}
        for key, action in gi.key_map.items():
            self.keys.setdefault(action, key)
        self.buttons = {}
        for button, action in gi._button_map(0).items():
            self.buttons.setdefault(action, button)
        self.pins = {}
        for pin, action in (gi.pin_map or {}).items():
            self.pins.setdefault(action, pin)
        self.taps = 0

    @property
    def pointer(self):
        return self.mode in POINTERS

    def _send(self, *events):
        with md.quiet():
            for event in events:
                self.game.handle_event(event)

    def press(self, action):
        """A button press and its release."""
        pg, E = self.pygame, self.pygame.event.Event
        if self.mode == "keyboard":
            key = self.keys[action]
            self._send(E(pg.KEYDOWN, key=key, mod=0, unicode="", scancode=0),
                       E(pg.KEYUP, key=key, mod=0, unicode="", scancode=0))
        elif self.mode == "gamepad":
            if action in HAT:
                self._send(E(pg.JOYHATMOTION, instance_id=0, joy=0, hat=0, value=HAT[action]),
                           E(pg.JOYHATMOTION, instance_id=0, joy=0, hat=0, value=(0, 0)))
            else:
                button = self.buttons[action]
                self._send(E(pg.JOYBUTTONDOWN, instance_id=0, joy=0, button=button),
                           E(pg.JOYBUTTONUP, instance_id=0, joy=0, button=button))
        elif self.mode == "gpio":
            pin = self.pins.get(action, 900 + len(action))
            self._send(E(self.im.GPIO_PRESS_EVENT, action=action, gpio_pin=pin),
                       E(self.im.GPIO_RELEASE_EVENT, action=action, gpio_pin=pin))
        else:
            raise AssertionError(f"{self.mode} has no buttons")

    def tap(self, pos):
        """A click (the pointer moving there first) or a tap; every other
        tap of a finger, the first among them, slides SLIDE px onto *pos*
        before it lifts."""
        pg, E = self.pygame, self.pygame.event.Event
        x, y = int(pos[0]), int(pos[1])
        if self.mode == "mouse":
            self._send(E(pg.MOUSEMOTION, pos=(x, y), rel=(0, 0), buttons=(0, 0, 0), touch=False, window=None),
                       E(pg.MOUSEBUTTONDOWN, pos=(x, y), button=1, touch=False, window=None),
                       E(pg.MOUSEBUTTONUP, pos=(x, y), button=1, touch=False, window=None))
            return
        assert self.mode == "touch", self.mode
        self.taps += 1
        start = (max(0, x - SLIDE), y) if self.taps % 2 == 1 else (x, y)
        self._send(self.finger(pg.FINGERDOWN, start))
        if start != (x, y):
            self._send(self.finger(pg.FINGERMOTION, (x, y)))
        self._send(self.finger(pg.FINGERUP, (x, y)))

    def finger(self, kind, pos):
        w, h = self.env.w, self.env.h
        return self.pygame.event.Event(kind, touch_id=1, finger_id=0, x=(pos[0] + 0.5) / w,
                                       y=(pos[1] + 0.5) / h, dx=0.0, dy=0.0, pressure=1.0)


# ====================================================================== the minigames' controls
class Controls:
    """How the player of a minigame does what they mean: with buttons, the
    presses; with a pointer, where it taps. A: a tap on the play (the
    screen's middle); B: the EXIT button. Anything else a pointer does
    needs the minigame's own target (``point``)."""

    def buttons(self, run, intent, press):
        press(intent)

    def point(self, run, intent):
        if intent == "A":
            return self.middle(run)
        return None

    def middle(self, run):
        return run.env.w // 2, run.env.h // 2


class LcdControls(Controls):
    """The iC's games: a tap on the LCD."""

    def middle(self, run):
        return run.mode.lcd_rect().center


class HeadControls(Controls):
    def point(self, run, intent):
        hc = run.mode.head_charge
        button = {"UP": hc.up_button, "DOWN": hc.down_button}.get(intent)
        return button.rect.center if button is not None else super().point(run, intent)


class MogeraControls(Controls):
    def point(self, run, intent):
        cg = run.mode.counter_game
        if intent in ("UP", "DOWN") and cg is not None:
            return (cg.arrow_up_button if intent == "UP" else cg.arrow_down_button).rect.center
        return super().point(run, intent)


class PoopDodgeControls(LcdControls):
    def point(self, run, intent):
        m = run.mode
        if intent in ("UP", "DOWN"):
            return (m.up_button if intent == "UP" else m.down_button).rect.center
        return super().point(run, intent)


class ClassicShuffleControls(Controls):
    """Ver.1 throws high or low: UP / DOWN then A, or a tap above or below
    the screen's middle."""

    def buttons(self, run, intent, press):
        if isinstance(intent, tuple):
            press("UP" if intent[1] == HIGH else "DOWN")
            press("A")
            return
        press(intent)

    def point(self, run, intent):
        if isinstance(intent, tuple):
            h = run.env.h
            return run.env.w // 2, (h * 70 // 240 if intent[1] == HIGH else h * 170 // 240)
        return super().point(run, intent)


class ShuffleControls(LcdControls):
    """("pick", bucket): LEFT or RIGHT then A, or a tap on the bucket."""

    def buttons(self, run, intent, press):
        if isinstance(intent, tuple):
            press("LEFT" if intent[1] == 0 else "RIGHT")
            press("A")
            return
        press(intent)

    def point(self, run, intent):
        if isinstance(intent, tuple):
            lcd = run.mode.lcd_rect()
            x = lcd.left + lcd.width // 4 if intent[1] == 0 else lcd.right - lcd.width // 4
            return x, lcd.centery
        return super().point(run, intent)


class WhackControls(LcdControls):
    """("pick", hole): the cursor walked to it and A, or a tap on the hole."""

    def buttons(self, run, intent, press):
        if isinstance(intent, tuple):
            m = run.mode
            for _ in range(12):
                if m.pointer == intent[1]:
                    break
                press("RIGHT")
            press("A")
            return
        press(intent)

    def point(self, run, intent):
        if isinstance(intent, tuple):
            import pygame
            from training import digi_whack as dw
            m = run.mode
            col, row = dw.HOLES[intent[1]]
            x, y = m.at(col, row - dw.OUT_ROWS)
            return pygame.Rect(x, y, dw.HOLE_DOTS[0] * m.dot(),
                               (dw.HOLE_DOTS[1] + dw.OUT_ROWS) * m.dot()).center
        return super().point(run, intent)


class TileControls(Controls):
    """("pick", k): the highlight walked to tile k (*step* each press) and A,
    or a tap on the tile (Jokenpo, Study)."""
    step = "RIGHT"

    def tiles(self, run):
        raise NotImplementedError

    def buttons(self, run, intent, press):
        if isinstance(intent, tuple):
            for _ in range(8):
                if run.mode.choice == intent[1]:
                    break
                press(self.step)
            press("A")
            return
        press(intent)

    def point(self, run, intent):
        if isinstance(intent, tuple):
            rect, s = self.tiles(run)[intent[1]], run.mode.s
            return rect.centerx * s, rect.centery * s
        return super().point(run, intent)


class JokenpoControls(TileControls):
    def tiles(self, run):
        return [t[0] for t in run.mode.tiles]


class StudyControls(TileControls):
    step = "LEFT"

    def tiles(self, run):
        return run.mode.tile_rects


class LookControls(Controls):
    """LEFT and RIGHT guess: a tap on the strip's left or right half."""

    def point(self, run, intent):
        if intent in ("LEFT", "RIGHT"):
            m = run.mode
            x = m.bx + (46 if intent == "LEFT" else 194)
            return x * m.s, (m.by + 168 + 40) * m.s
        return super().point(run, intent)


class HigherLowerControls(Controls):
    """DOWN says lower, UP higher: a tap on the strip's left or right half."""

    def point(self, run, intent):
        if intent in ("DOWN", "UP"):
            m = run.mode
            x = m.bx + (46 if intent == "DOWN" else 194)
            return x * m.s, (m.by + 168 + 40) * m.s
        return super().point(run, intent)


CONTROLS = {
    "head": HeadControls, "mogera": MogeraControls, "classic_shuffle": ClassicShuffleControls,
    "building_smash": LcdControls, "poop_dodge": PoopDodgeControls, "shuffle": ShuffleControls,
    "digi_whack": WhackControls, "digi_mash": LcdControls, "gotcha": LcdControls,
    "digi_press": LcdControls,
    "jokenpo": JokenpoControls, "study": StudyControls, "look": LookControls,
    "higher_lower": HigherLowerControls,
}


class ModeRun(md.MinigameRun):
    """A minigame played in one input mode: ``send`` takes what the player
    means and makes it the mode's events."""

    def __init__(self, env, key, mode, bonus=False):
        super().__init__(env, key, bonus=bonus)
        self.device = Device(env, self.game, mode)
        self.controls = CONTROLS.get(key, Controls)()

    def send(self, intent, times=1, data=None):
        for _ in range(times):
            self.act(intent)

    def act(self, intent):
        device = self.device
        if not device.pointer:
            self.controls.buttons(self, intent, device.press)
            return
        if intent == "B":
            button = self.game.scene.training_exit_button
            assert button is not None, f"{self.key}: no EXIT button for a pointer"
            device.tap(button.rect.center)
            return
        pos = self.controls.point(self, intent)
        assert pos is not None, f"{self.key}: no {device.mode} way to {intent}"
        device.tap(pos)


# ====================================================================== the strategies
class Fresh:
    """A maker of a step that remembers what it did: one per play."""

    def __init__(self, make):
        self.make = make


def once(action):
    """A step that does *action(run)* on the first frame of the charge."""
    def make():
        done = []

        def step(run):
            if run.phase == "charge" and not done:
                done.append(True)
                action(run)
        return step
    return Fresh(make)


def head(run):
    hc = run.mode.head_charge
    if run.phase != "alert" and hc.phase == "charge" and hasattr(hc, "left_y"):
        run.send("UP" if hc.pattern[hc.current_index] == "A" else "DOWN")


def tag(run):
    run.send("A")
    run.mode.meter.level = 1                     # the tag table's critical (the outcome test's)
    run.send("A", 14)


def twin(run):
    mode = run.mode
    if run.phase != "charge" or mode.round >= 3:
        return
    charge = mode.charge
    while charge.is_open() and charge.presses < 10:
        run.send("A")


def count(run):
    if run.mode.count_match.phase == "count":
        run.send("A", COLOUR_MEGAHIT_SHAKES["Va"])
        return True


def count_z(run):
    if run.mode.count_match_z.phase == "count":
        run.send("A", ARROWS_ASKED_STAGE_3[run.mode.pets[0].attribute or ""])
        return True


def until(test):
    """A step that calls *test(run)* each frame of the charge until it says
    it acted."""
    def make():
        done = []

        def step(run):
            if run.phase == "charge" and not done and test(run):
                done.append(True)
        return step
    return Fresh(make)


@Fresh
def rpm_step():
    from battle.sim.battle_utils import ic_rpm_target
    from ui.minigames.rpm_rhythm import MS_PER_RPM, ZERO_RPM_INTERVAL_MS
    state = {}

    def step(run):
        bar = run.mode.count_bar
        if run.phase != "charge" or bar.start_ticks is None or not bar.is_counting():
            return
        if "every" not in state:
            target = ic_rpm_target(run.pets[0])
            state["every"] = max(2, round((ZERO_RPM_INTERVAL_MS - target * MS_PER_RPM) / 33))
            state["next"] = run.frames_played
        if run.frames_played >= state["next"]:
            run.send("A")
            state["next"] = run.frames_played + state["every"]
    return step


def excite(run):
    bar = run.mode.xaibar
    cx = bar._drawn_cx
    if cx is not None and (bar._sample_color_at(cx) or 0) == 3:
        run.send("A")
        return True


def mogera(run):
    mode = run.mode
    if mode.phase == "counter" and mode.counter_game:
        cg = mode.counter_game
        if (cg.phase == "active" and cg.attack_delay_timer == 0 and cg.attack_x >= 0
                and not cg.has_countered_current and not cg.counter_input_locked):
            run.send("UP" if cg.attacks[cg.current_attack_index] == "top" else "DOWN")
    elif mode.phase == "charge" and not getattr(run, "_charged", False):
        run._charged = True                     # (on the run: one per play)
        run.send("A", 10)


def classic_shuffle(version):
    """Each version's top play (test_classic_shuffle_outcomes.py)."""
    return Fresh(lambda: _classic_shuffle(version))


def _classic_shuffle(version):
    state = {"presses": 0}

    def step(run):
        if run.phase != "charge":
            return
        play = run.mode.play
        if play.done:
            return
        if version == 1:
            run.mode.guard = LOW
            run.send(("throw", HIGH))
        elif version == 3:
            if state["presses"] < 14 and run.frames_played % 2 == 0:
                state["presses"] += 1
                run.send("A")
        elif play.strength == (10 if version == 4 else 14):
            run.send("A")
    return step


def jokenpo(run):
    """Scissors every round against the pet's rock: the pet wins them all
    (it is the pet that trains)."""
    from training.jokenpo_rules import HANDS, SCISSORS
    mode = run.mode
    if run.phase == "charge" and mode.step == "choose" and len(mode.match.rounds) < 5:
        run.send(("pick", HANDS.index(SCISSORS)))


def look(run):
    """Left every round; after each verdict A goes on (the last round's
    verdict ends the game)."""
    from training import look_training as lt
    mode = run.mode
    if run.phase != "charge":
        return
    if mode.step == "choose":
        run.send("LEFT")
    elif mode.step == "verdict" and mode.elapsed() >= lt.SKIP_MS and len(mode.match.rounds) < 5:
        run.send("A")


def higher_lower(run):
    """The best guess every round (higher below 5, lower from 5; the numbers
    drawn bear it out); after each verdict A goes on (the last round's
    verdict ends the game)."""
    from training import higher_lower_training as ht
    mode = run.mode
    if run.phase != "charge":
        return
    if mode.step == "choose":
        run.send("UP" if mode.match.shown < 5 else "DOWN")
    elif mode.step == "verdict" and mode.elapsed() >= ht.SKIP_MS and len(mode.match.rounds) < 5:
        run.send("A")


def study(run):
    mode = run.mode
    if run.phase == "charge" and mode.step == "answer" and mode.page < 3:
        count_, _spots, choices = mode.question()
        run.send(("pick", choices.index(count_)))


def smash(run):
    m = run.mode
    if m.phase == "charge" and m.step == "aim":
        first, last = m.target()
        if first <= m.apex() <= last:
            run.send("A")


@Fresh
def dodge_step():
    from test_bonus_minigame_outcomes import BonusMinigameOutcomeTests
    plan = {}

    def step(run):
        m = run.mode
        if m.phase != "charge" or m.step != "run":
            return
        if "path" not in plan:
            plan["path"] = BonusMinigameOutcomeTests.dodge_plan(m)
            assert plan["path"] is not None, "this course cannot be cleared"
        target = plan["path"].get(m.view_left() - 1, m.lane)
        for _ in range(6):
            if m.step != "run" or m.lane == target:
                break
            run.send("UP" if target < m.lane else "DOWN")
    return step


def shuffle(run):
    m = run.mode
    if m.phase == "charge" and m.step == "choose":
        run.send(("pick", m.where))


def whack(run):
    from training import digi_whack as dw
    m = run.mode
    if m.phase != "charge" or m.step != "play" or m.hit_hole is not None:
        return
    out = [k for k, state in enumerate(m.holes) if state == dw.OUT]
    if out:
        run.send(("pick", out[0]))


def gotcha(run):
    from test_bonus_minigame_outcomes import BonusMinigameOutcomeTests
    from training import gotcha as gt
    m = run.mode
    if m.phase != "charge" or m.step != "play":
        return
    if all(BonusMinigameOutcomeTests.lands_under(m, ms) for ms in gt.FALL_ROW_MS):
        run.send("A")


def digi_press(run):
    """Eight rounds passed, the top prize; then a mistake, which ends it."""
    m = run.mode
    if m.phase == "charge" and m.step == "round" and m.bars and (m.figure != "botamon") == (m.passed < 8):
        run.send("A")


def air_signal(run):
    signal = run.mode.count_bar
    if run.mode.phase == "charge" and signal.would_score():
        run.send("A")


# ====================================================================== the tests
@unittest.skipUnless(md.has_modules("DMC", "IC", "DINOKUN", "TAMA", "TWIN", "PENC", "DMGZ", "DMOG"),
                     "modules folder not present")
class MinigameInputModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        from models.game_pet import GamePet
        from training import gotcha as gt
        for patcher in (mock.patch.object(GamePet, "should_sleep", return_value=False),
                        mock.patch("training.training.update_quest_progress"),
                        # Gotcha!'s stage 3 changes speed at random (the outcome test's)
                        mock.patch.object(gt, "STAGE3_SHIFT_CHANCE", 0)):
            patcher.start()
            self.addCleanup(patcher.stop)

    # ------------------------------------------------------------ playing
    def start(self, key, mode, party, seed=7, bonus=False, prepare=None):
        from harness import GAMEPAD
        rg = self.env.rg
        initial = {"keyboard": rg.KEYBOARD_MODE, "gamepad": GAMEPAD, "gpio": rg.GPIO_MODE,
                   "mouse": rg.MOUSE_MODE, "touch": rg.TOUCH_MODE}[mode]
        self.env.reset(seed=seed, input_mode=initial)
        md.make_party(self.env, party)
        if prepare is not None:
            prepare()
        return ModeRun(self.env, key, mode, bonus=bonus)

    def outcome(self, run):
        """What the play came to: (grade, won, the iC prize and success)."""
        self.assertTrue(run.left(), f"{run.key} did not hand the screen back")
        self.assertIsNotNone(run.result, f"{run.key} ended without a result")
        self.assertEqual(run.applied, 1)
        self.assertEqual(self.env.error_logs(), [], "errors logged during the play")
        mode = run.mode
        return (run.result.grade, run.result.won, getattr(mode, "prize", None), getattr(mode, "succeeded", None))

    def every_mode(self, key, step, grade=3, party=None, seed=7, bonus=False, prepare=None, patches=()):
        """*key* played by *step* in every mode: the same *grade* in each.
        *step* is a step (a function of the run) or a ``Fresh`` maker of one,
        made anew for each mode (a step that remembers what it did)."""
        from training.training_modes import BONUS_MODES
        bonus = bonus or key in BONUS_MODES
        party = party or (IC_PARTY if bonus else PARTIES[key])
        got = {}
        for mode in MODES:
            with self.subTest(mode=mode):
                play = step.make() if isinstance(step, Fresh) else step
                with _patched(patches):
                    run = self.start(key, mode, party, seed=seed, bonus=bonus, prepare=prepare)
                    run.finish(step=lambda: play(run))
                got[mode] = self.outcome(run)
                self.assertEqual(got[mode][0], grade, f"{key} by {mode}: grade")
        self.assertEqual(len(set(got.values())), 1, f"{key}: the modes differ: {got}")

    # ------------------------------------------------------------ the Training menu's
    def test_dummy(self):
        self.every_mode("dummy", once(lambda r: r.send("A", 14)))

    def test_head_to_head(self):
        self.every_mode("head", head)

    def test_tag(self):
        self.every_mode("tag", once(tag))

    def test_classic_shuffle_every_version(self):
        from training.classic_shuffle import ClassicShuffleTraining
        self.addCleanup(lambda: setattr(ClassicShuffleTraining, "VERSION", None))
        for version in (1, 2, 3, 4, 5):
            with self.subTest(version=version):
                ClassicShuffleTraining.VERSION = version
                self.every_mode("classic_shuffle", classic_shuffle(version),
                                party=["DMC", "DM20", "DMGZ", "IC"])

    def test_twin(self):
        self.every_mode("twin", twin, party=["TWIN", "DMC", "DMGZ", "IC"])

    def test_count_match_color(self):
        self.every_mode("count", until(count), party=[("PENC", {"attribute": "Va"}), "DMC", "DMGZ", "IC"])

    def test_count_bar(self):
        self.every_mode("count_bar", once(lambda r: (r.frames(1), r.send("A", 40))))

    def test_rpm(self):
        self.every_mode("rpm", rpm_step)

    def test_count_match_classic(self):
        self.every_mode("count_classic", once(lambda r: (r.frames(1), r.send("A", 40))))

    def test_count_match_z(self):
        self.every_mode("count_z", until(count_z))

    def test_excite(self):
        self.every_mode("excite", until(excite), prepare=lambda: setattr(self.env.gg, "xai", 7))

    def test_punch(self):
        self.every_mode("punch", once(lambda r: (r.frames(2), r.send("A", 20))))

    def test_mogera(self):
        self.every_mode("mogera", mogera)

    def test_jokenpo(self):
        self.every_mode("jokenpo", jokenpo, patches=(mock.patch("training.jokenpo_rules.pet_pick",
                                                                 return_value="rock"),))

    def test_look_this_way(self):
        self.every_mode("look", look, patches=(mock.patch("training.look_rules.look", return_value="left"),))

    def test_higher_or_lower(self):
        from training import higher_lower_rules
        higher_lower_rules.remember(5)
        self.addCleanup(higher_lower_rules.remember, 5)
        self.every_mode("higher_lower", higher_lower,
                        patches=(mock.patch("training.higher_lower_rules.draw",
                                            side_effect=lambda shown, rng=None: 9 if shown < 5 else 1),))

    # ------------------------------------------------------------ the iC's, the Burst's, the DinoKun's
    def test_building_smash(self):
        self.every_mode("building_smash", smash, seed=11)

    def test_poop_dodge(self):
        self.every_mode("poop_dodge", dodge_step, seed=11)

    def test_shuffle(self):
        self.every_mode("shuffle", shuffle, seed=11)

    def test_digi_whack(self):
        self.every_mode("digi_whack", whack, seed=11)

    def test_digi_mash(self):
        self.every_mode("digi_mash", once(lambda r: r.send("A", 31)), seed=11)

    def test_gotcha(self):
        self.every_mode("gotcha", gotcha, seed=11)

    def test_digi_press(self):
        self.every_mode("digi_press", digi_press, seed=11)

    def test_air_signal(self):
        """Its result is the Burst Points' blocks, 15 at most
        (test_bonus_minigame_outcomes)."""
        got = {}
        for mode in MODES:
            with self.subTest(mode=mode):
                run = self.start("air_signal", mode, BURST_PARTY, seed=11, bonus=True)
                run.finish(step=lambda: air_signal(run))
                self.outcome(run)
                got[mode] = run.mode.result
        self.assertEqual(set(got.values()), {15}, f"every point by every mode: {got}")

    def test_study(self):
        self.every_mode("study", study, party=DINOKUN)

    def test_every_minigame_is_here(self):
        """A minigame added to the menu needs its play in every mode here."""
        from training.training_modes import BONUS_MODES, TRAINING_MODES
        names = {"head": "head_to_head", "count": "count_match_color", "count_classic": "count_match_classic",
                 "count_z": "count_match_z", "look": "look_this_way", "classic_shuffle": "classic_shuffle_every_version",
                 "higher_lower": "higher_or_lower"}
        for key in list(TRAINING_MODES) + list(BONUS_MODES):
            self.assertTrue(hasattr(self, "test_" + names.get(key, key)), f"{key} has no input-mode test")

    def test_look_a_goes_on_after_a_verdict_in_every_mode(self):
        """A (a tap above the strip for a pointer) goes on from a verdict
        once it has shown, before the verdict would end by itself."""
        from training import look_training as lt
        for mode in MODES:
            with self.subTest(mode=mode), mock.patch("training.look_rules.look", return_value="left"):
                run = self.start("look", mode, PARTIES["look"])
                run.until(lambda: run.phase == "charge" and run.mode.step == "choose", what="the first guess")
                run.send("LEFT")
                run.until(lambda: run.mode.step == "verdict", what="the verdict")
                run.send("A")
                self.assertEqual(run.mode.step, "verdict", "not before the verdict has shown")
                run.until(lambda: run.mode.elapsed() >= lt.SKIP_MS, what="the verdict shown")
                run.send("A")
                self.assertEqual((run.mode.step, len(run.mode.match.rounds)), ("choose", 1), "on to round 2")

    # ------------------------------------------------------------ the menu
    def open_from_menu(self, key, mode, party, bonus=False):
        """The Training menu, then *key*'s tile started the mode's way:
        buttons walk the cursor to it (RIGHT, the pages turning past the
        edge) and press A; a pointer swipes the pages along until the tile
        shows, then clicks or taps it. Returns the game."""
        from harness import GAMEPAD
        env, rg = self.env, self.env.rg
        initial = {"keyboard": rg.KEYBOARD_MODE, "gamepad": GAMEPAD, "gpio": rg.GPIO_MODE,
                   "mouse": rg.MOUSE_MODE, "touch": rg.TOUCH_MODE}[mode]
        env.reset(seed=11 if bonus else 7, input_mode=initial)
        md.make_party(env, party)
        env.gg.configuration.sound_volume = 0
        game = env.game("training")
        env.frames(game, 4)
        device = Device(env, game, mode)
        grid = game.scene.grid
        target = next(i for i, card in enumerate(grid.cards) if card.key == key)
        if not device.pointer:
            # To its page along the row (past the edge the page turns, the
            # row kept), then to its row, then to its column
            per, columns = grid.items_per_page, grid.columns
            page, (row, column) = target // per, divmod(target % per, columns)
            for _ in range(len(grid.cards) * 3):
                if grid.index() == target:
                    break
                if grid.current_page != page:
                    device.press("RIGHT")
                elif grid.cursor_row != row:
                    device.press("DOWN" if row > grid.cursor_row else "UP")
                else:
                    device.press("RIGHT" if column > grid.cursor_col else "LEFT")
                env.frames(game, 8)
            self.assertEqual(grid.index(), target, f"{mode}: the cursor never reached {key}")
            device.press("A")
        else:
            for _ in range(grid.get_total_pages()):
                if grid.card_rect(target) is not None:
                    break
                self.swipe(device, grid.rect)
                env.frames(game, 20)
            rect = grid.card_rect(target)
            self.assertIsNotNone(rect, f"{mode}: {key}'s page never showed")
            device.tap(rect.center)
        env.frames(game, 45)                # the tile swells, then the game starts
        return game

    def swipe(self, device, rect):
        """A sideways swipe right to left across *rect* (the next page)."""
        pg, E = device.pygame, device.pygame.event.Event
        y = rect.centery
        points = [(rect.right - 10 - k * (rect.width - 20) // 4, y) for k in range(5)]
        if device.mode == "mouse":
            device._send(E(pg.MOUSEMOTION, pos=points[0], rel=(0, 0), buttons=(0, 0, 0), touch=False, window=None),
                         E(pg.MOUSEBUTTONDOWN, pos=points[0], button=1, touch=False, window=None))
            for p in points[1:]:
                device._send(E(pg.MOUSEMOTION, pos=p, rel=(0, 0), buttons=(1, 0, 0), touch=False, window=None))
            device._send(E(pg.MOUSEBUTTONUP, pos=points[-1], button=1, touch=False, window=None))
        else:
            device._send(device.finger(pg.FINGERDOWN, points[0]))
            for p in points[1:]:
                device._send(device.finger(pg.FINGERMOTION, p))
            device._send(device.finger(pg.FINGERUP, points[-1]))

    def test_the_menu_starts_them_in_every_mode(self):
        """Every minigame's tile starts it in every mode (a finger's taps
        sliding every other time, as in the plays)."""
        from training.training_modes import BONUS_MODES, TRAINING_MODES
        parties = dict(PARTIES, twin=["TWIN", "DMC"], study=DINOKUN, air_signal=BURST_PARTY,
                       classic_shuffle=["DMC", "DM20"], look=["TAMA", "DMC"], higher_lower=["TAMA", "DMC"])
        for key in list(TRAINING_MODES) + list(BONUS_MODES):
            bonus = key in BONUS_MODES
            spec = (BONUS_MODES if bonus else TRAINING_MODES)[key]
            for mode in MODES:
                with self.subTest(key=key, mode=mode):
                    game = self.open_from_menu(key, mode, parties.get(key, IC_PARTY), bonus=bonus)
                    started = getattr(game.scene, "mode", None)
                    self.assertIsNotNone(started, f"{key} did not start by {mode}")
                    self.assertIsInstance(started, spec["cls"])

    # ------------------------------------------------------------ leaving
    def test_b_or_exit_leaves_every_minigame_in_every_mode(self):
        from training.training_modes import BONUS_MODES, TRAINING_MODES
        parties = dict(PARTIES, twin=["TWIN", "DMC"], study=DINOKUN, air_signal=BURST_PARTY,
                       classic_shuffle=["DMC", "DM20"])
        for key in list(TRAINING_MODES) + list(BONUS_MODES):
            bonus = key in BONUS_MODES
            for mode in MODES:
                with self.subTest(key=key, mode=mode):
                    run = self.start(key, mode, parties.get(key, IC_PARTY), seed=11 if bonus else 7, bonus=bonus)
                    # its play (M.O.G.E.R.A.'s starts with the counter)
                    run.until(lambda: run.phase in run.mode.PLAY_PHASES, what="the play")
                    run.frames(3)
                    run.send("B")
                    run.until(run.at_menu, limit=90, what="the menu")
                    self.assertIsNone(run.result, "left without a result")


class _patched:
    """Every patcher of *patches* on, for a with block."""

    def __init__(self, patches):
        self.patches = patches

    def __enter__(self):
        for p in self.patches:
            p.start()

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()


if __name__ == "__main__":
    unittest.main()
