#=====================================================================
# Gotcha (ゲッチュー!, the Digivice iC 20X)
#=====================================================================
"""Gotcha!, the iC 20X's catch-Chuumon minigame.

Sources: the owner's account (2026-10-20: Chuumon walks left and right at
several speeds, shown as arrows on both sides at the top, and A drops the
trap to catch him), the playbook's 3, 5 and 7 catches paying 10/30/50 P,
and the owner's video of a 20X (``utilities/IC/10.mp4`` at 137-232 s:
three games, twelve drops -- nine catches, three misses -- and one stage
cleared), read frame by frame (``utilities/IC/video_analysis/gotcha/``)
with each key's chirp. The sprites are in
``utilities/IC/make_digi_whack_mash_sprites.py``.

* The 20X's READY and START open it (IC20Minigame). The trap hangs at the
  top, columns 8-23, its bottom on row 9; Chuumon walks along the bottom,
  rows 16-31, from the right edge, a column a step. At either edge he
  turns where he stands (that is a step) and takes a new speed: a step
  every 360 ms with no arrows, every 250 ms with an arrow a side, every
  125 ms with two (the arrows stand at the top corners and point in).
  Each game opens at a step every 280 ms, with no arrows. **Inferred:**
  that a turn picks its speed at random, among those three -- the film
  shows no order, one turn kept its speed, and none of its eight turns
  went back to the opening speed. A new stage keeps the speed (seen once).
* Stage 3 changes speed more often (owner, 2026-11-06; no film reached
  it): a turn there always takes another speed, and he may change speed
  mid-walk too, after any step. **Inferred:** how often --
  STAGE3_SHIFT_CHANCE a step, about once a crossing of the screen.
* A -- or a click or a tap anywhere -- drops the trap: a row lower every
  FALL_ROW_MS while Chuumon walks on under it. When its bottom reaches
  row 15, just over his head, he stops. Under it -- his left column 7-9,
  centred at 8 -- he is caught: the trap falls on over him to row 23,
  where only his feet show, to the key's chirp; it rests there 580 ms and
  goes back up, and he walks on as he was. Anywhere else (the film's
  misses: 5, 5 and 14) the trap stops where it is, and after 530 ms the
  player's own Digimon shows its defeat for three seconds, to the fail
  sound (the film's was the owner's pet; owner, 2026-10-21): the game is
  over. **Inferred:** whether columns 6 and 10 catch (no drop
  decided there on film), and that the fall's two rates are chosen at
  random (the film's 12 drops: 4 a row every ~94 ms, 8 every ~125 ms).
* Three catches clear stage 1, five stage 2 and seven stage 3 (the
  playbook; the film clears stage 1 with three and misses stage 2's
  fourth); the last catch's rest ends in CLEAR! with the success jingle,
  then READY and START, and Chuumon starts again from the right edge. The
  result is the stages cleared: none BAD, one GOOD, two GREAT, three
  EXCELLENT, paying 0, 10, 30 or 50 P (the film's 0P GET! and 10P GET!).
  Clearing all three is the success that raises Reliability.

The play screen (UI rework, 2026-11-08): a beam across the LCD's top, the
trap hanging from it on its rope (swaying a little while it waits), a tiled
floor. Chuumon waddles a hop a step, turns in a puff of dust; the speed
arrows slide in from the edges and nudge. The trap stretches as it falls
row by row; landing on Chuumon it squashes, kicks up dust, shakes the
screen and stars circle over it, then it is hauled back up; a miss stops it
short while Chuumon laughs. Your Digimon's defeat stands on its shadow,
sweating. Lamps: the stages top left, the stage's catches under the LCD.
"""
import math
import random

import pygame

from core import runtime_globals
from models.animation import PetFrame
from training.ic_minigame import (DOT, LCD, LCD_X, LCD_Y, PET_DOTS, WHITE, YELLOW, IC20Minigame,
                                  ease_out, hop)

