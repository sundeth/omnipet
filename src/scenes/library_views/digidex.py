"""
The Library's DIGIDEX tab (scene_digidex before): the devices (ALL first, the
party's next), then a device's Digimon on a paged grid at 32 px with a mark a
stage along the top (UP from the grid, then LEFT/RIGHT, jumps to a stage; the
last mark, F, is the device's Friends list where it has one). A on a Digimon
the player has met opens its evolution tree (the old tree, DigidexTree).

Speed (the Library lists thousands of Digimon): the rosters are built a few
modules a frame from the moment the Library opens (``Roster.step``), behind
whatever tab is showing; a page loads only the art of the Digimon met on it;
one not met is a shared "?" tile and loads nothing; names are read in the
description bar.
"""
import time

import pygame

from core import runtime_globals, constants
from models.game_digidex import known_pet_keys
from models.game_digidex_entry import GameDigidexEntry
from scenes.library_views.base import Pane
from ui import library_kit as kit
from utils.module_utils import get_module
from utils.sprite_utils import load_pet_sprites
from utils.utils_unlocks import unlock_item

FRIENDS = "F"


def group_of(entry):
    """The mark an entry stands under: its stage, or the Friends list."""
    return FRIENDS if getattr(entry, "availability", "Normal") == "Friend" else entry.stage


class Roster:
    """Every module's Digidex entries, built a few modules a frame."""

    def __init__(self):
        self.queue = None
        self.total = 0
        self.done = False
        self.mods = []                  # {"name", "entries", "eggs", "known", "total"}
        self.all = None
        self._known = {}

    def progress(self):
        return (self.total - len(self.queue or ()), self.total)

    def step(self, budget):
        """Build rosters for up to *budget* seconds (at least one module).
        True when every module is in."""
        if self.done:
            return True
        if self.queue is None:
            self._keys = known_pet_keys()
            self.queue = list(runtime_globals.game_modules.values())
            self.total = len(self.queue)
        started = time.perf_counter()
        while self.queue:
            self._build(self.queue.pop(0))
            if time.perf_counter() - started >= budget:
                break
        if not self.queue:
            self._finish()
        return self.done

    def _build(self, module):
        """One module's entries (scene_digidex._module_roster's rules)."""
        from utils.xros_utils import get_module_friends
        album, friends, eggs = [], [], []
        known_count = 0
        met = None
        roster = module.roster_summary()
        for name, version, attribute, stage, availability in roster:
            if availability == "Unobtainable":
                continue
            if availability == "Friend":
                if met is None:
                    met = get_module_friends(module.name)
                known = name in met
            else:
                known = (name, module.name, version) in self._keys
                known_count += known
            entry = GameDigidexEntry(name if known else "????", attribute if known else "???", stage,
                                     module.name, version, None, known, module.name_format)
            entry.availability = availability
            entry.real_name = name
            (eggs if not stage else friends if availability == "Friend" else album).append(entry)
        # Recruits (Digimon World's): raisable Digimon a friend-flagged enemy
        # recruits are listed again under Friends, known once recruited.
        recruits = getattr(module, "get_recruit_friends", lambda: [])()
        if recruits:
            met = get_module_friends(module.name)
            seen = set()
            for name, version, attribute, stage, _availability in roster:
                if name not in recruits or name in seen:
                    continue
                seen.add(name)
                known = name in met
                entry = GameDigidexEntry(name if known else "????", attribute if known else "???", stage,
                                         module.name, version, None, known, module.name_format)
                entry.availability = "Friend"
                entry.real_name = name
                friends.append(entry)
        self._known[module.name] = known_count
        album.sort(key=lambda e: (e.stage, e.version))
        friends.sort(key=lambda e: (e.stage, e.version))
        entries = album + friends
        if entries:
            self.mods.append({"name": module.name, "entries": entries, "eggs": eggs,
                              "known": sum(1 for e in entries if e.known), "total": len(entries)})

    def _finish(self):
        # The digidex-count unlocks, as the old scene granted them on opening
        for module in runtime_globals.game_modules.values():
            unlocks = getattr(module, "unlocks", [])
            if isinstance(unlocks, list):
                for unlock in unlocks:
                    if unlock.get("type") == "digidex" and "amount" in unlock \
                            and self._known.get(module.name, 0) >= unlock["amount"]:
                        unlock_item(module.name, "digidex", unlock["name"])
        everything = sorted((e for m in self.mods for e in m["entries"] if group_of(e) != FRIENDS),
                            key=lambda e: (e.stage, e.module.lower(), e.version))
        self.all = {"name": "ALL", "entries": everything, "eggs": [],
                    "known": sum(m["known"] for m in self.mods), "total": sum(m["total"] for m in self.mods)}
        self.done = True

    def module(self, name):
        return next((m for m in self.mods if m["name"] == name), None)


