"""
Count Match Color - the Pendulum Color's charge, and the drawing the Count
Match family shares (Count Match Z and Classic import ``CountScreen`` and the
helpers from here).

The game (unchanged by the 1.1 rework): READY shows the colour the pet's
attribute pays a Megahit for; then three seconds of shaking, the screen's
colour arriving Blue, then Yellow, then Red as the shakes add up (2 / 7 / 12;
the PENGZ variant 3 / 7 / 11), never cycling. No count is shown: the colour
is the only reading, as on the device.

The screens (UI rework 3.0, owner 2026-11-07: the device's motifs, its colours
with more tones, animation, every shake answered). The Pendulum Color's own
READY! (#129-#131: the colour band with comb teeth) and COUNT! (#132-#135: the
band with its zigzag edges, the letters green) are redrawn by us at 1x and
scaled whole, full screen at any size:

- READY keeps time with its sound (utils.sound_beats; owner 2026-11-08: a
  step a beep, from the first): the band opens and the letters drop in from
  the first beep (landed within 0.35 s); each beep lights one more tooth at
  each end of the comb, from the ends inward (four beeps, four teeth a side:
  the fourth, GO, lights the last), pops the gem and jolts the word; at GO the
  letters turn the device's black and the band bursts.
- COUNT!: each shake kicks the band, turns its zigzag edges a notch (the top
  one way, the bottom the other), hops a letter and throws sparks; a new
  colour wipes across from the middle (white lines on its front and on the
  band's edges) with a burst; a row of gems under the band (Blue > Yellow >
  Red, the order they arrive) lights as each is reached. A small Pendulum
  under it all rattles with every shake and shows the screen's colour; it
  asks for a SHAKE! when none comes.

Flash safety (owner 2026-11-08, minigame-rework.md): nothing alternates
faster than a state each 0.2 s; one-off flashes are thin lines or small
pieces (a gem, a tooth), and anything larger waits 1/3 s after the last.

The player's switches (ui.fx_settings, Gameplay): with Flashy Effects off the
screens are still, as before 1.1 -- READY and COUNT! at their settled look
(no drop-ins, kicks, hops, jolts, rattles, wipes, pops, edges turning), no
particles (sparks, bursts, tap rings) -- while the game still shows (the
colour reached, its gem, READY's teeth lit on the beeps); with Animated BGs
off the band's edges no longer drift by themselves when idle.

Cheap for a Pi Zero 2W: the backdrop, the band's pieces, the letters and the
gems are made once per screen size (colour keys with RLE, no per-pixel
alpha); a frame is a full-screen blit, three band strips, a blit a letter and
a few small fills. The effects step on the clock (30 a second) with their own
random numbers.
"""
import math
import random

import pygame

from core import runtime_globals
from ui.ui_manager import UIManager
from ui.components.minigame_banners import GLYPHS, OUTLINE, beat_steps, ease_back, glyph_surface, go_burst, trim
from ui.fx_settings import animated_backgrounds, flashy
from utils import pengz_count_match


class ShakeDetector:
    """
    Detects shake gestures from mouse/touch input for devices without accelerometer.
    Uses rapid left-right movement patterns to simulate shake gestures.
    """

    def __init__(self):
        self.positions = []  # Store recent mouse positions
        self.max_history = 10  # Keep last 10 positions
        self.shake_threshold = 100  # Minimum distance for shake detection (increased to avoid false positives)
        self.direction_changes = 0  # Count direction changes
        self.min_direction_changes = 2  # Minimum changes to detect shake (lowered from 3 to 2)
        self.last_direction = None
        self.shake_cooldown = 0  # Prevent too frequent shake detection

    def update(self):
        """Update the shake detector each frame."""
        if self.shake_cooldown > 0:
            self.shake_cooldown -= 1

    def add_mouse_position(self, pos):
        """Add a mouse position and check for shake patterns."""
        if self.shake_cooldown > 0:
            return False

        self.positions.append(pos)

        # Keep only recent positions
        if len(self.positions) > self.max_history:
            self.positions.pop(0)

        # Need at least 3 positions to detect direction changes
        if len(self.positions) < 3:
            return False

        # Check for rapid left-right movement
        return self._detect_shake_pattern()

    def _detect_shake_pattern(self):
        """Analyze recent positions for shake patterns."""
        if len(self.positions) < 3:
            return False

        # Calculate horizontal movement direction changes
        direction_changes = 0
        total_distance = 0

        for i in range(1, len(self.positions)):
            prev_pos = self.positions[i-1]
            curr_pos = self.positions[i]

            # Calculate horizontal movement
            dx = curr_pos[0] - prev_pos[0]
            total_distance += abs(dx)

            # Determine direction (only care about significant movement)
            if abs(dx) > 5:  # Minimum movement threshold
                current_direction = 1 if dx > 0 else -1

                if self.last_direction is not None and current_direction != self.last_direction:
                    direction_changes += 1

                self.last_direction = current_direction

        # Check if we have enough rapid direction changes and sufficient distance
        if direction_changes >= self.min_direction_changes and total_distance > self.shake_threshold:
            self._trigger_shake()
            return True

        return False

    def _trigger_shake(self):
        """Trigger a shake event and set cooldown."""
        self.positions.clear()
        self.direction_changes = 0
        self.last_direction = None
        self.shake_cooldown = 15  # Prevent rapid re-triggering (about 0.5 seconds at 30fps)

    def handle_pygame_event(self, event):
        """Handle pygame events for shake detection."""
        shake_detected = False

        # Handle mouse movement
        if event.type == pygame.MOUSEMOTION:
            shake_detected = self.add_mouse_position(event.pos)

        # Handle touch events (if available)
        elif hasattr(pygame, 'FINGERMOTION') and event.type == pygame.FINGERMOTION:
            # Convert normalized touch coordinates to screen coordinates
            touch_x = int(event.x * runtime_globals.SCREEN_WIDTH)
            touch_y = int(event.y * runtime_globals.SCREEN_HEIGHT)
            shake_detected = self.add_mouse_position((touch_x, touch_y))

        return shake_detected


# ====================================================================== the family's drawing
#: The effects step at 30 a second
STEP_MS = 33
KEY = (255, 0, 255)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
#: The gap between a word's letters (1x)
LETTER_GAP = 2

#: A 3x5 font for the few small words
SMALL = {
    "A": (".#.", "#.#", "###", "#.#", "#.#"), "C": (".##", "#..", "#..", "#..", ".##"),
    "E": ("###", "#..", "##.", "#..", "###"), "H": ("#.#", "#.#", "###", "#.#", "#.#"),
    "K": ("#.#", "#.#", "##.", "#.#", "#.#"), "S": (".##", "#..", ".#.", "..#", "##."),
    "M": ("#.#", "###", "###", "#.#", "#.#"), "X": ("#.#", "#.#", ".#.", "#.#", "#.#"),
    "O": (".#.", "#.#", "#.#", "#.#", ".#."), "D": ("##.", "#.#", "#.#", "#.#", "##."),
    "G": (".##", "#..", "#.#", "#.#", ".##"), "R": ("##.", "#.#", "##.", "#.#", "#.#"),
    "T": ("###", ".#.", ".#.", ".#.", ".#."), "!": (".#.", ".#.", ".#.", "...", ".#."),
}

#: A Pendulum, small, for the shake hint: outline, body, screen, buttons
DEVICE = (
    "....#######....",
    "..##ooooooo##..",
    ".#ooooooooooo#.",
    ".#oo#######oo#.",
    "#oo#sssssss#oo#",
    "#oo#sssssss#oo#",
    "#oo#sssssss#oo#",
    "#oo#sssssss#oo#",
    "#ooo#######ooo#",
    "#ooooooooooooo#",
    "#oooo#o#o#oooo#",
    ".#ooooooooooo#.",
    "..##ooooooo##..",
    "....#######....",
)