#: The trap: 16 dots wide from TRAP_COL and TRAP_ROWS tall, placed by its
#: bottom row -- hanging, where the catch is decided, and landed.
TRAP_COL = 8
TRAP_ROWS = 14
HANG_ROW, DECIDE_ROW, LAND_ROW = 9, 15, 23
#: Chuumon, 16 dots square on rows 16-31; his left column runs 0-16 and
#: starts each stage at the right edge, walking left.
CHUUMON_ROW = 16
LAST_COL = 16
#: Caught when his left column is within CATCH_RANGE of CENTRE_COL.
CENTRE_COL = 8
CATCH_RANGE = 1
#: Speeds: (ms a step, arrows a side). The opening speed, then each
#: turn's pick.
OPENING_SPEED = (280, 0)
SPEEDS = ((360, 0), (250, 1), (125, 2))
#: The stage (0-based) that changes speed more often, and the chance a step
#: there takes another speed mid-walk (an inference: 1 in 12, so about once
#: in a crossing of 16 steps, besides the turn).
SHIFTING_STAGE = 2
STAGE3_SHIFT_CHANCE = 1 / 12
#: The trap falls a row every one of these, the faster one drop in
#: FAST_FALL_CHANCE; its first row a row's time after the press.
FALL_ROW_MS = (94, 125)
FAST_FALL_CHANCE = 1 / 3
#: A catch rests landed before the trap goes back up; a miss holds the
#: trap over him before the pet's defeat (the "taunt"), whose two frames
#: take turns: the game's own defeat animation, LOSE and ANGRY.
CATCH_HOLD_MS = 580
MISS_HOLD_MS = 530
TAUNT_FRAME_MS = 500
TAUNT_MS = 3000
TAUNT_FRAMES = (PetFrame.LOSE, PetFrame.ANGRY)
#: The pet stands in the middle of the LCD for it.
TAUNT_COL = TAUNT_ROW = (LCD - PET_DOTS) // 2
#: The speed arrows: rows 2-6, three dots wide; the left ones at columns 0
#: and 4, the right ones mirrored at 29 and 25.
ARROW_ROW = 2
ARROW_COLS = (0, 4)
ARROW_DOTS = 3
#: Catches that clear each stage, and P for the stages cleared: none, 1, 2, 3.
TARGETS = (3, 5, 7)
PRIZES = (0, 10, 30, 50)
#: The device chirps its key sound on the press and again on a catch.
KEY_SOUND = "ic_menu"        # the iC's key chirp (10.mp4: a drop and a catch)
FAIL_SOUND = "ic_fail"

#: The show (drawing only): the beam, the rope, the floor's tiles, dust
BEAM = ((70, 156, 159), (32, 60, 76), (0, 16, 35))
ROPE = ((255, 183, 35), (173, 89, 39))
TILES = ((213, 240, 243), (192, 229, 243), (159, 175, 195))
DUST = ((213, 240, 243), (192, 207, 225))
SWEAT = (127, 210, 242)
HAUL_MS = 220


