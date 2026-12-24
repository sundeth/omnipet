"""
The Mini Xros Wars' DigiXros and its release (XWM)
==================================================

XWM's DigiXros is permanent: a material beaten in an X Battle and taken (a
`defeat_tag` route with `confirm`; utils.evolution_shows.route_show plays it
as the cutscene's kind "digixros", the material as its partner). The owner,
2026-12-01: "we need a different xros evolution animation for the XWM module,
you can do inspired on the implemented animation" (the DMXW's DEVICE,
ui.components.xros_animation). Its release is the form's death route, back
to the starter (kind "release"); the owner, 2026-12-03, of the old release
storyboard that blinked: "yes fix it", one like the DigiXros, in play in the
death's place. The cutscene (ui.evolution.cutscene) keeps its part: the
queued show, its clock, the sounds on its beats, the skip, the exit;
`MiniXros` and `MiniRelease` draw them, at 1x on a 240 picture scaled whole,
in the same bezel.

What the Mini itself shows for either is not recorded
(utilities/XWM/XWM_EVOLUTION_PLAN.md point 31: the video shows the offer and
the new form, not the animation; nhoko: the release "returns to the
starter"). The beats and sounds are the devices' (the DMXW's, from a
recording, as the temporary DigiXros); [I] marks the rest as inferred.

The DigiXros:

    enter   0.35 s  xros_start (1.1 s); the screen breaks away in blocks onto
                    the bezel (ORANGE, told from the DMXW's RED) and the
                    version's emblem (XWM's own backgrounds/bg_ver<n>)
    start   0.75 s  the emblem alone
    arrive  0.4 s a material, a blip: the material, the enemy beaten in the X
                    Battle, comes in from the right, where the enemy stood
                    [I], and stays there, facing the leader's side
    leader  0.5 s   the leader comes in from the left, the player's side [I],
                    facing the material it took, and lands
    xslash  1.2 s   xros_animation; the X: the DMXW's own frames for the
                    version (Xros Heart cross1, Blue Flare cross2, Twilight
                    cross3 [I]), their ground keyed out; without the DMXW an
                    X drawn in the same two strokes; the forms stay under it
                    for its first 0.72 s
    name    5.4 s   xros_evolution; the curtains part over 3 s on the new
                    form, which cheers; the DigiXros band with its name
    exit    0.35 s  the screen breaks into black blocks

The release, the DigiXros in reverse [I]:

    enter   0.35 s  xros_start; the screen breaks away onto the bezel
    start   0.75 s  the DigiXros form, standing in the middle
    xslash  1.2 s   xros_animation; the same X, the form under it for 0.72 s
    split   0.5 s   it comes apart: the starter (the leader) to the left,
                    facing the material it took, the material to the right
    leave   0.4 s a material, a blip: it goes back off to the right, where
                    it came from, the furthest first
    back    0.5 s   the starter steps back to the middle
    name    2.6 s   fail (the devices' own); it stands there, not cheering
                    (the release leaves it ill: nhoko); the band "DigiXros
                    Release" with its name
    exit    0.35 s  the screen breaks into black blocks

The material is the one the module's routes record for the form (the
starter's DigiXros route into it: utils.evolution_shows.xros_materials).
None known (the first rung's two, the starter's own reset), split, leave and
back are left out: the X gives the starter at once.

Flashy Effects off is the plainest, as a device: no blocks or slides. The
DigiXros: one material at a time on the right, then the leader alone on the
left, then the X alone; the band at once. The release: the form alone, the
X alone, the starter alone on the left, one material at a time on the
right, then the starter alone in the middle.

Flash rule (the owner's): the X's ground keyed out, the curtains a deep shade
of the X's colour with its own on their edges and under a quarter of the
screen, nothing alternating faster than 0.2 s a state, no white-out.

Pi Zero 2W: the bezel, the panel and the emblem are one picture made when the
show starts, the game's last frame shrunk to 1x once, the forms (the
cutscene's own HeroSprites) and the X frames colour-keyed RLE. A frame is
that picture, a few sprite blits, the X frame, two curtain fills, the band's
plate, and while the screen breaks up, its blocks.
"""
import math
import os
import random

