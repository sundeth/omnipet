"""
XAI Bar minigame (DMX ruleset)
==============================

The zones are read from the pet's bar art:

    assets/XaiBar_<type>_<level>.png   (96x30 source art, 3x blocks)

    type:  pet attribute — Va -> 1, ""(Free)/Da -> 2, Vi -> 3
    level: pets whose module shows Level as a stat take the band their
           STAGE and LEVEL put them in, read off the DMX attack table
           (battle_utils.dmx_tier_index); everyone else uses EFFORT:
               EFFORT 0-8 -> 1,  9-15 -> 2,  16+ -> 3

           The bar widens where the attacks change row, and both were read
           off the same device: a stage 6 pet steps at levels 5 and 10, but a
           stage 3 pet steps at 3 and 4, and a Baby II at 2 and 3. A flat
           `0-5 / 6-9 / 10` was stage 6's banding applied to every stage, so
           every pet below Ultimate got the wrong bar for most of its life.

The arrow travels left-to-right above the bar, bouncing inside the bar's
bounds minus a 2px (source) margin, at the classic speed (faster for lower
XAI numbers). A/LCLICK stops it; the color of the bar under the middle of the
arrow decides the result and recolors the arrow, and the minigame reports
finished half a second later so the player sees where they landed.

The color is the charge quality the protocols carry as Bad (0), Good (1),
Great (2), Excellent (3):

    red     -> 3  Excellent      the smallest zone, and the hardest to hit
    yellow  -> 2  Great
    blue    -> 1  Good           the widest colored zone
    grey    -> 0  Bad

Red and blue used to be the other way round, which inverted the whole
minigame: a level 1 bar carries 24px of blue against 6px of red, so
stopping on the hardest zone scored Good and the easiest scored
Excellent. Every consumer reads this one number -- the DMX wire's Attack
field and Excite Training's ``selected_strength == 3`` alike -- so the
sprite table below is keyed by it rather than by the color name.

Result mapping: red=3, yellow=2, blue=1, anything else 0.

The look (minigame rework; the owner's review 2026-11-08: "the bar can be a
little difficult to see, tone down the bar (maybe use the original
sprites)"): the bar IS the original sprite, at its true 1x (the 96x30 PNG is
3x3 blocks of a 32x10 drawing) scaled whole, larger than before: its black
frame with the rounded corners, its zones full height in their own hues,
each in three quiet tones (a light top row, the colour, a deep bottom row),
nothing else on it. The source still decides every result
(``_sample_color_at`` reads it, pixel for pixel, at the same fraction of
the bar as before). The arrow is a pin in the die's cyan over it; a stop
stamps the pin down and colours it, lights the zone it landed in (steady
for the hold, no blinking: flash safety) and throws a few sparks of that
colour (a shudder on Bad). Under the bar, the button that plays (A; CLICK
or TAP for the pointer), at the UI's scale. The same wherever it is played
(Excite Training, the battle's Xai Bar and Xai Roll+Bar, the online
sessions). The effects step on the clock with their own random numbers.
With Gameplay > Flashy Effects off (ui.fx_settings.flashy, owner
2026-11-08) the stop has no show: the pin only takes the zone's colour, as
the old arrow sprites did; the sweep, the stop and the result are the same.
"""

import random

import pygame

from core import runtime_globals
from ui.fx_settings import flashy
from utils.asset_utils import image_load

BAR_SRC_W = 96
BAR_SRC_H = 30
BAR_MARGIN_SRC = 2       # px margin inside the bar (source scale)
REFERENCE_WIDTH = 148    # old widget width at 240x240 — sizing reference
STOP_HOLD_MS = 500       # linger after stopping so the result is readable

#: The source art's block: its true pixels are 3x3 (a 32x10 drawing)
SRC_BLOCK = 3
BAR_W, BAR_H = BAR_SRC_W // SRC_BLOCK, BAR_SRC_H // SRC_BLOCK

#: What each result value is called on the wire, for the log.
QUALITY = ("Bad", "Good", "Great", "Excellent")

#: The old arrow art, keyed by result value, not by color name (see above).
#: The arrow is drawn in code now (``arrow_picture``), keyed the same way.
ARROW_SPRITES = {
    None: "assets/XaiArrow.png",
    3: "assets/XaiArrow_Red.png",
    2: "assets/XaiArrow_Yellow.png",
    1: "assets/XaiArrow_Blue.png",
}

