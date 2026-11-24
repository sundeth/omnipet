"""
Attack FX - weight and flash for attacks: the pets' shots in every training
minigame (training.Training) now, the battles later (owner, 2026-11-07: "add
some flair to the pet positions and attack animations to add some weight to
them and make them flashier ... a similar logic will be used in the battles
later, so be careful with speed").

    fx = AttackFX()
    fx.launch(x, y, power)           # a shot leaves (x, y): flash, sparks
    fx.gather(x, y)                  # energy drawn in before a strong shot
    fx.hit(x, y, power)              # a shot lands: flash, ring, burst, shake
    fx.hit(x, y, power, look=look_of(sprite))   # ... in the attack's own way
    fx.sparkle(x, y)                 # something won: sparks rising
    fx.explode(x, y, size)           # something blows up: fire and smoke, no white
    fx.smoke(x, y)                   # smoke drifting up
    fx.shatter(x, y, colors)         # something breaks apart: chunks and dust
    fx.shadow(surface, cx, bottom, width)   # under a Digimon
    fx.draw(surface)                 # the flashes and particles, last
    fx.apply_shake(surface)          # the camera shake, after everything

*power* is 1 (a shot), 2 (a strong one) or 3 (the strongest, a critical).
Positions are screen pixels; sizes grow with runtime_globals.UI_SCALE.

A hit takes its *look* from the attack sprite that landed (owner,
2026-11-11: "we want hit animations based on the attack sprite used, a
redish sprite should be fiery, grey could be an explosion ... or apply per
color range"): ``look_of(sprite)`` reads the sprite's colours once and
names one of LOOKS, with the sprite's own three main colours:

    spark     the classic white star (black dot sprites, white and pink ones)
    fire      red and orange: tongues of flame, embers rising, smoke
    thunder   yellow: jagged bolts, quick sparks
    nature    green: leaves whirling out, motes drifting
    water     cyan and blue: a crown of shards, drops falling
    dark      violet and purple: a ring closing in, then a small burst
    blast     grey: a fireball going to smoke, debris

The kind decides the shapes and the motion, the sprite its colours, so two
fire attacks of different reds do not land alike. LOOK_OVERRIDES names a
kind for a sprite file where the colours mislead.

The budget is a Pi Zero 2W drawing four pets against four enemies at 30
fps: nothing here blits with per-pixel alpha, and nothing follows a shot
in flight (no streaks or trails: owner, 2026-11-07, too many with a battle's
pets). Particles are filled
rectangles; the pictures (muzzle flashes, impact rings, ground shadows) are
drawn once per size on a colour key with RLE (a shadow solid, at half
strength by a surface alpha, which RLE blits cheaply; dithered until
2026-11-11, when the owner asked for no checkered patterns); the shake scrolls the finished frame in place, for a few
frames. With Gameplay > Flashy Effects off (``ui.fx_settings.flashy``) nothing is
spawned: no particles, flashes or shakes (shadows still drawn). It steps on
the clock, 33 ms a step (the minigames' 30 fps) however
fast it is drawn, with its own random numbers, so the game's own draws stay
as they were (the outcome tests rely on them).
"""
import math
import random

import pygame

from core import runtime_globals
from ui.fx_settings import flashy

STEP_MS = 33
KEY = (255, 0, 255)
WHITE = (255, 255, 255)
YELLOW = (255, 232, 96)
ORANGE = (255, 150, 40)
SHADOW = (0, 0, 0)
#: A shadow's strength (0-255): about the half dark the old checker gave
SHADOW_ALPHA = 120
#: An explosion's fire (no white: flash safety) and smoke
FIRE = ((255, 214, 72), (255, 140, 32), (214, 64, 20), (120, 30, 18))
SMOKE = ((150, 144, 156), (108, 102, 116), (72, 68, 80))
#: The most particles alive at once (the oldest go first)
MAX_PARTICLES = 160
#: Steps each flash lasts
MUZZLE_STEPS = 4
RING_STEPS = 6
BURST_STEPS = 3
BOOM_STEPS = 7
#: The looks a hit can take (look_of), and how long each one's picture
#: plays (steps)
LOOKS = ("spark", "fire", "thunder", "nature", "water", "dark", "blast")
LOOK_STEPS = {"fire": 8, "thunder": 6, "nature": 7, "water": 7, "dark": 9}
#: A sprite file's stem (as in assets/atk or a module's atk folder) -> the
#: look it takes whatever its colours say. Empty: the colour ranges have
#: been enough so far.
LOOK_OVERRIDES = {}


