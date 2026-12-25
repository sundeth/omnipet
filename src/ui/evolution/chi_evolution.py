"""
A Tamagotchi's evolution and hatching (owner, 2026-12-21: "evolution we want
a custom scene with its own music"; "custom chi evolutions ... or just make
ours like with the other modules")
=========================================================================

Every form change of a pet drawn in the `_chi` format (utils.chi_format)
plays this: the evolution cutscene's kind "chi", which ui.evolution.shows
builds for a `_chi` module's evolution, item evolution or hatching. It plays
on the main screen, which goes on behind it the whole time
(scenes.scene_evolution.MainScreen: the party but the pet that changes).

The device (the English GEN1, read off its running program on 2026-12-21:
utilities/TAMAGOTCHI/sprites_draft/moments.json "evolving: ..."): its tune
(2.6 s) as the screen closes in seven steps, a row in four at a time,
half-dotted, then the same rows solid; dark; the old pet back for 2.7 s; the
screen closes again in silence; dark; the new pet. Its half-dotted rows are
a checkered pattern, which the game never draws (owner, 2026-11-11): here
they are rows at half the light (the screen multiplied by grey), and the
solid ones the device's ink. With Flashy Effects off it is that:

    call    0.35  the pet where it stood (the screen's middle, on its
                  ground); the device's tune (sound "chi_evolution")
    close   2.77  the screen's sixteen rows close, 0.395 s a step: rows 1,
                  5, 9 and 13 half, then 3, 7, 11, 15, then 0, 4, 8, 12,
                  then 2, 6, 10, 14; then solid in the same order
    dark    0.43  all of it
    again   2.71  the old pet back
    close2  2.66  closing again, 0.38 s a step, in silence
    dark2   0.53
    name    3.0   the new pet
    exit    0.35

With Flashy Effects (ours) the same beats, under the module's song (its
`evolution_music`: modules/TAMA/music/chi_evolution.ogg, made by
utilities/TAMAGOTCHI/tools/build_chi_music.py, which opens with the device's
tune and hits on the reveal; without a song of the module's, or with the
music off, the device's tune):

    call        a glow comes up round the pet, in the new form's colour
    close       blinds slide across the rows in the device's order, from
                alternate sides: thin, in that colour, first, then full in
                its deep shade (a bright colour across the screen would
                glare)
    dark        the blinds shut, the module's stars twinkling on the pet
    again       the blinds slide away: the old pet hops, its glow pulsing,
                stars gliding in from the screen's sides to beside it (the
                pets beside it keep clear: MainScreen.room)
    close2      shut again
    dark2       three clusters of stars on it
    name        the blinds part from the pet's row outwards: the new form in
                its joy, the star clusters bursting out from it to beside it,
                its plate (its name) above it in its colours
    exit    0.6 the plate and the stars fade

The hatching (variant "hatch"): the egg wobbles, its two drawings quicker as
it goes (0.78, 0.63, 0.35, 0.33, 0.29, 0.63 s, as the device), while it
cracks (sound "chi_hatch"); then its burst drawing for 2.07 s; then the
baby. Ours adds the glow, stars gliding in, the stars bursting from the
burst, the baby's joy and the plate. No song either way.

A or a tap skips to the new form, another ends it (the cutscene's own rules).

The art is the module's: the forms' own `_chi` drawings (idle 0-1, joy 4-5;
an egg's wobble 0-1 and burst 5) in the format the pet is drawn in, its stars
(props.json "ending": ui.spa_art.ending_stars), and the colour of the new
form's Color set (ui.evolution.shows.chi).

Flash safety: nothing alternates faster than 0.29 s (the egg at its
quickest, as the device); the glow and the hop every 0.5 s; the device's
dark comes in steps and holds 0.43 s at least; ours slides, never cuts. No
white, no red.

Pi Zero 2W: every picture is scaled once and colour-keyed (RLE), no
per-pixel alpha; a frame is the main screen, at most sixteen rectangle
fills (and their seams), and a few blits.
"""
import pygame