def mix(a, b, t):
    """*a* moved *t* of the way to *b*."""
    return tuple(max(0, min(255, round(x + (y - x) * t))) for x, y in zip(a[:3], b[:3]))


def upscale(surface, scale):
    if scale <= 1:
        return surface
    return pygame.transform.scale(surface, (surface.get_width() * scale, surface.get_height() * scale))


def small_word(surface, text, x, y, color):
    """*text* in the 3x5 font at 1x."""
    for ch in text:
        glyph = SMALL.get(ch)
        if glyph:
            for j, row in enumerate(glyph):
                for i, c in enumerate(row):
                    if c == "#":
                        surface.fill(color, (x + i, y + j, 1, 1))
        x += 4


def small_width(text):
    return len(text) * 4 - 1


#: The family's pictures, kept across plays until the screen changes size
#: (a play builds a new minigame; repainting its screens each time made the
#: first frames stutter): {"size": (w, h, scale), "pictures": {key: surface}}
_PICTURES = {"size": None, "pictures": {}}
#: More than this many pictures and the store starts again
MAX_PICTURES = 240
#: A flash larger than a small piece starts again only this many steps after
#: the last (1/3 s; flash safety, minigame-rework.md)
FLASH_GAP = 10


class CountScreen:
    """A Count Match screen's clock, pictures and sparks.

    The clock steps at 30 a second whoever calls ``advance`` (the draw does);
    pictures are drawn at 1x by a painter and kept at the screen's scale until
    the screen changes size (shared by every play: ``_PICTURES``, each
    minigame's under its *owner*); sparks are filled rectangles; READY's
    beats come from its sound (utils.sound_beats) once.
    """

    def __init__(self, seed=7, owner="count"):
        self.rng = random.Random(seed)
        self.owner = owner
        self.tick = 0
        self._last = None
        self.sparks = []
        self.rings = []
        self._beats = None
        self.started = None
        self._flashed = None

    def may_flash(self):
        """Whether a large flash may start now (none in the last FLASH_GAP
        steps); if so it is counted as started."""
        if self._flashed is not None and 0 <= self.tick - self._flashed < FLASH_GAP:
            return False
        self._flashed = self.tick
        return True

    # ------------------------------------------------------------ the clock
    def restart(self):
        """The screen's own time starts again at its next draw."""
        self.started = None

    def elapsed(self):
        """Seconds since the screen's first draw (since ``restart``)."""
        now = pygame.time.get_ticks()
        if self.started is None or now < self.started:
            self.started = now
        return (now - self.started) / 1000.0

    def advance(self, on_step=None):
        """Step the effects for the time gone by (at most six steps)."""
        now = pygame.time.get_ticks()
        if self._last is None or now < self._last:
            self._last = now
            return
        steps = (now - self._last) // STEP_MS
        if steps <= 0:
            return
        self._last += steps * STEP_MS
        for _ in range(min(steps, 6)):
            self.tick += 1
            for spark in self.sparks:
                spark[0] += spark[2]
                spark[1] += spark[3]
                spark[3] += 0.25
                spark[4] -= 1
            self.sparks = [spark for spark in self.sparks if spark[4] > 0]
            for ring in self.rings:
                ring[2] += 1
            self.rings = [ring for ring in self.rings if ring[2] < 8]
            if on_step:
                on_step()

    def beats(self):
        """READY's beeps, seconds from its start (its sound's, scaled to its length)."""
        if self._beats is None:
            from utils.sound_beats import ready_beats
            duration = 0.0
            try:
                duration = float(runtime_globals.game_sound.get_duration("training_ready") or 0.0)
            except Exception:       # pylint: disable=broad-except
                duration = 0.0
            if duration <= 0:
                from battle import combat_constants
                import core.constants as constants
                duration = combat_constants.ALERT_DURATION_FRAMES / max(1, constants.FRAME_RATE)
            self._beats = ready_beats(duration)
        return self._beats

    # ------------------------------------------------------------ sizes and pictures
    @staticmethod
    def scale():
        return max(1, int(runtime_globals.UI_SCALE))

    def size(self):
        """The screen at 1x."""
        s = self.scale()
        return max(1, runtime_globals.SCREEN_WIDTH // s), max(1, runtime_globals.SCREEN_HEIGHT // s)

    def cached(self, key, painter):
        """The picture *key* (this owner's), painted once per screen size."""
        size = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, self.scale())
        pictures = _PICTURES["pictures"]
        if size != _PICTURES["size"] or len(pictures) > MAX_PICTURES:
            pictures = _PICTURES["pictures"] = {}
            _PICTURES["size"] = size
        key = (self.owner,) + tuple(key)
        picture = pictures.get(key)
        if picture is None:
            picture = pictures[key] = painter()
        return picture

    def keyed(self, small, zoom=1):
        """A 1x picture on KEY at the screen's scale (times *zoom*), keyed for
        RLE blits."""
        picture = upscale(small, self.scale() * zoom)
        picture.set_colorkey(KEY, pygame.RLEACCEL)
        return picture

    def backdrop(self, name, colors, stripes, extra=None):
        """The screen behind, exactly screen-sized: a gradient (top, bottom),
        faint diagonal stripes, then *extra(surface, w, h)* at 1x."""
        def paint():
            w, h = self.size()
            small = pygame.Surface((w, h))
            top, bottom = colors
            for y in range(h):
                small.fill(mix(top, bottom, y / max(1, h - 1)), (0, y, w, 1))
            if stripes:
                # Faint dotted diagonals every 12 pixels: one tile, repeated
                tile = pygame.Surface((12, 12))
                tile.fill(KEY)
                for y in range(0, 12, 2):
                    tile.fill(stripes, (y, y, 1, 1))
                tile.set_colorkey(KEY)
                for ty in range(0, h, 12):
                    for tx in range(0, w, 12):
                        small.blit(tile, (tx, ty))
            if extra:
                extra(small, w, h)
            big = upscale(small, self.scale())
            size = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT)
            if big.get_size() != size:
                out = pygame.Surface(size)
                out.fill(bottom)
                out.blit(big, (0, 0))
                big = out
            return big
        return self.cached(("backdrop", name), paint)

    def letters(self, text, colors, outline, block=5):
        """*text*'s letters at the screen's scale: ([(picture, x)], width),
        x the letter's ink from the word's left at 1x (blit at x - OUTLINE)."""
        def paint():
            out, x = [], 0
            for ch in text:
                if ch not in GLYPHS:
                    x += 3 * block
                    continue
                glyph = trim(GLYPHS[ch])
                out.append((self.keyed(glyph_surface(glyph, colors, outline, block)), x))
                x += len(glyph[0]) * block + LETTER_GAP
            return out, max(0, x - LETTER_GAP)
        return self.cached(("letters", text, colors, outline, block), paint)

    def draw_word(self, surface, text, colors, outline, cx, y, block=5, offsets=None, lit=None):
        """The word centred on *cx* (1x) with its top at *y*; *offsets(i)* a
        letter's (dx, dy) (1x), or None to hide it; *lit*: letters drawn with
        the *lit* colours instead (a set of indices)."""
        s = self.scale()
        letters, width = self.letters(text, colors, outline, block)
        lit_letters = self.letters(text, tuple(mix(c, WHITE, 0.7) for c in colors), outline, block)[0] if lit else None
        x0 = cx - width // 2
        for i, (pic, x) in enumerate(letters):
            dx, dy = (0, 0) if offsets is None else (offsets(i) or (None, None))
            if dx is None:
                continue
            if lit and i in lit:
                pic = lit_letters[i][0]
            surface.blit(pic, ((x0 + x - OUTLINE + dx) * s, (y - OUTLINE + dy) * s))

    # ------------------------------------------------------------ taps
    def tap(self, event_data, color=WHITE):
        """A ring where a click or a tap landed (*event_data*'s "pos",
        screen pixels); nothing for a button or a motion shake, nor with the
        flashy effects off."""
        if isinstance(event_data, dict) and event_data.get("pos") and flashy():
            x, y = event_data["pos"]
            self.rings.append([int(x), int(y), 0, tuple(color)])
            del self.rings[:-4]

    def _ring(self, age, color):
        def paint():
            radius = 3 + age
            size = 2 * radius + 3
            out = pygame.Surface((size, size))
            out.fill(KEY)
            pygame.draw.circle(out, mix(WHITE, color, age / 8), (size // 2, size // 2), radius, 1)
            return self.keyed(out)
        return self.cached(("ring", age, color), paint)

    def draw_rings(self, surface):
        if not self.rings or not flashy():
            return
        for x, y, age, color in self.rings:
            ring = self._ring(age, color)
            surface.blit(ring, (x - ring.get_width() // 2, y - ring.get_height() // 2))

    # ------------------------------------------------------------ sparks
    def burst(self, x, y, count, colors, spread=2.4, rise=2.2, life=(7, 12), ring=False):
        """*count* sparks from (x, y) at 1x: up and out, or a *ring* all round
        (none with the flashy effects off)."""
        if not flashy():
            return
        rng = self.rng
        for k in range(count):
            if ring:
                angle = 2 * math.pi * k / max(1, count) + rng.uniform(-0.2, 0.2)
                speed = rng.uniform(1.4, spread + 0.6)
                vx, vy = math.cos(angle) * speed, math.sin(angle) * speed * 0.75 - 0.6
            else:
                vx, vy = rng.uniform(-spread, spread), rng.uniform(-rise, -0.4)
            self.sparks.append([float(x), float(y), vx, vy, rng.randint(*life), colors[k % len(colors)]])
        del self.sparks[:-72]

    def draw_sparks(self, surface):
        if not self.sparks or not flashy():
            return
        s = self.scale()
        for x, y, _vx, _vy, life, color in self.sparks:
            size = (2 if life > 4 else 1) * s
            surface.fill(color, (int(x) * s, int(y) * s, size, size))

    # ------------------------------------------------------------ the shake hint
    #: The hint is drawn at twice the 1x size
    HINT_ZOOM = 2

    def device(self, screen_color, body=((236, 236, 246), (196, 198, 214), (130, 132, 156)),
               outline=(16, 14, 26)):
        """A small Pendulum (15x14 dots, keyed, at HINT_ZOOM) showing
        *screen_color*."""
        def paint():
            out = pygame.Surface((len(DEVICE[0]), len(DEVICE)))
            out.fill(KEY)
            hi, base, lo = body
            for j, row in enumerate(DEVICE):
                for i, c in enumerate(row):
                    if c == "#":
                        out.fill(outline, (i, j, 1, 1))
                    elif c == "o":
                        tone = hi if (i <= 3 or j <= 2) else (lo if (i >= 11 or j >= 11) else base)
                        out.fill(tone, (i, j, 1, 1))
                    elif c == "s":
                        tone = mix(screen_color, WHITE, 0.45) if j == 4 else (
                            mix(screen_color, BLACK, 0.3) if j == 7 else screen_color)
                        out.fill(tone, (i, j, 1, 1))
            return self.keyed(out, self.HINT_ZOOM)
        return self.cached(("device", tuple(screen_color), body, outline), paint)

    def draw_hint(self, surface, cx, y, screen_color, rattle, idle, word_color=(255, 236, 140),
                  line_color=(255, 255, 255), body=None):
        """The shake hint, its top at *y* and centred on *cx* (1x): the
        Pendulum rattling for *rattle* steps after a shake (motion lines
        either side), SHAKE! under it, blinking when *idle*; still, and
        SHAKE! steady, with the flashy effects off."""
        if not flashy():
            rattle, idle = 0, False
        s = self.scale()
        z = self.HINT_ZOOM
        device = self.device(screen_color) if body is None else self.device(screen_color, body)
        width = len(DEVICE[0]) * z
        dx = (2 if (self.tick // 2) % 2 else -2) if rattle else 0
        dy = -1 if rattle > 3 else 0
        x0 = cx - width // 2 + dx
        surface.blit(device, (x0 * s, (y + dy) * s))
        if rattle:
            for side, x in ((-1, x0 - 5), (1, x0 + width + 3)):
                for k, length in ((0, 12), (1, 7)):
                    top = y + 8 + (12 - length) // 2
                    surface.fill(line_color, ((x + side * k * 4) * s, top * s, 2 * s, length * s))
        if not idle or (self.tick // 8) % 2 == 0:
            word = self.cached(("hint_word", word_color), lambda: self._hint_word(word_color))
            surface.blit(word, (cx * s - word.get_width() // 2, (y + len(DEVICE) * z + 4) * s))

    def _hint_word(self, color):
        width = small_width("SHAKE!")
        out = pygame.Surface((width + 2, 7))
        out.fill(KEY)
        for dx, dy in ((0, 1), (1, 1), (2, 1), (0, 0), (2, 0), (0, 2), (1, 2), (2, 2), (1, 0)):
            small_word(out, "SHAKE!", dx, dy, (16, 14, 26))
        small_word(out, "SHAKE!", 1, 1, color)
        return self.keyed(out, self.HINT_ZOOM)


# ====================================================================== the attacks' scenery
class Scenery:
    """A training's own background under its attacks (Training.make_backdrop;
    owner 2026-11-08: unique ones drawn by us, not the modules' pictures,
    training only): a still picture painted once a screen size at 1x and
    scaled whole, and a few small pieces (clouds, mist) drifting across it
    very slowly -- standing still with Gameplay > Animated BGs off. A frame is
    one full-screen blit and a small keyed blit a piece."""

    def __init__(self, owner, paint, pieces=()):
        """*paint(surface, w, h)*: the still picture at 1x (opaque, w x h).
        *pieces*: (painter, y, start, speed): *painter()* a 1x picture keyed
        on KEY, its top *y* (1x), where it starts (0-1 of the way across) and
        its drift (1x pixels a second; negative to the left)."""
        self.view = CountScreen(owner=owner)
        self.paint = paint
        self.pieces = tuple(pieces)
        self._t = 0.0
        self._last = None

    def _clock(self):
        """Seconds of drift so far: it stops while Animated BGs is off."""
        now = pygame.time.get_ticks()
        if self._last is not None and now >= self._last and animated_backgrounds():
            self._t += min(0.25, (now - self._last) / 1000.0)
        self._last = now
        return self._t

    def _picture(self):
        view = self.view
        w, h = view.size()
        small = pygame.Surface((w, h))
        self.paint(small, w, h)
        big = upscale(small, view.scale())
        size = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT)
        if big.get_size() != size:
            out = pygame.Surface(size)
            out.fill(small.get_at((0, h - 1)))
            out.blit(big, (0, 0))
            big = out
        return big

    def prepare(self):
        """Paint the picture and the pieces now (before the first frame)."""
        view = self.view
        view.cached(("scene",), self._picture)
        for k, (painter, _y, _start, _speed) in enumerate(self.pieces):
            view.cached(("piece", k), lambda painter=painter: view.keyed(painter()))

    def draw(self, surface):
        view = self.view
        s = view.scale()
        w, _h = view.size()
        surface.blit(view.cached(("scene",), self._picture), (0, 0))
        t = self._clock()
        for k, (painter, y, start, speed) in enumerate(self.pieces):
            pic = view.cached(("piece", k), lambda painter=painter: view.keyed(painter()))
            pw = pic.get_width() // s
            span = w + pw
            x = int(start * span + speed * t) % span - pw
            surface.blit(pic, (x * s, y * s))


def cloud_picture(blobs, tones):
    """A pixel cloud at 1x, keyed on KEY: *blobs* (x, y, radius) circles,
    *tones* (light, base, shade): the shade under, the base, the light on
    the top left of the first three."""
    light, base, shade = tones
    right = max(x + r for x, y, r in blobs) + 2
    bottom = max(y + r for x, y, r in blobs) + 4
    out = pygame.Surface((right, bottom))
    out.fill(KEY)
    for x, y, r in blobs:
        pygame.draw.circle(out, shade, (x, y + 2), r)
    for x, y, r in blobs:
        pygame.draw.circle(out, base, (x, y), r)
    for x, y, r in blobs[:3]:
        pygame.draw.circle(out, light, (x - 1, y - 2), max(1, r - 3))
    return out


def paint_ridge(out, rng, w, base, low, high, step, tones, snow=None, fill=None):
    """A ridge of peaks across *w* at 1x: its crest between *high* and *low*
    (rows), a peak every *step* (min, max) columns, filled down to *base*;
    *tones* (lit, body, shaded, mist): the crest's slopes rising to the right
    lit, the falling ones shaded, the body (or *fill*) fading to the mist at
    the base; *snow* caps the peaks above a row."""
    lit, body, shade, mist = tones
    points, x = [], -rng.randint(0, step[1])
    up = True
    while x < w + step[1]:
        points.append((x, rng.randint(high, (high + low) // 2) if up else rng.randint((high + low) // 2, low)))
        x += rng.randint(*step)
        up = not up
    crest = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        for x in range(x0, x1):
            crest.append((x, round(y0 + (y1 - y0) * (x - x0) / max(1, x1 - x0))))
    heights = {x: y for x, y in crest if 0 <= x < w}
    # The body fading to the mist toward the base: one column, blitted down
    # from each crest
    column = pygame.Surface((1, base))
    for row in range(base):
        column.fill(mix(fill or body, mist, min(1.0, max(0.0, (row - high) / max(1, base - high)) * 1.2)),
                    (0, row, 1, 1))
    for x in range(w):
        y = heights.get(x, low)
        out.blit(column, (x, y), (0, y, 1, base - y))
        before = heights.get(x - 1, y)
        tone = lit if y < before else (shade if y > before else body)
        out.fill(tone, (x, y, 1, 2))
        if snow is not None and y < snow:
            out.fill(mix(WHITE, tone, 0.25), (x, y, 1, min(3, snow - y)))


# ====================================================================== Count Match Color
#: The Pendulum Color's colours, by the minigame's colour numbers (1 Red,
#: 2 Yellow, 3 Blue; 4 none yet, the device's lavender): (highlight, base,
#: shadow, deep), the device's hues with more tones
TONES = {
    1: ((255, 122, 106), (234, 42, 46), (162, 16, 42), (86, 6, 32)),
    2: ((255, 250, 170), (250, 218, 34), (202, 144, 12), (112, 70, 8)),
    3: ((108, 150, 255), (32, 68, 238), (18, 32, 158), (8, 12, 86)),
    4: ((244, 244, 255), (204, 206, 236), (146, 148, 192), (80, 82, 122)),
}
#: The order the colours arrive in (left to right on the gem row)
ARRIVAL = (3, 2, 1)
#: COUNT!'s letters (the device's green) and READY!'s (the device's black)
GREEN = ((196, 255, 190), (46, 226, 94), (16, 160, 72))
GREEN_OUTLINE = (6, 34, 18)
DARK_LETTERS = ((92, 84, 116), (30, 26, 44), (12, 10, 20))
LIGHT_LETTERS = ((255, 255, 255), (252, 248, 240), (226, 218, 214))
INK = (12, 10, 22)
#: The screen behind: the device's black, with the banners' faint stripes
BACKDROP = ((8, 6, 18), (24, 14, 42))
STRIPES = (30, 22, 50)

#: The band (1x): a device dot on its edges, the edges' and the body's heights
UNIT = 4
EDGE = 3 * UNIT
BODY = 48
BAND_H = 2 * EDGE + BODY
#: COUNT!'s edges (#132-#135): black trapezoids with coloured channels between,
#: repeating every PERIOD dots ('o' coloured, '#' the black)
PERIOD = 17
ZIGZAG = ("#########ooo##ooo", "o#######ooo####oo", "oo#####ooo######o")
#: READY!'s comb (#129-#131): teeth in two groups by the middle on top
#: (dots from the middle) and at both ends at the bottom
COMB_TOP = (-9, -7, -5, -3, 2, 4, 6, 8)
COMB_BOTTOM_ENDS = (1, 3, 5, 7)
#: Effect lengths (steps)
KICK, HOP, WIPE, FLASH, POP, RATTLE = 3, 4, 6, 3, 6, 6
#: Steps without a shake before the hint blinks
IDLE_STEPS = 30


class CountMatch:
    """
    Count Match minigame - displays ready and count sprites based on pet attribute.
    Handles the visual display and input for the counting phase.
    """

    #: This minigame draws the alert phase itself, showing an attribute
    #: specific ready sprite, instead of leaving it to the animated sprite.
    HAS_READY_PHASE = True

    def __init__(self, ui_manager: UIManager, pet=None, animated_sprite=None):
        """Initialize the count match minigame."""
        self.ui_manager = ui_manager
        if self.ui_manager is None:
            raise ValueError("UIManager cannot be None")

        self.pet = pet
        #: The PENGZ variant (utils.pengz_count_match): its colours arrive at
        #: 3 / 7 / 11 shakes and READY asks for the one the pet's attribute
        #: and G-Cells pay a Megahit for.
        self.pengz = pengz_count_match.applies(pet)
        self.phase = "ready"  # ready, count
        self.press_counter = 0
        self.rotation_index = 3

        # The animated sprite the callers share (the screens are drawn here
        # now; it is only stopped as a phase starts, as before)
        self.animated_sprite = animated_sprite

        # Shake detection for mouse/touch fallback
        self.shake_detector = ShakeDetector()

        #: Whether the screens draw their own scenery behind (the dark
        #: striped backdrop): the training sets it; a battle's charge draws
        #: only the band, the gems and the hint over the battle's own
        #: background (owner, 2026-11-08: the backgrounds are training only)
        self.scenery = False
        # The screens' clock, pictures and effects
        self.view = CountScreen(seed=12, owner="color")
        self._target = None
        self._reset_effects()

        self.set_phase("ready")

    #: Shakes needed to reach each colour, and the colour it reaches.
    #: "The order of appearance for the colors is Blue, then Yellow, then
    #: Red", and the manual's own chart names the counts: Blue at 2, Yellow
    #: at 7, Red at 12. Colours are 1=Red 2=Yellow 3=Blue, which is why the
    #: progression counts DOWN.
    #:
    #: Two rows of that chart record 6 for Yellow and 11 for Red rather than
    #: 7 and 12; the other three say 7 and 12, so the odd ones are read as
    #: the boundary being seen a shake early rather than as a per-attribute
    #: threshold -- the attribute changes which colour pays what, not when
    #: the colours arrive.
    COLOR_THRESHOLDS = ((12, 1), (7, 2), (2, 3))

    #: Shown before the first colour is reached. "If you do not shake at
    #: least two times, you will only get 0 or 1 Super Hits" -- so under two
    #: shakes there is no colour on screen at all, which is what this frame
    #: is for.
    NO_COLOR = 4

    @classmethod
    def color_for_shakes(cls, shakes):
        """The colour *shakes* has reached, or NO_COLOR below the first.

        **One pass, and it does not wrap.** This used to step one colour
        every three shakes and then cycle 3->2->1->3->2->1, so a player who
        kept shaking rolled past the colour they had earned and back round to
        it -- and the counts never lined up with the device's anyway. The
        device runs Blue, then Yellow, then Red and stops on Red.
        """
        for needed, color in cls.COLOR_THRESHOLDS:
            if shakes >= needed:
                return color
        return cls.NO_COLOR

    def get_pet_attribute_ready_frame(self):
        """Ready frame for the pet's target color.

        Ready0 is the generic sprite; Ready1/2/3 are the colored ones that
        match the Count1/2/3 colors the player must land on:
        Free/Vaccine -> Ready1 (red), Data -> Ready2 (yellow),
        Virus -> Ready3 (blue).
        """
        if not self.pet:
            return 1
        if self.pengz:
            return pengz_count_match.target_colour(self.pet)

        attr = getattr(self.pet, "attribute", "")

        if attr == "Da":
            return 2  # Data -> Ready2 (yellow)
        elif attr == "Vi":
            return 3  # Virus -> Ready3 (blue)
        return 1      # ""/Va (Free/Vaccine) -> Ready1 (red)

    def set_phase(self, phase):
        """Set the current phase (ready or count). Entering READY again
        while on it (the battle's alert asks every frame) changes nothing."""
        if phase == "ready" and self.phase == "ready" and self.view.started is not None:
            return
        self.phase = phase
        if phase in ("ready", "count") and self.animated_sprite:
            self.animated_sprite.stop()
        if phase == "count":
            # Reset counters when starting count phase
            self.press_counter = 0
            self.rotation_index = 4  # Start at 4 so first shake goes to 3
        if phase in ("ready", "count"):
            self.view.restart()
            self._reset_effects()
            self._target = None

    def handle_event(self, event):
        """Handle input events for the minigame."""
        if not isinstance(event, tuple) or len(event) != 2:
            return False

        event_type, event_data = event

        if self.phase == "count" and event_type in ("Y", "SHAKE"):
            before = self.rotation_index
            self.press_counter += 1
            self.rotation_index = (pengz_count_match.colour(self.press_counter) if self.pengz
                                   else self.color_for_shakes(self.press_counter))
            self._shaken(before)
            self.view.tap(event_data, TONES.get(self.rotation_index, TONES[4])[1])
            return True
        return False

    def update(self):
        """Update the minigame state each frame."""
        self.view.advance(self._step)
        # Fast path: if not counting, only update cooldowns
        self.shake_detector.update()
        if self.phase != "count":
            return

        # Detect shake from mouse/touch motion and generate SHAKE events
        # Minimize work by short-circuiting when mouse position hasn't changed
        last_pos = getattr(self, '_last_mouse_pos', None)
        mouse_pos = pygame.mouse.get_pos()
        if mouse_pos == last_pos:
            return

        # Feed new mouse position to shake detector and synthesize event only on detection
        if self.shake_detector.add_mouse_position(mouse_pos):
            self.handle_event(("SHAKE", None))
        self._last_mouse_pos = mouse_pos

    def get_press_counter(self):
        """Get the current press counter."""
        return self.press_counter

    def get_rotation_index(self):
        """Get the current rotation index."""
        return self.rotation_index

    # ------------------------------------------------------------ effects
    def _reset_effects(self):
        self._kick = self._wipe = self._flash = self._rattle = 0
        self._hops = {}
        self._pops = {}
        self._scroll = 0
        self._from_colour = None
        self._idle = 0
        self._go_burst = False
        self._beats_seen = 0
        self.view.sparks = []

    def _step(self):
        self._kick = max(0, self._kick - 1)
        self._wipe = max(0, self._wipe - 1)
        self._flash = max(0, self._flash - 1)
        self._rattle = max(0, self._rattle - 1)
        self._hops = {i: n - 1 for i, n in self._hops.items() if n > 1}
        self._pops = {i: n - 1 for i, n in self._pops.items() if n > 1}
        self._idle += 1
        # Idle, the edges drift a notch now and then (an animated background;
        # never on a still screen)
        if self.phase == "count" and self._idle > 12 and self.view.tick % 10 == 0 \
                and animated_backgrounds() and flashy():
            self._scroll += 1

    def _shaken(self, before):
        """A shake's show: the band kicks and its edges turn a notch, a letter
        hops, sparks; a new colour wipes in with a flash and a burst. None
        with the flashy effects off (the screen just shows the colour)."""
        self.view.advance(self._step)
        self._idle = 0
        if not flashy():
            return
        w, h = self.view.size()
        top = self._band_top(h)
        tones = TONES.get(self.rotation_index, TONES[4])
        self._kick = KICK
        self._rattle = RATTLE
        self._idle = 0
        self._scroll += 1
        self._hops[(self.press_counter - 1) % len("COUNT!")] = HOP
        for side in (-1, 1):
            x = w // 2 + side * self.view.rng.randint(20, max(21, w // 2 - 10))
            self.view.burst(x, top + EDGE, 3, (WHITE, tones[0], tones[1]), spread=1.6, rise=2.0)
        if self.rotation_index != before:
            self._from_colour = before
            self._wipe = WIPE
            self._flash = FLASH
            self._pops[self.rotation_index] = POP
            self.view.burst(w // 2, top + BAND_H // 2, 22, (WHITE, tones[0], tones[1], tones[2]),
                            spread=3.4, ring=True, life=(9, 15))

    # ------------------------------------------------------------ layout
    @staticmethod
    def _band_top(h):
        return h // 2 - BAND_H // 2 - 14

    # ------------------------------------------------------------ pictures
    def _edge(self, colour, kind, top):
        """The band's top or bottom edge at 1x, keyed: COUNT!'s zigzag (a
        PERIOD wider, to turn) or READY!'s comb."""
        view = self.view

        def paint():
            w, _h = view.size()
            hi, base, lo, deep = TONES[colour]
            width = w + 1 + PERIOD * UNIT if kind == "count" else w + 1
            units = width // UNIT + 1
            out = pygame.Surface((width, EDGE))
            out.fill(KEY)
            cells = set()
            if kind == "count":
                rows = ZIGZAG if top else tuple(reversed(ZIGZAG))
                shift = 0 if top else PERIOD // 2
                for j, row in enumerate(rows):
                    for u in range(units):
                        if row[(u + shift) % PERIOD] == "o":
                            cells.add((u, j))
            else:
                middle = w // (2 * UNIT)
                if top:
                    teeth = [middle + d for d in COMB_TOP]
                    rows = (0, 1)
                    for u in range(units):
                        cells.add((u, 2))
                else:
                    last = w // UNIT - 1
                    teeth = list(COMB_BOTTOM_ENDS) + [last - d for d in COMB_BOTTOM_ENDS]
                    rows = (1, 2)
                    for u in range(units):
                        cells.add((u, 0))
                for u in teeth:
                    for j in rows:
                        cells.add((u, j))
            # Each dot shaded by the light from the top left: the side next
            # to the black lit, the far side in shadow
            for (u, j) in cells:
                rect = pygame.Rect(u * UNIT, j * UNIT, UNIT, UNIT)
                tone = mix(base, hi, 0.35) if top else mix(base, lo, 0.4)
                out.fill(tone, rect)
                if (u - 1, j) not in cells:
                    out.fill(hi, (rect.x, rect.y, 1, UNIT))
                if (u + 1, j) not in cells:
                    out.fill(lo, (rect.right - 1, rect.y, 1, UNIT))
                if (u, j - 1) not in cells:
                    out.fill(mix(hi, WHITE, 0.3) if top else hi, (rect.x, rect.y, UNIT, 1))
                if (u, j + 1) not in cells and not top:
                    out.fill(deep, (rect.x, rect.bottom - 1, UNIT, 1))
            return view.keyed(out)
        return view.cached(("edge", colour, kind, top), paint)

    def _body(self, colour):
        """The band's body at 1x, opaque: lit from the top, faint LCD rows."""
        view = self.view

        def paint():
            w, _h = view.size()
            hi, base, lo, deep = TONES[colour]
            out = pygame.Surface((w + 1, BODY))
            for y in range(BODY):
                if y < 2:
                    tone = mix(base, hi, 0.75 - 0.3 * y)
                elif y < 12:
                    tone = mix(base, hi, 0.35 * (1 - (y - 2) / 10))
                elif y < BODY - 8:
                    tone = base
                elif y < BODY - 1:
                    tone = mix(base, lo, 0.25 + 0.5 * (y - (BODY - 8)) / 7)
                else:
                    tone = deep
                if 2 <= y < BODY - 8 and y % 4 == 3:
                    tone = mix(tone, lo, 0.12)
                out.fill(tone, (0, y, w + 1, 1))
            return upscale(out, view.scale())
        return view.cached(("body", colour), paint)

    def _gem(self, colour, lit, pop=False):
        """A gem of the row (16x12, 1x, keyed): the colour lit, or its socket."""
        view = self.view

        def paint():
            hi, base, lo, deep = TONES[colour]
            out = pygame.Surface((18, 14))
            out.fill(KEY)
            body = pygame.Rect(1, 1, 16, 12)
            out.fill(INK, body.inflate(0, -2))
            out.fill(INK, body.inflate(-2, 0))
            inner = body.inflate(-2, -2)
            if pop:
                out.fill(WHITE, inner)
            elif lit:
                out.fill(base, inner)
                out.fill(hi, (inner.x, inner.y, inner.w, 2))
                out.fill(lo, (inner.x, inner.bottom - 3, inner.w, 3))
                out.fill(deep, (inner.x, inner.bottom - 1, inner.w, 1))
                out.fill(WHITE, (inner.x + 2, inner.y + 1, 3, 1))
                out.fill(WHITE, (inner.x + 1, inner.y + 2, 1, 1))
            else:
                out.fill((34, 30, 54), inner)
                out.fill((50, 46, 74), (inner.x, inner.y, inner.w, 1))
                out.fill(mix(deep, base, 0.35), (inner.x + 3, inner.y + 3, inner.w - 6, inner.h - 6))
            return view.keyed(out)
        return view.cached(("gem", colour, lit, pop), paint)

    def _chevron(self, colour, lit):
        view = self.view

        def paint():
            rows = ("##...", ".##..", "..##.", "...##", "..##.", ".##..", "##...")
            out = pygame.Surface((5, 7))
            out.fill(KEY)
            color = TONES[colour][0] if lit else (62, 58, 88)
            for j, row in enumerate(rows):
                for i, c in enumerate(row):
                    if c == "#":
                        out.fill(color, (i, j, 1, 1))
            return view.keyed(out)
        return view.cached(("chevron", colour, lit), paint)

    # ------------------------------------------------------------ drawing
    def draw(self, surface):
        """The phase's screen: READY or COUNT!"""
        if self.phase == "ready":
            self.draw_ready(surface)
        elif self.phase == "count":
            self.draw_count(surface)

    def _draw_band(self, surface, colour, kind, y, ox=0, clip=None):
        view = self.view
        s = view.scale()
        width = runtime_globals.SCREEN_WIDTH
        if clip is not None:
            surface.set_clip(clip)
        top, bottom = self._edge(colour, kind, True), self._edge(colour, kind, False)
        if kind == "count":
            span = PERIOD * UNIT * s
            a = (self._scroll % PERIOD) * UNIT * s
            surface.blit(top, (ox * s, y * s), (span - a if a else 0, 0, width, EDGE * s))
            surface.blit(bottom, (ox * s, (y + EDGE + BODY) * s), (a, 0, width, EDGE * s))
        else:
            surface.blit(top, (ox * s, y * s))
            surface.blit(bottom, (ox * s, (y + EDGE + BODY) * s))
        surface.blit(self._body(colour), (ox * s, (y + EDGE) * s))
        if clip is not None:
            surface.set_clip(None)

    def _draw_gems(self, surface, cx, y, reached, pulse=None, still=False):
        """The gem row: Blue > Yellow > Red, those *reached* lit; *pulse* a
        colour framed and bobbing (framed and still when *still*)."""
        view = self.view
        s = view.scale()
        x = cx - (3 * 18 + 2 * 15) // 2
        for k, colour in enumerate(ARRIVAL):
            lit = colour in reached
            pop = 0 if still else self._pops.get(colour, 0)
            gem = self._gem(colour, lit, pop > POP - 2)
            dy = 0 if still else (-2 if pop > 2 else (-1 if (pulse == colour and (view.tick // 6) % 2) else 0))
            surface.blit(gem, (x * s, (y + dy) * s))
            if pulse == colour:
                bright = not still and (view.tick // 6) % 2 == 0   # 0.2 s a state (flash safety)
                c = WHITE if bright else TONES[colour][0]
                for bx, by in ((x - 2, y - 3 + dy), (x + 17, y - 3 + dy), (x - 2, y + 14 + dy), (x + 17, y + 14 + dy)):
                    surface.fill(c, (bx * s, by * s, 3 * s, s))
                    surface.fill(c, ((bx + (0 if bx < x else 2)) * s, (by + (0 if by < y else -2)) * s, s, 3 * s))
            x += 18
            if k < 2:
                nxt = ARRIVAL[k + 1]
                surface.blit(self._chevron(nxt, nxt in reached), ((x + 5) * s, (y + 3) * s))
                x += 15

    def draw_ready(self, surface):
        """READY!: the band in the colour to aim for, its comb lighting one
        more tooth at each end on each beep (from the first); the gem of that
        colour framed."""
        view = self.view
        view.advance(self._step)
        t = view.elapsed()
        s = view.scale()
        w, h = view.size()
        if self._target is None:
            self._target = self.get_pet_attribute_ready_frame()
        colour = self._target if self._target in TONES else 1
        tones = TONES[colour]
        beats = view.beats()
        if self.scenery:
            surface.blit(view.backdrop("penc", BACKDROP, STRIPES), (0, 0))
        y = self._band_top(h)
        passed = sum(1 for b in beats if t >= b)
        go = bool(beats) and t >= beats[-1]
        still = not flashy()
        if passed > self._beats_seen:
            # A beep (the first included): the gem pops, the Pendulum rattles
            self._beats_seen = passed
            if not still:
                self._pops[colour] = POP
                self._rattle = RATTLE
            if go and not self._go_burst:
                self._go_burst = True
                if not still:
                    self._flash = FLASH
        # The band opens from the middle (a third open on the first beep);
        # still, it is simply there
        opening = 1.0 if still else min(1.0, 0.3 + t / 0.2)
        clip = None
        if opening < 1:
            half = max(1, int(runtime_globals.SCREEN_WIDTH * opening / 2))
            clip = pygame.Rect(runtime_globals.SCREEN_WIDTH // 2 - half, 0, 2 * half, runtime_globals.SCREEN_HEIGHT)
        self._draw_band(surface, colour, "ready", y, clip=clip)
        # One more tooth at each end on each beep, from the ends inward (on
        # the band as far as it has opened)
        if clip is not None:
            surface.set_clip(clip)
        self._light_teeth(surface, y, w, beat_steps(beats, t, len(COMB_BOTTOM_ENDS)) if beats else 0)
        if clip is not None:
            surface.set_clip(None)
        if self._flash and not still:
            # GO: thin white lines along the band's edges, once (0.1 s)
            surface.fill(WHITE, (0, (y + EDGE) * s, runtime_globals.SCREEN_WIDTH, s * 2))
            surface.fill(WHITE, (0, (y + EDGE + BODY - 2) * s, runtime_globals.SCREEN_WIDTH, s * 2))
        # The letters drop in from the first beep (landed by 0.32 s), jolt on
        # each later one; still, they stand in place
        jolt = not still and any(0 <= t - b < 0.08 for b in beats[1:])
        letter_y = y + EDGE + (BODY - 39) // 2

        def offsets(i):
            start = 0.03 * i
            if t < start:
                return None
            dy = int(-30 * (1 - ease_back((t - start) / 0.17)))
            return (0, dy - (2 if jolt else 0))
        # Cream letters on the colour; from GO the device's black (a single
        # change, no flashing; still, they stay cream)
        dark = go and not still
        view.draw_word(surface, "READY!", DARK_LETTERS if dark else LIGHT_LETTERS,
                       tones[0] if dark else tones[3], w // 2, letter_y, offsets=None if still else offsets)
        self._draw_gems(surface, w // 2, y + BAND_H + 10, (colour,), pulse=colour, still=still)
        view.draw_hint(surface, w // 2, h - 66, tones[1], self._rattle, False)
        view.draw_sparks(surface)
        if go:
            # GO's stars, every minigame's the same (minigame_banners.go_burst)
            go_burst(surface, t - beats[-1], tones[0], s, w // 2, y + BAND_H // 2)

    def _light_teeth(self, surface, y, w, lit):
        """READY's comb: *lit* teeth at each end of both edges, from the ends
        inward (the top's four either side of the middle from the outside,
        the bottom's four at each end from the end): a step a beep."""
        s = self.view.scale()
        middle = w // (2 * UNIT)
        last = w // UNIT - 1
        top = sorted(COMB_TOP, key=abs, reverse=True)           # outside first, in pairs
        bottom = sorted(COMB_BOTTOM_ENDS)                         # ends first
        for d in top[:2 * lit]:
            u = middle + d
            surface.fill(WHITE, (u * UNIT * s, y * s, UNIT * s, 2 * UNIT * s))
        for d in bottom[:lit]:
            for u in (d, last - d):
                surface.fill(WHITE, (u * UNIT * s, (y + EDGE + BODY + UNIT) * s, UNIT * s, 2 * UNIT * s))

    def draw_count(self, surface):
        """COUNT!: the band in the colour reached, kicked by every shake."""
        view = self.view
        view.advance(self._step)
        t = view.elapsed()
        s = view.scale()
        w, h = view.size()
        if self.scenery:
            surface.blit(view.backdrop("penc", BACKDROP, STRIPES), (0, 0))
        colour = self.rotation_index if self.rotation_index in TONES else 4
        # Still (flashy effects off): no kick, no wipe, the letters in place
        still = not flashy()
        kick = 0 if still else self._kick
        y = self._band_top(h) + (1 if kick > 1 else 0)
        ox = (1 if view.tick % 2 else -1) if kick else 0
        if self._wipe and self._from_colour in TONES and not still:
            self._draw_band(surface, self._from_colour, "count", y, ox)
            half = int(runtime_globals.SCREEN_WIDTH * (1 - self._wipe / WIPE) / 2) + s
            clip = pygame.Rect(runtime_globals.SCREEN_WIDTH // 2 - half, 0, 2 * half, runtime_globals.SCREEN_HEIGHT)
            self._draw_band(surface, colour, "count", y, ox, clip=clip)
            # The wipe's front: a thin white line either side
            for x in (clip.left, clip.right - 2 * s):
                surface.fill(WHITE, (x, y * s, 2 * s, BAND_H * s))
        else:
            self._draw_band(surface, colour, "count", y, ox)
        if self._flash and not still:
            # A new colour: thin white lines along the band's edges (0.1 s;
            # the band itself never turns white: flash safety)
            surface.fill(WHITE, (0, (y + EDGE) * s, runtime_globals.SCREEN_WIDTH, s * 2))
            surface.fill(WHITE, (0, (y + EDGE + BODY - 2) * s, runtime_globals.SCREEN_WIDTH, s * 2))
        letter_y = y + EDGE + (BODY - 39) // 2
        hops = self._hops
        ripple = (view.tick // 3) % 30

        def offsets(i):
            start = 0.03 * i
            if t < start:
                return None
            dy = int(-18 * (1 - ease_back((t - start) / 0.18)))
            if i in hops:
                dy -= 4 if hops[i] > HOP // 2 else 2
            elif not self._kick and ripple == i:
                dy -= 1
            return (ox, dy)
        view.draw_word(surface, "COUNT!", GREEN, GREEN_OUTLINE, w // 2, letter_y,
                       offsets=None if still else offsets)
        reached = {c for c in ARRIVAL if c >= colour} if colour != 4 else set()
        self._draw_gems(surface, w // 2, self._band_top(h) + BAND_H + 10, reached,
                        pulse=colour if colour != 4 else None, still=still)
        view.draw_hint(surface, w // 2, h - 66, TONES[colour][1], self._rattle, self._idle > IDLE_STEPS)
        view.draw_sparks(surface)
        view.draw_rings(surface)


# ---------------------------------------------------------------- Color's attack scenery
def _lotus(out, x, y, colour):
    """A lotus pad at (x, y) (1x), in bloom in *colour* (TONES) or not."""
    pygame.draw.ellipse(out, (56, 128, 92), (x - 5, y, 11, 4))
    pygame.draw.ellipse(out, (96, 176, 116), (x - 4, y, 8, 2))
    if colour:
        hi, base, lo, _deep = TONES[colour]
        out.fill(lo, (x - 2, y - 1, 5, 2))
        out.fill(base, (x - 1, y - 3, 3, 3))
        out.fill(base, (x - 3, y - 2, 1, 1))
        out.fill(base, (x + 3, y - 2, 1, 1))
        out.fill(hi, (x, y - 4, 1, 2))


def paint_color_scene(out, w, h):
    """Count Match Color's scenery under the training's attacks, in the
    Pendulum Color's spirit (its continents: misty peaks over still water):
    a day sky, two ridges of peaks fading into the mist, a lake with the
    light on it, lotus pads in bloom in the minigame's three colours (on the
    left, away from the pets), the grass of the shore. 1x, painted once."""
    rng = random.Random(132)
    horizon = h * 5 // 8
    for y in range(horizon):
        out.fill(mix((104, 164, 240), (214, 234, 252), y / horizon), (0, y, w, 1))
    paint_ridge(out, rng, w, horizon, horizon - 40, horizon - 96, (14, 30),
                ((214, 228, 248), (160, 186, 226), (132, 156, 204), (210, 228, 248)), snow=horizon - 80)
    paint_ridge(out, rng, w, horizon, horizon - 8, horizon - 44, (10, 22),
                ((136, 200, 182), (98, 168, 160), (74, 136, 140), (182, 218, 226)))
    shore = h - 34
    for y in range(horizon, shore):
        out.fill(mix((178, 222, 240), (118, 178, 214), (y - horizon) / max(1, shore - horizon)), (0, y, w, 1))
    for _ in range(w // 5):                     # the light on the water
        x, y = rng.randrange(w), rng.randrange(horizon + 2, shore - 2)
        k = (y - horizon) / max(1, shore - horizon)
        out.fill(mix((240, 250, 255), (178, 222, 240), k), (x, y, rng.randint(3, 10), 1))
    out.fill((240, 250, 255), (0, horizon, w, 1))
    for y in range(shore, h):                   # the shore's grass
        out.fill(mix((138, 202, 118), (84, 152, 92), (y - shore) / max(1, h - shore)), (0, y, w, 1))
    out.fill((70, 128, 84), (0, shore, w, 1))
    for _ in range(w // 4):
        x, y = rng.randrange(w), rng.randrange(shore + 4, h - 1)
        out.fill((170, 224, 134), (x, y - 1, 1, 2))
        out.fill((112, 178, 100), (x + 1, y, 1, 2))
    blooms = (3, None, 2, 1, None, 3, 2, None, 1)
    for k, colour in enumerate(blooms):
        x = 10 + int(k * (w * 0.55) / len(blooms)) + rng.randint(-4, 4)
        y = shore - 12 + (k % 3) * 3 + rng.randint(0, 2)
        _lotus(out, x, y, colour)


#: Clouds drifting over Color's scenery: (light, base, shade)
SCENE_CLOUD = (WHITE, (238, 246, 255), (196, 218, 244))


def color_scenery():
    """Count Match Color's attack scenery (Training.make_backdrop)."""
    return Scenery("color_scene", paint_color_scene, (
        (lambda: cloud_picture(((10, 10, 8), (22, 6, 10), (34, 10, 7), (4, 13, 5), (42, 14, 4)), SCENE_CLOUD),
         10, 0.15, -3.0),
        (lambda: cloud_picture(((8, 7, 6), (17, 5, 7), (26, 8, 5)), SCENE_CLOUD), 34, 0.6, -4.5),
        (lambda: cloud_picture(((6, 6, 5), (14, 4, 6), (21, 7, 4)), SCENE_CLOUD), 60, 0.85, -2.0),
    ))


# ---------------------------------------------------------------- the PENGZ variant's attack scenery
#: The Pendulum Color Godzilla Edition's city (modules/PENGZ/backgrounds/
#: bg_gcell1_day.png, the picture behind the training on the owner's
#: reference videos), its own colours: the hazy sky, the towers far and near
#: with their pale faces and windows, the dark strip at their feet with its
#: few shrubs, the pale ground
CITY_SKY = ((222, 231, 239), (214, 223, 231), (203, 215, 224))
CITY_FAR = ((173, 195, 208), (181, 199, 206), (165, 186, 198))
CITY_NEAR = ((140, 162, 181), (132, 158, 173), (148, 174, 189), (123, 146, 165))
CITY_FACE = ((206, 215, 222), (198, 207, 214), (214, 223, 231))
CITY_WINDOW = (165, 186, 204)
CITY_PANE = (114, 136, 158)
CITY_STRIP = ((140, 144, 148), (123, 125, 132), (132, 134, 136), (160, 164, 168))
CITY_SHRUB = ((107, 121, 107), (126, 142, 122))
CITY_GROUND = ((181, 182, 189), (165, 166, 170), (172, 173, 178), (158, 159, 164))
CITY_HAZE = ((234, 240, 246), (228, 236, 243))


def _tower(out, rng, x, top, width, base, far):
    """A tower from *top* down to *base* (1x): its body, a pale face on its
    right, and on a near one its windows (rows of lit bands, or a grid of
    dark panes on a wide pale front, as the picture has both)."""
    body = rng.choice(CITY_FAR if far else CITY_NEAR)
    out.fill(body, (x, top, width, base - top))
    out.fill(mix(body, WHITE, 0.25), (x, top, width, 1))
    if far:
        return
    face = max(2, width // 4)
    out.fill(rng.choice(CITY_FACE), (x + width - face, top + 1, face, base - top - 1))
    out.fill(mix(body, BLACK, 0.12), (x, top, 1, base - top))
    front = width - face
    if width >= 26 and rng.random() < 0.5:
        pale = mix(body, WHITE, 0.3)                    # a pale front, dark panes in a grid
        out.fill(pale, (x + 2, top + 3, front - 3, base - top - 3))
        for wy in range(top + 6, base - 6, 7):
            for wx in range(x + 4, x + front - 5, 6):
                out.fill(CITY_PANE, (wx, wy, 4, 4))
                out.fill(mix(CITY_PANE, WHITE, 0.3), (wx, wy, 4, 1))
    else:
        for wy in range(top + 4, base - 3, 5):          # lit bands, a floor each
            out.fill(CITY_WINDOW, (x + 2, wy, max(1, front - 3), 2))
    if rng.random() < 0.3:                              # a mast
        out.fill(body, (x + width // 2, top - rng.randint(5, 10), 1, 10))


def paint_city_scene(out, w, h):
    """The PENGZ variant's scenery under the training's attacks: the
    Godzilla Edition's own city picture redrawn in pixels, nothing added to
    it. 1x, painted once."""
    rng = random.Random(1199)
    # The towers' feet, level with the feet of the target and of a pet in
    # the middle lane (the picture's are a little lower), and the ground
    base = h * 3 // 5
    ground = h * 3 // 4
    top, mid, low = CITY_SKY
    for y in range(base):
        k = y / max(1, base)
        out.fill(mix(top, mid, k / 0.3) if k < 0.3 else mix(mid, low, (k - 0.3) / 0.7), (0, y, w, 1))
    # The far towers, in the haze; then the near ones, some in front of others
    x = -rng.randint(0, 10)
    while x < w:
        width = rng.randint(12, 26)
        _tower(out, rng, x, base - rng.randint(h * 30 // 100, h * 46 // 100), width, base, True)
        x += width + rng.randint(0, 6)
    x = -rng.randint(0, 14)
    while x < w:
        width = rng.randint(16, 40)
        _tower(out, rng, x, base - rng.randint(h * 16 // 100, h * 40 // 100), width, base, False)
        x += width + rng.randint(-4, 5)
    # The strip at their feet: grey, broken, a few shrubs along its edge
    a, b, c, d = CITY_STRIP
    for y in range(base, ground):
        out.fill(mix(a, b, (y - base) / max(1, ground - base)), (0, y, w, 1))
    for _ in range(w * (ground - base) // 14):
        px, py = rng.randrange(w), rng.randrange(base + 1, ground)
        out.fill(c if rng.random() < 0.6 else d, (px, py, rng.randint(2, 7), 1))
    out.fill(mix(a, WHITE, 0.25), (0, base, w, 1))
    for _ in range(w // 18):
        px = rng.randrange(w)
        dark, light = CITY_SHRUB
        out.fill(dark, (px, base - 2, 5, 4))
        out.fill(dark, (px + 1, base - 3, 3, 1))
        out.fill(light, (px + 1, base - 2, 2, 1))
    # The ground: pale, faint streaks
    edge, flat, light, shade = CITY_GROUND
    out.fill(flat, (0, ground, w, h - ground))
    out.fill(edge, (0, ground, w, 2))
    for _ in range(w * (h - ground) // 40):
        px, py = rng.randrange(w), rng.randrange(ground + 3, h)
        out.fill(light if rng.random() < 0.5 else shade, (px, py, rng.randint(4, 14), 1))


def _haze(length, tones):
    """A wisp of the sky's haze at 1x, keyed: two flat streaks."""
    light, base = tones
    out = pygame.Surface((length, 4))
    out.fill(KEY)
    out.fill(base, (0, 1, length, 2))
    out.fill(base, (4, 3, length - 14, 1))
    out.fill(light, (6, 0, length - 16, 2))
    return out


def pengz_scenery():
    """The PENGZ variant's attack scenery (Training.make_backdrop): its city,
    the haze drifting a little over it (still with Animated BGs off)."""
    return Scenery("pengz_scene", paint_city_scene, (
        (lambda: _haze(46, CITY_HAZE), 9, 0.2, -2.0),
        (lambda: _haze(30, CITY_HAZE), 24, 0.7, -3.0),
    ))
