#=====================================================================
# DigiWhack (デジタタキ, the Digivice iC 20X)
#=====================================================================
"""Digi Whack, the iC 20X's whack-a-Digimon minigame.

Sources: the 20X booklet (p. 23: "stop the cursor with good timing, the
Digimon appears, hit it"), the owner's account of the device (2026-10-07:
one key moves the pointer, the other whacks; a whack lands only on a
Digimon that is out, anything else loses; 3 hits pass to the second stage,
5 to the third, 7 finish it) and the owner's videos of a 20X
(``utilities/IC/10.mp4`` and ``11.mp4``), read frame by frame with each
key's chirp. The sprites are in
``utilities/IC/make_digi_whack_mash_sprites.py``.

* The 20X's READY and START open it (IC20Minigame). Three holes stand in a
  triangle: top, bottom left, bottom right. In each, on its own, a Digimon
  rises (peeks over the rim), sometimes comes out, and sinks back (the
  videos: peeks of 0.4-2 s, outs of about 1.3 s in stage 1 and 1 s in
  stage 2, two at once now and then). Stage 3 is very fast (owner,
  2026-11-06; no run reached it on film): **inferred** from that, its
  Digimon are out 0.6 s, and its holes empty and peek in 0.6 of the time
  (PACE).
* The pointer stands under one hole and moves only when the device's
  Select key is pressed, a hole a press: top, left, right, top...
  Omnipet's arrow keys and SELECT move it (LEFT and UP back a hole, as a
  convenience the device does not have).
* The Decide key whacks the hole the pointer is under -- Omnipet's A. A
  Digimon that is out is hit: the "!" shows over the hole for HIT_MS and
  the hole empties. Anything else -- an empty hole, a Digimon only
  peeking or sinking -- is a miss and ends the game (the 10.mp4 run that
  failed ended at once on a whack at a hole whose Digimon had gone in).
* With a mouse the pointer follows the hole the mouse is over, and a click
  on a hole whacks it -- as Shuffle points at the bucket hovered and picks
  the one clicked; a finger's tap on a hole whacks it at once. (A first
  click that only moved the pointer left the Digimon, out about a second,
  gone before the second: owner, 2026-10-07, "not working with mouse".)
* Three hits clear stage 1, five stage 2 and seven stage 3; a cleared stage
  shows CLEAR! with the success jingle, then READY and START again. The
  result is the stages cleared: none BAD, one GOOD, two GREAT, three
  EXCELLENT, paying 0, 10, 30 or 50 P (the videos' 10P GET! after one
  stage and 30P GET! after two). Clearing all three is the success that
  raises Reliability.

The play screen (UI rework, 2026-11-08): a lawn with tufts of grass, the
holes and their Digimon at 1x. A Digimon pops up with a bounce, bobs while
it is out (taunting), shrinks as it sinks; the pointer glides from hole to
hole and bobs; a whack swings a mallet down on the hole -- a hit squashes
the Digimon under the stars with a burst and a shake, a miss thumps the
grass in a puff of dust under a red cross. Lamps: the stages top left, the
stage's hits under the LCD.
"""
import random

import pygame

from core import runtime_globals
from training.ic_minigame import (AMBER, DOT, INK, KEY_SOUND, LCD_X, LCD_Y, RED, WHITE, YELLOW, IC20Minigame,
                                  ease_back, ease_out, hop, keyed)

#: Each hole's top-left dot: top, bottom left, bottom right -- the order the
#: pointer moves in.
HOLES = ((12, 7), (4, 19), (20, 19))
HOLE_DOTS = (8, 5)
#: Where each state's sprite starts, rows above the hole's top.
PEEK_ROWS = 1
OUT_ROWS = 3
HIT_ROWS = 3
#: The pointer: a column in and six rows down from its hole's top.
CURSOR_OFFSET = (1, 6)
#: Hits that clear each stage.
TARGETS = (3, 5, 7)
#: P for the stages cleared: none, 1, 2, 3.
PRIZES = (0, 10, 30, 50)

