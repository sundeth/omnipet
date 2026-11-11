"""
Shake Punch Minigame - Handles the punch mechanics for shake training

Shake (A, Y or a motion sensor's SHAKE; a shaking pointer in mouse or touch
mode) to punch: each shake is one point, up to 20, within
combat_constants.PUNCH_HOLD_TIME_MS. Played by training's Punch, the battle's
Punch and Mogera charges and the online sessions.

The look (minigame rework, 2026-11-07), in the Vital Bracelet's motifs (VBE:
its training screen's landscape, the PUNCH caption, its ring that fills
round the training icon, yellow italic numbers outlined in black), drawn at
1x and scaled whole, full screen at any size:

- the landscape (sky, wisps of cloud, far hills, the field), made once a size;
- the target (a bag, a rock, a tree or a wall, as before) on the left, in more
  tones (assets/minigames/punch/, built by utilities/claude/ui_rework/
  excite_punch/build_art.py); every shake throws a glove into it from the
  right, upper and lower by turns: the target leans back (a bag or a tree
  swings, a rock or a wall jolts), a POW star at the contact, chips of the
  target flying;
- the ring of twenty segments round the count, filling a segment a shake in
  the band's colour (red for no attack, orange GOOD from 10, yellow GREAT from
  15, green at 20), each new segment flashing; crossing into a band pops its
  name under the ring; 20 bursts;
- the time left at the top left (blinking red in the last five seconds), the
  button that plays at the bottom;
- the pets, standing on the right (in training, the training's own column).

The effects step on the clock with their own random numbers: the game's
``random`` is drawn exactly as before (the target, once).

With Gameplay > Flashy Effects off (2026-11-11) a shake shows the glove and
the ring's next segment and nothing else: no POW star, no chips, the target
does not lean, the time left does not blink.

Against the recording (vb_punch, 5:27-5:43; owner, 2026-11-11: "our
implementation is great as is"; it skips most of the play), left as it is:
the device shows the mission's card (PUNCH, 20) for 3 s, READY? with 3, 2, 1
under it, a second each, then the play (a ring gauge round the pulse icon,
the Digimon under it), MISSION CLEAR! for 3 s and the grade with its trophies
(GOOD! x1) for 3.5 s. Ours: READY? then GO! on the four beeps (4 s), the ring
of twenty round the count with the target taking the gloves, the volley, the
VBE banners.
"""
import math
import os
import random

import pygame

from core import runtime_globals
from ui.fx_settings import flashy
from models.animation import PetFrame
import core.constants as constants
from battle import combat_constants
from utils.pygame_utils import blit_with_cache


class ShakeDetector:
    """
    Detects shake gestures from mouse/touch input for devices without accelerometer.
    Uses rapid left-right movement patterns to simulate shake gestures.
    """

    def __init__(self):
        self.positions = []  # Store recent mouse positions
        self.max_history = 10  # Keep last 10 positions
        self.shake_threshold = 50  # Minimum distance for shake detection
        self.direction_changes = 0  # Count direction changes
        self.min_direction_changes = 3  # Minimum changes to detect shake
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


# ---------------------------------------------------------------- the look
KEY = (255, 0, 255)
INK = (10, 10, 16)
WHITE = (255, 255, 255)
STEP_MS = 33
#: The bands (the old screen's colours): no attack, GOOD, GREAT, MAX
BAND_COLORS = ((226, 44, 44), (255, 140, 0), (255, 214, 0), (48, 214, 64))
BAND_FROM = (0, 10, 15, 20)
BAND_NAMES = (None, "GOOD", "GREAT", "MAX")
SEG_OFF, SEG_OFF_DARK = (44, 46, 58), (26, 28, 36)
#: VB's yellow, its red
VB_YELLOW = ((255, 250, 110), (255, 236, 0), (240, 190, 0))
VB_RED = ((255, 130, 120), (255, 44, 44), (196, 16, 24))
VB_WHITE = ((255, 255, 255), (244, 246, 252), (206, 212, 228))
#: The targets (the old file names) and the colours of their chips
TARGETS = (
    (constants.BAG1_PATH, constants.BAG2_PATH),
    (constants.ROCK1_PATH, constants.ROCK2_PATH),
    (constants.TREE1_PATH, constants.TREE2_PATH),
    (constants.BRICK1_PATH, constants.BRICK2_PATH),
)
CHIPS = {"bag": ((255, 255, 255), (255, 220, 90)), "rock": ((214, 198, 112), (150, 136, 60)),
         "tree": ((70, 200, 50), (30, 120, 24)), "brick": ((190, 132, 64), (120, 80, 30))}