def _scale():
    return max(1, int(runtime_globals.UI_SCALE))


def _keyed(width, height):
    surface = pygame.Surface((max(1, width), max(1, height)))
    surface.fill(KEY)
    return surface


def _finish(surface, scale):
    if scale > 1:
        surface = pygame.transform.scale(surface, (surface.get_width() * scale, surface.get_height() * scale))
    surface.set_colorkey(KEY, pygame.RLEACCEL)
    return surface


class Look:
    """How a hit looks: its *kind* (one of LOOKS) and the attack's own
    *colors*, brightest first (three of them)."""

    __slots__ = ("kind", "colors")

    def __init__(self, kind, colors=None):
        self.kind = kind if kind in LOOKS else "spark"
        self.colors = tuple(colors) if colors else (WHITE, YELLOW, ORANGE)

    def __repr__(self):
        return f"Look({self.kind!r}, {self.colors!r})"


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _hue(r, g, b):
    """The hue of a colour in degrees (0 red, 120 green, 240 blue)."""
    mx, mn = max(r, g, b), min(r, g, b)
    d = mx - mn
    if d == 0:
        return 0.0
    if mx == r:
        h = ((g - b) / d) % 6
    elif mx == g:
        h = (b - r) / d + 2
    else:
        h = (r - g) / d + 4
    return h * 60.0


def _kind_of_hue(hue):
    if hue < 50 or hue >= 335:
        return "fire"
    if hue < 75:
        return "thunder"
    if hue < 165:
        return "nature"
    if hue < 260:
        return "water"
    if hue < 295:
        return "dark"
    return "spark"                                   # magenta and pink


_look_cache = {}