from ui.evolution.chi_farewell import KEY, PLATE_IN, draw_room, keyed, name_plate
from ui.evolution.layers import BLACK, WHITE, clamp01, ease_in, ease_out, mix

#: The device's beats (s): the call before the screen closes, a step of the
#: first closing and of the second, the dark after each, the old pet back
CALL = 0.35
STEP, STEP2 = 0.395, 0.38
STEPS = 7
DARK, DARK2 = 0.43, 0.53
AGAIN = 2.71
NAME = 3.0
DEVICE_EXIT, EXIT = 0.35, 0.6
#: The hatching: each of the egg's drawings in turn (s), its burst, the baby
WOBBLES = (0.78, 0.63, 0.35, 0.33, 0.29, 0.63)
WOBBLE = round(sum(WOBBLES), 2)
BURST = 2.07
HATCH_NAME = 2.5
#: The screen's rows (the device's sixteen) and the order their groups (a
#: row in four: the row's number mod 4) close in
ROWS = 16
ORDER = (1, 3, 0, 2)
#: The device's ink, and its half-dotted rows' light (multiplied in)
INK = (16, 16, 20)
HALF = (128, 128, 128)
#: A drawing of a pet, the glow's pulse and the hop, a twinkle (s)
FRAME, GLOW, TWINKLE = 0.5, 0.5, 0.5
#: Pixels a star dot is on the 240 canvas (the device's dots at 3x)
STAR_DOT = 3
#: A blind's slide (s), and how far apart the rows open (s)
SLIDE, PART = 0.3, 0.04
#: The stars' burst (s), and their gathering into the egg before it (s)
BURST_OUT, GATHER = 0.8, 0.5
#: The colour when the new form has none (Tamatchi's pink)
DEFAULT = (233, 94, 153)
#: The device's sounds: its tune as the screen closes (unless the song plays:
#: it opens with it), the egg cracking as it wobbles
CALL_CUE = (("call", 0.0, "chi_evolution"),)
HATCH_CUE = (("wobble", 0.16, "chi_hatch"),)


def beats(lively, variant=""):
    """The storyboard's beats: with Flashy Effects (*lively*), or the
    device's; *variant* "hatch" the hatching."""
    leave = EXIT if lively else DEVICE_EXIT
    if variant == "hatch":
        return (("wobble", WOBBLE), ("burst", BURST), ("name", HATCH_NAME), ("exit", leave))
    return (("call", CALL), ("close", STEPS * STEP), ("dark", DARK), ("again", AGAIN),
            ("close2", STEPS * STEP2), ("dark2", DARK2), ("name", NAME), ("exit", leave))


def cues(variant, song):
    """Its sounds: the device's, but no tune where the *song* plays."""
    if variant == "hatch":
        return HATCH_CUE
    return () if song else CALL_CUE


def levels(step):
    """Each row group's state at closing step *step* (7: all dark): {group:
    0 open, 1 half, 2 solid}."""
    return {group: 0 if step < i else 1 if step < i + 4 else 2 for i, group in enumerate(ORDER)}


def _silhouette(picture, colour, grow):
    """*picture*'s shape in *colour*, *grow* pixels bigger all round,
    colour-keyed (RLE)."""
    w, h = picture.get_size()
    mask = pygame.mask.from_surface(picture)
    flat = pygame.Surface((w, h))
    mask.to_surface(flat, setcolor=colour, unsetcolor=KEY)
    flat.set_colorkey(KEY)
    out = pygame.Surface((w + 2 * grow, h + 2 * grow))
    out.fill(KEY)
    for dx in (-grow, 0, grow):
        for dy in (-grow, 0, grow):
            out.blit(flat, (grow + dx, grow + dy))
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