#: A hole's own cycle, in ms: empty, then a Digimon peeking, then -- one
#: time in OUT_CHANCE -- out for OUT_MS of the stage and sinking (peeking)
#: for SINK_MS, else straight back in. Each stage empties and peeks in its
#: PACE of those times (stage 3's 0.6 an inference: "very fast").
EMPTY_MS = (400, 1800)
PEEK_MS = (400, 1200)
OUT_CHANCE = 0.6
OUT_MS = (1300, 1000, 600)
PACE = (1.0, 1.0, 0.6)
SINK_MS = 400
HIT_MS = 500
#: A miss holds the screen a moment before the result.
MISS_HOLD_MS = 800

EMPTY, PEEK, OUT, SINK, HIT = "empty", "peek", "out", "sink", "hit"

#: The show (drawing only): the lawn and its tufts, the mallet, the dust
LAWN = (235, 254, 227)
TUFTS = ((139, 249, 150), (56, 168, 122))
MALLET = ((255, 150, 150), (234, 81, 81), (148, 59, 69), (173, 89, 39), (99, 83, 34))
DUST = ((213, 240, 243), (192, 207, 225), (173, 89, 39))
GLIDE_MS = 100
SWING_MS = 160
NEXT_KEYS = ("RIGHT", "DOWN", "SELECT")
BACK_KEYS = ("LEFT", "UP")