SWINGS = ("bag", "tree")
#: A pixel font's extra glyphs (the banners' 5x7 lacks them)
EXTRA_GLYPHS = {
    "?": (".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."),
    ":": (".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."),
}

GLOVE = (
    "...######.......",
    "..#hhhhrr#......",
    ".#hhrrrrrr######",
    "#hhrrrrrrrd#wwg#",
    "#hrrrrrrrrd#wwg#",
    "#hrrrdrrrrd#wwg#",
    "#rrrrdrrrdd#wwg#",
    ".#rrrrrrddd#wwg#",
    "..#dddddd#######",
    "...######.......",
)
GLOVE_COLORS = {"#": INK, "h": (150, 206, 255), "r": (40, 112, 236), "d": (20, 50, 150),
                "w": (250, 250, 255), "g": (180, 188, 210)}


def _mix(a, b, t):
    return tuple(max(0, min(255, round(x + (y - x) * t))) for x, y in zip(a[:3], b[:3]))


def _up(surface, k):
    if k <= 1:
        return surface
    out = pygame.transform.scale(surface, (surface.get_width() * k, surface.get_height() * k))
    if surface.get_colorkey():
        out.set_colorkey(surface.get_colorkey(), pygame.RLEACCEL)
    return out


def _keyed(surface, k=1):
    """Alpha art onto the magenta key (RLE), scaled by *k*."""
    out = pygame.Surface(surface.get_size())
    out.fill(KEY)
    out.blit(surface, (0, 0))
    hole = pygame.mask.from_surface(surface, 128).to_surface(setcolor=(0, 0, 0, 0), unsetcolor=KEY + (255,))
    out.blit(hole, (0, 0))
    out.set_colorkey(KEY)
    return _up(out, k)


def vb_word(text, tones, block=2, outline=INK, slant=3, bold=1):
    """*text* in the Vital Bracelet's manner (1x): the banners' 5x7 glyphs in
    *block* dots, heavy (*bold*), leaning right (one pixel every *slant*
    rows), in *tones* (light top rows, base, darker foot), outlined in
    *outline* with a drop shadow; keyed on KEY."""
    from ui.components.minigame_banners import GLYPHS, trim
    glyphs = [trim(EXTRA_GLYPHS.get(ch) or GLYPHS[ch]) if (ch in GLYPHS or ch in EXTRA_GLYPHS) else None
              for ch in text.upper()]
    height = 7 * block
    lean = (height - 1) // slant
    widths = [len(g[0]) * block + bold if g else 3 * block for g in glyphs]
    gap = block
    total = sum(widths) + gap * (len(glyphs) - 1) + lean
    face = pygame.Surface((total, height), pygame.SRCALPHA)
    light, base, dark = tones
    x0 = 0
    for g, w in zip(glyphs, widths):
        if g:
            for j, row in enumerate(g):
                for i, c in enumerate(row):
                    if c != "#":
                        continue
                    for r in range(block):
                        y = j * block + r
                        shift = (height - 1 - y) // slant
                        color = light if j < 2 else (base if j < 5 else dark)
                        face.fill(color + (255,), (x0 + i * block + shift, y, block + bold, 1))
        x0 += w + gap
    o = 2 if block >= 3 else 1
    out = pygame.Surface((total + 2 * o + 2, height + 2 * o + 2))
    out.fill(KEY)
    ink = pygame.mask.from_surface(face).to_surface(setcolor=tuple(outline) + (255,), unsetcolor=(0, 0, 0, 0))
    for dx in range(0, 2 * o + 1):
        for dy in range(0, 2 * o + 1):
            out.blit(ink, (dx, dy))
    for d in range(1, 3):                                        # the drop shadow
        out.blit(ink, (2 * o + d - 1, 2 * o + d - 1))
    out.blit(face, (o, o))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


_landscapes = {}