class Gotcha(IC20Minigame):
    def __init__(self, ui_manager):
        super().__init__(ui_manager)
        self.stage = 0
        self.catches = 0
        self.cleared = 0
        self.col = LAST_COL
        self.facing = -1                    # -1 walking left, 1 right
        self.step_ms, self.arrows = OPENING_SPEED
        self.next_step = 0
        self.trap_row = HANG_ROW
        self.fall_ms = FALL_ROW_MS[1]
        self.next_row = 0
        self._flipped = {}
        self._walked = (LAST_COL, 0)            # the last step's column and when
        self._turned_at = -10 ** 6
        self._arrows_at = (0, -10 ** 6)
        self._landed = None
        self._trap_shown = float(HANG_ROW)
        self._trap_clock = 0

    #-----------------------------------------------------------------
    # Rules
    #-----------------------------------------------------------------

    @staticmethod
    def now():
        return pygame.time.get_ticks()

    def start_game(self):
        self.step_ms, self.arrows = OPENING_SPEED
        self.begin_stage()

    def begin_stage(self):
        self.catches = 0
        self.col = LAST_COL
        self.facing = -1
        self.trap_row = HANG_ROW
        self.next_step = self.now() + self.step_ms
        self.set_step("play")

    def take_step(self):
        """Chuumon's next step: a column on, or at an edge a turn where he
        stands and a new speed. In stage 3 a turn always changes the speed,
        and a step may change it too."""
        end = 0 if self.facing < 0 else LAST_COL
        shifting = self.stage == SHIFTING_STAGE
        if self.col == end:
            self.facing = -self.facing
            self._turned_at = pygame.time.get_ticks()
            self.new_speed(other=shifting)
        else:
            self.col += self.facing
            if shifting and random.random() < STAGE3_SHIFT_CHANCE:
                self.new_speed(other=True)
        self.next_step += self.step_ms

    def new_speed(self, other=False):
        """A speed at random; with *other*, never the one he has."""
        current = (self.step_ms, self.arrows)
        choices = [speed for speed in SPEEDS if not other or speed != current]
        self.step_ms, self.arrows = random.choice(choices)

    def walk(self, until=None):
        """Chuumon's steps due by now (or by *until*)."""
        until = self.now() if until is None else until
        while self.next_step <= until:
            self.take_step()

    def caught(self):
        return abs(self.col - CENTRE_COL) <= CATCH_RANGE

    def drop(self):
        runtime_globals.game_sound.play(KEY_SOUND)
        self.fall_ms = FALL_ROW_MS[0] if random.random() < FAST_FALL_CHANCE else FALL_ROW_MS[1]
        self.next_row = self.now() + self.fall_ms
        self.set_step("drop")

    def lower_trap(self, last_row):
        """The trap's rows due by now, down to *last_row*; True there."""
        now = self.now()
        while self.trap_row < last_row and now >= self.next_row:
            self.trap_row += 1
            self.next_row += self.fall_ms
        return self.trap_row >= last_row

    def update_game(self):
        step = self.step
        if step == "play":
            self.walk()
        elif step == "drop":
            # His steps and the trap's rows in the order they fall due, so
            # he is judged where he stood as it reached DECIDE_ROW.
            while self.next_row <= self.now():
                self.walk(until=self.next_row - 1)
                self.trap_row += 1
                self.next_row += self.fall_ms
                if self.trap_row >= DECIDE_ROW:
                    # He stops where he is; under the trap, it falls on.
                    self.set_step("fall" if self.caught() else "missed")
                    return
            self.walk()
        elif step == "fall":
            if self.lower_trap(LAND_ROW):
                runtime_globals.game_sound.play(KEY_SOUND)
                self.catches += 1
                self.set_step("landed")
        elif step == "landed":
            if self.elapsed() >= CATCH_HOLD_MS:
                self.trap_row = HANG_ROW
                if self.catches >= TARGETS[self.stage]:
                    self.stage_cleared()
                else:
                    self.next_step = self.now() + self.step_ms
                    self.set_step("play")
        elif step == "missed":
            if self.elapsed() >= MISS_HOLD_MS:
                runtime_globals.game_sound.play(FAIL_SOUND)
                self.set_step("taunt")
        elif step == "taunt":
            if self.elapsed() >= TAUNT_MS:
                # The fail sound played as the taunt began.
                self.end_game(self.cleared, PRIZES[self.cleared], succeeded=False, sound=False)
        elif self.update_intro():
            self.begin_stage()

    def stage_cleared(self):
        self.cleared = self.stage + 1
        if self.stage == len(TARGETS) - 1:
            self.end_game(self.cleared, PRIZES[self.cleared], succeeded=True)
            return
        self.stage += 1
        self.start_intro(cleared=True)

    def handle_game_event(self, event):
        if self.step == "play" and (event[0] == "A" or self.tap_pos(event) is not None):
            self.drop()
            return True
        return False

    #-----------------------------------------------------------------
    # Drawing
    #-----------------------------------------------------------------

    def mirrored(self, name):
        """``art(name)`` facing the other way."""
        if name not in self._flipped:
            self._flipped[name] = pygame.transform.flip(self.art(name), True, False)
        return self._flipped[name]

    def draw_motif(self, layer):
        """The beam across the top, the tiled floor along the foot."""
        light, base, dark = BEAM
        layer.fill(dark, (LCD_X, LCD_Y, LCD * DOT, 8))
        layer.fill(base, (LCD_X, LCD_Y, LCD * DOT, 6))
        layer.fill(light, (LCD_X, LCD_Y + 1, LCD * DOT, 1))
        for x in range(LCD_X + 6, LCD_X + LCD * DOT, 24):
            layer.fill(light, (x, LCD_Y + 3, 2, 2))
        top, base, edge = TILES
        foot = LCD_Y + LCD * DOT
        layer.fill(edge, (LCD_X, foot - 6, LCD * DOT, 1))
        for k, x in enumerate(range(LCD_X, LCD_X + LCD * DOT, 12)):
            layer.fill(top if k % 2 else base, (x, foot - 5, 12, 5))

    def trap_row_shown(self):
        """The trap's row as drawn: the rule's, eased back up after a catch."""
        now = pygame.time.get_ticks()
        target = float(self.trap_row)
        if target < self._trap_shown:
            # Whole 33 ms steps since the last one taken; the clock moves on
            # only by those (it was set to now every draw, so at 60 fps a
            # draw never saw a whole step and the trap stayed down)
            steps = max(0, (now - self._trap_clock) // 33)
            self._trap_clock += steps * 33
            for _ in range(min(steps, 10)):
                self._trap_shown += (target - self._trap_shown) * 0.35
            if self._trap_shown - target < 0.1:
                self._trap_shown = target
        else:
            self._trap_shown = target
            self._trap_clock = now
        return self._trap_shown

    def draw_game(self, surface):
        step = self.step
        if step in ("clear", "ready", "start"):
            return              # CLEAR!, READY and START: the animated sprite's
        now = pygame.time.get_ticks()
        t = self.elapsed()
        if step == "taunt":
            self.shadow(surface, TAUNT_COL + PET_DOTS / 2, TAUNT_ROW + PET_DOTS, 10)
            self.blit_pet(surface, self.alternate(*TAUNT_FRAMES, period=TAUNT_FRAME_MS),
                          TAUNT_COL, TAUNT_ROW)
            if self.fancy:
                drip = (t % 700) / 700
                x, y = self.px(TAUNT_COL + 13, TAUNT_ROW + 2, 0, drip * 14)
                s = self.scale()
                surface.fill(SWEAT, (x, y, 3 * s, 4 * s))
                surface.fill(WHITE, (x, y, s, s))
            return
        # Chuumon: a hop a step, a puff on a turn, a laugh on a miss
        if self.col != self._walked[0]:
            self._walked = (self.col, now)
        since_step = now - self._walked[1]
        dy = -3 * hop(min(1.0, since_step / max(60, min(self.step_ms, 180))))
        sx = sy = 1.0
        if since_step < 50:
            sx, sy = 1.08, 0.92
        if now - self._turned_at < 40 and self._landed != ("turn", self._turned_at):
            self._landed = ("turn", self._turned_at)
            self.burst_bits((self.col + 8) * DOT, LCD * DOT - 6, 5, DUST, speed=(0.4, 1.2), up=0.4, gravity=0.03,
                            life=(8, 12), size=(2, 3))
        if step in ("fall", "landed"):
            dy, sx, sy = 0, 1.0, 1.0
        elif step == "missed":
            dy = -3 * hop((t % 200) / 200)                  # laughing
        if not self.fancy:
            dy = 0
        self.shadow(surface, self.col + 8, LCD - 1, 10)
        self.draw_sprite(surface, "gotcha_chuumon", self.col, CHUUMON_ROW, dy=dy, sx=sx, sy=sy,
                         flip=self.facing > 0)
        # The trap on its rope: swaying while it hangs, stretched as it falls,
        # squashed as it lands
        row = self.trap_row_shown() if self.fancy else self.trap_row
        top = row - TRAP_ROWS + 1
        sway = 0
        tsx = tsy = 1.0
        if step == "play" and self.trap_row == HANG_ROW and self.fancy:
            sway = 1 if (now // 400) % 2 else 0
        elif step == "drop" or step == "fall":
            tsx, tsy = 0.96, 1.05
        elif step in ("landed", "missed") and t < 160:
            k = 1 - ease_out(t / 160)
            tsx, tsy = 1 + 0.1 * k, 1 - 0.1 * k
            key = (step, self._walked, self.catches)
            if self._landed != key:
                self._landed = key
                if step == "landed":
                    self.fx.shake(2, 6)
                for d in (-1, 1):
                    x = (TRAP_COL + 8 + d * 8) * DOT
                    centre = 3.14159 if d < 0 else 0.0
                    self.burst_bits(x, (row + 1) * DOT, 6, DUST, speed=(0.6, 1.6), up=0.3, gravity=0.04,
                                    life=(8, 14), size=(2, 3), spread=(centre - 0.5, centre + 0.5))
        s = self.scale()
        rx, ry = self.px(TRAP_COL + 8, 0, sway - 1, 6)
        rope_h = max(0, int(round(top * DOT)) - 6)
        surface.fill(ROPE[1], (rx, ry, 3 * s, rope_h * s))
        for k in range(0, rope_h, 6):
            surface.fill(ROPE[0], (rx, ry + k * s, 2 * s, 3 * s))
        self.draw_sprite(surface, "gotcha_trap", TRAP_COL, top, dx=sway, sx=tsx, sy=tsy)
        if step == "landed" and self.fancy:
            for k in range(3):
                angle = now / 160 + k * 2.094
                x, y = self.px(TRAP_COL + 8, top - 1, 10 * math.cos(angle) - 1,
                               3 * math.sin(angle))
                surface.fill(YELLOW, (x, y, 3 * s, 3 * s))
                surface.fill(WHITE, (x + s, y + s, s, s))
        self.draw_speed(surface)

    def draw_speed(self, surface):
        """The speed arrows, sliding in from the edges and nudging."""
        now = pygame.time.get_ticks()
        if self._arrows_at[0] != self.arrows:
            self._arrows_at = (self.arrows, now)
        slide = 1 - ease_out((now - self._arrows_at[1]) / 200) if self.fancy else 0
        nudge = 1 if (now // 300) % 2 and self.fancy else 0
        for k in range(self.arrows):
            dx = -slide * 30 + nudge
            self.draw_sprite(surface, "gotcha_arrow", ARROW_COLS[k], ARROW_ROW, dx=dx)
            self.draw_sprite(surface, "gotcha_arrow", LCD - ARROW_COLS[k] - ARROW_DOTS, ARROW_ROW, dx=-dx,
                             flip=True)

    def draw_margins(self, surface):
        """The stages' lamps top left, the stage's catches under the LCD."""
        self.draw_lamps(surface, LCD_X + 6, LCD_Y // 2, 3, self.cleared)
        if self.step not in ("clear", "ready", "start", "taunt"):
            pop = (self.catches - 1, min(1.0, self.elapsed() / 260)) if self.step == "landed" else None
            self.draw_lamps(surface, 120, 240 - LCD_Y // 2, TARGETS[self.stage], self.catches,
                            colour=(255, 150, 246), rim=(160, 20, 150), pitch=14, pop=pop, centred=True)
