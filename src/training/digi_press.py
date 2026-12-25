#=====================================================================
# Digi Press (デジプレス, the Digivice Burst)
#=====================================================================
"""Digi Press, the Digivice Burst's own money game: the press comes down on
the skulls, never on Botamon.

Sources: the owner's video of a Burst (``utilities/IC/burst minigame/
burst_minigame_2_20261222.mp4``, 2026-12-22: nine plays, 42 rounds), read
frame by frame, sound included; and Wikimon's Digivice iC page
(``utilities/IC/sources/wikimon/Digivice_iC_Toy.html``) for the third bar.
The sprites are in ``utilities/IC/make_digi_press_sprites.py``. It stands
beside the Air Signal in the Burst's menu but earns no Burst Points: it pays
Fight Money, as the 10X's and the 20X's games do.

* The 20X's READY and START open it (IC20Minigame). A round shows one of
  three figures under the raised press: two skulls and Botamon (11, 16 and
  15 times on film). **Inferred:** that the three are equally likely.
* The floor's three bars light at 220, 490 and 710 ms, and a round nobody
  presses ends at 1330 ms. The pace never changes (nine rounds in a row).
* A -- or a click or a tap anywhere -- brings the press down at once, to the
  key's chirp; the bars stop where they are, and it stays down 660 ms.
* A skull has to be pressed before the third bar; Botamon left alone, or
  pressed only once the third bar is up (Wikimon). Filmed: skulls pressed at
  the first and second bars, which pass; Botamon pressed there, which ends
  the game; a skull left alone, which ends it; Botamon left alone, which
  passes. **From Wikimon only, not filmed:** a press after the third bar,
  a miss on a skull and a pass on Botamon.
* A round passed sounds the success jingle as the next figure appears. The
  first mistake ends the game: the player's own Digimon shows its defeat for
  three seconds, to the fail sound, as in Gotcha!, then what it earned.
* Prizes on film: nothing passed 0 P, one or two 10 P, four 20 P, eight
  50 P. **Assumed:** the steps between, 3 with the 10 P and 5-7 with the
  20 P; and that only a mistake ends a play (both 50 P plays went on to a
  ninth round and stopped at a skull left alone). The grades follow the
  prize: BAD, GOOD, GREAT, EXCELLENT. **Inferred:** that the top prize is
  the success that raises Reliability, as in the other iC games.

The play screen: a workshop wall, the housing bolted at the top, the press
an amber block on its shaft, the bars three lamps sunk in the floor. The
figure drops in, the press slams with dust and a short shake, the flattened
figure stays under it. Lamps: the prize's three steps top left, the rounds
passed under the LCD.
"""
import random

import pygame

from core import runtime_globals
from models.animation import PetFrame
from training.ic_minigame import DOT, KEY_SOUND, LCD, LCD_X, LCD_Y, PET_DOTS, WHITE, IC20Minigame, ease_in, ease_out

#: The figures; every one but Botamon is a skull, to be pressed.
BOTAMON = "botamon"
FIGURES = ("skull_1", "skull_2", BOTAMON)
#: A round: when each bar lights, and when it ends unpressed.
BAR_MS = (220, 490, 710)
ROUND_MS = 1330
#: How long the press stays down.
PRESSED_MS = 660
#: (rounds passed, prize), the grade being the step's place: 0-3.
PRIZES = ((0, 0), (1, 10), (4, 20), (8, 50))
FAIL_SOUND = "ic_fail"
PASS_SOUND = "ic_success"
#: The defeat after a mistake (Gotcha!'s).
TAUNT_FRAME_MS = 500
TAUNT_MS = 3000
TAUNT_FRAMES = (PetFrame.LOSE, PetFrame.ANGRY)
TAUNT_COL = TAUNT_ROW = (LCD - PET_DOTS) // 2

#: The drawing, in dots: the housing, the head (raised and down) and its
#: shaft, the figures' foot, the floor and its bars.
HOUSING_COL, HOUSING_ROWS = 8, 9
HEAD_COL, HEAD_UP, HEAD_DOWN = 9, 8, 15
SHAFT_COL = 12
FIGURE_COL, FIGURE_ROW = 12, 16
FLAT_COL = {"skull_1": 12, "skull_2": 12, BOTAMON: 11}
FLAT_ROW = 21
FLOOR_ROW = 24
BAR_COLS, BAR_ROW, BAR_SIZE = (11, 15, 19), 26, (2, 4)