import pygame

from core import runtime_globals
from ui import library_kit as kit
from ui.components.xros_animation import (
    GROUND, KEY, PANEL, SIZE, Cell, WholePicture, _ease_out, _mix, _seg, heroes, x_frames,
)
from ui.evolution.hero import HeroSprite, display_format
from ui.evolution.layers import BLACK, BlockWipe, x_stroke
from ui.fx_settings import flashy
from utils.asset_utils import image_load, resolve_path

#: The bezel's and the band's plates: told from the DMXW's DEVICE (RED)
THEME = "ORANGE"
#: Where the X is borrowed from, and its frames by the Mini's version: Xros
#: Heart's red (cross1), Blue Flare's (cross2), and for Twilight, which the
#: DMXW has none for, its last (cross3) [I]
BORROW_X = "DMXW"
X_BY_VERSION = {1: "cross1", 2: "cross2", 3: "cross3"}
#: The X drawn when the DMXW is not installed: (outer, core) by version
DRAWN_X = {1: ((214, 0, 0), (255, 176, 160)), 2: ((40, 96, 220), (176, 208, 255)),
           3: ((112, 56, 168), (214, 186, 240))}
#: The drawn X's five frames: how far each stroke has gone (the DMXW's own:
#: an empty first frame, the first stroke, then the second across it)
DRAWN_STEPS = ((0.0, 0.0), (0.5, 0.0), (1.0, 0.0), (1.0, 0.5), (1.0, 1.0))
#: The devices' beat a material (the cutscene's ARRIVE_EACH), the slides
MATERIAL_BEAT = 0.4
SLIDE, LEADER_SLIDE = 0.22, 0.3
#: With Flashy Effects the forms stay into the X's beat this long (of 1.2 s)
FORMS_INTO_X = 0.72
#: The curtains: their share of the screen at most, how long they part
CURTAIN_SHARE, CURTAIN = 0.25, 3.0


def version_of(module, *names):
    """The Mini's version (1-3) of the first of *names* its module has; 1."""
    for name in names:
        row = module.find_monster(name) if module is not None and name else None
        if row and row.get("version"):
            try:
                return int(row["version"])
            except (TypeError, ValueError):
                pass
    return 1


