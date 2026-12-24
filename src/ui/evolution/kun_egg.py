"""
The `_kun` devices' evolution: the egg of light (the DinoKun; owner,
2026-12-18: "the evolution animation, its very anticlimactic compared to the
digimon ones, make a new animation more in line with the others with 2
variations for the angel/demon"; "it should be applied to all including the
egg hatch")
=========================================================================

The DinoKun is an egg-and-dinosaur toy, so every form change is a little
hatching: the pet is wrapped in an egg of light that rocks, cracks and
bursts on the new form. It keeps the Digimon cutscene's weight and order
(the screen breaking away in blocks, a call, a charge, the climax on a bar
line of the music, the reveal, the name card, blocks closing) in the toy's
own idiom: a dusk sky over soft hills instead of the digital void, the
LCD's dots (solid squares of the pet's dot size) instead of DigiCode, an
egg drawn on the pet's own dot grid instead of the wireframe. Its music is
the module's own (utilities/DINOKUN/tools/build_music.py, 2026-12-19).

    enter   0.35  the game screen breaks into blocks (the Digimon ones')
    focus         the pet alone under the dusk sky, in its own colour;
                  egg-shaped rings pulse out round it
    gather        dots of light drift in and land on it; it glows in pulses
                  (0.45 s a state down to 0.25 s, never faster)
    shell         an egg closes round it: its outline rises from the bottom
                  on both sides, then the shell fills it up from below
    rock          the egg wobbles, then rocks wider, and brightens (a lean
                  on its dot grid, as a sprite would)
    crack         a crack zigzags across it and runs down; light leaks out
                  in beams behind it
    burst         (on a bar line: 4.25 s, the endings 7.25 s) the cap flies
                  off, the halves fall apart, chips and dots fly, a ring
                  races out; the new form stands in light
    fill          its colours come in a row of dots at a time, from the top
    name          it cheers (happy and idle, half a second each) in front of
                  a slow sunburst; the name card
    exit    0.35  blocks close in to black

The endings are told apart from it, and from each other, from their first
frame (owner, 2026-12-19: "didnt see much difference between animations,
you can choose"):

    the Angel's   light comes DOWN: a bright dawn; a pillar of light
                  lowers onto the pet as it opens; gold halos come down
                  onto its head one after another (the rings' place);
                  feathers fall from the start; the shell pours down from
                  the top; the egg rises into the light (rise) with a halo;
                  the shell's pieces float up; the Angel floats down as it
                  fills; "Holy Evolution"
    the Demon's   the dark comes UP: the sky darkens band by band from the
                  start; the floor splits open under the pet, glowing;
                  thorned rings close IN on it (the rings' place); it
                  shakes, angry; the dots rise out of the split; smoke and
                  two eyes in the dark egg (gloom); the pieces drop into the
                  split; the Demon fills from the bottom, rising out of the
                  dark; "Dark Evolution"

The hatching is the device's own burst in the dark where the module has its
drawings (ui.evolution.kun_burst: the DinoKun since 2026-12-19). Without
them it is this show with the real egg: its own idle frames, then its dots leaning, the crack over them, its hatching
frame (the `_kun` frame 4) as the lid lifts, and its own dots flying apart.

Variants (`EvolutionShow.style` for kind "kun"; cutscene.KUN_BEATS): "" an
ordinary evolution, "angel" and "demon" the endings (a route's `cutscene`
"holy", or "demon"/"dark": cutscene.KUN_STYLES), "hatch" the hatching with
the real egg.

Flash safety (the owner's rules): no white-out and nothing white or red
bigger than a quarter of the screen (the egg is a light tint of the scene's
colour, the beams thin); nothing alternates faster than 0.2 s a state (the
pulse slows to 0.25 s; the rocking is movement, a lean held 0.125 s at least);
no checkered pattern and no LCD window: it plays full screen.

Pi Zero 2W: every picture (the forms, the egg in its leans and glows, its
pieces, the name card) is made once per layout, colour-keyed RLE; a frame is
fills, a few polygons and circles, and a handful of keyed blits. Nothing is
blended per frame and no pixel is touched in Python per frame.
"""
import colorsys
import math
import random
from types import SimpleNamespace

import pygame

from ui.evolution.cutscene import NAME_TYPING
from ui.evolution.hero import display_format
from ui.evolution.layers import (
    BLACK, GOLD, WHITE, Banner, BlockWipe, Palette, Sparkles, Starburst, clamp01, ease_in, ease_out, mix,
)

#: The variants (cutscene.KUN_BEATS)
VARIANTS = ("", "angel", "demon", "hatch")
#: The scene's colour when the new form has none of its own (the blobs are
#: white): a night blue no line has (2026-12-20; it was the sage of the
#: module's background, and the owner: "the green gives an lcd look which we
#: want to avoid").
KUN_THEME = (124, 132, 236)
#: The hues (0-1) that read as a green LCD when a whole scene is in them: the
#: Triceratops line's teal is one, the Brontosaurus line's blue is not.
GREENS = (0.2, 0.53)
#: The colours the endings lean to: the Angel's gold, the Demon's violet;
#: the Angel's dawn sky, a morning blue over a gold horizon.
ANGEL = GOLD
DEMON = (150, 50, 210)
DAWN = ((64, 92, 168), (246, 196, 140))
#: The Angel's halos and the Demon's thorned rings: seconds one lives (one
#: starts every RING_EVERY), and the thorns' depth (a share of the radius).
HALO_LIFE = 1.2
THORN_LIFE = 1.2
THORN_DEPTH = 0.16
#: The Demon shaking in the call: seconds a side (movement, never a blink).
SHAKE = 0.25
#: The shell's pieces' gravity in the endings: the Angel's float up, the
#: Demon's drop into the split floor.
ANGEL_GRAVITY = -0.3
DEMON_GRAVITY = 1.4
#: The Demon's eyes in its egg.
EYES = (250, 220, 60)
#: The Angel's feathers.
FEATHERS = ((255, 250, 240), (255, 190, 220))
#: How much wider the egg is below its middle than above.
EGG_BULGE = 0.18
#: Dots of shell round the forms inside it: (sides, top), and under them.
EGG_MARGIN = (2, 2)
EGG_UNDER = 1
#: The egg's height for its width, at least.
EGG_TALL = 1.1
#: Shares of the screen's short side: a form at most (the Digimon ones'
#: 0.36), the egg at most.
FORM_SHARE = 0.36
EGG_SHARE = 0.5
#: Seconds a cheering frame shows (the game's half second).
CHEER = 0.5
#: Dots the egg's top row moves when it leans: its pictures (LEANS), and the
#: rocking: a wobble, then a wider rock, (lean, seconds) in turn, stretched
#: to the beat (the 1.2 s of an evolution's holds a lean at least 0.125 s:
#: movement, never a blink).
LEANS = (-2, -1, 0, 1, 2)
ROCK = ((1, 0.16), (0, 0.14), (-1, 0.14), (0, 0.14), (1, 0.13), (2, 0.13), (0, 0.13), (-2, 0.13), (0, 0.13))
#: Share of the rock after which the egg glows brighter (the wider rock)
ROCK_GLOW = 0.47
#: The gather's pulse: seconds of each state in turn (it lights up and back),
#: never under 0.25 s.
PULSE = (0.45, 0.4, 0.35, 0.3, 0.25)
#: Seconds between the egg rings, and how long one grows.
RING_EVERY = 0.45
RING_LIFE = 1.6
#: The burst: the pieces' gravity and speeds (screen pixels at 240 a second).
GRAVITY = 520
#: The crack's row, a share of the egg's height from its top.
CRACK_ROW = 0.42
#: The beams of light leaking from the crack, and the Angel's from above.
BEAMS = 7
SKY_BEAMS = 5
#: Bands of the sky, from the top down to the floor.
SKY_BANDS = 8


