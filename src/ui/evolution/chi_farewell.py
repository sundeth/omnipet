"""
A Tamagotchi's death: its farewell (owner, 2026-12-21: "ok a custom animation
for death, I want to see the mockup"; of the mockup,
utilities/claude/ui_rework/chi_death_mockup.py: "mockup is a go")
=========================================================================

Every pet of a module drawn in the `_chi` format (utils.chi_format) plays this
when it dies (utils.evolution_shows.farewell, queued by GamePet._die), through
the evolution cutscene's kind "farewell", over the main screen, which goes on
behind it the whole time (scenes.scene_evolution.MainScreen: the party but the
pet that died, moving as usual).

The device (the English GEN1, read off its running program on 2026-12-21:
utilities/TAMAGOTCHI/sprites_draft/moments.json "dying"): the pet in its sick
pose, the skull beside it coming and going, for 2.4 s while one tone sounds
twice; then the angel, two clusters of stars twinkling at its left, until a
new egg. With Flashy Effects off it is that:

    omen    2.6   the pet sick where it stood (the screen's middle, on its
                  ground), its two drawings; the skull on and off every
                  0.75 s; the device's tone (sound "chi_death")
    name    3.5   the angel where the pet was, the stars at its left
    exit    0.35

With Flashy Effects (ours, the mockup):

    omen    2.6   as the device
    night   1.4   the room darkens to night; the pet gives way to the angel
    rise    3.2   the angel rises to the sky's middle, swaying a dot each
                  way; the device's stars come out one by one round it
    name    3.5   a plate under it: its name, its age and its weight
    exit    0.8   the night lifts as the angel comes back down where the pet
                  stood: its grave (the module's dead override is the angel)

A or a tap skips to the plate, another ends it (the cutscene's own rules).

The art is the module's: the pet's own sick drawings (its `_chi` set), its
skull (overrides "sick"), its angel (overrides "dead", the grave), and the
stars (props/props.json "ending": ui.spa_art.ending_stars); each in the format
the pet is drawn in. A Dot pet's room darkens only so far (NIGHT_DOT): the
device's dark dots stay seen on it. Without the module's stars there are
none; without its angel the pet's own idle stands in.

Flash safety: nothing alternates faster than 0.5 s (the stars, the pet's
drawings), the skull every 0.75 s; the night comes in 1.4 s and goes in 0.8.

Pi Zero 2W: every picture is scaled once and colour-keyed (RLE), no
per-pixel alpha; a frame is the main screen, one multiply fill (the night),
and a few blits.
"""
import math

import pygame

from ui.evolution.layers import WHITE, clamp01, ease_in, ease_out, mix

#: The device's beats (s)
OMEN = 2.6
SKULL = 0.75
DEVICE_NAME, DEVICE_EXIT = 3.5, 0.35
#: Ours
FADE, RISE, NAME, EXIT = 1.4, 3.2, 3.5, 0.8
#: A drawing of the pet, of the stars (s)
FRAME, TWINKLE = 0.5, 0.5
#: A cluster of stars more (s), and the seconds one takes to come out
STAR_EVERY, STAR_IN = 0.45, 0.4
#: The plate's fade (s)
PLATE_IN = 0.6
#: The night (multiplied into the room), and how far a Dot pet's room goes
NIGHT = (84, 92, 150)
NIGHT_DOT = 0.35
#: Where the angel's middle ends, a share of the screen's height
SKY = 0.35
#: The stars' clusters on the 240 canvas (top-left) and their twinkle's phase;
#: never lower than the pets' heads
STARS = ((14, 30, 0.0), (178, 26, 0.25), (10, 104, 0.1), (184, 98, 0.35))
#: Pixels a star dot is on the 240 canvas (the device's dots at 3x)
STAR_DOT = 3
#: The plate: its middle a share of the screen's height down, its colours
PLATE_Y = 0.74
PLATE_BG, PLATE_LINE, PLATE_TEXT = (28, 30, 58), (236, 160, 16), (255, 250, 220)
#: The colour key of the keyed pictures
KEY = (255, 0, 255)
#: The room when neither the main screen nor its last frame is at hand
ROOM = (244, 244, 236)
#: Its sound: the device's tone, at the start
CUES = (("omen", 0.0, "chi_death"),)


def beats(lively):
    """The storyboard's beats: with Flashy Effects (*lively*), or the device's."""
    if lively:
        return (("omen", OMEN), ("night", FADE), ("rise", RISE), ("name", NAME), ("exit", EXIT))
    return (("omen", OMEN), ("name", DEVICE_NAME), ("exit", DEVICE_EXIT))


def keyed(picture, size):
    """*picture* at *size* (nearest), colour-keyed on KEY with RLE: no
    per-pixel alpha."""
    scaled = pygame.transform.scale(picture, (max(1, int(size[0])), max(1, int(size[1]))))
    out = pygame.Surface(scaled.get_size())
    out.fill(KEY)
    out.blit(scaled, (0, 0))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def draw_room(surface, cut, holder):
    """The main screen behind a `_chi` show: live (the scene's), else the
    game's last frame (scaled once to the screen, kept as *holder*'s
    ``_snapshot``; its ``_size`` is the screen's), else a plain light room."""
    if cut.world is not None:
        cut.world.draw(surface)
        return
    snapshot = cut.snapshot
    if snapshot is not None:
        if snapshot.get_size() != holder._size:
            if holder._snapshot is None:
                holder._snapshot = pygame.transform.scale(snapshot, holder._size)
            snapshot = holder._snapshot
        surface.blit(snapshot, (0, 0))
        return
    surface.fill(ROOM)