#: The gap between the pin's tip and the bar, and the prompt's, in bar pixels
PIN_GAP, PROMPT_GAP = 1, 2
#: The effects step at 30 a second
STEP_MS = 33

INK = (8, 10, 30)
PIN, PIN_LIGHT, PIN_DARK = (150, 248, 244), (236, 255, 252), (0, 168, 190)
WHITE = (255, 255, 255)
#: Each zone's (light, base, deep): the original's hues (the lavender grey,
#: the blue, the yellow, the red), a little softer than its pure primaries;
#: Bad's grey a step dimmer, so the zones worth something stand out
ZONE_TONES = {
    0: ((196, 194, 226), (164, 161, 204), (118, 114, 162)),
    1: ((104, 138, 255), (40, 76, 240), (20, 40, 164)),
    2: ((255, 244, 150), (255, 222, 44), (212, 156, 0)),
    3: ((255, 134, 126), (236, 40, 50), (158, 14, 34)),
}
PROMPT_FACE, PROMPT_DOWN = (39, 77, 241), (20, 40, 150)

#: A 3x5 pixel font for the few words drawn (Excite's screens share it)
FONT3 = {
    "A": (".#.", "#.#", "###", "#.#", "#.#"), "B": ("##.", "#.#", "##.", "#.#", "##."),
    "C": (".##", "#..", "#..", "#..", ".##"), "D": ("##.", "#.#", "#.#", "#.#", "##."),
    "E": ("###", "#..", "##.", "#..", "###"), "G": (".##", "#..", "#.#", "#.#", ".##"),
    "H": ("#.#", "#.#", "###", "#.#", "#.#"), "I": ("###", ".#.", ".#.", ".#.", "###"),
    "K": ("#.#", "#.#", "##.", "#.#", "#.#"), "L": ("#..", "#..", "#..", "#..", "###"),
    "M": ("#.#", "###", "###", "#.#", "#.#"), "N": ("##.", "#.#", "#.#", "#.#", "#.#"),
    "O": (".#.", "#.#", "#.#", "#.#", ".#."), "P": ("##.", "#.#", "##.", "#..", "#.."),
    "R": ("##.", "#.#", "##.", "#.#", "#.#"), "S": (".##", "#..", ".#.", "..#", "##."),
    "T": ("###", ".#.", ".#.", ".#.", ".#."), "U": ("#.#", "#.#", "#.#", "#.#", "###"),
    "X": ("#.#", "#.#", ".#.", "#.#", "#.#"), "Y": ("#.#", "#.#", ".#.", ".#.", ".#."),
    "0": ("###", "#.#", "#.#", "#.#", "###"), "1": (".#.", "##.", ".#.", ".#.", "###"),
    "2": ("##.", "..#", ".#.", "#..", "###"), "3": ("##.", "..#", ".#.", "..#", "##."),
    "4": ("#.#", "#.#", "###", "..#", "..#"), "5": ("###", "#..", "##.", "..#", "##."),
    "6": (".##", "#..", "###", "#.#", "###"), "7": ("###", "..#", ".#.", ".#.", ".#."),
    "8": ("###", "#.#", "###", "#.#", "###"), "9": ("###", "#.#", "###", "..#", "##."),
    "!": (".#.", ".#.", ".#.", "...", ".#."), "?": ("##.", "..#", ".#.", "...", ".#."),
}


def mix(a, b, t):
    return tuple(max(0, min(255, round(x + (y - x) * t))) for x, y in zip(a[:3], b[:3]))


def text3(surface, text, x, y, color, size=1):
    """*text* in the 3x5 font at (x, y), each dot *size* pixels."""
    for ch in text:
        glyph = FONT3.get(ch.upper())
        if glyph:
            for j, row in enumerate(glyph):
                for i, c in enumerate(row):
                    if c == "#":
                        surface.fill(color, (x + i * size, y + j * size, size, size))
        x += 4 * size


def text3_width(text, size=1):
    return (len(text) * 4 - 1) * size


def upscale(surface, k):
    return pygame.transform.scale(surface, (surface.get_width() * k, surface.get_height() * k)) if k > 1 else surface