class ChiEvolution:
    """Draws a `_chi` evolution or hatching for the cutscene *cut* (its
    show's ``chi``: the forms' drawings, the egg's burst, the stars, the
    colour)."""

    def __init__(self, cut):
        from ui.fx_settings import flashy
        show = cut.show
        data = dict(getattr(show, "chi", None) or {})
        # (the storyboard read the same setting as the cutscene started)
        self.lively = bool(flashy())
        self.variant = "hatch" if show.style == "hatch" else ""
        self.starts, self.lengths = cut.starts, cut.lengths
        self.name = show.to_name
        self.old_art = [f for f in data.get("old") or show.from_frames[:2] if f is not None]
        self.new_art = [f for f in data.get("new") or show.to_frames[:2] if f is not None]
        self.joy_art = [f for f in data.get("joy") or () if f is not None] or self.new_art
        self.burst_art = data.get("burst")
        self.star_art = [f for f in data.get("stars") or () if f is not None]
        # The thin blinds in its colour, the shut ones and the plate deep
        # (a bright colour across the screen would glare), their seams
        # deeper, its glow light
        theme = tuple(data.get("colour") or DEFAULT)
        self.theme, self.light = theme, mix(theme, WHITE, 0.55)
        self.curtain, self.deep = mix(theme, BLACK, 0.55), mix(theme, BLACK, 0.75)
        self._size = None
        self._snapshot = None
        self._glows = {}
        #: What the last draw put on screen: [(what, detail)] (tests)
        self.shown = []

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _layout(self, size, cut):
        from core import runtime_globals
        w, h = size
        self._size, self._snapshot, self._glows = size, None, {}
        unit = self.unit = min(w, h) / 240.0
        if cut.world is not None:
            spot = pygame.Rect(cut.world.spot)
        else:
            from utils.pet_utils import _ground_baseline_y
            pw, ph = runtime_globals.PET_WIDTH, runtime_globals.PET_HEIGHT
            spot = pygame.Rect((w - pw) // 2, _ground_baseline_y() - ph, pw, ph)
        self._spot = spot
        self.old = [keyed(f, spot.size) for f in self.old_art]
        self.new = [keyed(f, spot.size) for f in self.new_art]
        self.joy = [keyed(f, spot.size) for f in self.joy_art]
        self.burst = keyed(self.burst_art, spot.size) if self.burst_art is not None else None
        self.dot = max(1, spot.w // 16)
        star = max(1, int(round(STAR_DOT * unit)))
        self.stars = [keyed(f, (f.get_width() * star, f.get_height() * star)) for f in self.star_art]
        edges = [int(round(r * h / ROWS)) for r in range(ROWS + 1)]
        self.rows = [pygame.Rect(0, edges[r], w, edges[r + 1] - edges[r]) for r in range(ROWS)]
        self.pet_row = min(ROWS - 1, max(0, int(spot.centery * ROWS / h)))
        self.seam = max(1, int(round(unit)))
        # Where the stars settle: beside the pet, two a side (the pets
        # beside it keep clear of them: MainScreen.room), and where they
        # glide in from (off the screen's sides, at their heights)
        sw = self.stars[0].get_width() if self.stars else 0
        cx, cy = spot.center
        self.round_pet = ((spot.left - sw, cy - sw), (spot.right, cy - sw),
                          (spot.left - sw, spot.bottom - sw), (spot.right, spot.bottom - sw))
        self.sides = tuple((-sw if x < cx else w, y) for x, y in self.round_pet)
        if cut.world is not None:
            cut.world.room = (sw, sw) if self.lively else (0, 0)
        # Its name above it and above the stars, in its colours
        plate, pos = name_plate(self.name, [], unit, w, h, colours=(self.curtain, self.light, WHITE))
        self.plate = plate
        bottom = min(spot.top - int(round(6 * unit)), cy - sw - int(round(4 * unit)))
        self.plate_pos = (pos[0], max(2, bottom - plate.get_height()))

    def _glow(self, picture):
        """*picture*'s glow: its shape a dot bigger all round, light."""
        key = id(picture)
        if key not in self._glows:
            self._glows[key] = _silhouette(picture, self.light, self.dot)
        return self._glows[key]

    # ------------------------------------------------------------------
    # Pieces
    # ------------------------------------------------------------------
    def _since(self, cut, beat):
        return cut.t - self.starts[beat]

    def _pet(self, surface, cut, frames, what, lift=0, glow=False, alpha=1.0):
        """One of *frames* by the clock at the spot, *lift* pixels up, with
        its glow behind."""
        if not frames:
            return
        i = int(cut.clock / FRAME) % len(frames)
        x, y = self._spot.left, self._spot.top - lift
        if glow:
            halo = self._glow(frames[i])
            halo.set_alpha(None if alpha >= 1 else int(255 * alpha))
            surface.blit(halo, (x - self.dot, y - self.dot))
            self.shown.append(("glow", round(alpha, 3)))
        surface.blit(frames[i], (x, y))
        self.shown.append((what, i))

    def _star(self, surface, cut, pos, alpha=1.0, phase=0.0):
        if not self.stars or alpha <= 0:
            return
        frame = self.stars[int((cut.clock + phase) / TWINKLE) % len(self.stars)]
        frame.set_alpha(None if alpha >= 1 else int(255 * alpha))
        surface.blit(frame, (int(pos[0]), int(pos[1])))

    def _on_pet(self, surface, cut, count):
        """*count* clusters on the pet: one on it, then one each side."""
        sw = self.stars[0].get_width() if self.stars else 0
        cx, cy = self._spot.center
        spots = ((cx - sw / 2, cy - sw / 2), (cx - sw / 2 - self._spot.w * 0.7, cy - sw * 0.7),
                 (cx - sw / 2 + self._spot.w * 0.7, cy - sw * 0.7))[:count]
        for i, pos in enumerate(spots):
            self._star(surface, cut, pos, phase=0.25 * i)
        self.shown.append(("stars", len(spots) if self.stars else 0))

    def _drift(self, surface, cut, beat, gather=False):
        """Stars gliding in from the screen's sides to beside the pet, one
        after another through *beat*; *gather*: drawn into it over the
        beat's last GATHER s (the egg's, before its burst sends them out)."""
        if not self.stars:
            return
        s, length = self._since(cut, beat), self.lengths[beat]
        sw = self.stars[0].get_width()
        middle = (self._spot.centerx - sw / 2, self._spot.centery - sw / 2)
        pull = ease_in(clamp01((s - (length - GATHER)) / GATHER)) if gather else 0.0
        out = 0
        for i, (a, b) in enumerate(zip(self.sides, self.round_pet)):
            k = clamp01((s - 0.15 - 0.3 * i) / (0.55 * length))
            if k <= 0:
                continue
            q = ease_out(k)
            x, y = a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q
            x, y = x + (middle[0] - x) * pull, y + (middle[1] - y) * pull
            self._star(surface, cut, (x, y), min(1.0, 2 * k), 0.2 * i)
            out += 1
        self.shown.append(("stars", out))

    def _burst_stars(self, surface, cut, beat, alpha=1.0):
        """Clusters bursting out from the pet and twinkling where they land,
        beside it."""
        if not self.stars:
            return
        sw = self.stars[0].get_width()
        x0, y0 = self._spot.centerx - sw / 2, self._spot.centery - sw / 2
        q = ease_out(clamp01(self._since(cut, beat) / BURST_OUT)) if beat != "exit" else 1.0
        for i, (x, y) in enumerate(self.round_pet):
            self._star(surface, cut, (x0 + (x - x0) * q, y0 + (y - y0) * q), alpha * min(1.0, 0.3 + q), 0.17 * i)
        self.shown.append(("stars", len(self.round_pet)))

    # The device's rows
    def _rows(self, surface, step):
        state = levels(step)
        for r, rect in enumerate(self.rows):
            level = state[r % 4]
            if level == 1:
                surface.fill(HALF, rect, special_flags=pygame.BLEND_MULT)
            elif level == 2:
                surface.fill(INK, rect)
        self.shown.append(("rows", step))

    # Our blinds
    def _blind(self, surface, r, cover, full, side):
        """Row *r*'s blind *cover* of the way across from *side* (-1 the
        left, 1 the right, 0 both from the middle), *full* of its height (a
        third at least: thin and light, then the colour)."""
        if cover <= 0:
            return 0
        rect = self.rows[r]
        height = max(1, int(round(rect.h * (1 / 3 + 2 / 3 * full))))
        top = rect.top + (rect.h - height) // 2
        width = int(round(rect.w * min(1.0, cover)))
        colour = self.curtain if full >= 1 else mix(self.theme, self.curtain, full)
        if side < 0:
            box = pygame.Rect(0, top, width, height)
        elif side > 0:
            box = pygame.Rect(rect.w - width, top, width, height)
        else:
            half = width // 2
            surface.fill(colour, pygame.Rect(0, top, half, height))
            box = pygame.Rect(rect.w - half, top, half, height)
        surface.fill(colour, box)
        if full >= 1 and cover >= 1:
            surface.fill(self.deep, pygame.Rect(0, rect.bottom - self.seam, rect.w, self.seam))
        return 1 if cover >= 1 and full >= 1 else 0

    def _closing(self, surface, s, step):
        """The blinds closing, *s* into it, a step every *step* s: each group
        slides in thin and light on its first step, fills on its second."""
        shut = 0
        for i, group in enumerate(ORDER):
            side = -1 if i % 2 == 0 else 1
            cover = ease_out(clamp01((s - i * step) / SLIDE))
            full = ease_out(clamp01((s - (i + 4) * step) / SLIDE))
            for r in range(group, ROWS, 4):
                shut += self._blind(surface, r, cover, full, side)
        self.shown.append(("blinds", shut))

    def _shut(self, surface):
        for r in range(ROWS):
            self._blind(surface, r, 1.0, 1.0, -1)
        self.shown.append(("blinds", ROWS))

    def _opening(self, surface, s, parting=False):
        """The blinds sliding away *s* into it: back to their sides in the
        order they came (*parting*: from the pet's row outwards, each to
        both sides)."""
        shut = 0
        for r in range(ROWS):
            if parting:
                start, side = abs(r - self.pet_row) * PART, 0
            else:
                i = ORDER.index(r % 4)
                start, side = i * 0.08, -1 if i % 2 == 0 else 1
            shut += self._blind(surface, r, 1.0 - ease_in(clamp01((s - start) / SLIDE)), 1.0, side)
        self.shown.append(("blinds", shut))

    # ------------------------------------------------------------------
    # Draw
    # ------------------------------------------------------------------
    def draw(self, surface, cut):
        size = surface.get_size()
        if size != self._size:
            self._layout(size, cut)
        self.shown = []
        beat, p = cut.beat()
        if beat in ("dark", "dark2") and not self.lively:
            surface.fill(INK)
            self.shown.append(("ink", True))
            return
        draw_room(surface, cut, self)
        if self.variant == "hatch":
            (self._hatch_lively if self.lively else self._hatch_device)(surface, cut, beat)
        elif self.lively:
            self._lively(surface, cut, beat)
        else:
            self._device(surface, cut, beat)

    def _device(self, surface, cut, beat):
        if beat in ("name", "exit"):
            self._pet(surface, cut, self.new, "new")
            return
        self._pet(surface, cut, self.old, "old")
        if beat in ("close", "close2"):
            step = STEP if beat == "close" else STEP2
            self._rows(surface, min(STEPS - 1, int(self._since(cut, beat) / step)))

    def _egg(self, cut):
        """The egg's drawing at the device's pace."""
        s, at, i = self._since(cut, "wobble"), 0.0, 0
        for i, length in enumerate(WOBBLES):
            at += length
            if s < at:
                break
        frames = self.old
        if frames:
            n = i % len(frames)
            return frames[n], n
        return None, 0

    def _hatch_device(self, surface, cut, beat):
        if beat == "wobble":
            egg, n = self._egg(cut)
            if egg is not None:
                surface.blit(egg, self._spot.topleft)
                self.shown.append(("egg", n))
        elif beat == "burst":
            self._burst_picture(surface)
        else:
            self._pet(surface, cut, self.new, "new")

    def _burst_picture(self, surface):
        """The egg's burst drawing (no glow: its scattered dots would make a
        block of light)."""
        picture = self.burst or (self.old[-1] if self.old else None)
        if picture is None:
            return
        surface.blit(picture, self._spot.topleft)
        self.shown.append(("burst", True))

    def _pulse(self, cut):
        """The glow's strength: on and off every GLOW s (half, then full)."""
        return 1.0 if int(cut.clock / GLOW) % 2 == 0 else 0.5

    def _lively(self, surface, cut, beat):
        s = self._since(cut, beat)
        if beat == "call":
            self._pet(surface, cut, self.old, "old", glow=True, alpha=clamp01(s / CALL))
        elif beat == "close":
            self._pet(surface, cut, self.old, "old", glow=True)
            self._closing(surface, s, STEP)
        elif beat in ("dark", "dark2"):
            self._shut(surface)
            self._on_pet(surface, cut, 1 if beat == "dark" else 3)
        elif beat == "again":
            hop = self.dot if int(cut.clock / GLOW) % 2 else 0
            self._pet(surface, cut, self.old, "old", lift=hop, glow=True, alpha=self._pulse(cut))
            self._drift(surface, cut, "again")
            self._opening(surface, s)
        elif beat == "close2":
            self._pet(surface, cut, self.old, "old", glow=True)
            self._drift(surface, cut, "again")
            self._closing(surface, s, STEP2)
        elif beat == "name":
            self._burst_stars(surface, cut, "name")
            self._pet(surface, cut, self.joy, "joy")
            self._opening(surface, s, parting=True)
            self._plate(surface, s - 0.4)
        else:
            self._leaving(surface, cut, s)

    def _hatch_lively(self, surface, cut, beat):
        s = self._since(cut, beat)
        if beat == "wobble":
            egg, n = self._egg(cut)
            if egg is not None:
                halo = self._glow(egg)
                halo.set_alpha(None if self._pulse(cut) >= 1 else 128)
                surface.blit(halo, (self._spot.left - self.dot, self._spot.top - self.dot))
                surface.blit(egg, self._spot.topleft)
                self.shown.append(("egg", n))
            self._drift(surface, cut, "wobble", gather=True)
        elif beat == "burst":
            self._burst_stars(surface, cut, "burst")
            self._burst_picture(surface)
        elif beat == "name":
            self._burst_stars(surface, cut, "exit")
            self._pet(surface, cut, self.joy, "joy")
            self._plate(surface, s - 0.2)
        else:
            self._leaving(surface, cut, s)

    def _plate(self, surface, s):
        a = clamp01(s / PLATE_IN)
        if a > 0:
            self.plate.set_alpha(None if a >= 1 else int(255 * a))
            surface.blit(self.plate, self.plate_pos)
        self.shown.append(("plate", round(a, 3)))

    def _leaving(self, surface, cut, s):
        """The plate and the stars fade; the new form stands as the main
        screen will have it."""
        q = 1 - ease_in(clamp01(s / self.lengths["exit"]))
        self._burst_stars(surface, cut, "exit", q)
        self._pet(surface, cut, self.new, "new")
        self._plate(surface, PLATE_IN * q)
