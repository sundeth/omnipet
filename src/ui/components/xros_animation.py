"""
XrosAnimation - the temporary evolutions' animation (DigiXros, Mode Change).

UI rework 3.0: the owner chose option 1 DEVICE of the DigiXros mockups on
2026-12-01 (utilities/claude/ui_rework/xros_mockups.py; notes in
utilities/claude/ui_rework/audit_20261129/mockups_done.md and
audit_20261201/xros_device_done.md; the animation before it is backed up in
utilities/backups/src/ui/components/xros_animation_20261201.py). It is the
device's own screen, kept beat for beat, in a bezel. Each beat is as long as
the sound over it, from a recording of the device:

    0.0 s   the team background wipes in             <- xros_start (1.1 s, played
                                                        by the chooser on confirm)
    1.1 s   the friends, a beat of 0.4 s each with a blip ("menu"): each
            comes in from the side the device puts it on (left, right, ...)
            and stays, a row behind
    +0.5 s  the leader hops in front
    +1.2 s  the module's five X frames                <- xros_animation (1.2 s)
    +5.4 s  the curtains part slowly (3 s) on the new form, which cheers; a
            band with the kind (DigiXros) and its name <- xros_evolution (5.4 s)

Flashy Effects off (Gameplay > Flashy Effects, ui.fx_settings) is the device
exactly: one friend at a time beside the middle, then the leader alone, then
the X alone; nothing slides, hops or wipes.

The owner's flash rule: the X frames' own ground (cross1's white, cross2's
red, cross3's black) is keyed out, so half the screen never turns white or red
at once; the curtains are a deep shade of the X's colour with its full colour
on their edges, and all of them together cover under a quarter of the screen
(two at once: narrower than the mockup's); nothing alternates faster than
0.2 s a state.

A Burst Evolution (the Digivice Burst's, after the Air Signal: utils.burst_utils)
is the device's own beat, timed to its sound (burst_evolution, 3.1 s, played by
the battle as it starts; the owner's recordings of 2026-12-02): the background
(0.5 s), the leader (0.4 s), the leader blinking out (1.2 s: the device shows it
and nothing by turns; ours, with Flashy Effects, its silhouette in the new
form's colour, 0.3 s a state), the new form on the sound's held tone (curtains
1 s, then it stands 2 s). Its two levels are shown (owner: "there are 2 levels
of burst evolution, show that in the animation so its clear to the player"):
the band reads "Burst Evolution 1" or "2" (an Ultimate's "Burst Mode 1"/"2"),
or "Full Burst" for the F-Burst (the Air Signal's 15, which also wraps the
form in an Aura), and with Flashy Effects one ring runs out of the blink for
level 1, two for level 2, three for the Full Burst. No friends, no X, no xros
sounds.

A Mode Change shows no friends, and a form whose module has no X (every Mode
Change: Arresterdramon, Armamon, Erlangmon, Mechagodzilla) gets the fallback
on the X's beat: the leader's silhouette in the new form's colour twice (0.3 s
a state) and, with Flashy Effects, a ring.

Layout, at 1x (240 x 240): one Digimon fills the screen (a 192 x 192 panel:
the forms at 4x, the friends at 3x, or 2x from four, the background and the X
at 2x); two are stacked bands (forms 3x, friends 2x, the X 2x); three or four
take a quarter each (forms 2x, friends 1x, the X 1x); five to eight are short
bands with no name band. Forms are 16-dot art at those scales; an HD form is
drawn at the largest whole scale that fits the same box. The picture is drawn
at 1x and scaled whole (at 480 it is the 240 picture doubled), centred, the
sides dark on a screen that is not square.

Sounds and songs as before: a form whose temporary evolution names a song
(its `music`, the module's own or one of assets/music/) plays that instead of
the xros sounds, its hit on the reveal, faded as the animation ends (unless
`keep_song`: the battle plays it on).

A, B, START, a click or a tap skip (`handle_event`, `skip`, as the evolution
cutscene's): before the reveal, to the reveal (the skipped sounds stay
unplayed; a song still waiting for its hit comes in where it would be); on
the reveal, to the end.

Pi Zero 2W: everything is made when the animation starts: the bezels and
panels as one picture, each background scaled once, the forms
(ui.evolution.hero.HeroSprite) and the X frames as colour-keyed RLE pictures.
A frame is that picture, at most a background blit a cell, a few sprite
blits, the X frame, two curtain fills and the name band's plate: no
per-pixel or surface alpha.
"""

import copy
import math
import os

import pygame