#: The show (drawing only)
SLAM_MS = 50
LIFT_MS = 120
DROP_MS = 110
WALL, WALL_LINE, WALL_LIGHT = (159, 175, 195), (140, 156, 180), (180, 194, 212)
FLOOR = ((119, 171, 160), (32, 60, 76), (0, 16, 35))
BARS = ((255, 230, 84), (255, 183, 35), (255, 45, 45))
BAR_OFF = (0, 16, 35)
DUST = (WHITE, (209, 203, 241), (227, 192, 129))
SWEAT = (127, 210, 242)


def step_of(passed):
    """The prize step *passed* rounds reach: 0-3, the grade."""
    return max(k for k, (rounds, _prize) in enumerate(PRIZES) if passed >= rounds)


class DigiPress(IC20Minigame):
    GAME = "digi_press"

    def __init__(self, ui_manager):
        super().__init__(ui_manager)
        self.passed = 0
        self.figure = FIGURES[0]
        self.bars = 0
        self.right = False          # whether the press that is down was right
        #: Drawing only: the press that is down has landed; it lifts as this
        #: round starts
        self._landed = False
        self._lifting = False

    #-----------------------------------------------------------------
    # Rules
    #-----------------------------------------------------------------

    def start_game(self):
        self.new_round()

    def new_round(self):
        self.figure = random.choice(FIGURES)
        self.bars = 0
        self._lifting = self.step == "pressed"
        self.set_step("round")

    def bars_lit(self):
        return sum(self.elapsed() >= ms for ms in BAR_MS)

    def press(self):
        """The press comes down: right on a skull before the third bar, on
        Botamon only after it."""
        self.bars = self.bars_lit()
        late = self.bars >= len(BAR_MS)
        self.right = late if self.figure == BOTAMON else not late
        self._landed = False
        runtime_globals.game_sound.play(KEY_SOUND)
        self.set_step("pressed")

    def finish_round(self, right):
        if right:
            self.passed += 1
            runtime_globals.game_sound.play(PASS_SOUND)
            self.new_round()
        else:
            runtime_globals.game_sound.play(FAIL_SOUND)
            self.set_step("taunt")

    def update_game(self):
        step = self.step
        if step == "round":
            self.bars = self.bars_lit()
            if self.elapsed() >= ROUND_MS:
                self.finish_round(self.figure == BOTAMON)
        elif step == "pressed":
            if self.elapsed() >= PRESSED_MS:
                self.finish_round(self.right)
        elif step == "taunt":
            if self.elapsed() >= TAUNT_MS:
                # The fail sound played as the taunt began.
                grade = step_of(self.passed)
                self.end_game(grade, PRIZES[grade][1], succeeded=grade == len(PRIZES) - 1, sound=False)

    def handle_game_event(self, event):
        if self.step == "round" and (event[0] == "A" or self.tap_pos(event) is not None):
            if self.elapsed() < ROUND_MS:       # the round is over, its frame not yet run
                self.press()
            return True
        return False

    #-----------------------------------------------------------------
    # Drawing
    #-----------------------------------------------------------------

    def draw_motif(self, layer):
        """The workshop: a panelled wall, the floor with its three sockets."""
        size, floor = LCD * DOT, LCD_Y + FLOOR_ROW * DOT
        layer.fill(WALL, (LCD_X, LCD_Y, size, size))
        for x in range(LCD_X + 24, LCD_X + size, 48):
            layer.fill(WALL_LINE, (x, LCD_Y, 1, FLOOR_ROW * DOT))
            layer.fill(WALL_LIGHT, (x + 1, LCD_Y, 1, FLOOR_ROW * DOT))
        layer.fill(WALL_LINE, (LCD_X, LCD_Y + 72, size, 1))
        layer.fill(WALL_LIGHT, (LCD_X, LCD_Y + 73, size, 1))
        light, base, dark = FLOOR
        layer.fill(base, (LCD_X, floor, size, size - FLOOR_ROW * DOT))
        layer.fill(dark, (LCD_X, floor, size, 1))
        layer.fill(light, (LCD_X, floor + 1, size, 2))
        w, h = BAR_SIZE
        for col in BAR_COLS:
            x, y = LCD_X + col * DOT, LCD_Y + BAR_ROW * DOT
            layer.fill(light, (x - 1, y - 1, w * DOT + 2, h * DOT + 2))
            layer.fill(BAR_OFF, (x, y, w * DOT, h * DOT))

    def head_row(self, t):
        """The head's top row as drawn: slamming down, lifting as a round
        starts; at once where Flashy Effects are off, as on the device."""
        travel = HEAD_DOWN - HEAD_UP
        if self.step == "pressed":
            return HEAD_UP + travel * (ease_in(t / SLAM_MS) if self.fancy else 1)
        if self._lifting and self.fancy:
            return HEAD_UP + travel * (1 - ease_out(t / LIFT_MS))
        return HEAD_UP

    def draw_game(self, surface):
        step, t = self.step, self.elapsed()
        if step == "taunt":
            self.draw_defeat(surface, t)
            return
        if step not in ("round", "pressed"):
            return                              # READY and START: the animated sprite's
        w, h = BAR_SIZE
        s = self.scale()
        for col, colour in list(zip(BAR_COLS, BARS))[:self.bars]:
            x, y = self.at(col, BAR_ROW)
            surface.fill(colour, (x, y, w * DOT * s, h * DOT * s))
            surface.fill(WHITE, (x + s, y + s, 2 * s, h * DOT * s // 2))
        head = self.head_row(t)
        down = step == "pressed" and head >= HEAD_DOWN
        if down:
            self.draw_sprite(surface, f"digi_press_{self.figure}_flat", FLAT_COL[self.figure], FLAT_ROW)
            if not self._landed:
                self._landed = True
                self.slam()
        else:
            # It drops in as the round starts
            fall = -18 * (1 - ease_in(t / DROP_MS)) if step == "round" and self.fancy else 0
            self.shadow(surface, FIGURE_COL + 4, FLOOR_ROW, 8)
            self.draw_sprite(surface, f"digi_press_{self.figure}", FIGURE_COL, FIGURE_ROW, dy=fall)
        drop = int(round((head - HEAD_UP) * DOT))
        shaft = self.sprite("digi_press_shaft")
        for y in range(HOUSING_ROWS * DOT, HEAD_UP * DOT + drop, DOT):
            surface.blit(shaft, self.px(SHAFT_COL, 0, dy=y))
        self.draw_sprite(surface, "digi_press_housing", HOUSING_COL, 0)
        self.draw_sprite(surface, "digi_press_head", HEAD_COL, HEAD_UP, dy=drop)

    def slam(self):
        """The press lands: dust from both sides, a short shake."""
        if not self.fancy:
            return
        self.fx.shake(2, 5)
        for col, centre in ((HEAD_COL, 3.14159), (HEAD_COL + 14, 0.0)):
            self.burst_bits(col * DOT, FLOOR_ROW * DOT - 4, 7, DUST, speed=(0.8, 2.2), up=0.4, gravity=0.06,
                            life=(8, 14), size=(2, 3), spread=(centre - 0.5, centre + 0.5))

    def draw_defeat(self, surface, t):
        self.shadow(surface, TAUNT_COL + PET_DOTS / 2, FLOOR_ROW, 10)
        self.blit_pet(surface, self.alternate(*TAUNT_FRAMES, period=TAUNT_FRAME_MS), TAUNT_COL, TAUNT_ROW)
        if self.fancy:
            s = self.scale()
            x, y = self.px(TAUNT_COL + 13, TAUNT_ROW + 2, 0, (t % 700) / 700 * 14)
            surface.fill(SWEAT, (x, y, 3 * s, 4 * s))
            surface.fill(WHITE, (x, y, s, s))

    def draw_margins(self, surface):
        """The prize's steps top left, the rounds passed under the LCD."""
        self.draw_lamps(surface, LCD_X + 6, LCD_Y // 2, len(PRIZES) - 1, step_of(self.passed))
        total = PRIZES[-1][0]
        fresh = self.step == "round" and 0 < self.passed <= total
        pop = (self.passed - 1, min(1.0, self.elapsed() / 260)) if fresh else None
        self.draw_lamps(surface, 120, 240 - LCD_Y // 2, total, min(total, self.passed),
                        colour=(253, 150, 150), rim=(234, 81, 81), pitch=14, pop=pop, centred=True)