def name_plate(name, parts, unit, w, h, y=PLATE_Y, colours=(PLATE_BG, PLATE_LINE, PLATE_TEXT)):
    """A name on its plate, *parts* on a line under it, at the screen's scale:
    (plate, its top-left), its middle *y* of the screen's height down (the
    `_chi` evolution's plate is this one in the new form's colours)."""
    from ui.ui_constants import TEXT_FONT
    from utils.asset_utils import base_font
    background, edge, ink = colours
    title = base_font(TEXT_FONT, 32).render(name, False, ink)
    line = base_font(TEXT_FONT, 16).render("    ".join(parts), False, ink) if parts else None
    pw = max(title.get_width(), line.get_width() if line else 0) + 20
    ph = title.get_height() + (line.get_height() if line else 0) + 10
    plate = pygame.Surface((pw, ph))
    plate.fill(background)
    pygame.draw.rect(plate, edge, plate.get_rect(), 1)
    plate.blit(title, ((pw - title.get_width()) // 2, 4))
    if line:
        plate.blit(line, ((pw - line.get_width()) // 2, 4 + title.get_height()))
    scale = max(1, int(round(unit)))
    if scale > 1:
        plate = pygame.transform.scale(plate, (pw * scale, ph * scale))
    return plate, ((w - plate.get_width()) // 2, int(y * h) - plate.get_height() // 2)


class ChiFarewell:
    """Draws a farewell for the cutscene *cut* (its show's ``farewell``: the
    angel, the skull, the stars, the age, the weight, Dot or not)."""

    def __init__(self, cut):
        show = cut.show
        data = dict(getattr(show, "farewell", None) or {})
        self.lively = "night" in cut.starts
        self.starts, self.lengths = cut.starts, cut.lengths
        self.name = show.from_name
        self.sick_art = [f for f in show.from_frames if f is not None]
        self.angel_art = data.get("angel") or (self.sick_art[0] if self.sick_art else None)
        self.skull_art = data.get("skull")
        self.star_art = [f for f in data.get("stars") or () if f is not None]
        self.dot = bool(data.get("dot"))
        self.age, self.weight = data.get("age"), data.get("weight") or ""
        self._size = None
        self._spot = None
        self._snapshot = None
        self.plate = None
        #: What the last draw put on screen: [(what, detail)] (tests)
        self.shown = []

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _layout(self, size, cut):
        from core import runtime_globals
        w, h = size
        self._size, self._snapshot = size, None
        unit = self.unit = min(w, h) / 240.0
        world = cut.world
        if world is not None:
            spot = pygame.Rect(world.spot)
        else:
            from utils.pet_utils import _ground_baseline_y
            pw, ph = runtime_globals.PET_WIDTH, runtime_globals.PET_HEIGHT
            spot = pygame.Rect((w - pw) // 2, _ground_baseline_y() - ph, pw, ph)
        self._spot = spot
        self.sick = [keyed(f, spot.size) for f in self.sick_art]
        self.angel = keyed(self.angel_art, spot.size) if self.angel_art is not None else None
        k = spot.w / 48.0
        self.skull = keyed(self.skull_art, (24 * k, 24 * k)) if self.skull_art is not None else None
        dot = max(1, int(round(STAR_DOT * unit)))
        self.stars = [keyed(f, (f.get_width() * dot, f.get_height() * dot)) for f in self.star_art]
        # In the sky: above the pets' heads, which walk below (the mockup
        # left out a cluster where a pet stood; here they move)
        sh = self.stars[0].get_height() if self.stars else 0
        sky_floor = spot.top - sh - int(round(2 * unit))
        self.star_spots = [(int(round(x * unit)), min(int(round(y * unit)), sky_floor), phase) for x, y, phase in STARS]
        # The device's place for them: at the angel's left, level with it
        sw = self.stars[0].get_width() if self.stars else 0
        self.device_stars = (spot.left - sw, spot.top + (spot.h - (self.stars[0].get_height() if self.stars else 0)) // 2)
        if world is not None:
            # The pets beside it keep clear of the skull (_skull: a third of
            # it over the spot, the rest past its right) and, the device's
            # way, of the stars at its left
            skull = self.skull.get_width() - self.skull.get_width() // 3 if self.skull is not None else 0
            world.room = (0 if self.lively else sw, skull)
        self.sky = (w // 2, int(round(SKY * h)))
        self.plate = self._plate(unit, w, h)

    def _plate(self, unit, w, h):
        """The name, the age and the weight on their plate, at the screen's
        scale."""
        parts = []
        if self.age is not None:
            parts.append("Age %d" % int(self.age))
        if self.weight:
            parts.append(str(self.weight))
        plate_, self.plate_pos = name_plate(self.name, parts, unit, w, h)
        return plate_

    # ------------------------------------------------------------------
    # Pieces
    # ------------------------------------------------------------------
    def _world(self, surface, cut):
        draw_room(surface, cut, self)

    def _night(self, surface, k):
        """The room *k* of the way to night (a Dot pet's only so far)."""
        k = clamp01(k) * (NIGHT_DOT if self.dot else 1.0)
        if k > 0:
            surface.fill(mix(WHITE, NIGHT, k), special_flags=pygame.BLEND_MULT)
        self.shown.append(("night", round(k, 3)))

    def _blit(self, surface, picture, pos, alpha=1.0):
        if picture is None or alpha <= 0:
            return
        picture.set_alpha(None if alpha >= 1 else int(255 * alpha))
        surface.blit(picture, pos)

    def _sick(self, surface, cut, alpha=1.0):
        if not self.sick:
            return
        frame = self.sick[int(cut.clock / FRAME) % len(self.sick)]
        self._blit(surface, frame, self._spot.topleft, alpha)
        self.shown.append(("sick", self.sick.index(frame)))

    def _skull(self, surface, cut):
        if self.skull is None or int(cut.t / SKULL) % 2 == 0:
            return
        spot = self._spot
        surface.blit(self.skull, (spot.right - self.skull.get_width() // 3, spot.top - self.skull.get_height() // 3))
        self.shown.append(("skull", True))

    def _angel(self, surface, pos, alpha=1.0):
        self._blit(surface, self.angel, pos, alpha)
        self.shown.append(("angel", tuple(pos)))

    def _stars(self, surface, cut, alpha=1.0):
        """Ours: the clusters round the sky, one more every STAR_EVERY s from
        well into the night."""
        if not self.stars:
            return
        born0 = self.starts["night"] + 0.6 * self.lengths["night"]
        out = 0
        for i, (x, y, phase) in enumerate(self.star_spots):
            born = born0 + i * STAR_EVERY
            if cut.t < born:
                continue
            frame = self.stars[int((cut.clock + phase) / TWINKLE) % len(self.stars)]
            self._blit(surface, frame, (x, y), min(1.0, (cut.t - born) / STAR_IN) * alpha)
            out += 1
        self.shown.append(("stars", out))

    def _risen(self, cut):
        """Where the angel is (top-left) at the storyboard's time."""
        spot = self._spot
        r = clamp01((cut.t - self.starts["rise"]) / self.lengths["rise"])
        r = ease_out(r) if r < 1 else 1.0
        dot = max(1, spot.w // 16)
        s = cut.t - self.starts["rise"]
        sway = int(round(math.sin(s * math.pi / (1.0 if r < 1 else 1.5)) * dot))
        cx = spot.centerx + (self.sky[0] - spot.centerx) * r
        top = spot.top + (self.sky[1] - spot.h // 2 - spot.top) * r
        return int(cx - spot.w / 2) + sway, int(top)

    # ------------------------------------------------------------------
    # Draw
    # ------------------------------------------------------------------
    def draw(self, surface, cut):
        size = surface.get_size()
        if size != self._size:
            self._layout(size, cut)
        self.shown = []
        self._world(surface, cut)
        beat, p = cut.beat()
        if not self.lively and beat != "omen":
            self._draw_device(surface, cut)
            return
        getattr(self, "_draw_" + beat)(surface, cut, p)

    def _draw_omen(self, surface, cut, p):
        self._sick(surface, cut)
        self._skull(surface, cut)

    def _draw_device(self, surface, cut):
        """The device's ending: the angel where the pet was, its stars at its
        left, twinkling."""
        if self.stars:
            s = cut.t - self.starts["name"]
            surface.blit(self.stars[int(max(0.0, s) / TWINKLE) % len(self.stars)], self.device_stars)
            self.shown.append(("stars", 1))
        self._angel(surface, self._spot.topleft)

    def _draw_night(self, surface, cut, p):
        k = p * p * (3 - 2 * p)
        self._night(surface, k)
        self._sick(surface, cut, 1 - k)
        self._angel(surface, self._spot.topleft, k)

    def _draw_rise(self, surface, cut, p):
        self._night(surface, 1.0)
        self._stars(surface, cut)
        self._angel(surface, self._risen(cut))

    def _draw_name(self, surface, cut, p):
        self._draw_rise(surface, cut, 1.0)
        a = clamp01((cut.t - self.starts["name"]) / PLATE_IN)
        self._blit(surface, self.plate, self.plate_pos, a)
        self.shown.append(("plate", round(a, 3)))

    def _draw_exit(self, surface, cut, p):
        """The night lifts; the angel comes back down where the pet stood."""
        q = ease_in(p)
        self._night(surface, 1 - q)
        self._stars(surface, cut, 1 - q)
        top_sky = self._risen(cut)
        spot = self._spot.topleft
        self._angel(surface, (int(top_sky[0] + (spot[0] - top_sky[0]) * q), int(top_sky[1] + (spot[1] - top_sky[1]) * q)))
        self._blit(surface, self.plate, self.plate_pos, 1 - q)
