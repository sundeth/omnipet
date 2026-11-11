#=====================================================================
# Shuffle (シャッフル, the Digivice iC 10X)
#=====================================================================
"""Shuffle, the iC 10X's guessing minigame: which bucket is Chuumon in?

Read off the owner's video of a 10X (``utilities/IC/2.mp4``, five rounds;
the sprites and where they stand are in
``utilities/IC/make_poop_dodge_shuffle_sprites.py``) and the Master Book
(scan 64). A round:

1. Chuumon stands on the left of two buckets, still for a moment, then
   sinks into it, silently. The first round's is the opening scene, shown
   in place of READY; a later round's opens the round itself.
2. The SHUFFLE screen, its two frames taking turns, to the iC's shuffle
   tune; one bucket hops from the left to the right; the SELECT! screen,
   the same, to the game's READY sound (the device plays that one there).
   Both fill the screen, as the game's other two-frame animations do.
3. The player picks a bucket: LEFT/RIGHT move the pointer and A picks
   (the device's Select and Decide keys); with a mouse or a finger, the
   pointer follows it and a click or a tap on a bucket picks it.
4. The pointer goes, and Chuumon rises out of the bucket he is in until he
   peeks over its rim, and stays a moment. Found, he jumps up onto it and
   the next round starts from 1 there; missed, the game is over, to the
   iC's fail sound (its success jingle only for a game that reaches the
   tenth find).

The play screen (UI rework, 2026-11-08): a magic show's stage -- a
magenta valance with its bulbs chasing across the top, the buckets at 1x on
their shadows. Chuumon breathes on his bucket, crouches, hops and dives in
(the bucket squashes, dust puffs); SHUFFLE and SELECT! are the banner set's
(ui/banners/ic.py); between them the two buckets swap places in arcs, twice,
landing with a squash (the device hops one; who is where is drawn by the
rule, not the picture). The pointer bobs over the bucket chosen, glides to
the other and punches down on the pick; the buckets rattle, Chuumon pops up
with a bounce -- found: sparks and the find's lamp; missed: the empty
bucket shakes under a question mark. Under the LCD the ten finds' lamps,
top left the prize the finds have reached.

Where he ends up is even odds each round (the book's 100 tries: 49 left,
51 right).

The result is the finds: none BAD, one GOOD, two GREAT, three or more
EXCELLENT (owner, 2026-10-06). The prize is the book's ladder, 5 P for the
first find doubling to 2560 P for the tenth, which ends the game. **Inferred:**
a miss pays the ladder's step for the finds before it -- the device never
asks whether to stop, so a game that could only lose everything would never
pay -- and any find is the success that raises Reliability; the video shows
neither (its one run with a find ends before its result).
"""
import random

import pygame

from core import runtime_globals
from training.ic_minigame import (AMBER, DOT, INK, KEY_SOUND, LCD, LCD_X, LCD_Y, ORANGE, READY_20X_SOUND,
                                  START_20X_SOUND, WHITE, YELLOW, ICMinigame, ease_out, hop, keyed)

#: The buckets' columns; both stand on rows 15-30.
BUCKETS = (0, 16)
BUCKET_ROW = 15
#: Chuumon stands on the left bucket, his feet on its rim (rows 0-15), and
#: peeks out of a bucket with his head over the rim.
CHUUMON_ROWS = 16
PEEK_ROW = 8
#: The pointer stands over a bucket's middle (its point at row 15).
CURSOR_COL = 4
CURSOR_ROW = 9

#: The opening: Chuumon still, then a row lower every SINK_ROW_MS until he
#: is in, then the empty buckets a moment.
STILL_MS = 1100
SINK_ROW_MS = 80
EMPTY_MS = 300
INTRO_MS = STILL_MS + CHUUMON_ROWS * SINK_ROW_MS + EMPTY_MS
#: SHUFFLE: its two frames, four turns; the bucket's hop, left then right;
#: SELECT!: its two frames, six turns. The frames turn twice a second.
TITLE_FRAME_MS = 500
TITLE_MS = 4 * TITLE_FRAME_MS
HOP = ((BUCKETS[0], 500), (BUCKETS[1], 500))
HOP_MS = sum(ms for _, ms in HOP)
SELECT_FRAME_MS = 500
SELECT_MS = 6 * SELECT_FRAME_MS
TITLE_SOUND = "ic_shuffle"
#: SELECT! sounds the iC's own READY, three G3 a second apart, and START's G4
#: as it gives way to the buckets (2.mp4: the beeps at 8.37, 9.35 and 10.36
#: s, the G4 at 11.37 s held 0.53 s; owner, 2026-11-11: it played the game's
#: READY)
SELECT_SOUND = READY_20X_SOUND
SELECT_END_SOUND = START_20X_SOUND
#: The reveal (the video's 12.9-14.7 s and 79.2-81.2 s): the buckets alone
#: a moment, Chuumon rising a row every RISE_ROW_MS from out of sight to
#: peeking, then peeking a while; a find, then the next round, a miss, then
#: the result.
REVEAL_PAUSE_MS = 200
RISE_ROW_MS = 75
RISE_MS = (CHUUMON_ROWS - PEEK_ROW) * RISE_ROW_MS
PEEK_MS = 1000
REVEAL_MS = REVEAL_PAUSE_MS + RISE_MS + PEEK_MS

