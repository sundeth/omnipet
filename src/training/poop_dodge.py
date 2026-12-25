#=====================================================================
# PoopDodge (ウンチよけ, the Digivice iC 10X)
#=====================================================================
"""Poop Dodge, the iC 10X's dodging minigame: Sukamon throws poop, and the
Digimon dodges it up and down on its way to the goal.

Sources: the playbook's page on it (p. 54, scan 60), which prints every
course; the Master Book (p. 62) for the keys and the pay; and the owner's
video of a 10X (``utilities/IC/3.mp4``, one run through all three stages)
for the timing. The sprites are in
``utilities/IC/make_poop_dodge_shuffle_sprites.py``.

* The opening, in place of READY: Sukamon a moment, then throwing -- the
  playbook's frame sliding six dots left and back (the video's second pose,
  between, is too blurred to read; the throwing frame stands in for it).
  The device opens it silently and starts the game with its own tune.
* The LCD is four lanes of eight rows. The Digimon stands at the right
  (columns 24-30), in the second lane at first, and UP/DOWN move it a lane
  (the device's Select and Decide keys); with a mouse or a finger, two
  arrow plates in the margin beside the LCD do. The course scrolls right past it a dot every
  STEP_MS, the same in every stage.
* Three stages, each one of four courses at random (the playbook's A-D),
  printed as screens of four 8-dot columns from the goal (left) to the
  start (right). The stage's sound plays as its goal edge leaves the LCD's
  left side -- the video's 32.3 and 57.7 s, its success at 83.1 s.
* A poop touching the Digimon ends the game, even one it has passed: it is
  wide, and the Digimon moved into it (the playbook's warning). **Inferred:**
  what a hit shows -- the run freezes and the Digimon blinks before the
  result; the video has no hit.
* The result is the stages cleared: a hit in stage 1 BAD, in stage 2 GOOD,
  in stage 3 GREAT, none EXCELLENT (owner, 2026-10-06). They pay 0, 10, 20
  or 50 P (the books), and all three cleared is the success that raises
  Reliability.

The poops are the game's own (``assets/pet/poop_1.png``, ``poop_2.png``, one
maze cell, 8 dots a side) at 1x (assets/minigames/poop_dodge/poop_1-2.png),
their flies taking turns. The visible ones are found again only when the
course has moved a dot or the flies have turned (``course_view``).

The play screen (UI rework, 2026-11-08): four lanes on the LCD, their
dashed lines and the stages' goal lines running with the course,
which glides a pixel at a time between the device's dots (drawn at most a
dot ahead of the rule's view); the poops wobble, their flies buzzing. The
Digimon runs (a bob a dot, dust kicked up behind), slides to a new lane
with a stretch; a stage cleared sparks and lights its lamp; a hit squashes
it in a splat and it blinks a quarter second at a time. Sukamon breathes,
winds up, throws a poop over the lanes. Lamps: the stages top left, the
run's progress under the LCD (the three goals and the Digimon).
"""
import random

import pygame

from core import runtime_globals
from training.ic_minigame import (DOT, FRAME, INK, LCD, LCD_X, LCD_Y, WHITE, YELLOW, AMBER, ICMinigame, blink,
                                  ease_out, hop)
from ui.components.button import Button