from core import constants, runtime_globals
from ui import library_kit as kit
from ui.evolution.hero import HeroSprite, display_format
from ui.fx_settings import flashy
from utils.asset_utils import image_load, resolve_path
from utils.module_utils import get_module

#: The picture's logical size: drawn at 1x and scaled whole
SIZE = 240
#: Behind the bezels, and the panels' own dark (before a background)
GROUND = (14, 14, 18)
PANEL = (8, 10, 12)
WHITE = (255, 255, 255)
#: The colour key of the X frames
KEY = (255, 0, 254)
#: The bezels' and the name band's plates
THEME = "RED"
#: The name band's first line for the Digivice Burst's temporary evolution
#: (type "Burst", the Air Signal's: utils.burst_utils): an Ultimate's is its
#: Burst Mode (Wikimon: any Burst Evolution of an Ultimate gives it)
BURST_LABEL, BURST_MODE_LABEL = "Burst Evolution", "Burst Mode"
#: The F-Burst's (the Air Signal's 15: the Full Burst Evolution, with an Aura)
FULL_BURST_LABEL = "Full Burst"
#: An Ultimate's Evolution Stage
ULTIMATE = 6
#: The inputs that skip (the evolution cutscene's: scenes.scene_evolution)
SKIP_INPUTS = ("A", "B", "START", "LCLICK", "RCLICK")
#: A pixel of an X frame within this of its ground colour on every channel
#: is ground (the ground is the first frame's corner)
GROUND_TOLERANCE = 45
#: The curtains of every cell together stay under this share of the screen
CURTAIN_SHARE = 0.25
#: The background wipes in, 16 px a step, over this long (Flashy Effects)
WIPE = 0.32
#: A friend's slide in from its side, the leader's hop
FRIEND_SLIDE, LEADER_HOP = 0.22, 0.3
#: The Mode Change fallback: its silhouette's state, the two states' end
SILHOUETTE_STATE, SILHOUETTE_FOR = 0.3, 0.9


def _seg(t, start, length):
    """0..1: how far a beat from *start* lasting *length* has gone."""
    if length <= 0:
        return 1.0 if t >= start else 0.0
    return max(0.0, min(1.0, (t - start) / length))


def _ease_out(p):
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


def _ease_back(p):
    """A landing with a small overshoot."""
    p = max(0.0, min(1.0, p))
    return 1 + 2.7 * (p - 1) ** 3 + 1.7 * (p - 1) ** 2


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _log(text):
    try:
        runtime_globals.game_console.log(text)
    except Exception:
        pass