class DexPane(Pane):
    CHIP_H = 18
    PIP_H = 10
    CELL = 36
    TILE_W, TILE_GAP = 55, 3

    def __init__(self, view):
        super().__init__(view)
        self.roster = view.scene.roster
        self.mods = None
        self.m = 0
        self.level = "mods"                # mods, grid, stages
        self.sel = 0
        self.turn_t, self.turn_d = -9.0, 0
        self.open_t = 0.0
        self.mcols, self.mrows = (self.w + self.TILE_GAP) // (self.TILE_W + self.TILE_GAP), 2
        self.th = (self.h - self.PIP_H - 4) // 2
        self.mper = self.mcols * self.mrows
        self.cols = self.w // self.CELL
        self.rows = (self.h - self.CHIP_H - self.PIP_H) // self.CELL
        self.per = self.cols * self.rows
        self._frames = {}
        self._pages = None

    # ------------------------------------------------------------ data
    def ready(self):
        if self.mods is None and self.roster.done:
            party = [p.module for p in self.view.scene.party_modules()]
            mods = sorted(self.roster.mods, key=lambda m: (party.index(m["name"]) if m["name"] in party else 99,
                                                           -m["known"]))
            self.mods = [self.roster.all] + mods
            self.t = 0.0                      # the tiles arrive now
            self.busy(0.8)
        return self.mods is not None

    @property
    def deep(self):
        return self.level != "mods"

    @property
    def mod(self):
        return self.mods[self.m]

    @property
    def entries(self):
        return self.mod["entries"]

    def state(self):
        return None if self.mods is not None else self.roster.progress()

    def groups(self):
        out = []
        for e in self.entries:
            g = group_of(e)
            if not out or out[-1] != g:
                out.append(g)
        return out

    def page_list(self):
        """The device's grid pages: lists of entry indexes. A stage (and the
        Friends) starts a page of its own, so a stage mark always shows that
        stage from its first Digimon."""
        mod = self.mod
        if self._pages is None or self._pages[0] is not mod:
            pages, where, current, group = [], {}, [], None
            for i, entry in enumerate(mod["entries"]):
                g = group_of(entry)
                if current and (g != group or len(current) == self.per):
                    pages.append(current)
                    current = []
                group = g
                where[i] = (len(pages), len(current))
                current.append(i)
            if current:
                pages.append(current)
            self._pages = (mod, pages, where)
        return self._pages[1]

    def where(self, index):
        """(page, place on it) of an entry."""
        self.page_list()
        return self._pages[2][index]

    def pages(self):
        if self.level == "mods":
            return max(1, -(-len(self.mods) // self.mper))
        return max(1, len(self.page_list()))

    def frames(self, entry):
        """A met Digimon's first two frames (None when its art is missing)."""
        key = (entry.module, entry.real_name)
        if key not in self._frames:
            if len(self._frames) > 160:
                self._frames.clear()
            frames = None
            try:
                module = get_module(entry.module)
                sprites = load_pet_sprites(entry.real_name, module.folder_path, module.name_format, size=(48, 48),
                                           primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
                                           secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"))
                first = sprites.get(0) or sprites.get("0")
                second = sprites.get(1) or sprites.get("1") or first
                if first is not None:
                    frames = (first, second)
            except Exception as exc:               # a module's art is its own business: show the tile without it
                runtime_globals.game_console.log(f"[Library] sprite of {entry.real_name}: {exc}")
            self._frames[key] = frames
        return self._frames[key]

    # ------------------------------------------------------------ input
    def page(self, d):
        if not self.ready():
            return
        self.line = None
        self.turn_t, self.turn_d = self.t, d
        if self.level == "mods":
            page = (self.m // self.mper + d) % self.pages()
            self.m = min(page * self.mper + self.m % self.mper, len(self.mods) - 1)
        else:
            pages = self.page_list()
            at, place = self.where(self.sel)
            page = pages[(at + d) % len(pages)]
            self.sel = page[min(place, len(page) - 1)]
        self.sound()
        self.busy()

    @staticmethod
    def _grid_move(index, count, cols, per, dx, dy):
        """(new index, left the grid?) for a move on a paged grid."""
        col, row = index % cols, (index % per) // cols
        rows = per // cols
        pages = max(1, -(-count // per))
        if dx:
            if col + dx < 0:
                page = (index // per - 1) % pages
                return min(page * per + row * cols + cols - 1, count - 1), False
            if col + dx >= cols or index + dx >= count:
                page = (index // per + 1) % pages
                return min(page * per + row * cols, count - 1), False
            return index + dx, False
        if (dy < 0 and row == 0) or (dy > 0 and (row == rows - 1 or index + cols >= count)):
            return index, True
        return index + dy * cols, False

    def move(self, dx, dy):
        if not self.ready():
            return False
        self.line = None
        if self.level == "mods":
            new, left = self._grid_move(self.m, len(self.mods), self.mcols, self.mper, dx, dy)
            if new // self.mper != self.m // self.mper:
                self.turn_t, self.turn_d = self.t, dx
            if not left:
                self.sound()
            self.m = new
            return not left
        if self.level == "stages":
            groups = self.groups()
            here = group_of(self.entries[self.sel])
            if dx:
                at = groups.index(here) + dx
                if 0 <= at < len(groups):
                    self.jump(groups[at], dx)
                return True
            if dy > 0:
                self.level = "grid"
                self.sound()
                return True
            return False
        pages = self.page_list()
        at, place = self.where(self.sel)
        page = pages[at]
        col, row = place % self.cols, place // self.cols
        if dx:
            if 0 <= col + dx < self.cols and place + dx < len(page):
                self.sel = page[place + dx]
            else:
                page = pages[(at + dx) % len(pages)]
                self.sel = page[min(row * self.cols + (0 if dx > 0 else self.cols - 1), len(page) - 1)]
                self.turn_t, self.turn_d = self.t, dx
            self.sound()
            return True
        if dy < 0 and row == 0:
            self.level = "stages"
            self.sound()
            return True
        if dy > 0 and place + self.cols >= len(page):
            return False
        self.sel = page[place + dy * self.cols]
        self.sound()
        return True

    def jump(self, group, d=1):
        old = self.where(self.sel)[0]
        self.sel = next(i for i, e in enumerate(self.entries) if group_of(e) == group)
        new = self.where(self.sel)[0]
        if new != old:
            self.turn_t, self.turn_d = self.t, 1 if new > old else -1
        self.line = None
        self.sound()
        self.busy()

    def go_mod(self, index):
        if index != self.m:
            self.m, self.line = index, None

    def go(self, index):
        if index != self.sel or self.level != "grid":
            self.sel, self.level, self.line = index, "grid", None

    def press(self):
        if not self.ready():
            return
        self.press_t = self.t
        self.busy()
        if self.level == "mods":
            self.level, self.sel, self.open_t = "grid", 0, self.t
            self.sound()
        elif self.level == "stages":
            self.level = "grid"
            self.sound()
        else:
            entry = self.entries[self.sel]
            if not entry.known:
                self.nope("Not met yet")
            elif group_of(entry) == FRIENDS:
                self.nope(f"{entry.name}: a friend")
            else:
                self.sound()
                self.view.scene.open_tree(entry)

    def back(self):
        if self.mods is not None and self.level != "mods":
            self.level, self.line = "mods", None
            self.sound("cancel")
            self.busy()
            return True
        return False

    def describe(self):
        if not self.ready():
            done, total = self.roster.progress()
            return f"Loading... {done}/{total}"
        if self.line:
            return self.line
        if self.level == "mods":
            d = self.mod
            return f"{'All devices' if d['name'] == 'ALL' else d['name']}: {d['known']} of {d['total']} met"
        entry = self.entries[self.sel]
        stage = constants.stage_name(entry.stage).split("-", 1)[-1]
        if self.level == "stages":
            return "Jump to the Friends" if group_of(entry) == FRIENDS else f"Jump to {stage}"
        if not entry.known:
            return f"Not met yet: {'a friend' if group_of(entry) == FRIENDS else stage}"
        return f"{entry.name}  {entry.attribute or 'Free'}  {stage}"

    # ------------------------------------------------------------ drawing
    def mod_rect(self, i):
        k = i % self.mper
        step = self.TILE_W + self.TILE_GAP
        x0 = (self.w - (self.mcols * step - self.TILE_GAP)) // 2
        return pygame.Rect(x0 + (k % self.mcols) * step, (k // self.mcols) * (self.th + 4), self.TILE_W, self.th)

    def draw_mods(self, canvas, ox, oy, P, dt, active):
        page, pages = self.m // self.mper, self.pages()
        slide = int((1 - kit.ease((self.t - self.turn_t) / 0.16)) * 24) * self.turn_d
        first = page * self.mper
        cap = kit.cap_height()
        for i in range(first, min(first + self.mper, len(self.mods))):
            d = self.mods[i]
            k = self.pop(i - first)
            focused = active and i == self.m
            home = self.mod_rect(i).move(ox, oy)
            lift = (1 + int(self.t * 2) % 2) if focused else 0
            r = kit.plate(canvas, home.move(slide, int((1 - k) * 8) - lift), P, pressed=focused and self.pressed())
            pic = self.view.scene.module_icon(d["name"], 48) if d["name"] != "ALL" else None
            if pic is not None:
                canvas.blit(pic, (r.centerx - 24, r.y + 4))
            else:
                kit.well(canvas, (r.centerx - 24, r.y + 4, 48, 48), P)
                kit.L(canvas, "ALL" if d["name"] == "ALL" else d["name"][:4], r.centerx, r.y + 20, P["title"], "c", dot=2)
            kit.T(canvas, d["name"], r.centerx, r.y + 56, P["title"] if focused else P["text"], "c", maxw=r.w - 4)
            kit.L(canvas, f"{d['known']}/{d['total']}", r.centerx, r.y + 56 + cap + 3, P["dim"], "c")
            kit.bar(canvas, r.x + 5, r.bottom - 6, r.w - 10, 3, d["known"] / max(1, d["total"]), P)
            self.hit(home, self.press, lambda i=i: self.go_mod(i))
        self.pager(canvas, P, ox + self.w // 2, oy + self.h - 6, pages, page)
        if active:
            self.cursor.draw(canvas, self.mod_rect(self.m).move(ox, oy), P, self.t, dt)

    def cell(self, i):
        k = self.where(i)[1]
        x0 = (self.w - self.cols * self.CELL) // 2
        return pygame.Rect(x0 + (k % self.cols) * self.CELL, self.CHIP_H + (k // self.cols) * self.CELL,
                           self.CELL - 1, self.CELL - 1)

    def draw(self, canvas, ox, oy, P, dt, active):
        if not self.ready():
            done, total = self.roster.progress()
            kit.T(canvas, "Loading...", ox + self.w // 2, oy + self.h // 2 - 12, P["text"], "c")
            kit.bar(canvas, ox + self.w // 2 - 50, oy + self.h // 2 + 4, 100, 3, done / max(1, total), P)
            return
        if self.level == "mods":
            return self.draw_mods(canvas, ox, oy, P, dt, active)
        grow = kit.ease((self.t - self.open_t) / 0.18)
        oy += int((1 - grow) * 8)
        entries = self.entries
        self.sel = min(self.sel, len(entries) - 1)
        here = group_of(entries[self.sel])
        focus_rect = None
        chips_end = ox
        for n, g in enumerate(self.groups()):
            r = pygame.Rect(ox + n * 21, oy, 19, self.CHIP_H - 3)
            on = g == here
            kit.plate(canvas, r, P, dim=not on, cut=3)
            mark = FRIENDS if g == FRIENDS else constants.stage_name(g).split("-", 1)[0]
            kit.T(canvas, mark, r.centerx, r.y + 4, P["title"] if on else P["dim"], "c")
            self.hit(r.inflate(2, 4), lambda g=g: self.jump(g))
            if on and active and self.level == "stages":
                focus_rect = r
            chips_end = r.right
        d = self.mod
        page, pages = self.where(self.sel)[0], self.pages()
        right = ox + self.w - 2
        right -= kit.L(canvas, f"{d['known']}/{d['total']}", right, oy + 4, P["text"], "r") + 6
        pic = self.view.scene.module_icon(d["name"], 14) if d["name"] != "ALL" else None
        if pic is not None and right - 14 > chips_end:
            canvas.blit(pic, (right - 14, oy))
            right -= 18
        if right - kit.twidth(d["name"]) > chips_end + 2:
            kit.T(canvas, d["name"], right, oy + 4, P["title"], "r")
        slide = int((1 - kit.ease((self.t - self.turn_t) / 0.16)) * 24) * self.turn_d
        dark = kit.mix(P["panel_shadow"], P["background"], 0.5)
        mark = kit.mix(P["panel_light"], P["background"], 0.3)
        for i in self.page_list()[page]:
            entry = entries[i]
            home = self.cell(i).move(ox, oy)
            c = home.move(slide, 0)
            focused = active and self.level == "grid" and i == self.sel
            frames = self.frames(entry) if entry.known else None
            if frames:
                kit.well(canvas, c, P)
                pic = kit.fitted(frames[int(self.t * 2) % 2 if focused else 0], 32)
                canvas.blit(pic, (c.centerx - pic.get_width() // 2, c.bottom - 2 - pic.get_height() - (1 if focused else 0)))
            elif entry.known:
                kit.well(canvas, c, P)
                kit.T(canvas, entry.name[:4], c.centerx, c.centery - 3, P["text"], "c")
            else:
                canvas.fill(dark, c)
                kit.T(canvas, "?", c.centerx, c.centery - kit.cap_height() // 2, mark, "c")
            self.hit(home, self.press, lambda i=i: self.go(i))
            if focused:
                focus_rect = home.move(self.shake(), 0)
        self.pager(canvas, P, ox + self.w // 2, oy + self.h - 6, pages, page)
        if active and focus_rect is not None:
            self.cursor.draw(canvas, focus_rect, P, self.t, dt)