class DigiWhack(IC20Minigame):
    GAME = "digi_whack"
    FACE = LAWN

    def __init__(self, ui_manager):
        super().__init__(ui_manager)
        self._shown = [EMPTY] * len(HOLES)
        self._changed = [0] * len(HOLES)
        self._glide = (0, 0, -10 ** 6)
        self._shown_pointer = 0
        self._whacked = None            # (hole, when, hit): the mallet's swing
        self._thumped = None
        self._pictures = {}
        self.stage = 0
        self.hits = 0
        self.cleared = 0
        self.pointer = 0
        self.holes = [EMPTY] * len(HOLES)
        self.until = [0] * len(HOLES)      # when each hole's state ends
        self.hit_hole = None

    #-----------------------------------------------------------------
    # Rules
    #-----------------------------------------------------------------

    @staticmethod
    def now():
        return pygame.time.get_ticks()

    def start_game(self):
        self.begin_stage()

    def begin_stage(self):
        self.hits = 0
        self.hit_hole = None
        now = self.now()
        for k in range(len(HOLES)):
            self.holes[k] = EMPTY
            self.until[k] = now + self.paced(EMPTY_MS)
        self.set_step("play")

    def paced(self, span):
        """A time in *span*, at the stage's pace."""
        pace = PACE[self.stage]
        return random.randint(round(span[0] * pace), round(span[1] * pace))

    def set_hole(self, k, state, ms):
        self.holes[k] = state
        self.until[k] = self.now() + ms

    def advance_hole(self, k):
        """Hole *k*'s next state, its own one ending."""
        state = self.holes[k]
        if state == EMPTY:
            self.set_hole(k, PEEK, self.paced(PEEK_MS))
        elif state == PEEK:
            if random.random() < OUT_CHANCE:
                self.set_hole(k, OUT, OUT_MS[self.stage])
            else:
                self.set_hole(k, EMPTY, self.paced(EMPTY_MS))
        elif state == OUT:
            self.set_hole(k, SINK, SINK_MS)
        else:                                   # SINK, HIT
            self.set_hole(k, EMPTY, self.paced(EMPTY_MS))

    def move(self, step):
        self.pointer = (self.pointer + step) % len(HOLES)
        runtime_globals.game_sound.play(KEY_SOUND)

    def whack(self):
        runtime_globals.game_sound.play(KEY_SOUND)
        k = self.pointer
        self._whacked = (k, pygame.time.get_ticks(), self.holes[k] == OUT)
        if self.holes[k] == OUT:
            self.hits += 1
            self.hit_hole = k
            self.set_hole(k, HIT, HIT_MS)
        else:
            self.set_step("miss")

    def update_game(self):
        if self.step == "play":
            self.update_play()
        elif self.step == "miss":
            if self.elapsed() >= MISS_HOLD_MS:
                self.end_game(self.cleared, PRIZES[self.cleared], succeeded=False)
        elif self.update_intro():
            self.begin_stage()

    def update_play(self):
        now = self.now()
        for k in range(len(HOLES)):
            if now < self.until[k]:
                continue
            if self.holes[k] == HIT:
                self.hit_hole = None
                if self.hits >= TARGETS[self.stage]:
                    self.stage_cleared()
                    return
            self.advance_hole(k)

    def stage_cleared(self):
        self.cleared = self.stage + 1
        if self.stage == len(TARGETS) - 1:
            self.end_game(self.cleared, PRIZES[self.cleared], succeeded=True)
            return
        self.stage += 1
        self.start_intro(cleared=True)

    def hole_at(self, pos):
        """The hole a tap at screen *pos* landed on (with the rows a
        Digimon out stands above it), or None."""
        for k, (col, row) in enumerate(HOLES):
            x, y = self.at(col, row - OUT_ROWS)
            rect = pygame.Rect(x, y, HOLE_DOTS[0] * self.dot(), (HOLE_DOTS[1] + OUT_ROWS) * self.dot())
            if rect.collidepoint(pos):
                return k
        return None

    def handle_game_event(self, event):
        if self.step != "play" or self.hit_hole is not None:
            return False
        key, data = event
        if key == "A":
            self.whack()
            return True
        if key in NEXT_KEYS or key in BACK_KEYS:
            self.move(1 if key in NEXT_KEYS else -1)
            return True
        if key == "MOUSE_MOTION" and data and "pos" in data:
            # The mouse is the pointer: it stands under the hole hovered.
            k = self.hole_at(data["pos"])
            if k is not None and k != self.pointer:
                self.pointer = k
                runtime_globals.game_sound.play(KEY_SOUND)
            return True
        pos = self.tap_pos(event)
        if pos is not None:
            # A click or a tap whacks the hole it lands on.
            k = self.hole_at(pos)
            if k is not None:
                self.pointer = k
                self.whack()
            return True
        return False

    #-----------------------------------------------------------------
    # Drawing
    #-----------------------------------------------------------------

    def hole_art(self, k):
        """The sprite hole *k* shows and the rows above its top it starts."""
        return {HIT: ("digi_whack_hit", HIT_ROWS), OUT: ("digi_whack_out", OUT_ROWS),
                PEEK: ("digi_whack_peek", PEEK_ROWS), SINK: ("digi_whack_peek", PEEK_ROWS),
                }.get(self.holes[k], ("digi_whack_hole", 0))

    def draw_motif(self, layer):
        """Tufts of grass on the lawn."""
        rng = random.Random(5)
        holes = [pygame.Rect(LCD_X + (c - 1) * DOT, LCD_Y + (r - 4) * DOT, 10 * DOT, 10 * DOT) for c, r in HOLES]
        for _ in range(26):
            x, y = LCD_X + rng.randrange(4, 186), LCD_Y + rng.randrange(6, 188)
            if any(h.collidepoint(x, y) for h in holes):
                continue
            light, dark = TUFTS
            for dx, h in ((0, 3), (2, 5), (4, 3)):
                layer.fill(dark, (x + dx, y - h, 1, h))
                layer.fill(light, (x + dx, y - h, 1, 1))

    def picture(self, key, build):
        found = self._pictures.get(key)
        if found is None:
            pic = build()
            s = self.scale()
            if s > 1:
                pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s))
            found = self._pictures[key] = keyed(pic)
        return found

    def _pointer(self):
        """A yellow arrow pointing up, 6 dots wide, outlined."""
        w, h = 6 * DOT, 3 * DOT
        out = pygame.Surface((w + 2, h + 2), pygame.SRCALPHA)
        for j in range(h):
            half = min(w // 2, 2 + j * 2)
            out.fill(INK, (1 + w // 2 - half - 1, j, 2 * half + 2, 3))
        for j in range(h - 1):
            half = min(w // 2 - 1, 1 + j * 2)
            out.fill(YELLOW if j < h // 2 else AMBER, (1 + w // 2 - half, j + 1, 2 * half, 1))
        return out

    def _mallet(self, angle):
        """The mallet at 1x, its head at the top, turned *angle* degrees."""
        light, base, dark, wood, wood_dark = MALLET
        out = pygame.Surface((40, 40), pygame.SRCALPHA)
        out.fill(wood_dark, (18, 14, 5, 24))
        out.fill(wood, (19, 14, 3, 23))
        out.fill(INK, (7, 2, 27, 15))
        out.fill(dark, (8, 3, 25, 13))
        out.fill(base, (8, 3, 23, 10))
        out.fill(light, (9, 4, 21, 2))
        out.fill(WHITE, (10, 5, 3, 1))
        return pygame.transform.rotate(out, angle)

    def draw_game(self, surface):
        if self.step not in ("play", "miss"):
            return              # CLEAR!, READY and START: the animated sprite's
        now = pygame.time.get_ticks()
        for k, (col, row) in enumerate(HOLES):
            state = self.holes[k]
            if state != self._shown[k]:
                self._shown[k] = state
                self._changed[k] = now
                if state == HIT:
                    x, y = self.at(col + 4, row - 1)
                    self.fx.hit(x, y, 1)
            since = now - self._changed[k]
            name, above = self.hole_art(k)
            sx = sy = 1.0
            dy = 0
            if state == PEEK:
                sy = 0.6 + 0.4 * ease_back(since / 160)
            elif state == OUT:
                sy = 0.8 + 0.2 * ease_back(since / 160)
                dy = -1 if (since // 200) % 2 and self.fancy else 0     # taunting
            elif state == SINK:
                sy = 1 - 0.35 * ease_out(since / SINK_MS)
            elif state == HIT:
                pop = 1 - ease_out(since / 200)
                sx, sy = 1 + 0.3 * pop, 1 - 0.2 * pop
            if state != EMPTY:
                self.draw_sprite(surface, "digi_whack_hole", col, row)
            self.draw_sprite(surface, name, col, row - above, dy=dy, sx=sx, sy=sy)
        if self.step == "miss" and self.fancy:          # the miss's cross is ours
            col, row = HOLES[self.pointer]
            x, y = self.px(col + 2, row - 3)
            s = self.scale()
            for d in range(6):
                surface.fill(RED, (x + d * 4 * s, y + d * 4 * s, 4 * s, 4 * s))
                surface.fill(RED, (x + (5 - d) * 4 * s, y + d * 4 * s, 4 * s, 4 * s))
        self.draw_pointer(surface)
        self.draw_mallet(surface)

    def draw_pointer(self, surface):
        if self.pointer != self._shown_pointer:
            self._glide = (self._shown_pointer, self.pointer, pygame.time.get_ticks())
            self._shown_pointer = self.pointer
        start, end, when = self._glide
        k = ease_out((pygame.time.get_ticks() - when) / GLIDE_MS) if self.fancy else 1.0
        (c0, r0), (c1, r1) = HOLES[start], HOLES[end]
        col = c0 + (c1 - c0) * k + CURSOR_OFFSET[0]
        row = r0 + (r1 - r0) * k + CURSOR_OFFSET[1]
        bob = 2 * hop((pygame.time.get_ticks() % 600) / 600) if self.fancy else 0
        surface.blit(self.picture("pointer", self._pointer), self.px(col, row, -1, bob - 1))

    def draw_mallet(self, surface):
        """The mallet swinging down on the hole whacked; a miss thumps the
        grass."""
        if self._whacked is None or not self.fancy:
            return
        k, when, hit = self._whacked
        since = pygame.time.get_ticks() - when
        if since > SWING_MS + 200:
            return
        swing = min(1.0, since / SWING_MS)
        angle = 50 - 50 * ease_out(swing)
        step = int(round(angle / 25)) * 25
        pic = self.picture(("mallet", step), lambda: self._mallet(step))
        col, row = HOLES[k]
        x, y = self.px(col + 4, row - 6, 6, -6 * (1 - swing))
        surface.blit(pic, (x - pic.get_width() // 2, y))
        if swing >= 1 and not hit and self._thumped != when:
            self._thumped = when
            self.burst_bits((col + 4) * DOT, (row + 3) * DOT, 10, DUST, speed=(0.6, 2.0), up=1.0, gravity=0.12,
                            life=(8, 14), size=(1, 3))
            self.fx.shake(2, 6)


    def draw_margins(self, surface):
        """The stages' lamps top left, the stage's hits under the LCD."""
        self.draw_lamps(surface, LCD_X + 6, LCD_Y // 2, 3, self.cleared)
        if self.step in ("play", "miss"):
            pop = None
            if self.hit_hole is not None and self._whacked:
                pop = (self.hits - 1, min(1.0, (pygame.time.get_ticks() - self._whacked[1]) / 260))
            self.draw_lamps(surface, 120, 240 - LCD_Y // 2, TARGETS[self.stage], self.hits,
                            colour=(255, 150, 150), rim=(148, 59, 69), pitch=14, pop=pop, centred=True)