# ---------------------------------------------------------------- layout
class Cell:
    """Where one Digimon's DigiXros plays (1x): the whole screen, a band of
    two, a quarter, or a short band of up to eight."""

    def __init__(self, rect):
        r = self.rect = pygame.Rect(rect)
        self.big = r.h >= 200
        self.band = not self.big and r.w >= 200
        self.tiny = not self.big and not self.band and r.h < 100
        #: The forms' scale (16-dot art), the X's and the background's
        self.ps = 4 if self.big else 3 if self.band else 2
        self.xs = 2 if r.w >= 192 and r.h >= 96 else 1
        self.bs = 2 if (self.big or self.band) else 1
        if self.big:
            self.panel = pygame.Rect(r.x + 24, r.y + 6, 192, 192)
        elif self.band:
            self.panel = pygame.Rect(r.x + 24, r.y + 4, 192, r.h - 8)
        elif self.tiny:
            self.panel = pygame.Rect(r.x + 8, r.y + 4, r.w - 16, r.h - 8)
        else:
            self.panel = pygame.Rect(r.x + 12, r.y + 4, r.w - 24, r.h - 24)
        self.cx = self.panel.centerx
        self.floor = self.panel.bottom - (22 if self.big else 4 if self.tiny else 6)
        #: The band with the kind and the name (none in a short band)
        if self.big:
            self.name_rect = pygame.Rect(r.x + 8, r.y + 204, 224, 32)
        elif self.tiny:
            self.name_rect = None
        else:
            self.name_rect = pygame.Rect(self.panel.x + 4, self.panel.bottom - 18, self.panel.w - 8, 16)

    def friend_scale(self, n):
        """The friends' scale in the row behind (Flashy Effects)."""
        if self.big:
            return 3 if n <= 3 else 2
        return 2 if self.band else 1

    @property
    def back(self):
        """The friends' row's feet: a row behind the leader's head."""
        return self.floor - 16 * self.ps + (10 if self.big else 18)

    def spots(self, n, fs):
        """The friends' places in the row behind the leader, in the order they
        come: from the middle outward, left and right in turn (as the device
        puts them left, right, ...)."""
        step = min(16 * fs + 6, (self.panel.w - 8) // max(1, n))
        xs = [self.cx + int((k - (n - 1) / 2) * step) for k in range(n)]
        order = sorted(range(n), key=lambda k: (abs(k - (n - 1) / 2), k))
        left = [k for k in order if xs[k] <= self.cx]
        right = [k for k in order if xs[k] > self.cx]
        out = []
        while left or right:
            if left:
                out.append(xs[left.pop(0)])
            if right:
                out.append(xs[right.pop(0)])
        return out


def cells_for(n):
    """The cells of *n* Digimon on the 240 x 240 picture: the screen, two
    bands, quarters, or two columns of short bands."""
    if n <= 1:
        return [Cell((0, 0, SIZE, SIZE))]
    if n == 2:
        return [Cell((0, 0, SIZE, SIZE // 2)), Cell((0, SIZE // 2, SIZE, SIZE // 2))]
    if n <= 4:
        return [Cell(((i % 2) * 120, (i // 2) * 120, 120, 120)) for i in range(n)]
    rows = (n + 1) // 2
    h = SIZE // rows
    return [Cell(((i % 2) * 120, (i // 2) * h, 120, h)) for i in range(n)]


# ---------------------------------------------------------------- the module's art
def form_frames(module, name, pet=None):
    """*name*'s idle, idle, happy and angry frames at their own pixels (the
    evolution cutscene's: another installed module's when *module* has none);
    the pet's own sprites when neither has any; else [] (a placeholder)."""
    frames = []
    if module is not None and name:
        try:
            from ui.evolution.shows import pet_frames
            frames = pet_frames(module, name)
        except Exception as exc:
            _log(f"[Xros] sprites of {name}: {exc}")
    if not frames and pet is not None and hasattr(pet, "get_sprite"):
        try:
            from ui.pixel_art import native_pixels
            frames = [native_pixels(pet.get_sprite(i)) for i in range(3)]
        except Exception:
            frames = []
    frames = [f for f in frames if f is not None]
    return (frames * 4)[:4] if frames else []


def x_frames(module, name, scale):
    """The module's X (`<name>_1`..`_5` in its animations/ folder) at a whole
    *scale*, its ground (the first frame's corner colour) keyed out: colour-
    keyed RLE pictures; and the X's colour (the curtains'), from its crossing.
    ([], None) when the module has none."""
    if module is None or not name:
        return [], None
    raw = []
    for i in range(1, 6):
        path = os.path.join(module.folder_path, "animations", f"{name}_{i}.png")
        try:
            if os.path.exists(resolve_path(path)):
                raw.append(image_load(path).convert_alpha())
        except Exception as exc:
            _log(f"[Xros] X frame {path}: {exc}")
    if not raw:
        return [], None
    ground = raw[0].get_at((0, 0))
    tolerance = (GROUND_TOLERANCE, GROUND_TOLERANCE, GROUND_TOLERANCE, 255)
    frames, colour = [], None
    for i, pic in enumerate(raw):
        w, h = pic.get_size()
        keyed = pygame.mask.from_threshold(pic, ground, tolerance)
        clear = pygame.mask.from_surface(pic, 127)
        clear.invert()
        keyed.draw(clear, (0, 0))
        flat = display_format(pic)
        if flat is pic:                     # no display: a plain copy
            flat = pygame.Surface((w, h))
            flat.blit(pic, (0, 0))
        keyed.to_surface(flat, setcolor=KEY, unsetcolor=None)
        if i == len(raw) - 1:
            # The crossing's colour: the middle of the last frame, or the
            # nearest drawn pixel along its middle row
            for dx in range(w // 2 + 1):
                for x in (w // 2 - dx, w // 2 + dx):
                    if 0 <= x < w and not keyed.get_at((x, h // 2)):
                        colour = tuple(flat.get_at((x, h // 2)))[:3]
                        break
                if colour is not None:
                    break
        if scale > 1:
            flat = pygame.transform.scale(flat, (w * scale, h * scale))
        flat.set_colorkey(KEY, pygame.RLEACCEL)
        frames.append(flat)
    return frames, colour


def team_background(module, name, scale, size):
    """The team background (the module's backgrounds/ folder) at a whole
    *scale*, centred on a panel of *size* (cropped round its middle), or None."""
    if module is None or not name:
        return None
    for ext in (".png", ".jpg", ".jpeg", ".bmp"):
        path = os.path.join(module.folder_path, "backgrounds", name + ext)
        try:
            if not os.path.exists(resolve_path(path)):
                continue
            art = display_format(image_load(path))
            if scale > 1:
                art = pygame.transform.scale(art, (art.get_width() * scale, art.get_height() * scale))
            picture = display_format(pygame.Surface(size))
            picture.fill(PANEL)
            picture.blit(art, ((size[0] - art.get_width()) // 2, (size[1] - art.get_height()) // 2))
            return picture
        except Exception as exc:
            _log(f"[Xros] background {path}: {exc}")
    return None


class Form:
    """One Digimon taking its temporary form, and its pictures for its cell."""

    def __init__(self, pet, evo, cell):
        self.module = get_module(getattr(pet, "module", "") or "")
        self.leader = getattr(pet, "name", "") or ""
        self.to = evo.get("to") or ""
        kind = str(evo.get("type") or "")
        self.xros = kind.lower() == "xros"
        self.burst = kind.lower() == "burst"
        #: A Burst Evolution's level: 1 (9-11 blocks), 2 (12-14), 3 the
        #: Full Burst (15), as the battle passes it (``burst_level``); 0
        #: when unknown
        self.level = int(evo.get("burst_level") or 0) if self.burst else 0
        #: The name band's first line (the evolution cutscene's card: "DigiXros";
        #: a Burst Evolution, an Ultimate's Burst Mode)
        if self.xros:
            self.kind = "DigiXros"
        elif kind.lower() == "burst":
            stage = getattr(getattr(pet, "pet", pet), "stage", 0) or 0
            self.kind = BURST_MODE_LABEL if stage >= ULTIMATE else BURST_LABEL
            if self.level >= 3:
                self.kind = FULL_BURST_LABEL
            elif self.level:
                self.kind = f"{self.kind} {self.level}"
        else:
            self.kind = kind or "Mode Change"
        # A Mode Change brings no friends in (its `friend` is a requirement)
        self.friends = list(evo.get("friend") or []) if self.xros else []
        n = len(self.friends)
        ps, fs = cell.ps, cell.friend_scale(n)
        self.leader_hero = heroes(HeroSprite(self.leader, form_frames(self.module, self.leader, pet)), (ps,))[ps]
        self.to_hero = heroes(HeroSprite(self.to, form_frames(self.module, self.to)), (ps,))[ps]
        # Flashy Effects: a row of friends at fs; off, one at a time at ps
        self.friend_heroes = [heroes(HeroSprite(name, form_frames(self.module, name)), (fs, ps))
                              for name in self.friends]
        #: The new form's colour (the evolution cutscene's)
        self.colour = self.to_hero.colour()
        self.x, x_colour = x_frames(self.module, evo.get("animation"), cell.xs)
        self.x_colour = x_colour or self.colour
        if self.burst:
            self.x = []         # the device's blink instead
        self.background = team_background(self.module, evo.get("background"), cell.bs, cell.panel.size)
        # The Mode Change fallback's silhouette, made now
        self.silhouette = self.leader_hero.silhouette(_mix(self.colour, WHITE, 0.4)) if not self.x else None
        self.spots = cell.spots(n, fs)
        self.fs = fs


def heroes(base, targets):
    """{target: *base* (a HeroSprite) at the largest whole scale fitting a
    16-dot form at *target*} (an HD form, 48 dots, at 1x). Its art is read
    once; a second scale is a copy drawn at that scale."""
    out = {}
    for target in sorted(set(targets)):
        hero = copy.copy(base) if out else base
        hero.build(max(1, 16 * target // max(base.grid)))
        out[target] = hero
    return out


class WholePicture:
    """A 240 x 240 picture drawn at 1x and put on a screen of any size,
    scaled whole and centred, the sides GROUND: `canvas` gives what to draw
    on (the screen itself at 240), `present` puts it on the screen."""

    def __init__(self):
        self._canvas = None

    def canvas(self, surface):
        """(the 1x picture to draw on, where it goes or None)."""
        w, h = surface.get_size()
        scale = max(1, min(w, h) // SIZE)
        place = pygame.Rect((w - SIZE * scale) // 2, (h - SIZE * scale) // 2, SIZE * scale, SIZE * scale)
        if (w, h) != place.size:
            # The sides of a screen that is not square
            surface.fill(GROUND, (0, 0, w, max(0, place.y)))
            surface.fill(GROUND, (0, place.bottom, w, max(0, h - place.bottom)))
            surface.fill(GROUND, (0, place.y, max(0, place.x), place.h))
            surface.fill(GROUND, (place.right, place.y, max(0, w - place.right), place.h))
        if scale == 1:
            if place.size == (w, h):
                return surface, None
            return surface.subsurface(place), None
        if self._canvas is None:
            alpha = surface.get_flags() & pygame.SRCALPHA
            self._canvas = pygame.Surface((SIZE, SIZE)) if alpha else pygame.Surface((SIZE, SIZE), 0, surface)
        return self._canvas, place

    @staticmethod
    def present(surface, canvas, place):
        if place is None:
            return
        try:
            pygame.transform.scale(canvas, place.size, surface.subsurface(place))
        except (ValueError, pygame.error):
            surface.blit(pygame.transform.scale(canvas, place.size), place.topleft)


def _pose(hero, index):
    return hero.frames[index % len(hero.frames)]


def _idle(hero, T, seed=0):
    """The form's idle frames in turn, half a second each."""
    return _pose(hero, int(T * 2 + seed) % 2)


def burst(canvas, centre, p, colour, reach=26, rays=8, length=6):
    """One burst: short rays and a ring running out from *centre* once, *p*
    0..1. Thin lines only: never a filled flash."""
    if not 0 < p < 1:
        return
    cx, cy = centre
    d = reach * _ease_out(p)
    for k in range(rays):
        a = k * math.tau / rays + 0.39
        x0, y0 = cx + math.cos(a) * d * 0.55, cy + math.sin(a) * d * 0.55
        x1, y1 = cx + math.cos(a) * (d * 0.55 + length * (1 - p)), cy + math.sin(a) * (d * 0.55 + length * (1 - p))
        pygame.draw.line(canvas, colour, (int(x0), int(y0)), (int(x1), int(y1)), 1)
    r = int(d)
    if r > 1:
        pygame.draw.circle(canvas, colour, (int(cx), int(cy)), r, 1)


# ---------------------------------------------------------------- the animation
class XrosAnimation:
    # Segment lengths in seconds, matched to the sound that plays over each.
    SEG_BG = 1.1        # length of xros_start (21.wav)
    SEG_PER_FRIEND = 0.4  # each friend gets its own beat, with a menu blip
    SEG_PET = 0.5
    SEG_ANIM = 1.2      # length of xros_animation (22.wav)
    SEG_EVOLVED = 5.4   # length of xros_evolution (23.wav)
    SEG_CURTAIN = 3.0   # of SEG_EVOLVED, spent parting the curtains; the
                        # remaining 2.4s is the evolved form standing there
    #: With Flashy Effects the forms stay into the X's beat this long (of 1.2 s)
    FORMS_INTO_X = 0.6
    #: A Burst Evolution's beats (background, leader, blink, the new form,
    #: of which curtains): the reveal at 2.1 s, burst_evolution's held tone
    BURST_SEGMENTS = (0.5, 0.4, 1.2, 3.0, 1.0)
    #: A Burst's rings: the first's start into the blink, the gap to the
    #: second (level 2), each one's run
    BURST_RING_AT, BURST_RING_GAP, BURST_RING_RUN = 0.3, 0.25, 0.4

    def __init__(self, selections, keep_song=False):
        """
        Args:
            selections: list of (pet, temp_evo) for pets that ARE transforming.
            keep_song: the song goes on after the animation (a battle plays
                it on for its own length) instead of fading as it ends.
                Must be called BEFORE apply_temp_evolution so the pets' current
                sprites are still their pre-evolution forms.
        """
        fps = self.fps = constants.FRAME_RATE
        self.frame = 0
        # Which sound cues have already fired, and which friend is showing.
        self._anim_sound_played = False
        self._evolved_sound_played = False
        self._friend_shown = -1
        #: What the last draw put on screen: (cell, what, detail) (tests)
        self.shown = []

        self.cells = cells_for(len(selections))
        self.forms = [Form(pet, evo, cell) for (pet, evo), cell in zip(selections, self.cells)]
        #: Every form a Burst Evolution (the Air Signal's): the device's beat
        self.burst = bool(self.forms) and all(form.burst for form in self.forms)
        if self.burst:
            (self.SEG_BG, self.SEG_PET, self.SEG_ANIM,
             self.SEG_EVOLVED, self.SEG_CURTAIN) = self.BURST_SEGMENTS
        # Where each one's curtains close: over its new form, all of them
        # together under a quarter of the screen (the flash rule)
        room = int(CURTAIN_SHARE * SIZE * SIZE) // max(1, len(self.forms))
        for form, cell in zip(self.forms, self.cells):
            height = form.to_hero.size[1] + (24 if cell.big else 10)
            form.curtain = pygame.Rect(0, 0, min(cell.panel.w - 24, 160, (room - 1) // height), height)
            form.curtain.midbottom = (cell.cx, cell.floor + (12 if cell.big else 4))

        # The friends segment is as long as it needs to be: every friend gets
        # its own beat, so a form that fuses five of them takes longer than one
        # that fuses two. All cells run in sync, so the longest list sets it.
        self.max_friends = max((len(form.friends) for form in self.forms), default=0)

        # Segment boundaries in frames
        self.t_friends = int(self.SEG_BG * fps)
        self.t_pet = self.t_friends + int(self.max_friends * self.SEG_PER_FRIEND * fps)
        self.t_anim = self.t_pet + int(self.SEG_PET * fps)
        self.t_evolved = self.t_anim + int(self.SEG_ANIM * fps)
        self.t_end = self.t_evolved + int(self.SEG_EVOLVED * fps)
        self.friends_frames = max(1, self.t_pet - self.t_friends)
        self.anim_frames = max(1, self.t_evolved - self.t_anim)
        # ... and in seconds, for the drawing: friend k arrives on the frame
        # its blip plays (_friend_beat)
        m = max(1, self.max_friends)
        self.friend_at = [(self.t_friends - (-k * self.friends_frames // m)) / fps
                          for k in range(self.max_friends)]
        self.lead_at = self.t_pet / fps
        self.x_at = self.t_anim / fps
        self.rev_at = self.t_evolved / fps
        self.end_at = self.t_end / fps

        # The song a transforming form names (the first that does), its hit
        # on the reveal: started that far in, or after a wait. Evolution
        # music off (settings), the xros sounds play instead.
        from ui.evolution import audio
        self.song, self.song_module = next(
            ((evo.get("music"), getattr(pet, "module", "")) for pet, evo in selections
             if audio.evolution_music_on() and audio.song(evo.get("music"), getattr(pet, "module", ""))),
            ("", ""))
        offset = audio.song_offset(self.song, self.t_evolved / fps, self.song_module) if self.song else 0.0
        self._song_from = max(0.0, offset)
        self._song_frame = int(max(0.0, -offset) * fps)
        self._song_started = not self.song
        self._song_faded = not self.song or keep_song

        # The bezels and panels: one picture, made once
        from ui.ui_manager import UIManager
        self.palette = kit.palette(UIManager(THEME))
        base = display_format(pygame.Surface((SIZE, SIZE)))
        base.fill(GROUND)
        for cell in self.cells:
            kit.plate(base, cell.panel.inflate(8, 8), self.palette, cut=4)
            base.fill(PANEL, cell.panel)
        self.base = base
        self._whole = WholePicture()

    # ------------------------------------------------------------------

    @property
    def finished(self) -> bool:
        return self.frame >= self.t_end

    def _friend_beat(self, f):
        """Which friend is on screen at frame f (shared by every cell)."""
        if not self.max_friends:
            return 0
        return min(self.max_friends - 1,
                   (f - self.t_friends) * self.max_friends // self.friends_frames)

    def update(self):
        self.frame += 1
        f = self.frame

        # A blip as each friend arrives.
        if self.t_friends <= f < self.t_pet and self.max_friends:
            beat = self._friend_beat(f)
            if beat != self._friend_shown:
                self._friend_shown = beat
                runtime_globals.game_sound.play("menu")

        if self.song:
            from ui.evolution import audio
            if not self._song_started and f >= self._song_frame:
                self._song_started = True
                audio.start_music(self.song, self._song_from, self.song_module)
            if not self._song_faded and f >= self.t_end - int(0.8 * constants.FRAME_RATE):
                self._song_faded = True
                audio.fade_music(800)
            return

        # A Burst's one sound (burst_evolution) began with it (the battle's)
        if self.burst:
            return

        # The slash animation and the reveal each have their own sound, and
        # each segment is exactly as long as its sound.
        if not self._anim_sound_played and f >= self.t_anim:
            self._anim_sound_played = True
            runtime_globals.game_sound.play("xros_animation")

        if not self._evolved_sound_played and f >= self.t_evolved:
            self._evolved_sound_played = True
            runtime_globals.game_sound.play("xros_evolution")

    # ------------------------------------------------------------------ skip

    def handle_event(self, event) -> bool:
        """A, B, START, a click or a tap skip (`skip`); True when it took the
        event."""
        if isinstance(event, tuple) and event and event[0] in SKIP_INPUTS:
            self.skip()
            return True
        return False

    def skip(self):
        """Before the reveal, jump to it (the skipped sounds stay unplayed; a
        song still waiting for its hit comes in where it would be); on the
        reveal, end."""
        if self.frame < self.t_evolved:
            sound = runtime_globals.game_sound
            for name in ("xros_start", "xros_animation", "burst_evolution"):
                try:
                    sound.stop(name)
                except Exception:
                    pass
            self._anim_sound_played = True
            self._friend_shown = self.max_friends
            if self.song and not self._song_started:
                from ui.evolution import audio
                self._song_started = True
                at = self._song_from + max(0, self.t_evolved - self._song_frame) / self.fps
                audio.start_music(self.song, at, self.song_module)
            self.frame = self.t_evolved
        else:
            if not self._song_faded:
                from ui.evolution import audio
                self._song_faded = True
                audio.fade_music(250)
            self.frame = self.t_end

    # ------------------------------------------------------------------ drawing

    def draw(self, surface):
        canvas, place = self._whole.canvas(surface)
        canvas.blit(self.base, (0, 0))
        T = self.frame / self.fps
        lively = flashy()
        self.shown = []
        for index, (cell, form) in enumerate(zip(self.cells, self.forms)):
            self._draw_cell(canvas, index, cell, form, T, lively)
        self._whole.present(surface, canvas, place)

    def _draw_cell(self, canvas, index, cell, form, T, lively):
        panel = cell.panel
        shown = self.shown
        if form.background is not None:
            rows = panel.h
            if lively:      # it wipes in, a band of 16 px at a time
                rows = min(panel.h, int(_seg(T, 0.0, WIPE) * (panel.h // 16 + 1)) * 16)
            if rows > 0:
                canvas.blit(form.background, panel.topleft, (0, 0, panel.w, rows))
                shown.append((index, "background", rows))
        old = canvas.get_clip()
        canvas.set_clip(panel)
        n = len(form.friends)
        ps = cell.ps
        forms_until = self.x_at + self.SEG_ANIM * self.FORMS_INTO_X if (lively and not self.burst) else self.x_at
        if T < forms_until:
            if lively:
                # The friends come in from their side and stay, a row behind;
                # the leader hops in front
                fs, back = form.fs, cell.back
                for k, name in enumerate(form.friends):
                    if T < self.friend_at[k]:
                        continue
                    hero = form.friend_heroes[k][fs]
                    spot = form.spots[k]
                    side = -1 if spot <= cell.cx else 1
                    p = _seg(T, self.friend_at[k], FRIEND_SLIDE)
                    start = cell.cx + side * (panel.w // 2 + 16 * fs)
                    x = int(start + (spot - start) * _ease_out(p))
                    hop = int(abs(math.sin(p * math.pi)) * 6)
                    self._blit_bottom(canvas, _idle(hero, T, k), x, back - hop)
                    shown.append((index, "friend", name))
                if T >= self.lead_at:
                    hero = form.leader_hero
                    drop = int((1 - _ease_back(_seg(T, self.lead_at, LEADER_HOP))) * 24)
                    self._blit_bottom(canvas, _idle(hero, T), cell.cx, cell.floor - drop)
                    shown.append((index, "leader", form.leader))
            else:
                # The device: one friend at a time beside the middle (left,
                # right, ...), then the leader alone
                if n and self.friend_at[0] <= T < self.lead_at:
                    k = min(n - 1, self._friend_beat(self.frame))
                    hero = form.friend_heroes[k][ps]
                    x = cell.cx + (-1 if k % 2 == 0 else 1) * panel.w // 4
                    self._blit_bottom(canvas, _idle(hero, T, k), x, cell.floor)
                    shown.append((index, "friend", form.friends[k]))
                elif self.lead_at <= T < self.x_at:
                    self._blit_bottom(canvas, _idle(form.leader_hero, T), cell.cx, cell.floor)
                    shown.append((index, "leader", form.leader))
        if self.x_at <= T < self.rev_at:
            self._draw_x(canvas, index, cell, form, T, lively)
        if T >= self.rev_at:
            # The new form cheers behind the curtains parting slowly
            hero = form.to_hero
            pose = 2 if int(T * 2) % 2 == 0 else 0
            self._blit_bottom(canvas, _pose(hero, pose), cell.cx, cell.floor)
            shown.append((index, "form", form.to))
            if self._curtains(canvas, form, form.curtain, T):
                shown.append((index, "curtains", form.curtain))
        canvas.set_clip(old)
        if cell.name_rect is not None and T >= self.rev_at + 0.3:
            self._name_band(canvas, index, cell, form, _seg(T, self.rev_at + 0.3, 1.0), lively)

    def _draw_x(self, canvas, index, cell, form, T, lively):
        """The module's X: its five frames over the X's 1.2 s, at a whole
        scale; with none, the Mode Change fallback."""
        if form.burst:
            self._draw_burst(canvas, index, cell, form, T, lively)
            return
        cx, cy = cell.panel.center
        if form.x:
            i = min(len(form.x) - 1, (self.frame - self.t_anim) * len(form.x) // self.anim_frames)
            picture = form.x[max(0, i)]
            canvas.blit(picture, (cx - picture.get_width() // 2, cy - picture.get_height() // 2))
            self.shown.append((index, "x", max(0, i)))
            return
        # No X in the module: the leader's silhouette in the new form's
        # colour twice (0.3 s a state), then a ring
        since = T - self.x_at
        if since < SILHOUETTE_FOR and int(since / SILHOUETTE_STATE) % 2 == 0:
            picture = form.silhouette
            canvas.blit(picture, (cx - picture.get_width() // 2, cy - picture.get_height() // 2))
            self.shown.append((index, "silhouette", form.leader))
        if lively:
            p = _seg(T, self.x_at + 0.6, 0.5)
            if 0 < p < 1:
                burst(canvas, (cx, cy), p, form.colour, reach=50, rays=8)
                self.shown.append((index, "ring", p))

    def _draw_burst(self, canvas, index, cell, form, T, lively):
        """A Burst Evolution's blink: the leader and, by turns (0.3 s a
        state), nothing (the device) or with Flashy Effects its silhouette in
        the new form's colour; with Flashy Effects a ring a level runs out
        of it (one for Burst Evolution 1, two for 2)."""
        since = T - self.x_at
        hero = form.leader_hero
        if int(since / SILHOUETTE_STATE) % 2 == 0:
            self._blit_bottom(canvas, _idle(hero, T), cell.cx, cell.floor)
            self.shown.append((index, "leader", form.leader))
        elif lively:
            self._blit_bottom(canvas, form.silhouette, cell.cx, cell.floor)
            self.shown.append((index, "silhouette", form.leader))
        if not lively:
            return
        centre = (cell.cx, cell.floor - hero.size[1] // 2)
        for k in range(max(1, form.level)):
            p = _seg(T, self.x_at + self.BURST_RING_AT + k * self.BURST_RING_GAP, self.BURST_RING_RUN)
            if 0 < p < 1:
                burst(canvas, centre, p, form.colour if k == 0 else _mix(form.colour, WHITE, 0.4),
                      reach=36 + 22 * k, rays=8 + 4 * k)
                self.shown.append((index, "ring", k))

    def _curtains(self, canvas, form, rect, T):
        """The devices' reveal: two curtains in a deep shade of the X's
        colour, its own colour on their edges, parting from the middle."""
        p = _seg(T, self.rev_at, self.SEG_CURTAIN)
        if p >= 1:
            return False
        part = int(rect.h // 2 * (1 - p))
        if part <= 0:
            return False
        body = _mix(form.x_colour, (36, 36, 44), 0.55)
        canvas.fill(body, (rect.x, rect.y, rect.w, part))
        canvas.fill(body, (rect.x, rect.bottom - part, rect.w, part))
        canvas.fill(form.x_colour, (rect.x, rect.y + part - 2, rect.w, 2))
        canvas.fill(form.x_colour, (rect.x, rect.bottom - part, rect.w, 2))
        return True

    def _name_band(self, canvas, index, cell, form, p, lively):
        """The kind and the form's name on a plate opening from the middle."""
        if p <= 0:
            return
        P, full = self.palette, cell.name_rect
        half = int(full.w / 2 * (_ease_out(p / 0.25) if lively else 1))
        if half <= 2:
            return
        kit.plate(canvas, pygame.Rect(full.centerx - half, full.y, 2 * half, full.h), P, cut=3)
        if half < full.w // 2:
            return
        if cell.big:
            kit.T(canvas, form.kind, full.x + 8, full.y + 5, P["dim"])
            kit.T(canvas, form.to, full.x + 8, full.y + 18, P["title"], maxw=full.w - 16)
        else:
            kit.T(canvas, form.to, full.centerx, full.y + 5, P["title"], "c", maxw=full.w - 8)
        self.shown.append((index, "name", form.to))

    @staticmethod
    def _blit_bottom(canvas, picture, cx, bottom):
        canvas.blit(picture, (cx - picture.get_width() // 2, bottom - picture.get_height()))