def version_background(module, version, size):
    """The version's emblem (the module's backgrounds/bg_ver<n>: its own
    pixels at a whole scale, else the `_high` picture smoothed down once to
    cover *size*), centred on a panel of *size*; None without one."""
    if module is None:
        return None
    folder = os.path.join(module.folder_path, "backgrounds")
    for name, high in ((f"bg_ver{version}", False), (f"bg_ver{version}_high", True)):
        path = os.path.join(folder, name + ".png")
        try:
            if not os.path.exists(resolve_path(path)):
                continue
            art = display_format(image_load(path))
            w, h = art.get_size()
            if high:
                factor = max(size[0] / w, size[1] / h)
                art = pygame.transform.smoothscale(art, (max(1, round(w * factor)), max(1, round(h * factor))))
            else:
                whole = max(1, min(size[0] // w, size[1] // h))
                art = pygame.transform.scale(art, (w * whole, h * whole))
            picture = display_format(pygame.Surface(size))
            picture.fill(PANEL)
            picture.blit(art, ((size[0] - art.get_width()) // 2, (size[1] - art.get_height()) // 2))
            return picture
        except Exception as error:
            runtime_globals.game_console.log(f"[Xros] background {path}: {error}")
    return None


def drawn_x(version, scale):
    """An X in the devices' two strokes (the first top right to bottom
    left, then the second across it), five frames of 96 x 48 at *scale*,
    colour-keyed RLE; and its colour."""
    outer, core = DRAWN_X.get(version, DRAWN_X[1])
    w, h = 96, 48
    first, second = ((w - 6, 4), (6, h - 4)), ((6, 4), (w - 6, h - 4))
    frames = []
    for p1, p2 in DRAWN_STEPS:
        small = display_format(pygame.Surface((w, h)))
        small.fill(KEY)
        for (a, b), p in ((first, p1), (second, p2)):
            x_stroke(small, a, b, 14, outer, p)
            x_stroke(small, a, b, 6, core, p)
        picture = pygame.transform.scale(small, (w * scale, h * scale)) if scale > 1 else small
        picture.set_colorkey(KEY, pygame.RLEACCEL)
        frames.append(picture)
    return frames, outer


def _materials(cut):
    """The cutscene's materials: its partner (the one beaten, or given
    back), then any more."""
    return ([cut.partner] if cut.partner is not None and cut.partner.name else []) + list(cut.extras)


class _MiniScreen:
    """What XWM's DigiXros and its release share: the bezel and the
    version's emblem as one picture, the X, the game's last frame broken up
    as the show starts, the band, the black blocks at the end."""

    def __init__(self, cut):
        show = cut.show
        self.cell = cell = Cell((0, 0, SIZE, SIZE))
        panel = cell.panel
        module = runtime_globals.game_modules.get(show.module or "")
        self.version = version_of(module, show.from_name, show.to_name)
        self.ps = cell.ps
        # The X: the DMXW's own when it is installed, else drawn
        borrowed = runtime_globals.game_modules.get(BORROW_X)
        frames, colour = x_frames(borrowed, X_BY_VERSION.get(self.version, "cross1"), cell.xs) \
            if borrowed is not None else ([], None)
        self.x_borrowed = bool(frames)
        if not frames:
            frames, colour = drawn_x(self.version, cell.xs)
        self.x, self.x_colour = frames, colour or cut.new.colour()
        # The bezel, the panel and the emblem: one picture
        from ui.ui_manager import UIManager
        self.palette = kit.palette(UIManager(THEME))
        base = display_format(pygame.Surface((SIZE, SIZE)))
        base.fill(GROUND)
        kit.plate(base, panel.inflate(8, 8), self.palette, cut=4)
        base.fill(PANEL, panel)
        self.background = version_background(module, self.version, panel.size)
        if self.background is not None:
            base.blit(self.background, panel.topleft)
        self.base = base
        # Where the forms stand: the leader in the left quarter, one form
        # alone in the right quarter (Flashy Effects off), the materials a
        # little behind
        self.leader_x = panel.x + panel.w // 4
        self.alone_x = panel.right - panel.w // 4
        self.back = cell.floor - 6
        # The game's last frame at 1x, broken up as the show starts
        self.snapshot = self._shrunk(cut.snapshot)
        self.wipe = BlockWipe((SIZE, SIZE), 1, panel.center, random.Random(cut.seed))
        self.kind, self.name = cut.board.label, show.to_name
        starts = cut.starts
        self.x_at = starts.get("xslash", 0.0)
        self.rev_at = starts.get("name", self.x_at)
        self.exit_at = starts.get("exit", cut.total)
        self.x_length = cut.lengths.get("xslash", 1.2)
        self.enter_length = cut.lengths.get("enter", 0.35)
        self.exit_length = cut.lengths.get("exit", 0.35)
        self.whole = WholePicture()
        #: What the last draw put on screen: (what, detail) (tests)
        self.shown = []

    def spots_for(self, n, fs):
        """The places of *n* materials at scale *fs* on the right half."""
        panel = self.cell.panel
        left, right = panel.centerx + 10, panel.right - 6
        step = min(16 * fs + 4, (right - left) // max(1, n))
        mid = (left + right) // 2
        return [int(mid + (k - (n - 1) / 2) * step) for k in range(n)]

    @staticmethod
    def _shrunk(snapshot):
        """The middle 240 square of the game's last frame, at 1x."""
        if snapshot is None:
            return None
        w, h = snapshot.get_size()
        scale = max(1, min(w, h) // SIZE)
        rect = pygame.Rect((w - SIZE * scale) // 2, (h - SIZE * scale) // 2, SIZE * scale, SIZE * scale)
        try:
            square = snapshot.subsurface(rect)
            return display_format(pygame.transform.scale(square, (SIZE, SIZE)) if scale > 1 else square.copy())
        except (ValueError, pygame.error):
            return None

    # ------------------------------------------------------------------
    def draw(self, surface, cut):
        canvas, place = self.whole.canvas(surface)
        t, clock = cut.t, cut.clock
        lively = flashy()
        self.shown = []
        canvas.blit(self.base, (0, 0))
        old = canvas.get_clip()
        canvas.set_clip(self.cell.panel)
        self._scene(canvas, t, clock, lively)
        canvas.set_clip(old)
        if t >= self.rev_at + 0.3:
            self._band(canvas, _seg(t, self.rev_at + 0.3, 1.0), lively)
        if lively and t < self.enter_length:
            # The game's last frame breaks away in blocks onto the bezel
            p = _seg(t, 0.0, self.enter_length)
            if self.snapshot is not None:
                self.wipe.keep(canvas, self.snapshot, p)
            else:
                self.wipe.cover(canvas, BLACK, 1 - p)
            self.shown.append(("enter", p))
        if lively and t >= self.exit_at:
            self.wipe.cover(canvas, BLACK, _seg(t, self.exit_at, self.exit_length))
            self.shown.append(("exit", t))
        self.whole.present(surface, canvas, place)

    def _scene(self, canvas, t, clock, lively):
        """What the panel shows at *t*."""
        raise NotImplementedError

    def _x(self, canvas, t):
        """The X's frame for its beat, in the middle of the panel."""
        if not self.x_at <= t < self.x_at + self.x_length:
            return
        i = min(len(self.x) - 1, max(0, int((t - self.x_at) / self.x_length * len(self.x))))
        picture = self.x[i]
        cx, cy = self.cell.panel.center
        canvas.blit(picture, (cx - picture.get_width() // 2, cy - picture.get_height() // 2))
        self.shown.append(("x", i))

    def _band(self, canvas, p, lively):
        """The kind ("DigiXros", "DigiXros Release") and the form's name on
        a plate opening from the middle."""
        if p <= 0:
            return
        P, full = self.palette, self.cell.name_rect
        half = int(full.w / 2 * (_ease_out(p / 0.25) if lively else 1))
        if half <= 2:
            return
        kit.plate(canvas, pygame.Rect(full.centerx - half, full.y, 2 * half, full.h), P, cut=3)
        if half < full.w // 2:
            return
        kit.T(canvas, self.kind, full.x + 8, full.y + 5, P["dim"])
        kit.T(canvas, self.name, full.x + 8, full.y + 18, P["title"], maxw=full.w - 16)
        self.shown.append(("name", self.name))

    @staticmethod
    def _idle(hero, clock, seed=0):
        return hero.frames[int(clock * 2 + seed) % 2 % len(hero.frames)]

    @staticmethod
    def _stand(canvas, picture, cx, bottom):
        canvas.blit(picture, (cx - picture.get_width() // 2, bottom - picture.get_height()))


class MiniXros(_MiniScreen):
    """XWM's DigiXros for one `EvolutionCutscene` (kind "digixros"): made
    when its storyboard is laid out (`restart`), drawn by its `draw`."""

    def __init__(self, cut):
        super().__init__(cut)
        cell, panel = self.cell, self.cell.panel
        # The materials: the one beaten (the partner), then any more
        self.materials = _materials(cut)
        n = len(self.materials)
        ps, fs = self.ps, 3 if n <= 2 else 2
        self.fs = fs
        # The cutscene's own forms at whole scales: the leader (turned to
        # face the material: cutscene.EvolutionCutscene mirrors it), the new
        # form; a material at fs in a row, and at ps on its own (Flashy off)
        self.leader = heroes(cut.old, (ps,))[ps]
        self.new = heroes(cut.new, (ps,))[ps]
        self.material_heroes = [heroes(hero, (fs, ps)) for hero in self.materials]
        self.spots = self.spots_for(n, fs)
        # The curtains over the new form, under a quarter of the screen
        height = self.new.size[1] + 24
        room = int(CURTAIN_SHARE * SIZE * SIZE) - 1
        self.curtain = pygame.Rect(0, 0, min(panel.w - 24, 160, room // height), height)
        self.curtain.midbottom = (cell.cx, cell.floor + 12)
        starts = cut.starts
        self.arrive_at = starts.get("arrive", 0.0)
        self.material_at = [self.arrive_at + MATERIAL_BEAT * k for k in range(n)]
        self.lead_at = starts.get("leader", self.arrive_at)

    def _scene(self, canvas, t, clock, lively):
        self._forms(canvas, t, clock, lively)
        if t < self.rev_at:
            self._x(canvas, t)
        else:
            # The new form cheers (happy and idle, half a second each)
            frames = self.new.frames
            picture = frames[2 % len(frames)] if int(clock * 2) % 2 == 0 else frames[0]
            self._stand(canvas, picture, self.cell.cx, self.cell.floor)
            self.shown.append(("form", self.name))
            if self._curtains(canvas, t):
                self.shown.append(("curtains", self.curtain))

    def _forms(self, canvas, t, clock, lively):
        """The materials and the leader, until the X has them."""
        until = self.x_at + FORMS_INTO_X if lively else self.x_at
        if t >= until:
            return
        cell, panel = self.cell, self.cell.panel
        if lively:
            for k, sizes in enumerate(self.material_heroes):
                if t < self.material_at[k]:
                    continue
                # The enemy beaten comes from where it stood: the right
                hero = sizes[self.fs]
                p = _seg(t, self.material_at[k], SLIDE)
                start = panel.right + hero.size[0]
                x = int(start + (self.spots[k] - start) * _ease_out(p))
                hop = int(abs(math.sin(p * math.pi)) * 6)
                self._stand(canvas, self._idle(hero, clock, k), x, self.back - hop)
                self.shown.append(("material", hero.name))
            if t >= self.lead_at:
                # The leader from the player's side, landing with a hop
                p = _seg(t, self.lead_at, LEADER_SLIDE)
                start = panel.x - self.leader.size[0]
                x = int(start + (self.leader_x - start) * _ease_out(p))
                hop = int(abs(math.sin(p * math.pi)) * 10)
                self._stand(canvas, self._idle(self.leader, clock), x, cell.floor - hop)
                self.shown.append(("leader", self.leader.name))
            return
        # The device: one material at a time on the right, then the leader
        # alone on the left
        if self.material_at and self.material_at[0] <= t < self.lead_at:
            k = min(len(self.material_heroes) - 1, int((t - self.arrive_at) / MATERIAL_BEAT))
            hero = self.material_heroes[k][self.ps]
            self._stand(canvas, self._idle(hero, clock, k), self.alone_x, cell.floor)
            self.shown.append(("material", hero.name))
        elif self.lead_at <= t < self.x_at:
            self._stand(canvas, self._idle(self.leader, clock), self.leader_x, cell.floor)
            self.shown.append(("leader", self.leader.name))

    def _curtains(self, canvas, t):
        """The devices' reveal: two curtains in a deep shade of the X's
        colour, its own colour on their edges, parting from the middle."""
        p = _seg(t, self.rev_at, CURTAIN)
        rect = self.curtain
        part = int(rect.h // 2 * (1 - p))
        if p >= 1 or part <= 0:
            return False
        body = _mix(self.x_colour, (36, 36, 44), 0.55)
        canvas.fill(body, (rect.x, rect.y, rect.w, part))
        canvas.fill(body, (rect.x, rect.bottom - part, rect.w, part))
        canvas.fill(self.x_colour, (rect.x, rect.y + part - 2, rect.w, 2))
        canvas.fill(self.x_colour, (rect.x, rect.bottom - part, rect.w, 2))
        return True


class MiniRelease(_MiniScreen):
    """XWM's DigiXros undone for one `EvolutionCutscene` (kind "release"):
    the DigiXros form under the X comes apart, the material it took goes
    back to the right, the starter is left standing."""

    def __init__(self, cut):
        super().__init__(cut)
        show = cut.show
        # The material(s) given back (the partner, then any more)
        self.materials = _materials(cut)
        n = len(self.materials)
        ps, fs = self.ps, 3 if n <= 2 else 2
        self.fs = fs
        self.fused = heroes(cut.old, (ps,))[ps]
        self.starter = heroes(cut.new, (ps,))[ps]
        # The starter as the leader, facing the material it gives back
        self.facing = heroes(HeroSprite(show.to_name, show.to_frames, mirror=True), (ps,))[ps] \
            if n else self.starter
        self.material_heroes = [heroes(hero, (fs, ps)) for hero in self.materials]
        self.spots = self.spots_for(n, fs)
        starts = cut.starts
        self.split_at = starts.get("split", self.rev_at)
        self.leave_at = starts.get("leave", self.rev_at)
        self.back_at = starts.get("back", self.rev_at)
        #: The order they leave: the furthest right first; when each goes
        self.leave_order = list(range(n - 1, -1, -1))
        self.leave_time = {k: self.leave_at + MATERIAL_BEAT * i for i, k in enumerate(self.leave_order)}

    def _scene(self, canvas, t, clock, lively):
        cell = self.cell
        if t < (self.x_at + FORMS_INTO_X if lively else self.x_at):
            # The DigiXros form, until the X has it
            self._stand(canvas, self._idle(self.fused, clock), cell.cx, cell.floor)
            self.shown.append(("fused", self.fused.name))
        if t < self.x_at + self.x_length:
            self._x(canvas, t)
            return
        if t >= self.rev_at:
            # The starter, left standing
            self._stand(canvas, self._idle(self.starter, clock), cell.cx, cell.floor)
            self.shown.append(("starter", self.starter.name))
        elif lively:
            self._apart(canvas, t, clock)
        else:
            self._plain(canvas, t, clock)

    def _apart(self, canvas, t, clock):
        """Flashy Effects: the form comes apart, the materials leave, the
        starter steps back."""
        cell, panel = self.cell, self.cell.panel
        for k, sizes in enumerate(self.material_heroes):
            hero = sizes[self.fs]
            if t < self.leave_at:
                # Out of the form to its place on the right
                p = _seg(t, self.split_at, SLIDE)
                x = int(cell.cx + (self.spots[k] - cell.cx) * _ease_out(p))
            else:
                # Back off to the right, where it came from
                p = _seg(t, self.leave_time[k], SLIDE)
                if p >= 1:
                    continue
                end = panel.right + hero.size[0]
                x = int(self.spots[k] + (end - self.spots[k]) * p * p)
            hop = int(abs(math.sin(p * math.pi)) * 6)
            self._stand(canvas, self._idle(hero, clock, k), x, self.back - hop)
            self.shown.append(("material", hero.name))
        if t < self.back_at:
            # The starter out of the form to the left, facing them
            p = _seg(t, self.split_at, LEADER_SLIDE)
            x = int(cell.cx + (self.leader_x - cell.cx) * _ease_out(p))
            hop = int(abs(math.sin(p * math.pi)) * 10)
        else:
            # It steps back to the middle
            p = _seg(t, self.back_at, LEADER_SLIDE)
            x = int(self.leader_x + (cell.cx - self.leader_x) * _ease_out(p))
            hop = int(abs(math.sin(p * math.pi)) * 6)
        self._stand(canvas, self._idle(self.facing, clock), x, cell.floor - hop)
        self.shown.append(("starter", self.starter.name))

    def _plain(self, canvas, t, clock):
        """The device: the starter alone on the left, one material at a time
        on the right, then the starter alone in the middle."""
        cell = self.cell
        if t < self.leave_at:
            self._stand(canvas, self._idle(self.facing, clock), self.leader_x, cell.floor)
            self.shown.append(("starter", self.starter.name))
        elif t < self.back_at:
            i = min(len(self.leave_order) - 1, int((t - self.leave_at) / MATERIAL_BEAT))
            k = self.leave_order[i]
            hero = self.material_heroes[k][self.ps]
            self._stand(canvas, self._idle(hero, clock, k), self.alone_x, cell.floor)
            self.shown.append(("material", hero.name))
        else:
            self._stand(canvas, self._idle(self.starter, clock), cell.cx, cell.floor)
            self.shown.append(("starter", self.starter.name))