def _egg_inside(w, h):
    """The dots inside an egg *w* x *h* dots (narrow end up)."""
    inside = set()
    for y in range(h):
        v = (y + 0.5) / h * 2 - 1
        for x in range(w):
            u = (x + 0.5) / w * 2 - 1
            if (u / (1 + EGG_BULGE * v) * 0.985) ** 2 + v * v <= 1.0:
                inside.add((x, y))
    return inside


def egg_tones(w, h):
    """The egg of light on a *w* x *h* dot grid: {(x, y): tone}, a tone of
    "rim" (its outline), "light" (the shine, top left), "shade" (bottom
    right), "spot" (a dinosaur egg's spots) or "shell"."""
    inside = _egg_inside(w, h)
    spots = ((0.38, -0.12), (-0.36, 0.3), (0.12, 0.56), (-0.08, -0.48))
    tones = {}
    for x, y in inside:
        u, v = (x + 0.5) / w * 2 - 1, (y + 0.5) / h * 2 - 1
        if any((x + dx, y + dy) not in inside for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            tones[(x, y)] = "rim"
        elif (u + 0.36) ** 2 + (v + 0.46) ** 2 < 0.045:
            tones[(x, y)] = "light"
        elif any((u - su) ** 2 + (v - sv) ** 2 < 0.018 for su, sv in spots):
            tones[(x, y)] = "spot"
        elif 0.6 * u + 0.8 * v > 0.55:
            tones[(x, y)] = "shade"
        else:
            tones[(x, y)] = "shell"
    return tones


def egg_outline(steps=28):
    """The egg's outline as points round a unit egg (x -1..1, y -1..1, top
    first): the egg rings."""
    points = []
    for i in range(steps):
        t = 2 * math.pi * i / steps
        v = -math.cos(t)
        points.append((math.sin(t) * (1 + EGG_BULGE * v) / 1.015, v))
    return points


def _key_for(colours):
    key = (255, 0, 254)
    while key in colours:
        key = (key[0], (key[1] + 1) % 256, key[2])
    return key


def paint(dots, grid, scale, shift=None, pad=0):
    """*dots* ({(x, y): rgb}) on *grid*, *scale* screen pixels a dot, each
    row moved *shift(y)* dots right, in a picture *pad* dots wider on each
    side: colour-keyed RLE."""
    gw, gh = grid
    key = _key_for(set(dots.values()))
    small = display_format(pygame.Surface((gw + 2 * pad, gh)))
    small.fill(key)
    for (x, y), rgb in dots.items():
        small.set_at((x + pad + (shift(y) if shift else 0), y), rgb)
    picture = pygame.transform.scale(small, ((gw + 2 * pad) * scale, gh * scale))
    picture.set_colorkey(key, pygame.RLEACCEL)
    return picture


def own_colour(hero):
    """The form's own colour (HeroSprite.own_colour), or KUN_THEME
    for a form with none (the blobs and the egg are white)."""
    return hero.own_colour() or KUN_THEME


def sky_of(theme):
    """The colour of the scene round an egg of *theme*: the same one, but
    KUN_THEME for a green (no green scenes: GREENS); the egg and its light
    keep the form's own."""
    hue, _light, _sat = colorsys.rgb_to_hls(*(c / 255 for c in theme))
    return KUN_THEME if GREENS[0] <= hue <= GREENS[1] else theme


class KunEgg:
    """The egg of light for one `EvolutionCutscene` (kind "kun"): made when
    its storyboard is laid out (`restart`), drawn by its `draw`."""

    def __init__(self, cut):
        show = cut.show
        self.variant = show.style if show.style in VARIANTS else ""
        self.hatch = self.variant == "hatch"
        self.angel, self.demon = self.variant == "angel", self.variant == "demon"
        theme = own_colour(cut.new)
        if self.angel:
            # Gold, whatever the form's own (Angekun's outline brown
            # outweighs its yellow)
            theme = mix(theme, ANGEL, 0.75)
        elif self.demon:
            theme = mix(theme, DEMON, 0.5)
        self.theme, self.sky = theme, sky_of(theme)
        self.palette = Palette(theme)
        self.starts, self.lengths = cut.starts, cut.lengths
        self.label, self.name = cut.board.label, show.to_name
        self.old, self.new = cut.old, cut.new
        #: The forms' moods: the old one's in the call, the new one's on the
        #: card (MOOD_FRAMES: 2 happy, 3 angry; None idle).
        self.mood_old = 3 if self.demon else 2 if self.angel else None
        self.mood_new = 3 if self.demon else 2
        self.seed = cut.seed
        self._size = None
        #: What the last draw put on screen: [(what, detail)] (tests)
        self.shown = []

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    @staticmethod
    def _drawn(hero):
        """The box of *hero*'s drawn dots, as (left, right, top, bottom) in
        dots from its grid's bottom middle."""
        dots = hero.pixels[0] or {(0, 0): None}
        gw, gh = hero.grid
        xs, ys = [x for x, _y in dots], [y for _x, y in dots]
        return min(xs) - gw / 2, max(xs) + 1 - gw / 2, min(ys) - gh, max(ys) + 1 - gh

    def _layout(self, size):
        w, h = size
        self._size = size
        short = min(w, h)
        unit = short / 240.0
        self.unit, self.line = unit, max(1, int(round(unit)))
        rng = random.Random(self.seed)
        old, new = self.old, self.new
        theme, sky, P = self.theme, self.sky, self.palette

        # The egg on the forms' dot grid: the real egg for a hatching, else
        # one of light round both forms (the old one goes in, the new one
        # comes out).
        if self.hatch:
            egg_grid = old.grid
            egg_box = None
        else:
            boxes = [self._drawn(hero) for hero in (old, new)]
            left = min(b[0] for b in boxes) - EGG_MARGIN[0]
            right = max(b[1] for b in boxes) + EGG_MARGIN[0]
            top = min(b[2] for b in boxes) - EGG_MARGIN[1]
            ew = int(math.ceil(right - left))
            eh = max(int(math.ceil(EGG_UNDER - top)), int(math.ceil(ew * EGG_TALL)))
            egg_grid, egg_box = (ew, eh), ((left + right) / 2, EGG_UNDER)
        grid = max(max(old.grid), max(new.grid))
        scale = max(1, int(round(FORM_SHARE * short / grid)))
        if not self.hatch:
            scale = max(1, min(scale, int(EGG_SHARE * short // egg_grid[1])))
        self.scale = scale
        for hero in (old, new):
            hero.build(scale)
        self.cx, self.floor_y = w // 2, int(h * 0.6)
        self.old_pos = (self.cx - old.size[0] // 2, self.floor_y - old.size[1])
        self.new_pos = (self.cx - new.size[0] // 2, self.floor_y - new.size[1])
        self.new_centre = (self.cx, self.new_pos[1] + new.size[1] // 2)
        self.reach = math.hypot(w, h) / 2 + 2

        # The sky: bands from the top down to the floor, soft hills on the
        # sides, the ground; the Demon's darkens band by band (its second
        # set); the Angel's dawn warmer.
        if self.angel:
            top, low = mix(DAWN[0], theme, 0.12), mix(DAWN[1], theme, 0.15)
        elif self.demon:
            top, low = mix(theme, BLACK, 0.88), mix(theme, BLACK, 0.64)
        else:
            top, low = mix(sky, BLACK, 0.84), mix(sky, BLACK, 0.55)
        band_h = -(-self.floor_y // SKY_BANDS)
        self.bands = [(i * band_h, band_h, mix(top, low, (i / (SKY_BANDS - 1)) ** 1.4))
                      for i in range(SKY_BANDS)]
        self.dark_bands = [mix(colour, BLACK, 0.55) for _y, _h, colour in self.bands]
        self.hill = mix(sky, BLACK, 0.74)
        self.hills = [(int(0.1 * w), self.floor_y + int(0.06 * h), int(0.24 * w)),
                      (int(0.9 * w), self.floor_y + int(0.08 * h), int(0.22 * w))]
        self.ground = mix(sky, BLACK, 0.8)
        self.ground_line = mix(sky, BLACK, 0.5)
        self.floaters = [(rng.uniform(0, w), rng.random(), unit * rng.uniform(8, 22), rng.uniform(0, 6.3),
                          max(self.line, int(scale * rng.choice((0.75, 1, 1)))))
                         for _ in range(14)]
        self.floater = mix(sky, BLACK, 0.42 if not self.demon else 0.6)

        # The egg's pictures
        self._build_egg(egg_grid, egg_box, rng)

        # The egg rings: its outline, from the egg's middle
        self.ring_points = egg_outline()
        self.ring_colours = [mix(P.light, low, 0.85 * i / 5) for i in range(6)]

        # The Angel's call: the pillar of light lowering onto the pet (a
        # light core in a softer column, no wider than the egg) and the
        # halos coming down onto its head, gold fading into the sky
        self.halo = mix(GOLD, WHITE, 0.35)
        self.pillar = (mix(low, P.light, 0.35), mix(low, P.light, 0.7))
        self.halo_colours = [mix(self.halo, low, 0.8 * i / 5) for i in range(6)]
        # The Demon's: thorned rings closing in (brighter as they close) and
        # the split floor under it, a jagged dark gap with a glowing seam
        self.thorn_points = [(px * (1 - THORN_DEPTH * (i % 2)), py * (1 - THORN_DEPTH * (i % 2)))
                             for i, (px, py) in enumerate(egg_outline(32))]
        self.thorn_colours = [mix(P.light, top, 0.85 * (5 - i) / 5) for i in range(6)]
        span, steps = 0.42 * w, 14
        self.split_y = self.floor_y + max(2 * self.line, int(0.03 * h))
        self.split = [(self.cx - span + 2 * span * i / steps, rng.uniform(-1, 1) * 2.5 * unit,
                       math.sin(math.pi * i / steps) * rng.uniform(0.7, 1.0)) for i in range(steps + 1)]
        # (the gap, its seam, the glow round it)
        self.split_colours = (mix(theme, BLACK, 0.92), mix(theme, WHITE, 0.35), mix(theme, BLACK, 0.35))

        # The gather: dots of light (of the pet's dot size) drifting in to a
        # dot of the old form; the Angel's from above, the Demon's out of
        # the split floor.
        cells = [(x, y) for (x, y) in old.pixels[0]] or [(0, 0)]
        self.motes = []
        for i in range(26):
            if self.angel:
                angle = -math.pi / 2 + rng.uniform(-0.9, 0.9)
            else:
                angle = rng.uniform(0, 2 * math.pi)
            x, y = rng.choice(cells)
            target = (self.old_pos[0] + x * scale, self.old_pos[1] + y * scale)
            far = 0.75 * max(w, h)
            start = (target[0] + math.cos(angle) * far, target[1] + math.sin(angle) * far)
            if self.demon:
                start = (self.cx + rng.uniform(-0.8, 0.8) * span, self.split_y)
            colour = (mix(theme, BLACK, 0.35) if i % 3 else mix(theme, WHITE, 0.25)) if self.demon else (
                P.light if i % 3 else mix(theme, WHITE, 0.75))
            self.motes.append((start, target, 0.15 + 0.55 * i / 25 + rng.uniform(0, 0.08), colour))

        # The gather's glow, and the new form's silhouette in the burst
        self.glow = mix(theme, WHITE, 0.4) if self.demon else mix(theme, WHITE, 0.6)
        self.dim = mix(theme, BLACK, 0.45)

        # The Angel's feathers; the Demon's smoke
        self.feathers = [(rng.uniform(0, w), rng.random(), unit * rng.uniform(22, 36), rng.uniform(0, 6.3),
                          FEATHERS[i % 2]) for i in range(10)] if self.angel else []
        span = max(self.egg_size[0], old.size[0]) * 0.8
        self.puffs = [(self.cx + rng.uniform(-1, 1) * span, rng.random(), rng.uniform(0.8, 1.3))
                      for _ in range(9)] if self.demon else []
        self.smoke = (mix(theme, BLACK, 0.82), mix(theme, BLACK, 0.6))

        # The burst's confetti: dots flying out from the egg's middle
        ex, ey = self.egg_centre
        self.confetti = []
        for i in range(20):
            angle = rng.uniform(0, 2 * math.pi)
            speed = unit * rng.uniform(70, 150)
            colour = ((P.light, mix(theme, BLACK, 0.5), EYES)[i % 3] if self.demon else
                      FEATHERS[i % 2] if self.angel and i % 3 == 0 else
                      (P.light, theme, mix(theme, WHITE, 0.8))[i % 3])
            self.confetti.append((math.cos(angle) * speed, math.sin(angle) * speed,
                                  max(self.line, int(unit * rng.uniform(2, 3.5))), colour))

        # The reveal: a slow sunburst behind the new form in the sky's
        # shades, sparkles, the name card
        shades = SimpleNamespace(deep=mix(mix(low, top, 0.2), sky, 0.12), void=mix(low, top, 0.55))
        self.sunburst = Starburst(self.new_centre, 0.8 * max(w, h), shades)
        self.sparkles = Sparkles(8, rng)
        banner_top = self.floor_y + int(0.07 * h)
        card = P if sky == theme else Palette(sky)
        self.banner = Banner(w, banner_top, unit, card, self.label, self.name)
        if banner_top + self.banner.height > h:
            self.banner = Banner(w, max(0, h - self.banner.height), unit, card, self.label, self.name)
        self.wipe = BlockWipe(size, unit, self.egg_centre, rng)
        self._snapshot = None

    def _build_egg(self, grid, box, rng):
        """The egg's pictures (its leans and, for the egg of light, its three
        glows), its crack and the pieces it bursts into."""
        gw, gh = grid
        scale, theme = self.scale, self.theme
        if self.hatch:
            colours = [dict(self.old.pixels[0])]
            # The crack in the egg's darkest colour (its outline)
            self.crack_colour = min(colours[0].values(), key=sum) if colours[0] else BLACK
            left = self.old_pos[0]
            bottom = self.floor_y
        else:
            tones = egg_tones(gw, gh)
            colours = []
            for glow in range(3):
                g = glow / 2
                if self.demon:
                    tone = {"rim": mix(theme, WHITE, 0.2 + 0.25 * g), "light": mix(theme, BLACK, 0.3),
                            "shell": mix(theme, BLACK, 0.62 - 0.1 * g), "shade": mix(theme, BLACK, 0.76),
                            "spot": mix(theme, BLACK, 0.86)}
                else:
                    tone = {"rim": mix(theme, BLACK, 0.5), "light": mix(theme, WHITE, 0.88),
                            "shell": mix(theme, WHITE, 0.5 + 0.18 * g), "shade": mix(theme, WHITE, 0.28 + 0.16 * g),
                            "spot": mix(theme, WHITE, 0.12 + 0.14 * g)}
                colours.append({pos: tone[t] for pos, t in tones.items()})
            self.crack_colour = mix(theme, WHITE, 0.7) if self.demon else mix(theme, BLACK, 0.55)
            centre_x, under = box
            left = self.cx + int(round((centre_x - gw / 2) * scale))
            bottom = self.floor_y + under * scale
        self.egg_grid = grid
        self.egg_pos = (left, bottom - gh * scale)
        self.egg_size = (gw * scale, gh * scale)
        self.egg_centre = (left + gw * scale // 2, bottom - gh * scale // 2)
        pad = max(abs(lean) for lean in LEANS)

        def shift_for(lean):
            return lambda y: int(round(lean * (1 - y / max(1, gh - 1))))

        # Leans by glow: {(lean, glow): picture}, those the beats show: the
        # rocking leans at glows 0 and 1, the crack's upright egg at glow 2;
        # the hatching egg has its own colours only
        wanted = [(lean, glow) for glow in range(min(2, len(colours))) for lean in LEANS]
        if len(colours) > 2:
            wanted.append((0, 2))
        self.eggs = {(lean, glow): paint(colours[glow], grid, scale, shift_for(lean), pad)
                     for lean, glow in wanted}
        self.pad = pad * scale
        # The shell's outline alone (it rises round the old form)
        rims = {pos: rgb for pos, rgb in colours[0].items()
                if any((pos[0] + dx, pos[1] + dy) not in colours[0] for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))}
        self.rim = paint(rims, grid, scale)

        # The crack: a zigzag across the egg at CRACK_ROW, right to left,
        # then down from its middle (where the halves part)
        dots = colours[-1]
        xs = sorted({x for x, _y in dots})
        ys = sorted({y for _x, y in dots})
        top, low = (ys[0], ys[-1]) if ys else (0, gh - 1)
        row = top + int(round((low - top) * CRACK_ROW))
        middle = (xs[0] + xs[-1]) // 2 if xs else gw // 2
        # A jagged line, each dot touching the next by a side (a staircase,
        # never dots touching at corners only: no checkered look)
        across = self._path([(x, row + (0, -1, -1, 0, 1, 1)[x % 6]) for x in reversed(xs)], dots)
        start = max((y for x, y in across if x == middle), default=row) + 1
        end = top + int(round((low - top) * 0.78))
        down = self._path([(middle + (0, 0, 1, 1)[(y - start) % 4], y) for y in range(start, end + 1)], dots)
        self.crack = across + down
        self.crack_split = len(across)
        crack_y = {}
        for x, y in across:
            crack_y[x] = min(y, crack_y.get(x, y))

        # The pieces: the cap above the crack, the halves under it (split at
        # the crack down the middle), the crack's dots flying as chips
        cracked = set(self.crack)
        cap, left_half, right_half = {}, {}, {}
        for (x, y), rgb in dots.items():
            if (x, y) in cracked:
                continue
            if y < crack_y.get(x, row):
                cap[(x, y)] = rgb
            elif x <= middle:
                left_half[(x, y)] = rgb
            else:
                right_half[(x, y)] = rgb
        u = self.unit
        # (picture, start velocity x, y: screen pixels a second)
        self.pieces = [(paint(cap, grid, scale), rng.uniform(-60, 60) * u, -260 * u),
                       (paint(left_half, grid, scale), -95 * u, -70 * u),
                       (paint(right_half, grid, scale), 95 * u, -70 * u)]
        ex, ey = self.egg_centre
        self.chips = []
        for x, y in self.crack:
            rect = pygame.Rect(self.egg_pos[0] + x * scale, self.egg_pos[1] + y * scale, scale, scale)
            angle = math.atan2(rect.centery - ey, rect.centerx - ex) + rng.uniform(-0.5, 0.5)
            speed = u * rng.uniform(110, 220)
            self.chips.append((rect, math.cos(angle) * speed, math.sin(angle) * speed - 80 * u,
                               dots.get((x, y), self.crack_colour)))
        # The Demon's eyes: two dots each side of the middle, over the crack
        eye_y = top + int(round((low - top) * 0.3))
        self.eyes = ((middle - 3, eye_y), (middle + 2, eye_y))

    @staticmethod
    def _path(steps, dots):
        """*steps* (dots in order) joined by a side: where one moves both
        ways from the last, a dot at the corner between; only the egg's."""
        path = []
        for x, y in steps:
            if path and path[-1][0] != x and path[-1][1] != y:
                path.append((path[-1][0], y))
            path.append((x, y))
        return [dot for dot in path if dot in dots]

    # ------------------------------------------------------------------
    # Time
    # ------------------------------------------------------------------
    def _since(self, cut, beat):
        """Seconds into *beat* (negative before it; absent: never)."""
        return cut.t - self.starts[beat] if beat in self.starts else -1.0

    def _lift(self, cut):
        """Pixels the Angel's egg has risen: it lifts in the rise, hovers,
        and the Angel floats down in the fill."""
        if not self.angel or "rise" not in self.starts:
            return 0
        top = 0.1 * self._size[1]
        t = cut.t
        if t < self.starts["rise"]:
            return 0
        if t < self.starts["fill"]:
            hover = (math.sin(cut.clock * 2.4) * self.scale
                     if self.starts["rock"] <= t < self.starts["burst"] else 0)
            return int(top * ease_out((t - self.starts["rise"]) / self.lengths["rise"]) + hover)
        return int(top * (1 - ease_in((t - self.starts["fill"]) / self.lengths["fill"])))

    # ------------------------------------------------------------------
    # Pieces
    # ------------------------------------------------------------------
    def _sky(self, surface, cut, burst=0.0):
        """The sky, the hills and the ground; *burst* (0-1) the sunburst
        growing behind the new form, in the sky only."""
        w, h = self._size
        t, clock = cut.t, cut.clock
        dark = 0.0
        if self.demon and "shell" in self.starts and t >= self.starts["focus"]:
            # The Demon's dark rolls in from the top as the call opens, a
            # band at a time, until the shell
            dark = clamp01((t - self.starts["focus"]) / (self.starts["shell"] - self.starts["focus"]))
        for i, (y, tall, colour) in enumerate(self.bands):
            surface.fill(self.dark_bands[i] if dark * SKY_BANDS > i else colour, (0, y, w, tall))
        if burst > 0:
            clip = surface.get_clip()
            surface.set_clip(pygame.Rect(0, 0, w, self.floor_y).clip(clip))
            self.sunburst.draw(surface, clock, burst)
            surface.set_clip(clip)
            self.shown.append(("sunburst", burst))
        if self.angel and "rise" in self.starts and t >= self.starts["rise"]:
            self._sky_beams(surface, clock, ease_out(self._since(cut, "rise") / self.lengths["rise"]))
        if self.angel and t < self.starts.get("burst", 0.0):
            self._pillar(surface, cut)
        for x, phase, speed, sway, side in self.floaters:
            y = self.floor_y - ((phase * self.floor_y + clock * speed) % self.floor_y)
            surface.fill(self.floater, (int(x + 4 * self.unit * math.sin(clock + sway)), int(y), side, side))
        for hx, hy, r in self.hills:
            pygame.draw.circle(surface, self.hill, (hx, hy), r)
        surface.fill(self.ground, (0, self.floor_y, w, h - self.floor_y))
        surface.fill(self.ground_line, (0, self.floor_y, w, 2 * self.line))
        if self.demon:
            self._split(surface, cut)
        self.shown.append(("sky", self.variant))

    def _sky_beams(self, surface, clock, grow):
        """The Angel's light from above: soft beams fanning down to the egg."""
        if grow <= 0:
            return
        colour = mix(self.bands[-1][2], self.palette.light, 0.45)
        spread = 0.45 * self._size[0] * grow
        for i in range(SKY_BEAMS):
            f = (i + 0.5) / SKY_BEAMS - 0.5
            x = self.cx + (f + 0.03 * math.sin(clock * 1.1 + i)) * 2 * spread
            half = spread / SKY_BEAMS * 0.32
            top = self.cx + f * spread * 0.35
            pygame.draw.polygon(surface, colour, ((top - half * 0.3, 0), (top + half * 0.3, 0),
                                                  (x + half, self.floor_y), (x - half, self.floor_y)))
        self.shown.append(("beams", SKY_BEAMS))

    def _rings(self, surface, clock, since, until=None):
        """Egg-shaped rings pulsing out from the egg's middle, from *since*
        (clock seconds) on, none spawned after *until*."""
        if clock <= since:
            return
        ex, ey = self.egg_centre
        ew, eh = self.egg_size
        last = int((clock - since) / RING_EVERY)
        if until is not None:
            last = min(last, int((until - since) / RING_EVERY))
        first = max(0, math.ceil((clock - since - RING_LIFE) / RING_EVERY))
        for k in range(last, first - 1, -1):
            age = (clock - since - k * RING_EVERY) / RING_LIFE
            if not 0 <= age < 1:
                continue
            grow = 0.45 + 1.4 * ease_out(age)
            rx, ry = ew / 2 * grow, eh / 2 * grow
            colour = self.ring_colours[min(len(self.ring_colours) - 1, int(age * len(self.ring_colours)))]
            pygame.draw.polygon(surface, colour, [(ex + px * rx, ey + py * ry) for px, py in self.ring_points],
                                self.line)
            self.shown.append(("ring", k))

    def _pillar(self, surface, cut):
        """The Angel's pillar of light: it lowers from the top onto the pet
        as the call opens (0.6 s), then stands."""
        if "focus" not in self.starts or cut.t < self.starts["focus"]:
            return
        down = ease_out(clamp01(self._since(cut, "focus") / 0.6))
        bottom = int(self.floor_y * down)
        if bottom <= 0:
            return
        ew = self.egg_size[0]
        for colour, share in zip(self.pillar, (0.8, 0.36)):
            low, high = ew * share / 2, ew * share * 0.3
            pygame.draw.polygon(surface, colour, ((self.cx - high, 0), (self.cx + high, 0),
                                                  (self.cx + low, bottom), (self.cx - low, bottom)))
        self.shown.append(("pillar", bottom))

    def _halos(self, surface, clock, since, until=None):
        """The Angel's halos coming down onto the pet's head, one every
        RING_EVERY from *since* (clock seconds), none started after *until*."""
        if clock <= since:
            return
        ew = self.egg_size[0]
        head = self.old_pos[1] - 2 * self.scale
        last = int((clock - since) / RING_EVERY)
        if until is not None:
            last = min(last, int((until - since) / RING_EVERY))
        for k in range(max(0, last - 3), last + 1):
            age = (clock - since - k * RING_EVERY) / HALO_LIFE
            if not 0 <= age < 1:
                continue
            y = 0.04 * self._size[1] + (head - 0.04 * self._size[1]) * ease_out(age)
            rx = ew * (0.5 - 0.26 * ease_out(age))
            ry = max(self.line, rx / 3.5)
            colour = self.halo_colours[min(len(self.halo_colours) - 1, int(age * len(self.halo_colours)))]
            pygame.draw.ellipse(surface, colour, (self.cx - rx, y - ry, 2 * rx, 2 * ry), 2 * self.line)
            self.shown.append(("halo_down", k))

    def _thorns(self, surface, clock, since, until=None):
        """The Demon's thorned rings closing in on the pet, one every
        RING_EVERY from *since*, none started after *until*."""
        if clock <= since:
            return
        ex, ey = self.egg_centre
        ew, eh = self.egg_size
        last = int((clock - since) / RING_EVERY)
        if until is not None:
            last = min(last, int((until - since) / RING_EVERY))
        for k in range(max(0, last - 3), last + 1):
            age = (clock - since - k * RING_EVERY) / THORN_LIFE
            if not 0 <= age < 1:
                continue
            grow = 1.9 - 1.35 * ease_in(age)
            rx, ry = ew / 2 * grow, eh / 2 * grow
            colour = self.thorn_colours[min(len(self.thorn_colours) - 1, int(age * len(self.thorn_colours)))]
            pygame.draw.polygon(surface, colour, [(ex + px * rx, ey + py * ry) for px, py in self.thorn_points],
                                self.line)
            self.shown.append(("thorns", k))

    def _split(self, surface, cut):
        """The Demon's split floor: a jagged gap under the pet opening as the
        call opens (0.6 s), its seam glowing; wider in the gloom."""
        if "focus" not in self.starts or cut.t < self.starts["focus"]:
            return
        wide = ease_out(clamp01(self._since(cut, "focus") / 0.6))
        if "gloom" in self.starts and cut.t >= self.starts["gloom"]:
            wide += 0.6 * ease_out(clamp01(self._since(cut, "gloom") / 0.5))
        y = self.split_y
        for colour, gap in ((self.split_colours[2], (7 * wide + 2.5) * self.unit),
                            (self.split_colours[0], 7 * self.unit * wide)):
            upper = [(x, y + jag - gap * open_) for x, jag, open_ in self.split]
            lower = [(x, y + jag + gap * open_) for x, jag, open_ in reversed(self.split)]
            pygame.draw.polygon(surface, colour, upper + lower)
        if wide > 0.3:
            pygame.draw.lines(surface, self.split_colours[1], False, [(x, y + jag) for x, jag, _o in self.split],
                              2 * self.line)
        self.shown.append(("split", round(wide, 2)))

    def _opening(self, surface, cut, until=None):
        """The call round the pet, by variant: the egg rings pulsing out;
        the Angel's pillar, halos coming down and feathers; the Demon's
        split floor and thorned rings closing in. *until*: the beat after
        which no ring starts."""
        since = cut.clock - self._since(cut, "focus") if "focus" in self.starts else cut.clock
        stop = cut.clock - self._since(cut, until) if until in self.starts else None
        if self.angel:
            # (the pillar is the sky's, from the call to the burst)
            self._feathers(surface, cut.clock)
            self._halos(surface, cut.clock, since, stop)
        elif self.demon:
            # (the split floor is the sky's, from the call on)
            self._thorns(surface, cut.clock, since, stop)
        else:
            self._rings(surface, cut.clock, since, stop)

    def _shake(self, cut):
        """The Demon's shake in the call: a dot to a side, SHAKE s a side."""
        if not self.demon:
            return 0
        return self.scale if int(cut.clock / SHAKE) % 2 else -self.scale

    def _act(self, hero, mood, clock):
        """The form's frame: *mood*'s (MOOD_FRAMES index) and idle frame 0 in
        turn, half a second each, or its idle animation."""
        frames = hero.frames
        if mood is not None and len(frames) > mood:
            return frames[mood] if int(clock / CHEER) % 2 == 0 else frames[0]
        return frames[int(clock / CHEER) % min(2, len(frames))]

    def _old(self, surface, cut, mood=None, shake=0):
        surface.blit(self._act(self.old, mood, cut.clock), (self.old_pos[0] + shake, self.old_pos[1]))
        self.shown.append(("form", self.old.name))
        if shake:
            self.shown.append(("shake", shake))

    def _egg(self, surface, lean=0, glow=0, lift=0, rows=None, upto=None):
        """The egg leaning *lean* dots, its *glow* (0-2), *lift* pixels up;
        *rows*: only its dots from that row down (it fills up); *upto*: only
        those above that row (the Angel's, poured from the top)."""
        picture = self.eggs.get((lean, glow)) or self.eggs[(lean, 0)]
        x, y = self.egg_pos[0] - self.pad, self.egg_pos[1] - lift
        if upto is not None:
            surface.blit(picture, (x, y), (0, 0, picture.get_width(), upto * self.scale))
        elif rows is None:
            surface.blit(picture, (x, y))
        else:
            top = rows * self.scale
            surface.blit(picture, (x, y + top), (0, top, picture.get_width(), picture.get_height() - top))
        self.shown.append(("egg", (lean, glow)))

    def _crack(self, surface, count, lift=0):
        """The first *count* dots of the crack."""
        x0, y0 = self.egg_pos[0], self.egg_pos[1] - lift
        s = self.scale
        for x, y in self.crack[:count]:
            surface.fill(self.crack_colour, (x0 + x * s, y0 + y * s, s, s))
        if count:
            self.shown.append(("crack", count))

    def _eyes(self, surface, lean=0, lift=0):
        """The Demon's eyes in its egg (two dots wide each), leaning with it."""
        s, gh = self.scale, self.egg_grid[1]
        for x, y in self.eyes:
            shift = int(round(lean * (1 - y / max(1, gh - 1))))
            surface.fill(EYES, (self.egg_pos[0] + (x + shift) * s, self.egg_pos[1] - lift + y * s, 2 * s, s))
        self.shown.append(("eyes", 2))

    def _halo(self, surface, centre_x, top, grow):
        if grow <= 0:
            return
        rx = max(self.line * 2, int(0.22 * self.egg_size[0] * grow))
        ry = max(self.line, rx // 3)
        pygame.draw.ellipse(surface, self.halo, (centre_x - rx, top - ry, 2 * rx, 2 * ry), 2 * self.line)
        self.shown.append(("halo", rx))

    def _feathers(self, surface, clock):
        """The Angel's feathers drifting down, swaying (small leaves)."""
        h = self._size[1]
        u = self.unit
        for x, phase, speed, sway, colour in self.feathers:
            y = (phase * h + clock * speed) % (h + 20 * u) - 10 * u
            dx = 9 * u * math.sin(clock * 1.6 + sway)
            lean = math.cos(clock * 1.6 + sway) * 0.6
            fx, fy = x + dx, y
            length, width = 7 * u, 2.5 * u
            ux, uy = math.sin(lean), math.cos(lean)
            pygame.draw.polygon(surface, colour, (
                (fx - ux * length, fy - uy * length), (fx + uy * width, fy - ux * width),
                (fx + ux * length, fy + uy * length), (fx - uy * width, fy + ux * width)))
        if self.feathers:
            self.shown.append(("feathers", len(self.feathers)))

    def _smoke(self, surface, clock, amount):
        """The Demon's smoke rising from the floor round the egg."""
        if amount <= 0:
            return
        u = self.unit
        for x, phase, size in self.puffs:
            age = (clock * 0.55 * size + phase) % 1.0
            r = int(u * (4 + 12 * age) * size * amount)
            if r <= 0:
                continue
            y = self.floor_y - int(age * 70 * u)
            centre = (int(x + 6 * u * math.sin(clock + phase * 6)), y)
            pygame.draw.circle(surface, self.smoke[0], centre, r)
            pygame.draw.circle(surface, self.smoke[1], centre, r, self.line)
        self.shown.append(("smoke", len(self.puffs)))

    def _beams(self, surface, clock, grow, lift=0):
        """Light leaking from the crack: beams from the egg's middle."""
        if grow <= 0:
            return
        ex, ey = self.egg_centre[0], self.egg_centre[1] - lift
        length = self.reach * 0.62 * ease_out(grow)
        colour = mix(self.theme, WHITE, 0.45) if not self.demon else mix(self.theme, WHITE, 0.3)
        for i in range(BEAMS):
            a = clock * 0.35 + i * 2 * math.pi / BEAMS
            b = a + 0.12
            pygame.draw.polygon(surface, colour, ((ex, ey), (ex + math.cos(a) * length, ey + math.sin(a) * length),
                                                  (ex + math.cos(b) * length, ey + math.sin(b) * length)))
        self.shown.append(("beams", BEAMS))

    def _flying(self, surface, s, lift=0):
        """The shell's pieces and chips *s* seconds after the burst, while
        they are on screen."""
        if s < 0:
            return
        g = GRAVITY * self.unit * (ANGEL_GRAVITY if self.angel else DEMON_GRAVITY if self.demon else 1.0)
        h = self._size[1]
        x0, y0 = self.egg_pos[0], self.egg_pos[1] - lift
        shown = 0
        clip = surface.get_clip()
        if self.demon:
            # into the split floor
            surface.set_clip(pygame.Rect(0, 0, self._size[0], self.split_y).clip(clip))
        for picture, vx, vy in self.pieces:
            y = y0 + vy * s + 0.5 * g * s * s
            if -picture.get_height() < y < h:
                surface.blit(picture, (int(x0 + vx * s), int(y)))
                shown += 1
        for rect, vx, vy, colour in self.chips:
            y = rect.y - lift + vy * s + 0.5 * g * s * s
            if -rect.h < y < h:
                surface.fill(colour, (int(rect.x + vx * s), int(y), rect.w, rect.h))
                shown += 1
        surface.set_clip(clip)
        if shown:
            self.shown.append(("pieces", shown))

    def _new(self, surface, cut, lift=0, filled=None, mood=None, hop=0):
        """The new form: in light, a row of dots at a time in colour
        (*filled*: 0-1, from the top; the Demon's from the bottom), or
        acting."""
        x, y = self.new_pos[0], self.new_pos[1] - lift - hop
        hero = self.new
        if filled is None:
            surface.blit(self._act(hero, mood, cut.clock), (x, y))
            self.shown.append(("form", hero.name))
            return
        gh, s = hero.grid[1], self.scale
        rows = min(gh, int(filled * gh + 0.999)) if filled > 0 else 0
        light = hero.silhouette(self.glow)
        frame = hero.frames[int(cut.clock / CHEER) % min(2, len(hero.frames))]
        w, tall = hero.size
        cut_y = (gh - rows) * s if self.demon else rows * s
        if self.demon:
            surface.blit(light, (x, y), (0, 0, w, cut_y))
            surface.blit(frame, (x, y + cut_y), (0, cut_y, w, tall - cut_y))
        else:
            surface.blit(frame, (x, y), (0, 0, w, cut_y))
            surface.blit(light, (x, y + cut_y), (0, cut_y, w, tall - cut_y))
        if 0 < rows < gh:
            pad = 2 * s
            surface.fill(self.palette.light, (x - pad, y + cut_y - self.line // 2, w + 2 * pad, self.line))
        self.shown.append(("fill", rows))

    # ------------------------------------------------------------------
    # Draw
    # ------------------------------------------------------------------
    def draw(self, surface, cut):
        size = surface.get_size()
        if size != self._size:
            self._layout(size)
        self.shown = []
        beat, p = cut.beat()
        getattr(self, "_draw_" + beat)(surface, cut, p)

    def _draw_enter(self, surface, cut, p):
        self._sky(surface, cut)
        self._old(surface, cut)
        snapshot = cut.snapshot
        if snapshot is not None:
            if snapshot.get_size() != self._size:
                if self._snapshot is None:
                    self._snapshot = pygame.transform.scale(snapshot, self._size)
                snapshot = self._snapshot
            self.wipe.keep(surface, snapshot, p)
        else:
            self.wipe.cover(surface, BLACK, 1 - p)
        self.shown.append(("enter", p))

    def _draw_focus(self, surface, cut, p):
        self._sky(surface, cut)
        self._opening(surface, cut)
        self._old(surface, cut, self.mood_old if not self.hatch else None, self._shake(cut))

    def _pulse_on(self, s):
        """Whether the gather's glow is on *s* seconds in (PULSE, then its
        last state's length over and over)."""
        k, at = 0, 0.0
        while True:
            step = PULSE[min(k, len(PULSE) - 1)]
            if s < at + step:
                return k % 2 == 1
            at += step
            k += 1

    def _draw_gather(self, surface, cut, p):
        self._sky(surface, cut)
        self._opening(surface, cut)
        s = self._since(cut, "gather")
        shake = self._shake(cut)
        if self._pulse_on(s):
            surface.blit(self.old.silhouette(self.dim if self.demon else self.glow),
                         (self.old_pos[0] + shake, self.old_pos[1]))
            self.shown.append(("glow", self.old.name))
        else:
            self._old(surface, cut, self.mood_old, shake)
        landed = 0
        side = self.scale
        for (sx, sy), (tx, ty), arrive, colour in self.motes:
            q = (p - (arrive - 0.35)) / 0.35
            if q < 0 or q >= 1:
                landed += q >= 1
                continue
            k = ease_in(q)
            surface.fill(colour, (int(sx + (tx - sx) * k), int(sy + (ty - sy) * k), side, side))
        self.shown.append(("motes", landed))

    def _draw_shell(self, surface, cut, p):
        self._sky(surface, cut)
        self._opening(surface, cut, until="shell")
        self._old(surface, cut, self.mood_old)
        gh = self.egg_grid[1]
        rect = self.rim.get_rect()
        grown = int(gh * ease_out(clamp01(p / 0.5)))
        fill = clamp01((p - 0.3) / 0.7)
        filled = int(round(gh * ease_in(fill))) if fill < 1 else gh
        if self.angel:
            # Poured from the top: the outline comes down both sides, then
            # the shell fills it down
            surface.blit(self.rim, self.egg_pos, (0, 0, rect.w, grown * self.scale))
            if fill > 0:
                self._egg(surface, upto=filled)
            self.shown.append(("shell", -grown))
            return
        # The outline rises from the bottom, both sides; then the shell fills
        rim = gh - grown
        surface.blit(self.rim, (self.egg_pos[0], self.egg_pos[1] + rim * self.scale),
                     (0, rim * self.scale, rect.w, rect.h - rim * self.scale))
        if fill > 0:
            self._egg(surface, rows=gh - filled)
        self.shown.append(("shell", rim))

    def _draw_rise(self, surface, cut, p):
        self._sky(surface, cut)
        lift = self._lift(cut)
        self._feathers(surface, cut.clock)
        self._egg(surface, lift=lift)
        self._halo(surface, self.egg_centre[0], self.egg_pos[1] - lift - 4 * self.scale, ease_out((p - 0.25) / 0.6))

    def _draw_gloom(self, surface, cut, p):
        self._sky(surface, cut)
        self._smoke(surface, cut.clock, ease_out(p / 0.5))
        self._egg(surface)
        if p >= 0.6:
            self._eyes(surface)

    @staticmethod
    def _lean(p):
        """The rocking's lean at *p* of the beat (ROCK, stretched to it)."""
        total = sum(hold for _lean, hold in ROCK)
        at = p * total
        for lean, hold in ROCK:
            if at < hold:
                return lean
            at -= hold
        return 0

    def _draw_rock(self, surface, cut, p):
        self._sky(surface, cut)
        if self.hatch:
            self._rings(surface, cut.clock, cut.clock - self._since(cut, "focus"),
                        until=cut.clock - self._since(cut, "rock"))
        lift = self._lift(cut)
        if self.angel:
            self._feathers(surface, cut.clock)
        if self.demon:
            self._smoke(surface, cut.clock, 1.0)
        lean = self._lean(p)
        glow = 0 if self.hatch else (0 if p < ROCK_GLOW else 1)
        self._egg(surface, lean, glow, lift)
        if self.demon:
            self._eyes(surface, lean, lift)
        if self.angel:
            self._halo(surface, self.egg_centre[0], self.egg_pos[1] - lift - 4 * self.scale, 1.0)

    def _draw_crack(self, surface, cut, p):
        self._sky(surface, cut)
        lift = self._lift(cut)
        if self.angel:
            self._feathers(surface, cut.clock)
        if self.demon:
            self._smoke(surface, cut.clock, 1.0)
        self._beams(surface, cut.clock, (p - 0.3) / 0.7, lift)
        if self.hatch and p >= 0.7 and len(self.old.frames) > 2:
            # The egg's own hatching frame: the lid lifts
            surface.blit(self.old.frames[2], (self.old_pos[0], self.old_pos[1] - lift))
            self.shown.append(("hatching", 2))
            return
        self._egg(surface, 0, 0 if self.hatch else 2, lift)
        across = self.crack_split
        count = int(len(self.crack[:across]) * ease_out(p / 0.55))
        if p > 0.45:
            count = across + int((len(self.crack) - across) * clamp01((p - 0.45) / 0.35))
        self._crack(surface, count, lift)
        if self.demon:
            self._eyes(surface, 0, lift)
        if self.angel:
            self._halo(surface, self.egg_centre[0], self.egg_pos[1] - lift - 4 * self.scale, 1.0)

    def _draw_burst(self, surface, cut, p):
        self._sky(surface, cut)
        lift = self._lift(cut)
        if self.angel:
            self._feathers(surface, cut.clock)
        if self.demon:
            self._smoke(surface, cut.clock, 1.0)
        s = self._since(cut, "burst")
        # Two rings racing out from the middle
        ex, ey = self.egg_centre[0], self.egg_centre[1] - lift
        for k, colour in enumerate((self.palette.light, self.theme)):
            r = self.reach * ease_out(clamp01((p - 0.12 * k) / 0.75))
            if r > self.line * 2:
                pygame.draw.circle(surface, colour, (ex, ey), int(r), 2 * self.line)
        self._new(surface, cut, lift, filled=0.0)
        self._flying(surface, s, lift)
        k = ease_out(p)
        for vx, vy, r, colour in self.confetti:
            pygame.draw.circle(surface, colour, (int(ex + vx * k), int(ey + vy * k + 30 * self.unit * p * p)), r)
        if self.angel:
            self._halo(surface, self.egg_centre[0], self.egg_pos[1] - lift - 4 * self.scale, 1.0)
        self.shown.append(("burst", p))

    def _draw_fill(self, surface, cut, p):
        self._sky(surface, cut, burst=p)
        lift = self._lift(cut)
        if self.angel:
            self._feathers(surface, cut.clock)
        if self.demon:
            self._smoke(surface, cut.clock, 1.0)
        self._new(surface, cut, lift, filled=p)
        self._flying(surface, self._since(cut, "burst"), self._lift_at_burst(cut))
        if self.angel:
            self._halo(surface, self.cx, self.new_pos[1] - lift - 3 * self.scale, 1.0)

    def _lift_at_burst(self, cut):
        """The lift the pieces flew from (the Angel's egg was raised)."""
        return int(0.1 * self._size[1]) if self.angel else 0

    def _draw_name(self, surface, cut, p):
        self._sky(surface, cut, burst=1.0)
        if self.angel:
            self._feathers(surface, cut.clock)
        if self.demon:
            self._smoke(surface, cut.clock, 1.0)
        s = self._since(cut, "name")
        hop = int(abs(math.sin(clamp01(s / 0.5) * math.pi)) * 8 * self.unit)
        self._flying(surface, self._since(cut, "burst"), self._lift_at_burst(cut))
        self._new(surface, cut, mood=self.mood_new, hop=hop)
        self.sparkles.draw(surface, self.new_centre, (self.new.size[0] * 0.75, self.new.size[1] * 0.75),
                           cut.clock, self.unit, self.line)
        if self.angel:
            self._halo(surface, self.cx, self.new_pos[1] - hop - 3 * self.scale, 1.0)
        self.banner.draw(surface, s / NAME_TYPING)
        self.shown.append(("name", self.name))

    def _draw_exit(self, surface, cut, p):
        self._draw_name(surface, cut, 1.0)
        self.wipe.cover(surface, BLACK, p)
        self.shown.append(("exit", p))