#: Each stage's courses, as the playbook prints them: four lanes, top to
#: bottom, each a column of 8 dots per character from the goal (left) to
#: the start (right), "#" a poop. The screens are four characters wide.
COURSES = {
    1: {
        "A": (
            ".#.. .... .... .... .... ....",
            "..#. .#.. .... .#.. .... ....",
            ".... .... ..#. .... ..#. ....",
            "#... ..#. .... ..#. .... ....",
        ),
        "B": (
            ".#.. .... ..#. ..#. ..#. ....",
            "..#. .... ..#. ..#. ..#. ....",
            ".... ..#. ..#. ..#. ..#. ....",
            "#... .... .... .... .... ....",
        ),
        "C": (
            ".#.. .... .... .... .... ....",
            "..#. .#.. .#.# .#.# .... ....",
            ".... .... ..## ..## ..#. ....",
            "#... ..#. .... .... .... ....",
        ),
        "D": (
            ".#.. #### #### #### .### ....",
            "..#. .... .... .... .... ....",
            ".... #### #### #### .... ....",
            "#... #### #### #### ..## ....",
        ),
    },
    2: {
        "A": (
            ".... ..#. .... ..#. ..#.",
            ".#.. .... .#.. .... ....",
            ".... .... .... .... ....",
            "..#. .#.. ..#. .#.. .#..",
        ),
        "B": (
            ".... #### #### .### ..#.",
            ".#.. .... .... .... ....",
            ".... #### #### .... ....",
            "..#. #### #### ..## .#..",
        ),
        "C": (
            ".... ..#. .... .#.. ..#.",
            ".#.. .... .#.. ..#. ....",
            ".... .... .... .... ....",
            "..#. .#.. ..#. #... .#..",
        ),
        "D": (
            ".... .... ..#. ..#. ..#.",
            ".#.. .... ..#. ..#. ....",
            ".... .... ..#. ..#. ....",
            "..#. .... .... .... .#..",
        ),
    },
    3: {
        "A": (
            ".... #### .#.# .#.. .#.#",
            ".... #### #... ..#. #...",
            ".... .... ..#. .... ..#.",
            ".... #### #..# #... #..#",
        ),
        "B": (
            ".... .#.# .... .... .#.#",
            ".... #... .#.# ###. #...",
            ".... ..#. ..#. ##.. ..#.",
            ".... #..# #.#. ...# #..#",
        ),
        "C": (
            ".... .... .#.. ##.# .#.#",
            ".... .... ..#. .##. #...",
            ".... ..#. .... .... ..#.",
            ".... .... #... #.## #..#",
        ),
        "D": (
            ".... ...# ##.# #### .#.#",
            ".... ##.. .##. #### #...",
            ".... ###. .... .... ..#.",
            ".... .... #.## #### #..#",
        ),
    },
}

LANES = 4
CELL = 8                    # dots a lane is tall, and a poop wide
PLAYER_COL = 24             # the Digimon's columns: 24-30
PLAYER_WIDTH = 7
START_LANE = 1
#: Milliseconds the course takes a dot (the video: 160 dots in 25.4 s).
STEP_MS = 159
#: Empty dots before the first stage's start screen (the video's first poop
#: comes 3.25 s in); empty dots after the goal, for the view to end on.
LEAD_IN = 20
RUN_OUT = LCD
#: A stage counts as cleared when its goal edge is this far past the LCD's
#: left side (the video: 2-3 dots).
CLEAR_PAST = 2

#: The opening (the video's 2.35-4.3 s): Sukamon still, then the throwing
#: frame a dot further left every SLIDE_MS, held where the unread second
#: pose stands, then back a dot at a time.
STILL_MS = 450
SLIDE_MS = 67
THROW_OUT = range(-1, -8, -1)          # -1 ... -7
HOLD_AT, HOLD_MS = -10, 470
THROW_BACK = range(-10, -3)            # -10 ... -4
READY_TOTAL_MS = STILL_MS + (len(THROW_OUT) + len(THROW_BACK)) * SLIDE_MS + HOLD_MS

#: The poops' flies turn this often.
FLY_MS = 500
#: A hit: the run stops and the Digimon blinks, then the result (each state
#: held a quarter second: flash safety, at least 0.2 s).
HIT_MS = 1200
BLINK_MS = 250
#: A lane change slides this long (drawing only: the rule moves at once).
SLIDE_LANE_MS = 90
#: The lanes' colours, the dashes between them, the goal lines, a
#: splat's browns and the dust (the game palette's)
LANES_FACE = ((244, 247, 255), (233, 238, 255))
DASH = (208, 216, 244)
SPLAT = ((133, 75, 50), (173, 89, 39), (99, 83, 34))
DUST = ((213, 240, 243), (192, 207, 225))
#: The Digimon's own green (its art's body colour), for its mark on the track
PLAYER_GREEN = (56, 168, 122)

START_SOUND = "ic_poop_start"
STAGE_SOUND = "ic_poop_stage"
PRIZES = (0, 10, 20, 50)