def keyed(surface, k=1):
    """*surface* (alpha art) scaled by *k* onto a magenta colour key with RLE:
    no per-pixel alpha left to blend each frame (the Pi's budget)."""
    out = pygame.Surface(surface.get_size())
    out.fill((255, 0, 255))
    mask = pygame.mask.from_surface(surface, 128)
    art = surface.copy()
    out.blit(art, (0, 0))
    hole = mask.to_surface(setcolor=(0, 0, 0, 0), unsetcolor=(255, 0, 255, 255))
    out.blit(hole, (0, 0))
    out = upscale(out, k)
    out.set_colorkey((255, 0, 255), pygame.RLEACCEL)
    return out


def prompt_text():
    """The button that plays, as the input mode names it."""
    mode = runtime_globals.INPUT_MODE
    if mode == runtime_globals.TOUCH_MODE:
        return "TAP"
    if mode == runtime_globals.MOUSE_MODE:
        return "CLICK"
    return "A"


def key_cap(text, down=False, face=PROMPT_FACE, face_down=PROMPT_DOWN):
    """A key cap with *text* (1x, opaque on INK's outline, keyed on magenta)."""
    width = max(15, text3_width(text, 2) + 8)
    height = 14
    out = pygame.Surface((width, height + 1))
    out.fill((255, 0, 255))
    top = 1 if down else 0
    color = face_down if down else face
    if not down:
        out.fill(INK, (1, height, width - 2, 1))
    out.fill(INK, (1, top, width - 2, height))
    out.fill(INK, (0, top + 1, width, height - 2))
    out.fill(color, (1, top + 1, width - 2, height - 2))
    out.fill(mix(color, WHITE, 0.45), (2, top + 1, width - 4, 1))
    out.fill(mix(color, INK, 0.4), (2, top + height - 2, width - 4, 1))
    text3(out, text, (width - text3_width(text, 2)) // 2, top + 2, WHITE, 2)
    out.set_colorkey((255, 0, 255), pygame.RLEACCEL)
    return out


def arrow_picture(value=None):
    """The pin (1x, 9x11, keyed on magenta): cyan while it moves, the
    landed zone's colour after (a value 0 grey)."""
    rows = (
        ".#######.",
        "#hhhhhhh#",
        "#hbbbbbd#",
        "#bbbbbbd#",
        ".#bbbbd#.",
        "..#bbd#..",
        "..#bbd#..",
        "...#d#...",
        "...#d#...",
        "....#....",
        "....#....",
    )
    if value is None:
        light, base, dark = PIN_LIGHT, PIN, PIN_DARK
    else:
        light, base, dark = ZONE_TONES[value]
        light = mix(light, WHITE, 0.35)
    out = pygame.Surface((9, len(rows)))
    out.fill((255, 0, 255))
    colors = {"#": INK, "h": light, "b": base, "d": dark}
    for j, row in enumerate(rows):
        for i, c in enumerate(row):
            if c in colors:
                out.fill(colors[c], (i, j, 1, 1))
    out.set_colorkey((255, 0, 255), pygame.RLEACCEL)
    return out


def _classify_color(pixel):
    """Map a bar pixel to its result value: red 3, yellow 2, blue 1, None."""
    if len(pixel) > 3 and pixel[3] < 200:
        return None
    r, g, b = pixel[0], pixel[1], pixel[2]
    if r > 180 and g > 140 and b < 100:
        return 2  # yellow -> Great
    if r > 180 and g < 110 and b < 110:
        return 3  # red    -> Excellent
    if b > 180 and r < 110:
        return 1  # blue   -> Good
    return None


class XaiBar:
    """XAI bar minigame for the DMX ruleset."""

    def __init__(self, x, y, xai_number, pet, fit_width=None, center_x=None):
        # x is kept for API compatibility; the widget centers itself so the
        # pixel-perfect scaled bar always sits nicely regardless of caller
        # (on *center_x* when given). *fit_width*: the most it may take
        # across (Excite Training: the room left of the pets); the scale is
        # the largest whole one of the bar's true pixels that fits.
        self.xai_number = xai_number
        self.pet = pet

        #: Screen pixels a bar pixel (the source's 3x3 block)
        self.scale = self.scale_for(fit_width)
        #: The pin's and the effects' pixel: half a bar pixel
        self.unit = max(1, self.scale // 2)

        bar_type = self._bar_type(pet)
        bar_level = self._bar_level(pet)
        self.bar_name = f"XaiBar_{bar_type}_{bar_level}"
        self._last_src_x = None
        self.bar_source = image_load(
            f"assets/{self.bar_name}.png").convert_alpha()

        k = self.scale
        self.width = BAR_W * k
        self.height = BAR_H * k

        if center_x is None:
            self.x = (runtime_globals.SCREEN_WIDTH - self.width) // 2
        else:
            self.x = int(center_x) - self.width // 2
        self.y = y

        # What each bar pixel column draws: the zone value, or None (the frame)
        self._columns = self._read_columns()
        self.bar_sprite, self._bar_lit = self._bar_pictures()

        # The pin, a picture a result
        u = self.unit
        self.arrow_sprites = {key: upscale(arrow_picture(key), u) for key in (None, 0, 1, 2, 3)}
        for pic in self.arrow_sprites.values():
            pic.set_colorkey((255, 0, 255), pygame.RLEACCEL)
        self.arrow_sprite = self.arrow_sprites.get(None)
        arrow_h = self.arrow_sprite.get_height()

        # Arrow rides just above the bar
        self.arrow_y = self.y - PIN_GAP * k - arrow_h

        # The arrow CENTER travels within the bar minus the 2px source margin
        # (the same fraction of the bar as ever)
        margin = BAR_MARGIN_SRC * self.width / BAR_SRC_W
        self.arrow_min_cx = self.x + margin
        self.arrow_max_cx = self.x + self.width - margin

        self.arrow_cx = float(self.arrow_min_cx)
        self.arrow_dir = 1
        self.arrow_animating = False
        self.stopped = False
        self.selected_strength = None
        self.result_color = None
        self._stop_tick = None
        self._last_update_ms = None
        self._drawn_cx = None

        #: The prompt under the bar (the button that plays)
        self.show_prompt = True
        self._prompts = {}
        # Effects (their own clock and random numbers)
        self._rng = random.Random(7)
        self._fx_last = pygame.time.get_ticks()
        self._tick = 0
        self._stop_step = None
        self._sparks = []
        self._segment = None

    @staticmethod
    def scale_for(fit_width=None):
        """The bar's whole scale (screen pixels a bar pixel): about the old
        148/240 footprint of the screen's short side (a wide screen does not
        blow it up), no wider than *fit_width*."""
        short = min(runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT)
        target_w = short * (REFERENCE_WIDTH / 240.0)
        scale = max(1, round(target_w / BAR_W))
        if fit_width:
            scale = max(1, min(scale, int(fit_width) // BAR_W))
        return scale

    # ------------------------------------------------------------------
    # Bar selection
    # ------------------------------------------------------------------

    @staticmethod
    def _bar_type(pet):
        """The column pattern, which is the attribute.

        Free shares Data's rather than Vaccine's -- read off the device on a
        Free Yarmon and a Data Herissmon, both type 2, against a Vaccine
        Varudurumon's 1 and a Virus Agumon X's 3.
        """
        attr = getattr(pet, "attribute", "") if pet else ""
        if attr == "Va":
            return 1
        if attr == "Vi":
            return 3
        return 2  # Da, and "" (Free) with it

    @staticmethod
    def _bar_level(pet):
        """Which of the three bar arts this pet plays.

        Devices that level their Digimon scale the bar off the level and the
        rest off effort, and `battle_utils.pet_tier_index` is where that
        decision lives -- Count Match Z widens on the same ladder, so a copy
        here would be a second place for the two to disagree.
        """
        from battle.sim.battle_utils import pet_tier_index
        return pet_tier_index(pet)

    # ------------------------------------------------------------------
    # Game flow
    # ------------------------------------------------------------------

    def start(self):
        self.arrow_animating = True
        self.stopped = False
        self.arrow_dir = 1
        self.arrow_cx = float(self.arrow_min_cx)
        self.selected_strength = None
        self.result_color = None
        self.arrow_sprite = self.arrow_sprites.get(None)
        self._stop_tick = None
        self._last_update_ms = None
        self._drawn_cx = None
        self._stop_step = None
        self._segment = None

    def stop(self):
        """Freeze the arrow, read the color under it, recolor the arrow."""
        if self.stopped:
            return
        self.arrow_animating = False
        self.stopped = True
        self._stop_tick = pygame.time.get_ticks()
        self._last_update_ms = None
        # Use the last-rendered position so the result matches what the
        # player actually saw, regardless of update/draw ordering.
        if self._drawn_cx is not None:
            self.arrow_cx = self._drawn_cx

        self.result_color = self._sample_color_at(self.arrow_cx)
        self.selected_strength = self.result_color or 0
        colored = self.arrow_sprites.get(self.selected_strength)
        if colored is not None:
            self.arrow_sprite = colored

        runtime_globals.game_console.log(
            f"[XaiBar] stopped on {QUALITY[self.selected_strength]} "
            f"({self.selected_strength}) -- bar {self.bar_name}, "
            f"arrow at {self.arrow_cx:.1f}, source px {self._last_src_x}")
        self._on_stop()

    def is_finished(self):
        """True once the post-stop hold (0.5s) has elapsed."""
        return (self.stopped and self._stop_tick is not None
                and pygame.time.get_ticks() - self._stop_tick >= STOP_HOLD_MS)

    def _sample_color_at(self, center_x):
        """Classify the bar color under the arrow center.

        Samples the SOURCE sprite column (the bar on screen is the source at
        a whole scale of its 3x3 blocks, so the column under the pin is the
        column sampled), scanning bottom-up so bottom-anchored color zones
        are found even when they don't span the full bar height.
        """
        src_x = int((center_x - self.x) * BAR_SRC_W / self.width)
        src_x = max(0, min(BAR_SRC_W - 1, src_x))
        self._last_src_x = src_x
        for src_y in range(BAR_SRC_H - 1 - BAR_MARGIN_SRC, BAR_MARGIN_SRC - 1, -1):
            value = _classify_color(self.bar_source.get_at((src_x, src_y)))
            if value is not None:
                return value
        return None

    def update(self):
        self._advance()
        if not self.arrow_animating:
            return
        # Real delta-time movement, same speed rule as the old bar:
        # lower XAI numbers move faster.
        now = pygame.time.get_ticks()
        if self._last_update_ms is None:
            self._last_update_ms = now
        dt_ms = min(100, max(1, now - self._last_update_ms))
        self._last_update_ms = now

        # Expressed as how long the arrow takes to cross the bar rather than a
        # pixel rate, so it plays the same at any resolution. A low XAI is the
        # hard roll and still sweeps fastest; the old rate left the easy end
        # taking about five seconds per pass, which just felt stalled.
        travel = max(1.0, float(self.arrow_max_cx - self.arrow_min_cx))
        crossing_s = 0.55 + (max(1, min(7, self.xai_number)) - 1) * 0.15
        speed_pps = travel / crossing_s
        self.arrow_cx += self.arrow_dir * speed_pps * dt_ms / 1000.0

        if self.arrow_cx <= self.arrow_min_cx:
            self.arrow_cx = float(self.arrow_min_cx)
            self.arrow_dir = 1
        elif self.arrow_cx >= self.arrow_max_cx:
            self.arrow_cx = float(self.arrow_max_cx)
            self.arrow_dir = -1

    def get_result(self):
        """Result value (0-3): red=3, yellow=2, blue=1, no color=0."""
        return self.selected_strength if self.selected_strength is not None else 0

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, _ = event
        if event_type in ("A", "LCLICK") and self.arrow_animating:
            self.stop()
            return True
        return False

    # ------------------------------------------------------------------
    # The pictures (made once)
    # ------------------------------------------------------------------

    def _source_pixel(self, bx, by):
        """The source's colour at bar pixel (bx, by): the middle of its block."""
        return self.bar_source.get_at((bx * SRC_BLOCK + 1, by * SRC_BLOCK + 1))

    def _read_columns(self):
        """Each bar pixel column's zone (0-3), or None where the frame is:
        the same classification the result uses, plus the grey of Bad."""
        mid = BAR_H // 2
        columns = []
        for bx in range(BAR_W):
            pixel = self._source_pixel(bx, mid)
            value = _classify_color(pixel)
            if value is None:
                bright = pixel[3] >= 200 and max(pixel[0], pixel[1], pixel[2]) > 90
                value = 0 if bright else None
            columns.append(value)
        return columns

    def _bar_pictures(self):
        """The original bar at its true 1x, its zones in their tones, scaled;
        and the same with the zones lit (a landed zone)."""
        pictures = []
        for lit in (False, True):
            art = pygame.Surface((BAR_W, BAR_H))
            art.fill((255, 0, 255))
            for by in range(BAR_H):
                for bx in range(BAR_W):
                    pixel = self._source_pixel(bx, by)
                    if pixel[3] < 200:
                        continue                                # the rounded corners
                    value = self._columns[bx]
                    inner = 0 < by < BAR_H - 1
                    if value is None or not inner:
                        art.fill(INK, (bx, by, 1, 1))           # the frame
                        continue
                    light, base, deep = ZONE_TONES[value]
                    color = light if by == 1 else deep if by == BAR_H - 2 else base
                    if lit:
                        color = mix(color, WHITE, 0.45)
                    art.fill(color, (bx, by, 1, 1))
            picture = upscale(art, self.scale)
            picture.set_colorkey((255, 0, 255), pygame.RLEACCEL)
            pictures.append(picture)
        return pictures[0], pictures[1]

    def _prompt(self, down):
        key = (prompt_text(), down)
        if key not in self._prompts:
            pic = upscale(key_cap(key[0], down), max(1, int(runtime_globals.UI_SCALE)))
            pic.set_colorkey((255, 0, 255), pygame.RLEACCEL)
            self._prompts[key] = pic
        return self._prompts[key]

    # ------------------------------------------------------------------
    # Effects
    # ------------------------------------------------------------------

    def _on_stop(self):
        """The stop's show: the zone landed in, sparks of its colour."""
        self._advance()
        self._stop_step = self._tick
        k = self.scale
        bx = max(0, min(BAR_W - 1, int((self.arrow_cx - self.x) / k)))
        value = self.selected_strength or 0
        # The run of columns drawn as the zone the arrow is over
        drawn = self._columns[bx]
        a = b = bx
        if drawn is not None:
            while a > 0 and self._columns[a - 1] == drawn:
                a -= 1
            while b + 1 < BAR_W and self._columns[b + 1] == drawn:
                b += 1
            self._segment = (a, b, drawn)
        if not flashy():
            return                                          # no particles
        count = (10, 8, 10, 16)[value]
        color = ZONE_TONES[value][0]
        # Sparks in the pin's pixels (half a bar pixel), from the bar's top
        per = k / self.unit
        x0 = (self.arrow_cx - self.x) / self.unit
        for n in range(count):
            vx = self._rng.uniform(-2.2, 2.2)
            vy = self._rng.uniform(-3.0, -0.8) if value else self._rng.uniform(-1.0, 0.2)
            life = self._rng.randint(6, 12)
            self._sparks.append([x0, per * 0.5, vx, vy, life, WHITE if n % 3 == 0 else color])

    def _advance(self):
        now = pygame.time.get_ticks()
        steps = (now - self._fx_last) // STEP_MS
        if steps <= 0:
            return
        self._fx_last += steps * STEP_MS
        for _ in range(min(steps, 6)):
            self._tick += 1
            for spark in self._sparks:
                spark[0] += spark[2]
                spark[1] += spark[3]
                spark[3] += 0.35
                spark[4] -= 1
            self._sparks = [s for s in self._sparks if s[4] > 0]

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def draw(self, surface):
        self._advance()
        k, u = self.scale, self.unit
        fx = flashy()
        since = None if self._stop_step is None or not fx else self._tick - self._stop_step
        shake = 0
        if since is not None and since < 6 and (self.selected_strength or 0) == 0:
            shake = u if (since // 2) % 2 else -u              # a miss shudders
        ox, oy = self.x + shake, self.y
        surface.blit(self.bar_sprite, (ox, oy))

        if self.arrow_animating or self.stopped:
            cx = self.arrow_cx
            self._drawn_cx = self.arrow_cx
        else:
            cx = (self.arrow_min_cx + self.arrow_max_cx) / 2

        if self._segment is not None and since is not None:
            # The zone landed in, lit for the hold (steady: no blinking)
            a, b, _value = self._segment
            surface.blit(self._bar_lit, (ox + a * k, oy + k),
                         (a * k, k, (b - a + 1) * k, (BAR_H - 2) * k))

        if self.arrow_sprite:
            arrow_x = int(cx) - self.arrow_sprite.get_width() // 2
            drop = 0
            if since is not None:
                drop = (2 * u if since < 3 else u)            # stamped down
            surface.blit(self.arrow_sprite, (arrow_x + shake, self.arrow_y + drop))

        for x, y, _vx, _vy, life, color in (self._sparks if fx else ()):
            size = 2 * u if life > 5 else u
            surface.fill(color, (self.x + int(x * u), oy + int(y * u), size, size))

        if self.show_prompt:
            pic = self._prompt(self.stopped)
            surface.blit(pic, (self.x + self.width // 2 - pic.get_width() // 2,
                               self.y + self.height + PROMPT_GAP * k))