def look_of(sprite, name=None):
    """The Look a hit of *sprite* (an attack sprite, at any size) takes,
    read from its colours once and kept. *name*: its file's stem, for
    LOOK_OVERRIDES. None for no sprite."""
    if sprite is None:
        return None
    entry = _look_cache.get(id(sprite))
    if entry is not None and entry[0] is sprite:
        return entry[1]
    w, h = sprite.get_size()
    small = sprite
    if w > 24 or h > 24:
        small = pygame.transform.scale(sprite, (min(w, 24), min(h, 24)))
    hues = {}
    tones = {}
    white = grey = coloured = 0
    sw, sh = small.get_size()
    for y in range(sh):
        for x in range(sw):
            r, g, b, a = small.get_at((x, y))
            if a < 128:
                continue
            mx, mn = max(r, g, b), min(r, g, b)
            if mx < 56:
                continue                             # the outline, a dot sprite's ink
            tone = (r // 24 * 24 + 12, g // 24 * 24 + 12, b // 24 * 24 + 12)
            tones[tone] = tones.get(tone, 0) + 1
            saturation = (mx - mn) / mx
            if saturation < 0.22:
                if mx >= 200:
                    white += 1
                else:
                    grey += 1
                continue
            coloured += 1
            kind = _kind_of_hue(_hue(r, g, b))
            hues[kind] = hues.get(kind, 0.0) + saturation * mx / 255.0
    if coloured * 4 >= max(1, coloured + white + grey):
        kind = max(hues, key=hues.get)
    elif grey > white:
        kind = "blast"
    else:
        kind = "spark"
    if name is not None:
        kind = LOOK_OVERRIDES.get(str(name), kind)
    colors = None
    if tones and kind != "spark":
        ranked = sorted(tones, key=tones.get, reverse=True)[:3]
        ranked.sort(key=lambda c: c[0] + c[1] + c[2], reverse=True)
        while len(ranked) < 3:
            ranked.append(_mix(ranked[-1], (0, 0, 0), 0.35))
        colors = [tuple(min(255, v) for v in c) for c in ranked]
    look = Look(kind, colors)
    if len(_look_cache) > 512:
        _look_cache.clear()
    _look_cache[id(sprite)] = (sprite, look)
    return look


def share_look(sprite, picture):
    """*picture* was made from *sprite* (several of it flying together, a
    critical inside its gold rim): its hits look as *sprite*'s do, whatever
    the picture's added colours would say."""
    if sprite is None or picture is None or picture is sprite:
        return
    _look_cache[id(picture)] = (picture, look_of(sprite))


class AttackFX:

    def __init__(self, seed=7):
        self.rng = random.Random(seed)
        self.tick = 0
        self._last = pygame.time.get_ticks()
        # [x, y, vx, vy, life, color, size, gravity, target or None]
        self.particles = []
        # [x, y, age, kind, power]
        self.flashes = []
        self.offset = (0, 0)
        self._shake = 0.0
        self._shake_steps = 0
        self._shake_total = 1
        self._pictures = {}
        #: How many particles an event throws, against the full number (a
        #: battle's eight Digimon land more hits at once than a training)
        self.density = 1.0

    # ------------------------------------------------------------ clock
    def update(self):
        now = pygame.time.get_ticks()
        steps = (now - self._last) // STEP_MS
        if steps <= 0:
            return
        self._last += steps * STEP_MS
        for _ in range(min(steps, 6)):
            self._step()

    def _step(self):
        self.tick += 1
        alive = []
        for p in self.particles:
            target = p[8]
            if target is not None:
                # Drawn in: closes on its target, gone when there
                p[0] += (target[0] - p[0]) * 0.35
                p[1] += (target[1] - p[1]) * 0.35
            else:
                p[0] += p[2]
                p[1] += p[3]
                p[3] += p[7]
                p[2] *= 0.92
            p[4] -= 1
            if p[4] > 0:
                alive.append(p)
        self.particles = alive
        for f in self.flashes:
            f[2] += 1
        steps = {"muzzle": MUZZLE_STEPS, "ring": RING_STEPS, "burst": BURST_STEPS, "boom": BOOM_STEPS}
        self.flashes = [f for f in self.flashes if f[2] < (steps.get(f[3]) or LOOK_STEPS[f[3]])]
        if self._shake_steps > 0:
            amp = self._shake * self._shake_steps / self._shake_total
            self._shake_steps -= 1
            dx = self.rng.choice((-1, 1)) * max(1, round(amp))
            dy = self.rng.choice((-1, 0, 1)) * round(amp / 2)
            self.offset = (dx, dy)
        else:
            self.offset = (0, 0)

    # ------------------------------------------------------------ events
    def _spark(self, x, y, vx, vy, life, color, size, gravity, target=None):
        self.particles.append([float(x), float(y), vx, vy, life, color, size, gravity, target])
        if len(self.particles) > MAX_PARTICLES:
            del self.particles[:len(self.particles) - MAX_PARTICLES]

    def shake(self, amplitude, steps):
        """Shake the camera *amplitude* pixels (1x), easing out over *steps*."""
        if not flashy():
            return
        if amplitude >= self._shake * self._shake_steps / max(1, self._shake_total):
            self._shake, self._shake_steps, self._shake_total = float(amplitude), steps, steps

    def launch(self, x, y, power=1, direction=-1):
        """A shot leaves (x, y) flying *direction* (-1 left, 1 right)."""
        if not flashy():
            return
        s = _scale()
        power = max(1, min(3, int(power)))
        self.flashes.append([int(x), int(y), 0, "muzzle", power])
        for k in range(3 + 2 * power):
            speed = self.rng.uniform(1.2, 3.2) * s
            self._spark(x, y, direction * speed, self.rng.uniform(-1.6, 1.0) * s,
                        self.rng.randint(4, 8), WHITE if k % 2 else YELLOW, s, 0.12 * s)
        if power >= 2:
            self.shake(power - 1, 4)

    def gather(self, x, y, radius=18):
        """One mote of energy drawn in to (x, y), for a strong shot's wind-up."""
        if not flashy():
            return
        s = _scale()
        angle = self.rng.uniform(0, 2 * math.pi)
        r = radius * s
        self._spark(x + math.cos(angle) * r, y + math.sin(angle) * r, 0, 0, 7,
                    YELLOW if self.rng.random() < 0.5 else WHITE, s, 0, (x, y))

    def _count(self, number):
        return max(1, int(round(number * self.density)))

    def hit(self, x, y, power=1, look=None, shake=True):
        """A shot lands at (x, y): a flash, a burst of particles, a shake.
        *look* (``look_of`` the attack sprite) gives it the attack's own
        way of landing and colours; None, or the "spark" look, is the white
        star, the ring and the sparks. *shake* False: no camera shake (a
        battle shakes for its criticals and knock-outs only)."""
        if not flashy():
            return
        s = _scale()
        power = max(1, min(3, int(power)))
        kind = look.kind if look is not None else "spark"
        if kind == "blast":
            self._blast(x, y, power, look.colors, s)
        elif kind in LOOK_STEPS:
            self.flashes.append([int(x), int(y), 0, kind, power, look.colors])
            getattr(self, "_land_" + kind)(x, y, power, look.colors, s)
        else:
            self.flashes.append([int(x), int(y), 0, "ring", power])
            self.flashes.append([int(x), int(y), 0, "burst", power])
            for k in range(self._count(14 + 6 * power)):
                angle = self.rng.uniform(0, 2 * math.pi)
                speed = self.rng.uniform(2.0, 4.5 + power) * s
                color = (WHITE, YELLOW, ORANGE)[k % 3]
                self._spark(x, y, math.cos(angle) * speed, math.sin(angle) * speed - s,
                            self.rng.randint(8, 15), color, 2 * s if k % 2 == 0 else s, 0.25 * s)
        if shake:
            self.shake(2 + power, 9)

    # The looks' particles (their pictures: _look_picture)
    def _land_fire(self, x, y, power, colors, s):
        """Embers rising off the flame, a little smoke after them."""
        for k in range(self._count(8 + 3 * power)):
            self._spark(x + self.rng.uniform(-5, 5) * s, y + self.rng.uniform(-2, 4) * s,
                        self.rng.uniform(-0.9, 0.9) * s, -self.rng.uniform(1.0, 2.8) * s,
                        self.rng.randint(9, 17), colors[k % 3], 2 * s if k % 3 == 0 else s, -0.03 * s)
        for k in range(self._count(1 + power)):
            self._spark(x + self.rng.uniform(-4, 4) * s, y - 4 * s, self.rng.uniform(-0.3, 0.3) * s,
                        -self.rng.uniform(0.5, 0.9) * s, self.rng.randint(14, 20), SMOKE[k % 3], 3 * s, -0.01 * s)

    def _land_thunder(self, x, y, power, colors, s):
        """Quick sparks thrown straight out, gone at once."""
        bright = _mix(colors[0], WHITE, 0.6)
        for k in range(self._count(10 + 4 * power)):
            angle = self.rng.uniform(0, 2 * math.pi)
            speed = self.rng.uniform(3.0, 6.0 + power) * s
            self._spark(x, y, math.cos(angle) * speed, math.sin(angle) * speed,
                        self.rng.randint(3, 6), bright if k % 2 else colors[0], s, 0)

    def _land_nature(self, x, y, power, colors, s):
        """Motes drifting out and up, slowly."""
        for k in range(self._count(8 + 3 * power)):
            angle = self.rng.uniform(0, 2 * math.pi)
            speed = self.rng.uniform(0.6, 2.2) * s
            self._spark(x, y, math.cos(angle) * speed, math.sin(angle) * speed - 0.4 * s,
                        self.rng.randint(14, 22), colors[k % 3], 2 * s if k % 2 == 0 else s, -0.02 * s)

    def _land_water(self, x, y, power, colors, s):
        """Drops thrown up and out, falling back."""
        for k in range(self._count(10 + 4 * power)):
            angle = self.rng.uniform(-math.pi, 0)
            speed = self.rng.uniform(1.5, 3.6 + power * 0.5) * s
            self._spark(x, y, math.cos(angle) * speed, math.sin(angle) * speed - s,
                        self.rng.randint(10, 16), colors[k % 3], 2 * s if k % 3 == 0 else s, 0.35 * s)

    def _land_dark(self, x, y, power, colors, s):
        """Motes drawn in to the middle as the ring closes."""
        radius = (18 + 3 * power) * s
        for k in range(self._count(8 + 3 * power)):
            angle = self.rng.uniform(0, 2 * math.pi)
            self._spark(x + math.cos(angle) * radius, y + math.sin(angle) * radius, 0, 0,
                        self.rng.randint(5, 8), colors[k % 3], 2 * s if k % 2 == 0 else s, 0, (x, y))

    def _blast(self, x, y, power, colors, s):
        """A fireball going to smoke, debris in the attack's own greys."""
        self.flashes.append([int(x), int(y), 0, "boom", power])
        for k in range(self._count(6 + 3 * power)):
            angle = self.rng.uniform(0, 2 * math.pi)
            speed = self.rng.uniform(1.2, 3.0 + power) * s
            self._spark(x, y, math.cos(angle) * speed, math.sin(angle) * speed - s, self.rng.randint(7, 13),
                        FIRE[k % 3], 2 * s if k % 3 == 0 else s, 0.2 * s)
        for k in range(self._count(4 + 2 * power)):
            angle = self.rng.uniform(-math.pi, 0.2)
            speed = self.rng.uniform(1.5, 3.6) * s
            self._spark(x, y, math.cos(angle) * speed, math.sin(angle) * speed, self.rng.randint(11, 18),
                        colors[k % 3], 2 * s, 0.3 * s)
        for k in range(self._count(1 + power)):
            self._spark(x + self.rng.uniform(-5, 5) * s, y + self.rng.uniform(-3, 3) * s,
                        self.rng.uniform(-0.5, 0.5) * s, -self.rng.uniform(0.5, 1.1) * s, self.rng.randint(16, 24),
                        SMOKE[k % 3], 3 * s, -0.01 * s)

    def sparkle(self, x, y, count=8, color=YELLOW):
        """A small burst of sparks rising from (x, y): something won."""
        if not flashy():
            return
        s = _scale()
        for k in range(count):
            angle = self.rng.uniform(-math.pi, 0)
            speed = self.rng.uniform(1.0, 2.6) * s
            self._spark(x + self.rng.uniform(-6, 6) * s, y, math.cos(angle) * speed, math.sin(angle) * speed,
                        self.rng.randint(8, 14), WHITE if k % 3 == 0 else color, s, 0.12 * s)

    def explode(self, x, y, size=1):
        """Something blows up at (x, y) (a wreck going up, a target bursting
        apart): a fireball growing and going to smoke, fire flung out, smoke
        rising, a shake. No white in it, so a chain of them is no strobe
        (flash safety, minigame-rework.md)."""
        if not flashy():
            return
        s = _scale()
        size = max(1, min(3, int(size)))
        self.flashes.append([int(x), int(y), 0, "boom", size])
        for k in range(8 + 4 * size):
            angle = self.rng.uniform(0, 2 * math.pi)
            speed = self.rng.uniform(1.2, 3.0 + size) * s
            self._spark(x, y, math.cos(angle) * speed, math.sin(angle) * speed - s, self.rng.randint(7, 13),
                        FIRE[k % 3], 2 * s if k % 3 == 0 else s, 0.2 * s)
        for k in range(2 + size):
            self._spark(x + self.rng.uniform(-5, 5) * s, y + self.rng.uniform(-3, 3) * s,
                        self.rng.uniform(-0.5, 0.5) * s, -self.rng.uniform(0.5, 1.1) * s, self.rng.randint(16, 24),
                        SMOKE[k % 3], 3 * s, -0.01 * s)
        self.shake(1 + size, 6)

    def shatter(self, x, y, colors, count=14):
        """Something breaks apart at (x, y) (a training target at MAX):
        chunks in its own *colors* flung out and falling, a puff of dust; no
        flash at all."""
        if not flashy():
            return
        s = _scale()
        colors = [c for c in (colors or ()) if c != WHITE] or [ORANGE]
        for k in range(count):
            angle = self.rng.uniform(-math.pi, 0.2)
            speed = self.rng.uniform(1.5, 4.0) * s
            self._spark(x + self.rng.uniform(-4, 4) * s, y, math.cos(angle) * speed, math.sin(angle) * speed,
                        self.rng.randint(12, 20), colors[k % len(colors)], (3 if k % 3 == 0 else 2) * s, 0.3 * s)
        for k in range(3):
            self._spark(x + self.rng.uniform(-8, 8) * s, y + self.rng.uniform(-4, 4) * s,
                        self.rng.uniform(-0.8, 0.8) * s, -self.rng.uniform(0.2, 0.6) * s, self.rng.randint(12, 18),
                        SMOKE[k % 2], 3 * s, -0.005 * s)
        self.shake(2, 6)

    def smoke(self, x, y, count=2):
        """Smoke drifting up from (x, y): something burnt, smouldering."""
        if not flashy():
            return
        s = _scale()
        for k in range(count):
            self._spark(x + self.rng.uniform(-6, 6) * s, y, self.rng.uniform(-0.3, 0.3) * s,
                        -self.rng.uniform(0.4, 0.9) * s, self.rng.randint(14, 22), SMOKE[k % 3],
                        (3 if k % 2 == 0 else 2) * s, -0.005 * s)

    # ------------------------------------------------------------ pictures
    def _boom(self, age, size, scale):
        """An explosion's fireball: yellow at its heart, orange, then red
        and going to smoke, broken up at the end (never white)."""
        key = ("boom", age, size, scale)
        picture = self._pictures.get(key)
        if picture is None:
            r = 4 + 3 * size + (2 + size) * min(age, 4)
            d = 2 * r + 3
            c = d // 2
            out = _keyed(d, d)
            if age < 2:
                layers = ((r, FIRE[1]), (r * 2 // 3, FIRE[0]))
            elif age < 4:
                layers = ((r, FIRE[2]), (r * 3 // 4, FIRE[1]), (r // 3, FIRE[0]))
            else:
                layers = ((r, SMOKE[2]), (r * 3 // 4, SMOKE[1]), (r // 3, FIRE[3]))
            for radius, color in layers:
                pygame.draw.circle(out, color, (c, c), max(1, radius))
            if age >= 5:                              # breaking up
                for y in range(0, d, 2):
                    for x in range((y // 2) % 2 + age % 2, d, 3):
                        out.fill(KEY, (x, y, 1, 1))
            picture = self._pictures[key] = _finish(out, scale)
        return picture

    def _look_picture(self, kind, age, power, scale, colors):
        """A look's picture at *age* (made once per kind, age, power, scale
        and colours): shapes filled in the attack's colours on the colour
        key, nothing blended."""
        key = (kind, age, power, scale, colors)
        picture = self._pictures.get(key)
        if picture is None:
            if len(self._pictures) > 600:
                self._pictures = {k: v for k, v in self._pictures.items() if k[0] == "shadow"}
            bright, mid, deep = colors
            reach = 14 + 4 * power
            d = 2 * reach + 3
            c = d // 2
            out = _keyed(d, d)
            if kind == "fire":
                # Three tongues on a bed of embers, each taller and shorter
                # in turn, rising; then thinning out
                life = LOOK_STEPS["fire"]
                size = (6 + 2 * power) * (1.0 if age < 5 else (life - age) / 4.0)
                base = c + reach // 2 - age
                for j, dx in enumerate((-0.55, 0.55, 0.0)):
                    tall = size * (1.5 + 0.5 * ((age + 2 * j) % 3))
                    wide = size * (0.55 if j < 2 else 0.75)
                    cx = c + dx * size
                    for color, k in ((deep, 1.0), (mid, 0.7), (bright, 0.38)):
                        if j < 2 and color is bright:
                            continue
                        pygame.draw.polygon(out, color, (
                            (int(cx - wide * k), base), (int(cx + wide * k), base),
                            (int(cx + (1 if (age + j) % 2 else -1) * wide * 0.3), int(base - tall * k))))
                    pygame.draw.circle(out, deep if j < 2 else mid, (int(cx), base), max(1, int(wide * 0.9)))
                pygame.draw.circle(out, bright, (c, base), max(1, int(size * 0.4)))
            elif kind == "thunder":
                # Jagged bolts from the middle, redrawn every other step;
                # at the end only their tips are left
                rng = random.Random(age // 2 * 31 + power)
                core = _mix(bright, WHITE, 0.6)
                for b in range(4 + power):
                    angle = b * 2 * math.pi / (4 + power) + rng.uniform(-0.3, 0.3)
                    points = [(c, c)]
                    for seg in range(1, 4):
                        r = reach * seg / 3.0
                        a = angle + rng.uniform(-0.5, 0.5)
                        points.append((int(c + math.cos(a) * r), int(c + math.sin(a) * r)))
                    if age >= 4:
                        points = points[2:]
                    pygame.draw.lines(out, mid, False, points, 3)
                    pygame.draw.lines(out, core, False, points, 1)
                if age < 2:
                    pygame.draw.circle(out, core, (c, c), 2 + power)
            elif kind == "nature":
                # Leaves whirling outward
                count = 5 + power
                r = 3 + (reach - 5) * min(1.0, (age + 1) / 6.0)
                leaf = max(2, 4 + power - age // 2)
                for k in range(count):
                    a = k * 2 * math.pi / count + age * 0.45
                    lx, ly = c + math.cos(a) * r, c + math.sin(a) * r
                    tx, ty = math.cos(a + 1.2) * leaf, math.sin(a + 1.2) * leaf
                    nx, ny = -ty * 0.45, tx * 0.45
                    pygame.draw.polygon(out, bright if k % 2 else mid, (
                        (int(lx - tx), int(ly - ty)), (int(lx + nx), int(ly + ny)),
                        (int(lx + tx), int(ly + ty)), (int(lx - nx), int(ly - ny))))
                if age < 2:
                    pygame.draw.circle(out, deep, (c, c), 3 + power)
                    pygame.draw.circle(out, bright, (c, c), 1 + power)
            elif kind == "water":
                # A crown of shards opening out, a thin ring behind them
                count = 6 + power
                r = 3 + (reach - 4) * min(1.0, (age + 1) / 6.0)
                shard = max(1, 5 + power - age)
                if age < 5:
                    pygame.draw.circle(out, deep, (c, c), max(2, int(r * 0.75)), 1)
                for k in range(count):
                    a = k * 2 * math.pi / count - math.pi / 2
                    lx, ly = c + math.cos(a) * r, c + math.sin(a) * r
                    ox, oy = math.cos(a) * shard, math.sin(a) * shard
                    px, py = -oy * 0.45, ox * 0.45
                    pygame.draw.polygon(out, bright if k % 2 == 0 else mid, (
                        (int(lx + ox), int(ly + oy)), (int(lx + px), int(ly + py)),
                        (int(lx - ox * 0.6), int(ly - oy * 0.6)), (int(lx - px), int(ly - py))))
                if age < 2:
                    pygame.draw.circle(out, mid, (c, c), 4 + power)
                    pygame.draw.circle(out, bright, (c, c), 2 + power)
            elif kind == "dark":
                # A ring closing in on a dark heart, then a small burst
                if age < 5:
                    r = int(reach * (1.0 - age / 5.5))
                    pygame.draw.circle(out, deep, (c, c), max(3, r), 2)
                    if r > 6:
                        pygame.draw.circle(out, mid, (c, c), r - 3, 1)
                    pygame.draw.circle(out, deep, (c, c), 2 + age)
                else:
                    grow = age - 5
                    length = 5 + 2 * power + 3 * grow
                    inner = 0 if grow == 0 else 2 * grow + 1
                    for k in range(8):
                        a = k * math.pi / 4
                        ray = length if k % 2 == 0 else int(length * 0.6)
                        for step in range(inner, ray + 1):
                            out.fill(bright if grow < 2 else mid,
                                     (c + int(round(math.cos(a) * step)), c + int(round(math.sin(a) * step)), 1, 1))
                    if grow < 2:
                        pygame.draw.circle(out, deep, (c, c), 3 + power - grow)
            picture = self._pictures[key] = _finish(out, scale)
        return picture

    def _muzzle(self, age, power, scale):
        key = ("muzzle", age, power, scale)
        picture = self._pictures.get(key)
        if picture is None:
            r = 4 + 2 * power
            size = 2 * r + 3
            c = size // 2
            out = _keyed(size, size)
            if age == 0:
                for d in range(-r, r + 1):          # a four-point star
                    out.fill(WHITE, (c + d, c, 1, 1))
                    out.fill(WHITE, (c, c + d, 1, 1))
                for d in range(-(r // 2), r // 2 + 1):
                    out.fill(WHITE, (c + d, c + d, 1, 1))
                    out.fill(WHITE, (c + d, c - d, 1, 1))
                out.fill(WHITE, (c - 2, c - 2, 5, 5))
            elif age == 1:
                for d in range(-r - 1, r + 2):
                    out.fill(YELLOW, (c + d, c, 1, 1))
                    out.fill(YELLOW, (c, c + d, 1, 1))
                out.fill(WHITE, (c - 1, c - 1, 3, 3))
            elif age == 2:
                pygame.draw.circle(out, YELLOW, (c, c), max(2, r - 2), 1)
            else:
                for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r)):
                    out.fill(ORANGE, (c + dx, c + dy, 1, 1))
            picture = self._pictures[key] = _finish(out, scale)
        return picture

    def _burst(self, age, power, scale):
        """A hit's starburst: eight white rays, then thinner, then sparks."""
        key = ("burst", age, power, scale)
        picture = self._pictures.get(key)
        if picture is None:
            r = 11 + 3 * power + 2 * age
            size = 2 * r + 3
            c = size // 2
            out = _keyed(size, size)
            color = WHITE if age < 2 else YELLOW
            for k in range(8):
                angle = k * math.pi / 4 + (math.pi / 8 if age == 1 else 0)
                length = r if k % 2 == 0 else int(r * 0.6)
                inner = 0 if age == 0 else (r // 3 if age == 1 else r // 2)
                for d in range(inner, length + 1):
                    px = c + int(round(math.cos(angle) * d))
                    py = c + int(round(math.sin(angle) * d))
                    width = 2 if (age == 0 and d < length * 0.6) else 1
                    out.fill(color, (px - width // 2, py - width // 2, width, width))
            if age == 0:
                pygame.draw.circle(out, WHITE, (c, c), max(3, r // 3))
            picture = self._pictures[key] = _finish(out, scale)
        return picture

    def _ring(self, age, power, scale):
        key = ("ring", age, power, scale)
        picture = self._pictures.get(key)
        if picture is None:
            r = 6 + (5 + power) * age
            size = 2 * r + 3
            out = _keyed(size, size)
            color = WHITE if age == 0 else (YELLOW if age < 3 else ORANGE)
            pygame.draw.circle(out, color, (size // 2, size // 2), r, 2 if age < 2 else 1)
            if age >= 3:                             # breaking up
                for k in range(0, size, 3):
                    out.fill(KEY, (k, 0, 1, size))
            picture = self._pictures[key] = _finish(out, scale)
        return picture

    def _shadow(self, width, scale):
        key = ("shadow", width, scale)
        picture = self._pictures.get(key)
        if picture is None:
            height = max(3, width // 4)
            out = _keyed(width, height)
            a, b = width / 2.0, height / 2.0
            for j in range(height):
                for i in range(width):
                    if ((i + 0.5 - a) / a) ** 2 + ((j + 0.5 - b) / b) ** 2 <= 1.0:
                        out.fill(SHADOW, (i, j, 1, 1))
            picture = _finish(out, scale)
            # Half dark: the whole picture at half strength (it was a checker
            # of dark dots until 2026-11-11; owner: "no checkered patterns
            # anywhere"). A colour key and a surface alpha keep the RLE blit.
            picture.set_alpha(SHADOW_ALPHA, pygame.RLEACCEL)
            self._pictures[key] = picture
        return picture

    # ------------------------------------------------------------ drawing
    def shadow(self, surface, cx, bottom, width):
        """A half-dark shadow *width* screen pixels wide, centred on *cx*,
        its lower edge on *bottom*."""
        s = _scale()
        picture = self._shadow(max(4, int(width // s)), s)
        surface.blit(picture, (int(cx) - picture.get_width() // 2, int(bottom) - picture.get_height()))

    def draw(self, surface):
        """The flashes and particles, over everything else."""
        self.update()
        s = _scale()
        draw = {"muzzle": self._muzzle, "ring": self._ring, "burst": self._burst, "boom": self._boom}
        for flash in self.flashes:
            x, y, age, kind, power = flash[:5]
            if kind in draw:
                picture = draw[kind](age, power, s)
            else:
                picture = self._look_picture(kind, age, power, s, flash[5])
            surface.blit(picture, (x - picture.get_width() // 2, y - picture.get_height() // 2))
        for p in self.particles:
            size = p[6] if p[4] > 2 else max(1, p[6] // 2)
            surface.fill(p[5], (int(p[0]), int(p[1]), size, size))

    def apply_shake(self, surface):
        """The camera shake: the finished frame moved a pixel or few."""
        dx, dy = self.offset
        if dx or dy:
            s = _scale()
            surface.scroll(dx * s, dy * s)

    def busy(self):
        """Whether anything is still flying or flashing."""
        return bool(self.particles or self.flashes or self._shake_steps)