#: The arrows for a mouse or a finger (UI rework, 2026-11-29; they were the
#: old framed Buttons, 30 px boxes over the LCD's frame and the Digimon's top
#: lane): two plates in the iC's blue in the margin right of the LCD, beside
#: the Digimon, the upper half's and the lower half's (base coordinates of the
#: 240-pixel layout). Invisible Buttons take the presses (Head Charge's and
#: Mogera's way); the minigame draws them, the UI manager's press lights them.
BUTTON_W, BUTTON_H = 18, 56
BUTTON_X = 240 - BUTTON_W - 1
UP_Y, DOWN_Y = 48, 136


def course_lanes(stage, name):
    """A course as four lane strings, a character per 8-dot column."""
    return [lane.replace(" ", "") for lane in COURSES[stage][name]]


class PoopDodge(ICMinigame):
    READY_MS = READY_TOTAL_MS
    GAME = "poop_dodge"

    def __init__(self, ui_manager):
        super().__init__(ui_manager)
        self.courses = {stage: random.choice("ABCD") for stage in COURSES}
        self.lane = START_LANE
        self.cleared = 0
        self._build_course()
        self.frozen_view = self.start_view
        self._poop_frames = None
        self._view = None           # (key, the poops in sight)
        self._lane_from = START_LANE
        self._lane_at = -10 ** 6
        self._cleared_at = None
        self._dust_view = None
        self._thrown = False
        self._splatted = False
        self._goal_line = None
        self.up_button = self.down_button = None
        self._make_buttons()

    #-----------------------------------------------------------------
    # The course
    #-----------------------------------------------------------------

    def _build_course(self):
        """Lay the stages out on one map, goal at the left: run-out, stage
        3, stage 2, stage 1, lead-in. Each lane is a row of dots, True
        where a poop is; ``goal_edges[n]`` is where stage n's goal is."""
        width = RUN_OUT
        cells = []                  # (dot column, lane)
        self.goal_edges = {}
        for stage in (3, 2, 1):
            lanes = course_lanes(stage, self.courses[stage])
            self.goal_edges[stage] = width
            for lane, row in enumerate(lanes):
                for col, char in enumerate(row):
                    if char == "#":
                        cells.append((width + col * CELL, lane))
            width += len(lanes[0]) * CELL
        width += LEAD_IN
        self.map_width = width
        self.cells = cells
        self.occupied = [[False] * width for _ in range(LANES)]
        for x, lane in cells:
            for dx in range(CELL):
                self.occupied[lane][x + dx] = True
        self.start_view = width - LCD

    def view_left(self):
        """The map's dot at the LCD's left edge now."""
        if self.step != "run":
            return self.frozen_view
        return self.start_view - self.elapsed() // STEP_MS

    def hits(self, view_left=None, lane=None):
        """Whether a poop touches the Digimon."""
        view_left = self.view_left() if view_left is None else view_left
        lane = self.lane if lane is None else lane
        row = self.occupied[lane]
        first = view_left + PLAYER_COL
        return any(row[first:first + PLAYER_WIDTH])

    #-----------------------------------------------------------------
    # Rules
    #-----------------------------------------------------------------

    def start_game(self):
        self.frozen_view = self.start_view
        self.set_step("run")
        runtime_globals.game_sound.play(START_SOUND)

    def update_game(self):
        if self.step == "run":
            view = self.view_left()
            stage = self.cleared + 1
            if view <= self.goal_edges[stage] - CLEAR_PAST:
                self.cleared = stage
                self.on_stage_cleared()
                if stage == 3:
                    self.frozen_view = view
                    self.end_game(3, PRIZES[3], succeeded=True)
                    return
                runtime_globals.game_sound.play(STAGE_SOUND)
            if self.hits(view):
                self.frozen_view = view
                self.set_step("hit")
        elif self.step == "hit" and self.elapsed() >= HIT_MS:
            self.end_game(self.cleared, PRIZES[self.cleared], succeeded=False)

    def move(self, step):
        lane = max(0, min(LANES - 1, self.lane + step))
        if lane != self.lane:
            self._lane_from = self.shown_lane()
            self._lane_at = pygame.time.get_ticks()
            self.lane = lane
            if self.hits():
                self.frozen_view = self.view_left()
                self.set_step("hit")

    def handle_game_event(self, event):
        if self.step != "run":
            return False
        event_type = event[0]
        if event_type in ("UP", "DOWN"):
            self.move(-1 if event_type == "UP" else 1)
            return True
        pos = self.tap_pos(event)
        if pos is not None and self.pointer_mode():
            for button, step in ((self.up_button, -1), (self.down_button, 1)):
                if button is not None and button.rect.collidepoint(pos):
                    # The game's one press on the plate (the tap never
                    # reaches the UI manager, which gives it to what it took)
                    from ui import press
                    press.play(self.ui_manager, button.rect)
                    self.move(step)
                    return True
        return False

    #-----------------------------------------------------------------
    # Buttons
    #-----------------------------------------------------------------

    @staticmethod
    def pointer_mode():
        return runtime_globals.INPUT_MODE in (runtime_globals.MOUSE_MODE,
                                              runtime_globals.TOUCH_MODE)

    def _make_buttons(self):
        """UP and DOWN for a mouse or a finger, as Head Charge has: invisible
        Buttons, drawn by the minigame (``arrow_plate``)."""
        self.up_button = Button(BUTTON_X, UP_Y, BUTTON_W, BUTTON_H, "",
                                callback=lambda: self.move(-1), draw_background=False)
        self.down_button = Button(BUTTON_X, DOWN_Y, BUTTON_W, BUTTON_H, "",
                                  callback=lambda: self.move(1), draw_background=False)
        self._plates = {}
        for button in (self.up_button, self.down_button):
            self.ui_manager.add_component(button)

    def arrow_plate(self, up, scale):
        """An arrow's plate at the screen's scale: the iC's blue with a dark
        rim, its corners cut, a light row on top and a shade at the bottom,
        a white arrow head outlined in ink (cached)."""
        key = (up, scale)
        picture = self._plates.get(key)
        if picture is None:
            w, h = BUTTON_W, BUTTON_H
            out = pygame.Surface((w, h), pygame.SRCALPHA)
            face, deep = FRAME[0], FRAME[1]
            out.fill(INK, (2, 0, w - 4, h))
            out.fill(INK, (0, 2, w, h - 4))
            out.fill(INK, (1, 1, w - 2, h - 2))
            out.fill(face, (2, 2, w - 4, h - 4))
            out.fill(tuple(min(255, c + (255 - c) * 2 // 5) for c in face), (3, 2, w - 6, 1))
            out.fill(deep, (2, h - 4, w - 4, 2))
            rows = 6
            cx, top = w // 2, h // 2 - rows // 2 - 1

            def head(colour, y0):
                # A row a step wider each way from the tip
                for k in range(rows):
                    y = y0 + k if up else y0 + rows - 1 - k
                    out.fill(colour, (cx - k - 1, y, 2 * k + 2, 1))
            head(FRAME[2], top + 1)
            head(WHITE, top)
            picture = self._plates[key] = pygame.transform.scale(out, (w * scale, h * scale))
        return picture

    #-----------------------------------------------------------------
    # The show's moments (drawing only)
    #-----------------------------------------------------------------

    def on_stage_cleared(self):
        self._cleared_at = pygame.time.get_ticks()
        x, y = self.at(PLAYER_COL + PLAYER_WIDTH / 2, self.lane * CELL + 2)
        self.fx.sparkle(x, y, 10, YELLOW)

    def shown_lane(self):
        """The lane the Digimon is drawn in (a fraction while it slides)."""
        if not self.fancy:
            return self.lane
        k = ease_out((pygame.time.get_ticks() - self._lane_at) / SLIDE_LANE_MS)
        return self._lane_from + (self.lane - self._lane_from) * k

    #-----------------------------------------------------------------
    # Drawing
    #-----------------------------------------------------------------

    def draw_motif(self, layer):
        """Four lanes, every other one a shade deeper."""
        for lane in range(LANES):
            layer.fill(LANES_FACE[lane % 2], (LCD_X, LCD_Y + lane * CELL * DOT, LCD * DOT, CELL * DOT))

    def draw_ready(self, surface):
        t = self.ready_elapsed()
        self.draw_lanes(surface, 0)
        if t < STILL_MS:
            self.shadow(surface, 16, LCD, 16)
            breath = 0.03 * hop((t % 450) / 450)
            self.draw_sprite(surface, "poop_dodge_sukamon", 0, 0, sx=1 + breath, sy=1 - breath)
            return
        t -= STILL_MS
        out = len(THROW_OUT) * SLIDE_MS
        squash = 1.0
        if t < out:
            dx = THROW_OUT[min(len(THROW_OUT) - 1, t // SLIDE_MS)]
            squash = 1 - 0.06 * min(1.0, t / out)             # the wind-up
        elif t < out + HOLD_MS:
            dx = HOLD_AT
            k = (t - out) / HOLD_MS
            squash = 1.06 - 0.06 * k                          # the throw
            if self.fancy:
                self.draw_thrown(surface, k)
        else:
            k = (t - out - HOLD_MS) // SLIDE_MS
            dx = THROW_BACK[min(len(THROW_BACK) - 1, k)]
        self.shadow(surface, 14 + dx, LCD, 16)
        self.draw_sprite(surface, "poop_dodge_sukamon_throw", dx, 0, sx=2 - squash, sy=squash)

    def draw_thrown(self, surface, k):
        """The poop Sukamon throws, arcing off over the lanes."""
        x = 10 + 26 * k
        y = 8 - 9 * hop(min(1.0, k * 1.2)) + 14 * k
        frame = self.poop_frames()[(pygame.time.get_ticks() // FLY_MS) % 2]
        surface.blit(frame, self.at(x, y))

    def poop_frames(self):
        """The poops, each frame of their flies, at 1x, keyed, made once."""
        if self._poop_frames is None:
            self._poop_frames = [self.sprite("poop_1"), self.sprite("poop_2")]
        return self._poop_frames

    def course_view(self):
        """The poops in sight, [(dot column on the LCD, lane)], and the
        frame of their flies; found again only when the course has moved or
        the flies have turned."""
        view = max(0, min(self.map_width - LCD, self.view_left()))
        frame = (pygame.time.get_ticks() // FLY_MS) % 2
        key = (view, frame)
        if self._view is None or self._view[0] != key:
            shown = [(x - view, lane) for x, lane in self.cells if -CELL < x - view < LCD + 1]
            self._view = (key, (frame, shown))
        return self._view[1]

    def glide(self):
        """1x pixels the course has run past its dot (0-5), while it runs
        (none with Flashy Effects off: a dot at a time, as the device)."""
        if self.step != "run" or not self.fancy:
            return 0
        return (self.elapsed() % STEP_MS) * DOT // STEP_MS

    def draw_lanes(self, surface, glide):
        """The dashed lines between the lanes and the stages' goal lines,
        running with the course."""
        s = self.scale()
        ox, oy = self.at(0, 0)
        view = self.view_left() if self.phase == "charge" else self.start_view
        shift = (-view * DOT + glide) % 24
        w, h = 12 * s, 2 * s
        for lane in range(1, LANES):
            y = oy + (lane * CELL * DOT - 1) * s
            for k in range(-1, LCD * DOT // 24 + 1):
                surface.fill(DASH, (ox + (k * 24 + shift) * s, y, w, h))
        for edge in self.goal_edges.values():
            col = edge - view
            if -2 < col < LCD + 1:
                surface.blit(self.goal_line(), (ox + (col * DOT + glide - 6) * s, oy))

    def goal_line(self):
        """A goal line down the LCD: an ink line between two white ones, made
        once (chequered until 2026-11-11; owner: "no checkered patterns
        anywhere")."""
        if self._goal_line is None:
            out = pygame.Surface((6, LCD * DOT))
            out.fill(WHITE)
            out.fill(INK, (2, 0, 2, LCD * DOT))
            s = self.scale()
            self._goal_line = pygame.transform.scale(out, (6 * s, LCD * DOT * s)) if s > 1 else out
        return self._goal_line

    def draw_game(self, surface):
        glide = self.glide()
        now = pygame.time.get_ticks()
        self.draw_lanes(surface, glide)
        frame, shown = self.course_view()
        pic = self.poop_frames()[frame]
        for col, lane in shown:
            wobble = 0.04 * hop(((now + col * 97 + lane * 211) % 700) / 700)
            self.draw_sprite(surface, ("poop", frame), col, lane * CELL, dx=glide, sx=1 + wobble,
                             sy=1 - wobble, pic=pic)
        self.draw_player(surface)

    def draw_player(self, surface):
        t = self.elapsed()
        lane = self.shown_lane()
        sliding = pygame.time.get_ticks() - self._lane_at < SLIDE_LANE_MS
        row = lane * CELL
        sx = sy = 1.0
        dy = 0
        if self.step == "run":
            view = self.view_left()
            dy = -1 if view % 2 and self.fancy else 0        # the run's bob, a dot at a time
            if sliding:
                sx, sy = 0.86, 1.14
            if view != self._dust_view and view % 3 == 0:
                self._dust_view = view
                self.burst_bits((PLAYER_COL + PLAYER_WIDTH) * DOT - 4, (lane * CELL + CELL) * DOT - 4, 2, DUST,
                                speed=(0.4, 1.0), up=0.4, gravity=0.02, life=(6, 10), size=(1, 2),
                                spread=(-0.6, 0.2))
        elif self.step == "hit":
            if not self._splatted:
                self._splatted = True
                self.burst_bits((PLAYER_COL + 3) * DOT, (self.lane * CELL + 3) * DOT, 12, SPLAT,
                                speed=(0.8, 2.4), up=1.2, gravity=0.2, life=(8, 14), size=(1, 3))
                self.fx.shake(2, 7)
            squash = 1 - ease_out(t / 300)
            sx, sy = 1 + 0.25 * squash, 1 - 0.25 * squash
            if not blink(t, BLINK_MS):
                return
        self.shadow(surface, PLAYER_COL + PLAYER_WIDTH / 2, row + CELL, 6)
        self.draw_sprite(surface, "poop_dodge_player", PLAYER_COL, row, dy=dy, sx=sx, sy=sy)

    def draw_margins(self, surface):
        """The stages' lamps top left; under the LCD the run's track, its
        three goals and the Digimon on it."""
        pop = None
        if self._cleared_at is not None:
            pop = (self.cleared - 1, min(1.0, (pygame.time.get_ticks() - self._cleared_at) / 260))
        self.draw_lamps(surface, LCD_X + 6, LCD_Y // 2, 3, self.cleared, pop=pop)
        s = self.scale()
        left, width, y = 48, 144, 240 - LCD_Y // 2
        x0, y0 = self.ui_manager.scale_position(left, y)
        surface.fill((198, 207, 238), (x0, y0, width * s, 2 * s))
        span = max(1, self.start_view - (self.goal_edges[3] - CLEAR_PAST))
        view = self.view_left() if self.phase == "charge" else self.start_view

        def at(v):
            return left + int(width * min(1.0, max(0.0, (self.start_view - v) / span)))
        for stage in (1, 2, 3):
            gx, gy = self.ui_manager.scale_position(at(self.goal_edges[stage] - CLEAR_PAST) - 1, y - 4)
            surface.fill(AMBER if self.cleared >= stage else (160, 170, 206), (gx, gy, 2 * s, 8 * s))
        mx, my = self.ui_manager.scale_position(at(view) - 3, y - 2)
        surface.fill(INK, (mx - s, my - s, 8 * s, 8 * s))
        surface.fill(PLAYER_GREEN, (mx, my, 6 * s, 6 * s))

    def draw_charge(self, surface):
        super().draw_charge(surface)
        if self.pointer_mode() and self.step == "run":
            # Outside the LCD's clip: the plates stand in its margin.
            scale = max(1, int(runtime_globals.UI_SCALE))
            for button, up in ((self.up_button, True), (self.down_button, False)):
                picture = self.arrow_plate(up, scale)
                surface.blit(picture, picture.get_rect(center=button.rect.center))
