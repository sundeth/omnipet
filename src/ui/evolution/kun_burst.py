"""
The `_kun` devices' hatching: the burst in the dark (the DinoKun; owner,
2026-12-19: "can we replace the hatch animation with an analogous to the real
device?")
=========================================================================

His Dinkie Dino shows no egg. Its screen goes dark; a dot of light comes on,
hops about and grows; it bursts, small and large in turn; the burst closes to
a bar, the bar opens into the newborn's outline, and the screen turns light
round it (47 s, silent: utilities/DINOKUN/video/notes_owner.md). This plays
the device's own drawings (modules/<M>/props/hatch_<n>.png, listed under
"hatching" in its props.json: ui.spa_art.hatching_screens) in a quarter of
the time, full screen, as a fire in a starry night and not as an LCD (owner,
2026-12-20: "some 'ghosting' effect and the green gives an lcd look which we
want to avoid"): a drawing is gone when the next one comes, each dot a solid
colour of the fire, hottest in the middle, and no green.

    enter   0.35  the game screen breaks into blocks on the dark
    spark   2.45  the night, then the light's six drawings, 0.35 s each
    blaze   3.2   the burst, large and small in turn, 0.4 s each (the
                  device: 1.5 s), embers flying out of it (ours)
    close   1.2   it closes, four drawings, the embers drawn back in
    grow    1.8   the bar, then the newborn's outline opening out of it
    born    0.8   light spreads from it, dot by dot, to the whole screen, the
                  newborn now in its own art; the device's sparks round it
    name    1.9   it cheers; the sparks step out and back; the name card
    exit    0.35  blocks close in to black

The device ends on a checkerboard and its reverse. That is left out (the
owner's rules: no checkered patterns, no full-screen flashing): the light
spreading takes its place, once.

A `_kun` module with no hatching of its own keeps the egg of light's
(ui.evolution.kun_egg, variant "hatch"; ui.evolution.shows.build chooses).

Flash safety: the burst's states hold 0.4 s, its outer dots a deeper orange
so the large one is not much brighter than the small; the light comes once.

Pi Zero 2W: every drawing is one colour-keyed RLE picture made with the
layout; a frame is a fill, a blit, some 40 small fills (stars and embers)
and, as the light spreads, a blit a row of dots.
"""
import math
import random
from types import SimpleNamespace

import pygame

from ui import spa_art
from ui.evolution.cutscene import NAME_TYPING
from ui.evolution.hero import display_format
from ui.evolution.kun_egg import CHEER, KUN_THEME, paint
from ui.evolution.layers import BLACK, WHITE, Banner, BlockWipe, Palette, Starburst, clamp01, ease_in, mix

#: Dots across the screen's short side: the device's 19 columns and a margin
DOTS_ACROSS = 20
#: The blaze's drawings in turn
BLAZES = 8
#: Where the newborn's feet stand, a share of the screen's height (the card
#: goes under them)
FLOOR = 0.62
#: The fire's colours from its middle out (the first is the light's own, from
#: the module's drawings), and how far each reaches, in dots
FIRE = ((255, 206, 92), (246, 142, 58))
FIRE_REACH = (3.2, 5.6)
#: Embers: how many, seconds one flies, how far (a share of the screen's
#: short side), and their colours as they cool
EMBERS, EMBER_LIFE, EMBER_REACH = 26, 1.5, (0.3, 0.62)
EMBER_COLOURS = ((255, 206, 92), (246, 142, 58), (176, 78, 96), (96, 58, 120))
#: The stars of the night, and the seconds one holds a brightness
STARS, TWINKLE = 22, 0.9
#: The light's radius as the newborn appears in it, in dots
BORN_RADIUS = 6.5
#: Seconds a step of the sparks holds
SPARK_STEP = 0.5


def _box(dots):
    """(left, top, right, bottom) of *dots*, right and bottom past the last."""
    xs, ys = [x for x, _y in dots], [y for _x, y in dots]
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