def landscape(width, height, scale):
    """The Vital Bracelet's training landscape at *scale* (once a size): a sky
    lightening to the horizon with wisps of cloud, far blue hills, nearer
    green ones, the field darkening toward the front with trees dotted on it."""
    key = (width, height, scale)
    picture = _landscapes.get(key)
    if picture is not None:
        return picture
    w, h = -(-width // scale), -(-height // scale)
    art = pygame.Surface((w, h))
    horizon = int(h * 0.47)
    sky = ((58, 104, 176), (110, 160, 210), (172, 206, 230))
    for y in range(horizon):
        t = y / max(1, horizon - 1)
        color = _mix(sky[0], sky[1], t * 2) if t < 0.5 else _mix(sky[1], sky[2], (t - 0.5) * 2)
        art.fill(color, (0, y, w, 1))
    # Wisps of cloud: long thin streaks, lit on top
    rng = random.Random(5)
    for n in range(9):
        cy = rng.randint(6, max(8, horizon - 30))
        cx = rng.randint(-20, w)
        length = rng.randint(30, 80)
        for row in range(3):
            ln = length - row * 12
            if ln <= 0:
                break
            color = (236, 242, 250) if row == 0 else (206, 220, 240) if row == 1 else (178, 198, 228)
            art.fill(color, (cx + row * 7, cy + row, ln, 1))
            art.fill(_mix(color, sky[1], 0.4), (cx + row * 7 + ln, cy + row, 6, 1))
    # Far hills (blue), nearer hills (green)
    for layer, (color, top, amp, period) in enumerate((((96, 132, 168), horizon - 16, 7, 61),
                                                       ((74, 128, 104), horizon - 8, 5, 37))):
        for x in range(w):
            y = int(top + amp * (0.5 + 0.5 * math.sin(x / period * math.pi * 2 + layer * 1.7)))
            art.fill(color, (x, y, 1, horizon - y))
            art.fill(_mix(color, WHITE, 0.25), (x, y, 1, 1))
    # The field: bands darkening to the front, trees dotted along the far edge
    field = ((132, 184, 96), (98, 160, 76), (70, 132, 70), (52, 108, 64))
    rows = h - horizon
    for y in range(rows):
        t = y / max(1, rows - 1)
        band = min(3, int(t * 4 * (0.6 + 0.4 * t)))
        art.fill(field[band], (0, horizon + y, w, 1))
    for n in range(14):
        tx = rng.randint(0, w - 4)
        ty = horizon + rng.randint(2, max(3, rows // 3))
        art.fill((40, 92, 48), (tx, ty - 3, 3, 3))
        art.fill((70, 140, 64), (tx, ty - 3, 2, 1))
        art.fill((92, 64, 40), (tx + 1, ty, 1, 1))
    picture = _up(art, scale).convert()
    if len(_landscapes) > 6:
        _landscapes.clear()
    _landscapes[key] = picture
    return picture


def _star_picture(radius, core, rim, outline):
    """A POW star (1x): eight points, a white core, keyed."""
    size = radius * 2 + 3
    out = pygame.Surface((size, size))
    out.fill(KEY)
    c = size // 2
    cells = set()
    for y in range(size):
        for x in range(size):
            dx, dy = abs(x - c), abs(y - c)
            if dx + dy <= radius * 0.55 or (dx <= 1 and dy <= radius) or (dy <= 1 and dx <= radius) \
                    or (abs(dx - dy) <= 0 and dx <= radius * 0.7):
                cells.add((x, y))
    for x, y in cells:
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) not in cells and 0 <= nx < size and 0 <= ny < size:
                out.fill(outline, (nx, ny, 1, 1))
    for x, y in cells:
        d = abs(x - c) + abs(y - c)
        out.fill(core if d <= radius * 0.35 else rim, (x, y, 1, 1))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def _glove_picture():
    width = max(len(r) for r in GLOVE)
    out = pygame.Surface((width, len(GLOVE)))
    out.fill(KEY)
    for j, row in enumerate(GLOVE):
        for i, ch in enumerate(row):
            if ch in GLOVE_COLORS:
                out.fill(GLOVE_COLORS[ch], (i, j, 1, 1))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def _ring_segments(radius, thick, count):
    """The ring's segments (1x): for each, its pixels, clockwise from the top,
    a pixel gap between segments."""
    size = radius * 2 + 1
    segments = [[] for _ in range(count)]
    for y in range(size):
        for x in range(size):
            dx, dy = x - radius + 0.5, y - radius + 0.5
            d = math.hypot(dx, dy)
            if radius - thick <= d <= radius:
                angle = (math.degrees(math.atan2(dx, -dy)) + 360) % 360
                pos = angle / (360 / count)
                index = int(pos)
                if pos - index < 0.12 * (radius / max(1, d)):
                    continue                            # the gap
                segments[index % count].append((x, y, d))
    return segments, size


class ShakePunch:
    """Minigame for shake training punch mechanics with mouse/touch shake detection."""

    #: The ring (1x): its radius and thickness, its segments
    RING_R, RING_T, RING_N = 25, 6, 20

    def __init__(self, ui_manager, pets):
        self.ui_manager = ui_manager
        #: Training draws the VB's landscape behind; a battle (the default)
        #: its own background (owner, 2026-11-08: training's only)
        self.in_training = False
        self.pets = pets
        self.strength = 0
        self.bar_level = 20
        self.bar_timer = 0
        self.phase = "punch"
        #: Whether draw() draws the pets (the battle and the sessions); a
        #: caller that draws them itself (training) sets it False
        self.own_pets = True

        # Shake detection for mouse/touch fallback
        self.shake_detector = ShakeDetector()
        self.mouse_tracking_enabled = True
        self.last_mouse_pos = (0, 0)

        # The target: one draw of the game's random, as always
        selected_sprites = random.choice(TARGETS)
        index = TARGETS.index(selected_sprites)
        self.target_kind = ("bag", "rock", "tree", "brick")[index]
        self.k = max(1, int(runtime_globals.UI_SCALE))
        self.art_k = max(1, int(round(2 * runtime_globals.UI_SCALE)))
        arts = [self._target_art(path) for path in selected_sprites]
        # bag1/bag2: the target whole and struck, at a whole scale (the
        # training's volley flies into bag1)
        self.bag1, self.bag2 = [_up(a, self.art_k) for a in arts]
        self._leans = self._lean_pictures(arts[0])

        # Effects (their own clock and random numbers)
        self._rng = random.Random(20)
        self._fx_last = pygame.time.get_ticks()
        self._tick = 0
        self._punches = []          # [age, lane]
        self._chips = []
        self._lean = 0
        self._lean_v = 0
        self._seg_pop = {}
        self._band_pop = None
        self._burst = 0
        self._press = 0
        self._cache = {}
        self._ring_state = None
        self.prepare()

    def _target_art(self, path):
        """The target's 1x art: the coloured copy (assets/minigames/punch/),
        else the original."""
        name = os.path.splitext(os.path.basename(path))[0].lower()
        new = os.path.join("assets", "minigames", "punch", name + ".png")
        from utils.asset_utils import image_load
        return image_load(new if os.path.exists(new) else path).convert_alpha()

    def _lean_pictures(self, art):
        """The target leaning back from a punch, -3..3 (keyed, scaled): a
        swinging one (bag, tree) sheared from its top, the others shifted."""
        pictures = {}
        w, h = art.get_size()
        for lean in range(-3, 4):
            out = pygame.Surface((w + 8, h), pygame.SRCALPHA)
            for y in range(h):
                if self.target_kind in SWINGS:
                    dx = round(lean * y / (h - 1))
                else:
                    dx = lean // 2
                out.blit(art, (4 + dx, y), (0, y, w, 1))
            pictures[lean] = _keyed(out, self.art_k)
        return pictures

    def set_phase(self, phase):
        """Set the current minigame phase."""
        self.phase = phase
        if phase == "punch":
            self.bar_timer = pygame.time.get_ticks()

    def get_strength(self):
        """Get current strength level."""
        return self.strength

    def reset_strength(self):
        """Reset strength to 0."""
        self.strength = 0

    def is_time_up(self):
        """Check if the punch time limit has been reached."""
        return pygame.time.get_ticks() - self.bar_timer > combat_constants.PUNCH_HOLD_TIME_MS

    def handle_event(self, event):
        """Handle input events for strength building."""
        if not isinstance(event, tuple) or len(event) != 2:
            return False

        event_type, event_data = event

        if self.phase == "punch" and event_type in ("Y", "SHAKE"):
            runtime_globals.game_sound.play("menu")
            before = self.strength
            self.strength = min(self.strength + 1, self.bar_level)
            self._punch(before)
            return True
        return False

    def update(self):
        """Update the minigame state each frame."""
        self.shake_detector.update()
        self._advance()

        # Detect shake from mouse/touch motion and generate SHAKE events
        if self.phase == "punch":
            mouse_pos = pygame.mouse.get_pos()
            if mouse_pos != getattr(self, '_last_mouse_pos', None):
                # Directly feed mouse position to shake detector
                shake_detected = self.shake_detector.add_mouse_position(mouse_pos)
                if shake_detected:
                    # Generate synthetic SHAKE tuple event
                    shake_event = ("SHAKE", None)
                    self.handle_event(shake_event)
                self._last_mouse_pos = mouse_pos

    # ------------------------------------------------------------ effects
    def _punch(self, before):
        """A shake's show: a glove into the target, its lean, a segment."""
        self._advance()
        lane = len(self._punches) % 2 if self._punches else (before % 2)
        self._punches.append([0, lane])
        del self._punches[:-3]
        if not flashy():
            return                  # Flashy Effects off: the glove alone (no star, chips, lean, pops or bursts)
        self._press = 3
        if self.strength > before:
            self._seg_pop[self.strength - 1] = 4
            band = self._band(self.strength)
            if band != self._band(before) and BAND_NAMES[band]:
                self._band_pop = [band, 0]
            if self.strength >= self.bar_level:
                self._burst = 12

    @staticmethod
    def _band(strength):
        band = 0
        for i, start in enumerate(BAND_FROM):
            if strength >= start:
                band = i
        return band

    def _contact(self, lane):
        """Where a punch lands (screen): the target's right side."""
        tx, ty = self._target_pos()
        th = self.bag1.get_height()
        y = ty + th * (0.42 if lane == 0 else 0.62)
        return tx + self.bag1.get_width() - 4 * self.k, int(y)

    def _land(self, lane):
        """A punch lands: the target leans, chips fly (neither with Flashy
        Effects off: the target stands still)."""
        if not flashy():
            return
        cx, cy = self._contact(lane)
        self._lean_v = -3                                # pushed away from the glove
        colors = CHIPS[self.target_kind]
        count = 14 if self._burst else 5
        for n in range(count):
            self._chips.append([float(cx), float(cy), self._rng.uniform(0.5, 3.0) * self.k,
                                self._rng.uniform(-3.0, 0.5) * self.k, self._rng.randint(6, 11),
                                colors[n % 2]])
        del self._chips[:-40]

    def _advance(self):
        now = pygame.time.get_ticks()
        steps = (now - self._fx_last) // STEP_MS
        if steps <= 0:
            return
        self._fx_last += steps * STEP_MS
        for _ in range(min(steps, 6)):
            self._tick += 1
            for punch in self._punches:
                punch[0] += 1
                if punch[0] == 3:
                    self._land(punch[1])
            self._punches = [p for p in self._punches if p[0] < 8]
            # The lean: a damped swing back to rest
            if self._lean_v:
                self._lean = max(-3, min(3, self._lean + self._lean_v))
                self._lean_v = 0
            elif self._lean:
                self._lean = -self._lean + (1 if self._lean > 0 else -1) if abs(self._lean) > 1 else 0
            for chip in self._chips:
                chip[0] += chip[2]
                chip[1] += chip[3]
                chip[3] += 0.4 * self.k
                chip[4] -= 1
            self._chips = [c for c in self._chips if c[4] > 0]
            self._seg_pop = {i: n - 1 for i, n in self._seg_pop.items() if n > 1}
            if self._band_pop:
                self._band_pop[1] += 1
                if self._band_pop[1] > 24:
                    self._band_pop = None
            self._burst = max(0, self._burst - 1)
            self._press = max(0, self._press - 1)

    # ------------------------------------------------------------ layout
    def _target_pos(self):
        """The target's top-left (screen): where the training's volley finds
        it (Training.TARGET_X, the screen's middle)."""
        s = runtime_globals.UI_SCALE
        return int(50 * s), runtime_globals.SCREEN_HEIGHT // 2 - self.bag1.get_height() // 2

    def _pets_left(self):
        size = runtime_globals.OPTION_ICON_SIZE
        return runtime_globals.SCREEN_WIDTH - size - int(16 * runtime_globals.UI_SCALE)

    def _ring_centre(self):
        tx, _ty = self._target_pos()
        left = tx + self.bag1.get_width()
        x = (left + self._pets_left()) // 2
        return x, int(58 * runtime_globals.UI_SCALE)

    # ------------------------------------------------------------ pictures
    def _picture(self, key, make):
        pic = self._cache.get(key)
        if pic is None:
            pic = self._cache[key] = make()
        return pic

    def _ring_pictures(self):
        """The ring's pictures, made once (screen scale): the ring with every
        segment off (its rim, its face, the ticks where GOOD and GREAT
        begin), and each segment lit in its band's colour and in white (its
        flash), with where it goes."""
        def make():
            segments, size = _ring_segments(self.RING_R, self.RING_T, self.RING_N)
            r, t = self.RING_R, self.RING_T

            def paint(art, pixels, color, dark, ox=0, oy=0):
                light = _mix(color, WHITE, 0.45)
                for x, y, d in pixels:
                    top = y < r                 # lit from above: light outer edge above, dark below
                    if d > r - 1.2:
                        c = light if top else dark
                    elif d < r - t + 1.2:
                        c = dark if top else color
                    else:
                        c = color
                    art.fill(c, (x + 1 - ox, y + 1 - oy, 1, 1))

            base = pygame.Surface((size + 2, size + 2))
            base.fill(KEY)
            pygame.draw.circle(base, INK, (r + 1, r + 1), r + 1)
            pygame.draw.circle(base, (20, 22, 30), (r + 1, r + 1), r - t)
            pygame.draw.circle(base, (34, 36, 48), (r + 1, r + 1), r - t, 1)
            for pixels in segments:
                paint(base, pixels, SEG_OFF, SEG_OFF_DARK)
            for start in (BAND_FROM[1], BAND_FROM[2]):
                a = math.radians(start * 360 / self.RING_N)
                base.fill(WHITE, (r + 1 + round(math.sin(a) * (r + 1)), r + 1 - round(math.cos(a) * (r + 1)), 1, 1))
            base.set_colorkey(KEY)
            lit, flash = [], []
            for i, pixels in enumerate(segments):
                xs = [p[0] for p in pixels] or [0]
                ys = [p[1] for p in pixels] or [0]
                ox, oy = min(xs) + 1, min(ys) + 1
                box = (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)
                color = BAND_COLORS[self._band(i + 1)]
                on = pygame.Surface(box)
                on.fill(KEY)
                paint(on, pixels, color, _mix(color, INK, 0.35), ox, oy)
                on.set_colorkey(KEY)
                white = pygame.Surface(box)
                white.fill(KEY)
                for x, y, _d in pixels:
                    white.fill(WHITE, (x + 1 - ox, y + 1 - oy, 1, 1))
                white.set_colorkey(KEY)
                place = (ox * self.k, oy * self.k)
                lit.append((_up(on, self.k), place))
                flash.append((_up(white, self.k), place))
            return _up(base, self.k), lit, flash
        return self._picture("ring", make)

    def _ring(self):
        """The ring at this strength: the unlit ring and the lit segments,
        composed when the strength moves."""
        if self._ring_state is not None and self._ring_state[0] == self.strength:
            return self._ring_state[1]
        base, lit, _flash = self._ring_pictures()
        picture = base.copy()
        for on, place in lit[:self.strength]:
            picture.blit(on, place)
        picture.set_colorkey(KEY, pygame.RLEACCEL)
        self._ring_state = (self.strength, picture)
        return picture

    def _seg_flash(self, i):
        return self._ring_pictures()[2][i]

    def _number(self, value):
        band = self._band(value)
        tones = VB_YELLOW if band in (1, 2) else (VB_RED if band == 0 else
                                                  ((200, 255, 190), (72, 230, 90), (30, 160, 50)))
        return self._picture(("n", value, band), lambda: _up(vb_word(str(value), tones, block=3), self.k))

    def prepare(self):
        """Make the pictures a shake would otherwise make mid-play (the ring,
        every count, the band names): a shake's frame then only blits."""
        self._ring_pictures()
        for value in range(self.bar_level + 1):
            self._number(value)
        for band in (1, 2, 3):
            self._band_word(band)
        self._ring()
        seconds = -(-combat_constants.PUNCH_HOLD_TIME_MS // 1000)
        for value in range(seconds + 1):
            self._timer(value, value <= 5)
        landscape(runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, self.k)

    def _band_word(self, band):
        tones = ((255, 255, 255), _mix(BAND_COLORS[band], WHITE, 0.3), BAND_COLORS[band])
        return self._picture(("band", band), lambda: _up(vb_word(BAND_NAMES[band] + "!", tones, block=1), self.k))

    def _timer(self, seconds, warn):
        tones = VB_RED if warn else VB_YELLOW
        return self._picture(("t", seconds, warn), lambda: _up(vb_word(str(seconds), tones, block=2), self.k))

    def _clock_icon(self):
        def make():
            rows = ("..###..", ".#...#.", "#..#..#", "#..##.#", "#.....#", ".#...#.", "..###..")
            art = pygame.Surface((7, 8))
            art.fill(KEY)
            art.fill(INK, (2, 0, 3, 1))
            for j, row in enumerate(rows):
                for i, c in enumerate(row):
                    if c == "#":
                        art.fill(WHITE if (i, j) not in ((3, 2), (3, 3), (4, 3)) else INK, (i, j + 1, 1, 1))
                    elif 0 < j < 6 and 0 < i < 6 and not (j in (1, 5) and i in (1, 5)):
                        art.fill((200, 210, 230), (i, j + 1, 1, 1))
            for i, j in ((3, 2), (3, 3), (4, 3)):
                art.fill(INK, (i, j + 1, 1, 1))
            art.set_colorkey(KEY)
            return _up(art, self.k)
        return self._picture("clock", make)

    def _prompt(self, down):
        from ui.minigames.xai_bar import key_cap, prompt_text
        text = prompt_text()
        return self._picture(("prompt", text, down), lambda: _up(
            key_cap(text, down, face=(36, 38, 50), face_down=(70, 74, 92)), self.k))

    # ------------------------------------------------------------ drawing
    def draw(self, surface):
        """Draw the punch minigame interface."""
        if self.phase != "punch":
            return
        self._advance()
        k = self.k
        screen_w, screen_h = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
        if self.in_training:
            surface.blit(landscape(screen_w, screen_h, k), (0, 0))
        self.draw_target(surface)

        # The gloves and their stars
        glove = self._picture("glove", lambda: _up(_glove_picture(), self.art_k))
        for n, (age, lane) in enumerate(self._punches):
            cx, cy = self._contact(lane)
            if n == len(self._punches) - 1:
                # Only the newest glove shows: a quick one-two pulls the
                # last one back
                reach = (14, 7, 1, 0, 0, 4, 9, 14)[min(age, 7)] * self.art_k
                surface.blit(glove, (cx + reach - 2 * self.art_k, cy - glove.get_height() // 2))
            if 3 <= age < 7 and flashy():
                big = self._burst > 0
                star = self._picture(("star", big), lambda big=big: _up(
                    _star_picture(9 if big else 6, WHITE, (255, 226, 64), (230, 110, 20)), self.k))
                surface.blit(star, (cx - star.get_width() // 2, cy - star.get_height() // 2))
        for x, y, _vx, _vy, life, color in self._chips:
            size = 2 * k if life > 5 else k
            surface.fill(color, (int(x), int(y), size, size))

        self.draw_hud(surface)

        # Draw pets spread on the right, no scaling
        if self.own_pets:
            self._draw_own_pets(surface)

    def draw_target(self, surface):
        """The target where the volley will find it, leaning from the punches
        (a bag hangs from a rope)."""
        tx, ty = self._target_pos()
        k = self.k
        if self.target_kind == "bag":
            rope_x = tx + self.bag1.get_width() // 2 - k // 2
            surface.fill((150, 140, 120), (rope_x, 0, max(1, k), max(0, ty + 2 * k)))
        else:
            shadow = self._picture("shadow", self._shadow_picture)
            surface.blit(shadow, (tx + self.bag1.get_width() // 2 - shadow.get_width() // 2,
                                  ty + self.bag1.get_height() - shadow.get_height() // 2))
        lean = self._leans.get(self._lean) or self._leans[0]
        surface.blit(lean, (tx - 4 * self.art_k, ty))

    def _shadow_picture(self):
        w = 18
        art = pygame.Surface((w, 4))
        art.fill(KEY)
        # Solid (its first and last rows were a checker until 2026-11-11:
        # "no checkered patterns anywhere"), the ends of those rows shorter
        for y, (x0, x1) in enumerate(((5, 13), (1, 17), (1, 17), (5, 13))):
            art.fill((40, 74, 46), (x0, y, x1 - x0, 1))
        art.set_colorkey(KEY)
        return _up(art, self.art_k)

    def draw_hud(self, surface):
        """PUNCH, the time left, the ring and its count, the band's name, the
        button that plays."""
        k = self.k
        s = runtime_globals.UI_SCALE
        screen_h = runtime_globals.SCREEN_HEIGHT
        rx, ry = self._ring_centre()
        # PUNCH, as the VB writes it, over the ring
        title = self._picture("title", lambda: _up(vb_word("PUNCH", VB_WHITE, block=2), self.k))
        surface.blit(title, (rx - title.get_width() // 2, int(6 * s)))
        # The time left, top left (red and blinking near the end)
        max_ms = combat_constants.PUNCH_HOLD_TIME_MS
        elapsed_ms = pygame.time.get_ticks() - self.bar_timer
        remaining_ms = max(0, max_ms - elapsed_ms)
        remaining_sec = int(remaining_ms / 1000) + (1 if remaining_ms % 1000 > 0 else 0)
        warn = remaining_sec <= 5
        clock = self._clock_icon()
        surface.blit(clock, (int(4 * s), int(6 * s)))
        # Blinking in the last seconds, 0.2 s a state (flash safety); steady
        # with Flashy Effects off
        if not (warn and (self._tick // 6) % 2 and flashy()):
            timer = self._timer(remaining_sec, warn)
            surface.blit(timer, (int(4 * s) + clock.get_width() + 2 * k, int(4 * s)))
        # The ring, its newest segment flashing, the count inside
        ring = self._ring()
        rx0, ry0 = rx - ring.get_width() // 2, ry - ring.get_height() // 2
        jolt = k if self._seg_pop and max(self._seg_pop.values()) > 2 else 0
        surface.blit(ring, (rx0, ry0 - jolt))
        for i, n in self._seg_pop.items():
            if n > 1 and i < self.RING_N:
                flash, (fx, fy) = self._seg_flash(i)
                surface.blit(flash, (rx0 + fx, ry0 - jolt + fy))
        number = self._number(self.strength)
        pop = k if self._press > 1 else 0
        surface.blit(number, (rx - number.get_width() // 2 + k, ry - number.get_height() // 2 - pop))
        if self._burst:                     # steady (it flickered every step)
            star = self._picture(("star", True), lambda: _up(
                _star_picture(9, WHITE, (255, 226, 64), (230, 110, 20)), self.k))
            for a in range(6):
                angle = a * math.pi / 3 + self._burst * 0.2
                d = (self.RING_R + 4 + (12 - self._burst) * 2) * k
                surface.blit(star, (rx + int(math.sin(angle) * d) - star.get_width() // 2,
                                    ry - int(math.cos(angle) * d) - star.get_height() // 2))
        # The band just reached, popping under the ring
        if self._band_pop:
            band, age = self._band_pop
            word = self._band_word(band)
            rise = max(0, 4 - age) * k
            if age < 18 or (age // 6) % 2 == 0:
                surface.blit(word, (rx - word.get_width() // 2, ry + (self.RING_R + 5) * k + rise))
        # The button that plays, at the bottom
        prompt = self._prompt(self._press > 0)
        surface.blit(prompt, (rx - prompt.get_width() // 2, screen_h - prompt.get_height() - int(10 * s)))

    def _draw_own_pets(self, surface):
        """The pets in a column on the right (the training's own layout), in
        IDLE and ANGRY by turns on a timer: they do not move with the
        shakes."""
        total = len(self.pets)
        if not total:
            return
        s = runtime_globals.UI_SCALE
        size = runtime_globals.OPTION_ICON_SIZE
        top = int(22 * s)
        available = runtime_globals.SCREEN_HEIGHT - top
        spacing = min(available // total, size + int(20 * s))
        frame_counter = pygame.time.get_ticks() // 16
        for i, pet in enumerate(self.pets):
            anim_toggle = (frame_counter + i * 5) // (15 * constants.FRAME_RATE / 30) % 2
            frame_id = PetFrame.IDLE1.value if anim_toggle == 0 else PetFrame.ANGRY.value
            sprite = pet.get_sprite(frame_id)
            if sprite is None:
                continue
            x = runtime_globals.SCREEN_WIDTH - size - int(16 * s)
            if total >= 3 and i % 2:
                x += int(8 * s)
            y = top + (available - spacing * total) // 2 + i * spacing
            blit_with_cache(surface, sprite, (x + (size - sprite.get_width()) // 2, y + size - sprite.get_height()))