#: The book's ladder: 5 P for the first find, doubling; the tenth, 2560 P,
#: is the last.
FIRST_PRIZE = 5
MOST_FINDS = 10

#: The show (drawing only): the buckets' swaps in the hop, the pointer's
#: glide, the valance and its bulbs' chase (each bulb's state held 0.25 s)
SWAPS = 2
GLIDE_MS = 120
CHASE_MS = 250
VALANCE = ((255, 150, 246), (255, 75, 238), (160, 20, 150))
BULB_ON, BULB_OFF = (255, 216, 0), (214, 40, 198)
DUST = ((213, 240, 243), (192, 207, 225))


def prize_for(finds):
    """P for *finds* finds in a row."""
    return FIRST_PRIZE * 2 ** (finds - 1) if finds else 0


class Shuffle(ICMinigame):
    READY_MS = INTRO_MS
    GAME = "shuffle"

    def __init__(self, ui_manager):
        super().__init__(ui_manager)
        self.finds = 0
        self.home = 0           # the bucket Chuumon stands on and sinks into
        self.where = 0          # the bucket he ends up in
        self.choice = 0         # the bucket the pointer is over
        self.hit = False
        self._shown_choice = 0
        self._glide = (0, 0, -10 ** 6)          # from, to, when
        self._landed = None
        self._peeked = False
        self._pictures = {}

    #-----------------------------------------------------------------
    # Rules
    #-----------------------------------------------------------------

    def start_game(self):
        self.new_round(opening=False)

    def new_round(self, opening=True):
        """Chuumon goes into a bucket and they are shuffled: the first
        round's opening was the READY scene; a later round's starts with him
        on the bucket he was found in."""
        self.home = self.where
        self.where = random.randrange(len(BUCKETS))
        self.choice = 0
        if opening:
            self.set_step("intro")
        else:
            self.show_title()

    def show_title(self):
        self.set_step("title")
        self.play_screen("shuffle", "play_shuffle_title", TITLE_MS)
        runtime_globals.game_sound.play(TITLE_SOUND)

    def show_select(self):
        self.set_step("select")
        self.play_screen("select", "play_shuffle_select", SELECT_MS)
        runtime_globals.game_sound.play(SELECT_SOUND)

    def play_screen(self, banner, method, ms):
        """SHUFFLE or SELECT!: the banner set's own, else the old screens."""
        player = self.animated_sprite
        if not (hasattr(player, "play_banner") and player.play_banner(banner, ms / 1000)):
            getattr(player, method)(ms / 1000)

    def update_game(self):
        t = self.elapsed()
        step = self.step
        if step == "intro" and t >= INTRO_MS:
            self.show_title()
        elif step == "title" and t >= TITLE_MS:
            self.animated_sprite.stop()
            self.set_step("hop")
        elif step == "hop" and t >= HOP_MS:
            self.show_select()
        elif step == "select" and t >= SELECT_MS:
            self.animated_sprite.stop()
            runtime_globals.game_sound.play(SELECT_END_SOUND)
            self.set_step("choose")
        elif step == "reveal" and t >= REVEAL_MS:
            if self.hit and self.finds < MOST_FINDS:
                self.new_round()
            else:
                self.finish()

    def pick(self, bucket):
        self.choice = bucket
        self.hit = bucket == self.where
        if self.hit:
            self.finds += 1
        runtime_globals.game_sound.play(KEY_SOUND)
        self.set_step("reveal")
        self._peeked = False

    def finish(self):
        self.end_game(min(self.finds, 3), prize_for(self.finds), succeeded=self.finds > 0,
                      cleared=self.finds >= MOST_FINDS)

    def point_at(self, choice):
        if choice != self.choice:
            self.choice = choice
            runtime_globals.game_sound.play(KEY_SOUND)

    def bucket_at(self, pos):
        """The bucket on that side of the LCD's middle."""
        return 0 if pos[0] < self.lcd_rect().centerx else 1

    def handle_game_event(self, event):
        if self.step != "choose":
            return False
        event_type, data = event
        if event_type in ("LEFT", "RIGHT"):
            self.point_at(0 if event_type == "LEFT" else 1)
            return True
        if event_type == "A":
            self.pick(self.choice)
            return True
        if event_type == "MOUSE_MOTION" and data and "pos" in data:
            self.point_at(self.bucket_at(data["pos"]))
            return True
        pos = self.tap_pos(event)
        if pos is not None:
            self.pick(self.bucket_at(pos))
            return True
        return False

    #-----------------------------------------------------------------
    # Drawing
    #-----------------------------------------------------------------

    def draw_motif(self, layer):
        """The show's valance across the LCD's top, its scalloped hem."""
        light, base, dark = VALANCE
        x0, y0, w = LCD_X, LCD_Y, LCD * DOT
        layer.fill(base, (x0, y0, w, 10))
        layer.fill(light, (x0, y0 + 1, w, 2))
        for k in range(w // 16):
            cx = x0 + k * 16 + 8
            for j in range(5):
                half = int((25 - j * j) ** 0.5 * 1.4)
                layer.fill(dark, (cx - half - 1, y0 + 10 + j, 2 * half + 2, 1))
                if half > 1:
                    layer.fill(base, (cx - half, y0 + 10 + j, 2 * half, 1))

    def draw_bulbs(self, surface):
        """The bulbs along the valance, chasing a step every CHASE_MS."""
        s = self.scale()
        step = pygame.time.get_ticks() // CHASE_MS if self.moving else 0
        ox, oy = self.at(0, 0)
        for k in range(LCD * DOT // 16):
            surface.fill(BULB_ON if (k + step) % 3 == 0 else BULB_OFF,
                         (ox + (k * 16 + 7) * s, oy + 4 * s, 3 * s, 3 * s))

    def draw_ready(self, surface):
        self.draw_intro(surface, self.ready_elapsed())

    def draw_intro(self, surface, t):
        """Chuumon on his bucket, crouching, hopping and diving into it."""
        self.draw_bulbs(surface)
        col = BUCKETS[self.home]
        if t < STILL_MS:
            # Standing on the rim, in front of it: breathing, then a crouch
            self.blit_buckets(surface)
            crouch = max(0.0, (t - (STILL_MS - 220)) / 220)
            breath = 0.03 * hop((t % 500) / 500)
            self.draw_sprite(surface, "shuffle_chuumon", col, 0, sx=1 + 0.12 * crouch + breath,
                             sy=1 - 0.14 * crouch - breath)
            return
        sink = (t - STILL_MS) / SINK_ROW_MS + 1
        lift = 8 * hop(min(1.0, (t - STILL_MS) / 240))     # the hop before the dive
        if not self.fancy:
            sink, lift = (t - STILL_MS) // SINK_ROW_MS + 1, 0
        if sink < CHUUMON_ROWS:
            self.blit_chuumon(surface, col, sink, dy=-lift, stretch=1.08)
        inside = t - STILL_MS - CHUUMON_ROWS * SINK_ROW_MS
        if inside >= 0 and self._landed != ("in", self.home, self.step):
            self._landed = ("in", self.home, self.step)
            self.puff(col)
        self.blit_buckets(surface, squash={self.home: inside} if inside >= 0 else None)

    def puff(self, col):
        """Dust from both sides of a bucket's foot."""
        for d, x in ((-1, col * DOT + 4), (1, (col + 15) * DOT - 4)):
            centre = 3.14159 if d < 0 else 0.0
            self.burst_bits(x, LCD * DOT - 4, 4, DUST, speed=(0.5, 1.4), up=0.4, gravity=0.03, life=(8, 14),
                            size=(2, 3), spread=(centre - 0.5, centre + 0.5))

    def reveal_row(self, t):
        """Where Chuumon's top is *t* ms into the reveal: out of sight
        (CHUUMON_ROWS), rising a row at a time, then peeking."""
        if t < REVEAL_PAUSE_MS:
            return CHUUMON_ROWS
        rows = (t - REVEAL_PAUSE_MS) // RISE_ROW_MS + 1
        return max(PEEK_ROW, CHUUMON_ROWS - rows)

    def blit_chuumon(self, surface, col, row, dy=0, stretch=1.0):
        """Chuumon with his top at *row* (a fraction allowed), nothing of him
        below the rim."""
        clip = surface.get_clip()
        x, y = self.at(0, 0)
        surface.set_clip(clip.clip((x, y, self.lcd_rect().width, (BUCKET_ROW + 1) * self.dot())))
        try:
            self.draw_sprite(surface, "shuffle_chuumon", col, row, dy=dy, sx=2 - stretch, sy=stretch)
        finally:
            surface.set_clip(clip)

    def bucket(self, surface, col, dx=0, dy=0, squash=None):
        """A bucket on its shadow; *squash* ms since it landed."""
        sx = sy = 1.0
        if squash is not None and squash < 260:
            k = 1 - ease_out(squash / 260)
            sx, sy = 1 + 0.1 * k, 1 - 0.1 * k
        self.shadow(surface, col + 7.5, LCD, 13 - min(6, abs(dy) / 6))
        self.draw_sprite(surface, "shuffle_bucket", col, BUCKET_ROW, dx=dx, dy=dy, sx=sx, sy=sy)

    def blit_buckets(self, surface, raised=None, squash=None, shake=0, jiggles=None):
        for k, col in enumerate(BUCKETS):
            lift = 2 if raised == k else 0
            jiggle = (1 if (pygame.time.get_ticks() // 50 + k) % 2 else -1) * shake
            jiggle += (jiggles or {}).get(k, 0)
            if not self.fancy:
                lift = jiggle = 0
            self.bucket(surface, col, dx=jiggle, dy=-lift, squash=(squash or {}).get(k))

    def pointer_picture(self):
        """The pointer at 1x: a yellow arrow pointing down, outlined."""
        found = self._pictures.get("pointer")
        if found is None:
            w, h = 7 * DOT, 7 * DOT
            out = pygame.Surface((w, h), pygame.SRCALPHA)
            stem = pygame.Rect(w // 2 - 6, 0, 12, h // 2)
            out.fill(INK, stem.inflate(2, 2).move(0, 1))
            for j in range(h // 2):
                half = h // 2 - j
                out.fill(INK, (w // 2 - half - 1, h // 2 - 1 + j, 2 * half + 2, 2))
            out.fill(YELLOW, stem.inflate(0, -1).move(0, 1))
            for j in range(h // 2 - 1):
                half = h // 2 - j - 1
                out.fill(YELLOW if j < h // 4 else ORANGE, (w // 2 - half, h // 2 + j, 2 * half, 1))
            out.fill(WHITE, (stem.x + 2, stem.y + 2, 2, stem.h - 4))
            s = self.scale()
            if s > 1:
                out = pygame.transform.scale(out, (w * s, h * s))
            found = self._pictures["pointer"] = keyed(out)
        return found

    def draw_game(self, surface):
        t = self.elapsed()
        step = self.step
        self.draw_bulbs(surface)
        if step == "intro":
            self.draw_intro(surface, t)
        elif step == "hop":
            if self.fancy:
                self.draw_swaps(surface, t)
            else:
                # Flashy Effects off, the device's hop: one bucket, on the
                # left and then on the right
                col = HOP[-1][0]
                for at, ms in HOP:
                    if t < ms:
                        col = at
                        break
                    t -= ms
                self.bucket(surface, col)
        elif step == "choose":
            if self.choice != self._shown_choice:
                self._glide = (self._shown_choice, self.choice, pygame.time.get_ticks())
                self._shown_choice = self.choice
            self.blit_buckets(surface, raised=self.choice)
            self.draw_pointer(surface, punch=0)
        elif step == "reveal":
            self.draw_reveal(surface, t)

    def draw_swaps(self, surface, t):
        """The two buckets changing places in arcs, SWAPS times."""
        each = HOP_MS / SWAPS
        k = min(SWAPS - 1, int(t // each))
        u = (t - k * each) / each
        move = ease_out(min(1.0, u / 0.8))
        landed = (u - 0.8) * each if u >= 0.8 else None
        left, right = BUCKETS
        for which in (0, 1):
            start, end = (left, right) if (which + k) % 2 == 0 else (right, left)
            col = start + (end - start) * move
            dy = -36 * hop(move) if which == 0 else 0
            self.bucket(surface, col, dy=dy, squash=landed)
        if landed is not None and self._landed != ("swap", k):
            self._landed = ("swap", k)
            self.puff(left)
            self.puff(right)

    def draw_pointer(self, surface, punch=0.0):
        start, end, when = self._glide
        k = ease_out((pygame.time.get_ticks() - when) / GLIDE_MS) if self.fancy else 1.0
        col = BUCKETS[start] + (BUCKETS[end] - BUCKETS[start]) * k + CURSOR_COL
        bob = 2 * hop((pygame.time.get_ticks() % 700) / 700) if self.fancy else 0
        if not self.fancy:
            punch = 0
        pic = self.pointer_picture()
        x, y = self.px(col, CURSOR_ROW, 0, -bob + punch)
        surface.blit(pic, (x, y))

    def draw_reveal(self, surface, t):
        found = self.hit
        rattle = 1 if t < REVEAL_PAUSE_MS else 0
        if t < 160:
            self.draw_pointer(surface, punch=5 * hop(t / 160))
        rise = max(0, t - REVEAL_PAUSE_MS) / RISE_ROW_MS + 1
        row = max(PEEK_ROW, CHUUMON_ROWS - rise) if self.fancy else self.reveal_row(t)
        peeking = CHUUMON_ROWS - rise <= PEEK_ROW
        bounce = 0
        if peeking:
            since = t - REVEAL_PAUSE_MS - (CHUUMON_ROWS - PEEK_ROW - 1) * RISE_ROW_MS
            bounce = -5 * hop(min(1.0, since / 220)) if since < 220 and self.fancy else 0
            if not self._peeked:
                self._peeked = True
                x, y = self.at(BUCKETS[self.where] + 7.5, PEEK_ROW + 2)
                if found:
                    self.fx.sparkle(x, y, 12, YELLOW)
        if t >= REVEAL_PAUSE_MS and row < CHUUMON_ROWS:
            wiggle = (0.05 if (t // 200) % 2 else -0.05) if found and peeking else 0.0
            self.blit_chuumon(surface, BUCKETS[self.where], row, dy=bounce, stretch=1.0 + wiggle)
        if not found and peeking:
            # The empty bucket shakes under a question mark
            self.blit_buckets(surface, jiggles={self.choice: 2 if (t // 60) % 2 else -2})
            if self.fancy:                              # the question mark is ours
                self.draw_question(surface, BUCKETS[self.choice] + 7.5, BUCKET_ROW - 3)
        else:
            self.blit_buckets(surface, shake=rattle)

    def draw_question(self, surface, col, row):
        s = self.scale()
        rows = (".###.", "#...#", "...#.", "..#..", "..#..", ".....", "..#..")
        x0, y0 = self.px(col, row, -7, -14)
        for j, line in enumerate(rows):
            for i, c in enumerate(line):
                if c == "#":
                    surface.fill(INK, (x0 + (i * 3 - 1) * s, y0 + (j * 3 - 1) * s, 5 * s, 5 * s))
        for j, line in enumerate(rows):
            for i, c in enumerate(line):
                if c == "#":
                    surface.fill(WHITE, (x0 + i * 3 * s, y0 + j * 3 * s, 3 * s, 3 * s))

    def prize_picture(self, amount):
        key = ("prize", amount)
        found = self._pictures.get(key)
        if found is None:
            from ui.components.minigame_banners import render_word
            pic = render_word(f"{amount}P", 2, ((255, 252, 196), YELLOW, AMBER), (160, 20, 150), gap=2)
            s = self.scale()
            if s > 1:
                pic = pygame.transform.scale(pic, (pic.get_width() * s, pic.get_height() * s))
                pic.set_colorkey((255, 0, 255))
            found = self._pictures[key] = pic
        return found

    def draw_margins(self, surface):
        """The ten finds' lamps under the LCD; the prize reached top left."""
        pop = None
        if self.step == "reveal" and self.hit and self._peeked:
            pop = (self.finds - 1, min(1.0, (self.elapsed() - REVEAL_PAUSE_MS - RISE_MS) / 260))
        self.draw_lamps(surface, 120, 240 - LCD_Y // 2, MOST_FINDS, self.finds, pitch=16, pop=pop,
                        centred=True)
        pic = self.prize_picture(prize_for(self.finds))
        x, y = self.ui_manager.scale_position(LCD_X, 3)
        surface.blit(pic, (x, y))