class KunBurst:
    """The burst for one `EvolutionCutscene` (kind "kun", variant "burst"):
    made when its storyboard is laid out (`restart`), drawn by its `draw`."""

    def __init__(self, cut):
        show = cut.show
        self.starts, self.lengths = cut.starts, cut.lengths
        self.label, self.name = cut.board.label, show.to_name
        self.new, self.seed = cut.new, cut.seed
        self.grid, self.light, self.spark_colour, self.steps = spa_art.hatching_screens(show.module)
        self.palette = Palette(KUN_THEME)
        self._size = None
        self._snapshot = None
        #: What the last draw put on screen: [(what, detail)] (tests)
        self.shown = []

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _layout(self, size):
        w, h = size
        self._size, self._snapshot = size, None
        unit = min(w, h) / 240.0
        self.line = max(1, int(round(unit)))
        self.unit = unit
        dot = self.dot = max(1, int(round(min(w, h) / DOTS_ACROSS)))
        rng = random.Random(self.seed)
        light = self.light
        #: The night, and the day the light brings
        self.night = mix(KUN_THEME, BLACK, 0.84)
        self.day = mix(KUN_THEME, WHITE, 0.36)

        # The device's screen over ours: its newborn stands on the floor, in
        # the middle
        left, top, right, foot = _box(self.steps["grow"][-1])
        self.cx, self.floor_y = w // 2, int(FLOOR * h)
        self.ox = self.cx - (left + right) * dot // 2
        self.oy = self.floor_y - foot * dot
        self.centre = (self.cx, self.floor_y - (foot - top) * dot // 2)

        def fire(dots, centre):
            """A drawing as fire: each dot's colour by how far it is from
            *centre* (the same dot keeps its colour from drawing to drawing)."""
            def heat(x, y):
                away = math.hypot(x + 0.5 - centre[0], y + 0.5 - centre[1])
                return light if away <= FIRE_REACH[0] else FIRE[0] if away <= FIRE_REACH[1] else FIRE[1]
            return paint({d: heat(*d) for d in dots}, self.grid, dot)

        def middle(dots):
            return sum(x for x, _y in dots) / len(dots) + 0.5, sum(y for _x, y in dots) / len(dots) + 0.5
        large, small = self.steps["blaze"]
        heart = middle(small)
        self.pictures = {"spark": [fire(dots, middle(dots)) for dots in self.steps["spark"]],
                         "blaze": [fire(dots, heart) for dots in (large, small)],
                         "close": [fire(dots, heart) for dots in self.steps["close"]],
                         "grow": [paint({d: light for d in dots}, self.grid, dot) for dots in self.steps["grow"]]}
        self.heart = (self.ox + heart[0] * dot, self.oy + heart[1] * dot)

        # The stars, off the middle where the light plays; the embers, each
        # with its way out of the fire
        star_tones = [mix(KUN_THEME, self.night, t) for t in (0.1, 0.45)]
        self.stars = []
        while len(self.stars) < STARS:
            x, y = rng.randrange(w), rng.randrange(h)
            if math.hypot(x - self.heart[0], y - self.heart[1]) > 0.2 * min(w, h):
                self.stars.append((x, y, rng.uniform(0, 4), star_tones))
        self.star = max(self.line, dot // 4)
        self.embers = []
        for i in range(EMBERS):
            angle = 2 * math.pi * (i * 0.618 + rng.uniform(-0.06, 0.06))
            self.embers.append((math.cos(angle), math.sin(angle), rng.uniform(*EMBER_REACH) * min(w, h),
                                i / EMBERS * EMBER_LIFE, max(self.line, dot // 2 if i % 3 else dot // 3)))

        # The newborn in its own art, its drawn dots where the outline's are
        hero = self.new
        hero.build(dot)
        hx0, _hy0, hx1, hy1 = _box(hero.pixels[0] or {(0, 0): None})
        self.new_pos = (self.ox + ((left + right) - (hx0 + hx1)) // 2 * dot, self.floor_y - hy1 * dot)

        # The light: the screen's day, a soft sunburst turning in it
        self.sunburst = Starburst(self.centre, 0.8 * max(w, h),
                                  SimpleNamespace(deep=mix(self.day, WHITE, 0.22), void=self.day))
        self.day_picture = display_format(pygame.Surface(size))
        self.reach = math.hypot(max(self.cx, w - self.cx), max(self.centre[1], h - self.centre[1])) + dot
        self.edge = mix(light, WHITE, 0.4)
        sparks = self.steps["born"][0]
        mid = (self.grid[0] / 2, self.grid[1] / 2)
        self.sparks = []
        for x, y in sorted(sparks):
            away = (1 if x > mid[0] else -1, 1 if y > mid[1] else -1)
            self.sparks.append((self.ox + x * dot, self.oy + y * dot, away))

        card = self.floor_y + int(0.07 * h)
        self.banner = Banner(w, card, unit, self.palette, self.label, self.name)
        if card + self.banner.height > h:
            self.banner = Banner(w, max(0, h - self.banner.height), unit, self.palette, self.label, self.name)
        self.wipe = BlockWipe(size, unit, self.centre, rng)

    # ------------------------------------------------------------------
    # Pieces
    # ------------------------------------------------------------------
    def _dark(self, surface, clock):
        """The night and its stars."""
        surface.fill(self.night)
        side = self.star
        for x, y, offset, tones in self.stars:
            surface.fill(tones[int(clock / TWINKLE + offset) % 2], (x, y, side, side))
        self.shown.append(("dark", None))

    def _screens(self, surface, name, index):
        """Drawing *index* of the beat *name*, alone: nothing of the last one."""
        surface.blit(self.pictures[name][index], (self.ox, self.oy))
        self.shown.append((name, index))

    def _embers(self, surface, seconds, back=None):
        """The embers *seconds* into the burst, flying out of it and cooling;
        *back* 0-1: drawn back into it as it closes."""
        hx, hy = self.heart
        flying = 0
        for ax, ay, reach, born, side in self.embers:
            age = seconds - born
            if age < 0:
                continue
            q = (age % EMBER_LIFE) / EMBER_LIFE
            out = reach * (1 - (1 - q) ** 2)
            if back is not None:
                out *= 1 - ease_in(back)
                q *= 1 - back
            if out < 2 * self.dot:
                continue            # still in the fire
            colour = EMBER_COLOURS[min(len(EMBER_COLOURS) - 1, int(q * len(EMBER_COLOURS)))]
            surface.fill(colour, (int(hx + ax * out), int(hy + ay * out), side, side))
            flying += 1
        self.shown.append(("embers", flying))

    def _newborn(self, surface, clock, cheer=False, hop=0):
        frames = self.new.frames
        mood = 2 if cheer and len(frames) > 2 else 1 if len(frames) > 1 else 0
        frame = frames[mood] if int(clock / CHEER) % 2 == 0 and cheer else frames[0]
        surface.blit(frame, (self.new_pos[0], self.new_pos[1] - hop))
        self.shown.append(("form", self.new.name))

    def _sparks(self, surface, clock):
        """The device's sparks round the newborn, a dot out and back."""
        out = self.dot * (int(clock / SPARK_STEP) % 2)
        for x, y, (ax, ay) in self.sparks:
            surface.fill(self.spark_colour, (x + ax * out, y + ay * out, self.dot, self.dot))
        self.shown.append(("sparks", len(self.sparks)))

    def _daylight(self, surface, clock):
        surface.fill(self.day)
        self.sunburst.draw(surface, clock, 1.0)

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
        self._dark(surface, cut.clock)
        snapshot = cut.snapshot
        if snapshot is not None:
            if snapshot.get_size() != self._size:
                if self._snapshot is None:
                    self._snapshot = pygame.transform.scale(snapshot, self._size)
                snapshot = self._snapshot
            self.wipe.keep(surface, snapshot, p)
        self.shown.append(("enter", p))

    def _draw_spark(self, surface, cut, p):
        """The device's first screen is dark, then the light's drawings."""
        self._dark(surface, cut.clock)
        at = int(p * (len(self.pictures["spark"]) + 1))
        if at:
            self._screens(surface, "spark", min(at, len(self.pictures["spark"])) - 1)

    def _draw_blaze(self, surface, cut, p):
        self._dark(surface, cut.clock)
        self._embers(surface, p * self.lengths["blaze"])
        self._screens(surface, "blaze", min(BLAZES - 1, int(p * BLAZES)) % 2)

    def _draw_close(self, surface, cut, p):
        self._dark(surface, cut.clock)
        self._embers(surface, self.lengths["blaze"], back=p)
        self._step(surface, "close", p)

    def _draw_grow(self, surface, cut, p):
        self._dark(surface, cut.clock)
        self._step(surface, "grow", p)

    def _step(self, surface, name, p):
        count = len(self.pictures[name])
        self._screens(surface, name, min(count - 1, int(p * count)))

    def _draw_born(self, surface, cut, p):
        """The light spreads from the newborn, a row of dots at a time."""
        self._dark(surface, cut.clock)
        dot = self.dot
        self._daylight(self.day_picture, cut.clock)
        radius = BORN_RADIUS * dot + (self.reach - BORN_RADIUS * dot) * ease_in(p)
        w, h = self._size
        mx, my = self.centre
        for row in range(-((my // dot) + 1), (h - my) // dot + 1):
            y = my + row * dot
            away = abs(row + 0.5) * dot
            if away >= radius:
                continue
            half = int(math.sqrt(radius * radius - away * away)) // dot * dot
            if half <= 0:
                continue
            rect = pygame.Rect(mx - half, y, 2 * half, dot)
            surface.blit(self.day_picture, rect, rect)
            for x in (mx - half, mx + half - dot):
                if 0 <= x < w:
                    surface.fill(self.edge, (x, y, dot, dot))
        if p > 0.5:
            self._sparks(surface, 0.0)
        self._newborn(surface, cut.clock)
        self.shown.append(("light", radius))

    def _draw_name(self, surface, cut, p):
        s = cut.t - self.starts["name"]
        self._daylight(surface, cut.clock)
        self._sparks(surface, max(0.0, s))
        hop = int(abs(math.sin(clamp01(s / 0.5) * math.pi)) * 8 * self.unit)
        self._newborn(surface, cut.clock, cheer=True, hop=hop)
        self.banner.draw(surface, s / NAME_TYPING)
        self.shown.append(("name", self.name))

    def _draw_exit(self, surface, cut, p):
        self._draw_name(surface, cut, 1.0)
        self.wipe.cover(surface, BLACK, p)
        self.shown.append(("exit", p))
