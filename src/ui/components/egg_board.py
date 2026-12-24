"""
Egg Board - the Egg Selection scene's content (UI rework 3.0, the mockup the
owner approved on 2026-11-20: utilities/claude/ui_rework/egg_mockups.py,
layout 1 PAGES: "PAGES is a go").

The FRONT: the four categories as tabs (the Library's: a plate each, the open
one wide with its icon and name and a line under it, the others narrow with
their icon) and under the open tab its modules as doors, every door the same
(a 56x62 plate, the icon slot 48x48 at 1x, the name under it), the last door
the SHOP (Omninet's modules shelf). L/R change the tab from anywhere; UP from
the doors' first row goes to the tabs and from there to the header; a click
or a tap on a tab opens it, on a door opens the module.

A MODULE (its own page; the scene's title is the module, BACK): its head (the
logo, the version, Digidex / Backgrounds / Secrets / Adventure in the old
page's colours; no Adventure for a module without one) and then a row a device: the device's art in a well (its
sprite over its screen background at 1x; a DIM card or a disc smoothly) with
the focused egg on the device's own screen, the device's name and its eggs in
cells beside it, three to a line. L/R turn to the module before / after in the
tab. A on an egg hatches it (the scene's ``hatch``); a locked egg (dark, a
padlock) shakes and the bar says which kind of secret it is, never its name.

Owner, 2026-11-20 ("the last item of the list is truncating", "we can use
autoscroll for long device names"): the focus keeps its whole row in view (a
device row's plate, the list's end on its last line), a scroll bar shows while
the list runs past the view, and a name that does not fit scrolls by itself.

The scene's rules (which modules and eggs, the locks, the hatch) are
utils.egg_rules.EggRules (the scene's ``rules``); this draws
at 1x with ui.library_kit and is scaled whole. A module's art is loaded when
its page is first shown; a tab's door icons when the tab is first shown.
"""
import os
import random

import pygame

from core import constants, game_globals, runtime_globals
from ui import library_kit as kit
from ui import pixel_art, press, scene_backdrop
from ui.components.component import UIComponent
from ui.components.shop_board import fit, palette
from ui import lcd_font
from utils import pet_formats
from utils.asset_utils import image_load
from utils.egg_rules import is_egg, starting_forms

#: The progress figures' percent sign in the devices' dots (ours, in their hand)
lcd_font.GLYPHS.setdefault("%", ("#...", "#..#", "...#", "..#.", ".#..", "#...", "#..#", "...."))

#: The categories, the old scene's: (the rules' name, the tab's word, its icon)
CATS = (("Classic", "CLASSICS", "Icon_Egg_Classic"), ("Modern", "MODERN", "Icon_Egg_Modern"),
        ("Conversions", "CONVERSIONS", "Icon_Egg_Conversions"), ("Custom", "CUSTOM", "Icon_Egg_Custom"))
#: Show the eggs not yet unlocked, dark with a padlock (the approved mockup);
#: False: left out, as the old scene did
SHOW_LOCKED = True
#: A SHOP door after a tab's modules (Omninet's modules shelf)
SHOP_DOOR = True
#: L/R on a module's page: the module before / after in its tab (False: the tab)
TURN_MODULES = True

STATS = (("Digidex", "digidex_percentage", (110, 210, 120)),
         ("Backgrounds", "backgrounds_percentage", (190, 130, 240)),
         ("Secrets", "secrets_percentage", (240, 210, 90)),
         ("Adventure", "adventure_percentage", (235, 100, 100)))
LOCK_KIND = {"battle": "won in battle", "versus": "won in versus", "pvp": "won in battles",
             "evolution": "by an evolution", "digidex": "by the Digidex", "adventure": "in the adventure",
             "egg": "by another egg"}
GOLD = kit.GOLD

TABS_Y, TABS_H, NARROW = 2, 19, 26
WIDE = 232 - 3 * (NARROW + 2)
DOOR_W, DOOR_H, SLOT = 56, 62, 48       # every door the same: new icons drop into the 48x48 slot
GAP = 3
WELL = (107, 82)                        # a device's art box (its art 105x80 at 1x)
CELL, PITCH = 34, 36                    # an egg's cell and its step
EGG_X = 4 + 4 + WELL[0] + 6             # the first egg cell's x
HEAD_H = 48
FRONT_TOP, PAGE_TOP, BOTTOM = 25, 1, 199

#: What the board remembers for the session: the tab and the door last open
_memory = {}


def marquee(canvas, text, x, y, w, color, t, align="l"):
    """*text* in *w* pixels from *x* (top of its capitals at *y*): as it is
    when it fits, else scrolling by itself: 1 s still, 24 px a second to its
    end, 1 s still, back to the start. True when it moves."""
    tw = kit.twidth(text)
    if tw <= w:
        kit.T(canvas, text, x + (w - tw) // 2 if align == "c" else x, y, color)
        return False
    run = tw - w
    k = t % (2.0 + run / 24.0)
    off = 0 if k < 1.0 else min(run, int((k - 1.0) * 24))
    old = canvas.get_clip()
    box = pygame.Rect(x, y - 4, w, 14)
    canvas.set_clip(box.clip(old) if old else box)
    kit.T(canvas, text, x - off, y, color)
    canvas.set_clip(old)
    return True


def _load(path):
    try:
        return image_load(path).convert_alpha() if os.path.exists(path) else None
    except (pygame.error, FileNotFoundError):
        return None


class EggBoard(UIComponent):
    #: The component in the scene (1x)
    RECT = (0, 24, 240, 200)

    def __init__(self, scene, rules, notice=False, preselected=None):
        super().__init__(*self.RECT)
        self.scene = scene
        self.rules = rules
        self.focusable = True
        self.is_dynamic = True
        self.description = ""
        #: ui.press: the board presses its own plates and cells
        self.own_press = True
        self.t = 0.0
        self.notice = notice            # no installed module has an egg: the notice and its two buttons
        self.notice_i = 0
        self.cursor = kit.Cursor()
        self.hits = []
        self._key = None
        self._busy_until = 0.8
        self._drag = None
        self._moving_text = False
        self.line, self.line_t = None, -9.0
        self.spin = []
        self.mods = {}                  # name -> the module's page data (built when first shown)
        self.icons = {}                 # name -> the door's picture (built when its tab is first shown)
        self.cats = [self._names(c[0]) for c in CATS]
        self.first = rules.is_first_pet
        self.recommended = self.first and rules._has_modules_for_category("modern", exclude_tutorial=True)
        self.page = None                # the module whose page is open
        self.key = None                 # ("door", name | "shop") or ("egg", name, device, egg)
        self.scroll = self.scroll_to = 0.0
        self._followed = None
        self.arrive = 0.0
        self.tab_t, self.tab_d = -9.0, 0
        self.cat = self._first_cat()
        self.widths = [float(WIDE if i == self.cat else NARROW) for i in range(len(CATS))]
        doors = self.doors()
        remembered = _memory.get("door")
        self.key = ("door", remembered if remembered in doors else (doors[0] if doors else "shop"))
        if preselected and any(preselected in names for names in self.cats):
            self.cat = next(i for i, names in enumerate(self.cats) if preselected in names)
            self.widths = [float(WIDE if i == self.cat else NARROW) for i in range(len(CATS))]
            self.open(preselected, sound=False)

    # ------------------------------------------------------------ the rules' lists
    def _names(self, category):
        """The modules of a category the player may hatch from (the old
        scene's load_available_modules, its progress figures left for each
        page to work out when it is shown)."""
        rules = self.rules
        if self.notice or not rules._has_modules_for_category(category.lower()):
            return []
        rules.calculate_module_stats = lambda name: {}
        try:
            rules.load_available_modules(category)
        finally:
            del rules.calculate_module_stats
        return list(rules.available_modules)

    def _first_cat(self):
        if self.first and self.recommended and self.cats[1]:
            return 1                                   # MODERN, the old scene's Recommended
        remembered = _memory.get("cat")
        if remembered is not None and self.cats[remembered]:
            return remembered
        return next((i for i, names in enumerate(self.cats) if names), 0)

    def doors(self, cat=None):
        names = list(self.cats[self.cat if cat is None else cat])
        return names + (["shop"] if SHOP_DOOR and names else [])

    def module(self, name):
        """The module's page data: its head, devices and eggs (built once)."""
        if name in self.mods:
            return self.mods[name]
        from utils.module_utils import get_module
        rules = self.rules
        module = get_module(name)
        available = rules._get_available_eggs(module)
        keys = {self._egg_key(e) for e in available}
        if SHOW_LOCKED:
            from utils.data_compat import availability
            shown = [e for e in starting_forms(module) if availability(e) != "Unobtainable"]
        else:
            shown = list(available)
        unlocks = {u.get("name"): u for u in (getattr(module, "unlocks", []) or []) if isinstance(u, dict)}
        eggs = {}
        for data in shown:
            locked = self._egg_key(data) not in keys
            why = ""
            if locked:
                special = data.get("special_key", "")
                why = ("Needs a G-Cell Fragment" if special == "gcell_fragment" else
                       "Secret egg: " + LOCK_KIND.get(unlocks.get(special, {}).get("type"), "a secret"))
            eggs[self._egg_key(data)] = {"data": data, "name": data["name"], "locked": locked, "why": why,
                                         "art": None}
        devices = []
        for raw in getattr(module, "devices", []) or []:
            if not isinstance(raw, dict) or not rules._device_has_art(module, raw):
                continue
            mine = [eggs[self._egg_key(e)] for e in rules._get_device_eggs(module, raw, shown)]
            if not mine:
                continue
            mine.sort(key=lambda e: e["locked"])        # the eggs it gives first
            devices.append({"name": raw.get("name", "Device"), "raw": raw, "eggs": mine, "art": None,
                            "screen": None, "card": not str(raw.get("background", "") or "").strip()})
        if not devices:
            # A module without devices.json: each egg its own "device", its
            # old egg-name art (devices/<egg>.png) or the module's logo
            for e in eggs.values():
                devices.append({"name": e["name"], "raw": None, "eggs": [e], "art": None, "screen": None,
                                "card": True, "legacy": True})
        for d in devices:
            d["open"] = any(not e["locked"] for e in d["eggs"])
        page = {"name": name, "module": module, "devices": devices, "version": str(getattr(module, "version", "")),
                "n_eggs": len(available), "has_eggs": any(is_egg(e) for e in shown), "logo": _load(os.path.join(module.folder_path, "logo.png")),
                "stats": None, "art_loaded": False}
        self.mods[name] = page
        return page

    @staticmethod
    def _egg_key(data):
        try:
            return data.get("name"), int(data.get("version", 0))
        except (TypeError, ValueError):
            return data.get("name"), 0

    def load_art(self, page):
        """The page's pictures, the first time it is shown: the devices over
        their screens, the eggs' two frames, the progress figures."""
        if page["art_loaded"]:
            return
        page["art_loaded"] = True
        module, rules = page["module"], self.rules
        try:
            stats = rules.calculate_module_stats(page["name"])
        except Exception as exc:
            runtime_globals.game_console.log(f"[EggBoard] progress of {page['name']}: {exc}")
            stats = {}
        # A figure of None is one the module does not have (no adventure): left out
        page["stats"] = [(word, int(round(stats.get(key, 0))), color) for word, key, color in STATS
                         if stats.get(key, 0) is not None]
        from utils import pet_formats
        from utils.sprite_utils import load_pet_sprites_resolved
        fmt = pet_formats.of(module.name_format)
        for d in page["devices"]:
            raw = d["raw"]
            if raw is not None:
                d["art"] = rules._compose_device_sprite(module, raw)
                bg = str(raw.get("background", "") or "").strip()
                if d["art"] is not None and bg:
                    data = next((b for b in getattr(module, "backgrounds", []) if b.get("name") == bg), None)
                    f = f"bg_{bg}_day.png" if data and data.get("day_night") else f"bg_{bg}.png"
                    pic = _load(os.path.join(module.folder_path, "backgrounds", f))
                    if pic is not None:
                        try:
                            s = max(1, min(100, int(raw.get("background_scale", 100))))
                            x, y = int(raw.get("background_x", 0)), int(raw.get("background_y", 0))
                        except (TypeError, ValueError):
                            s, x, y = 100, 0, 0
                        d["screen"] = pygame.Rect(x, y, pic.get_width() * s // 100,
                                                  pic.get_height() * s // 100).clip(d["art"].get_rect())
            elif d.get("legacy"):
                d["art"] = _load(os.path.join(module.folder_path, "devices", f"{d['name']}.png"))
            for e in d["eggs"]:
                if e["art"] is not None:
                    continue
                own = {} if fmt else None
                try:
                    sprites, _fmt = load_pet_sprites_resolved(
                        e["name"], module.folder_path, module.name_format,
                        primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
                        secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"),
                        own=own)
                except Exception as exc:
                    runtime_globals.game_console.log(f"[EggBoard] egg {e['name']}: {exc}")
                    sprites = {}
                if own:
                    # an egg wobbles as its device does (a `_kun` one narrow
                    # twice, then wide twice: kun_format POSES "idle")
                    frames = fmt.play(own, "idle")
                else:
                    frames = [f for f in (sprites.get(k, sprites.get(str(k))) for k in (0, 1)) if f is not None]
                e["art"] = self._egg_frames(frames)

    @staticmethod
    def _egg_frames(frames):
        """The egg's frames at their own pixels (16 px art in 48 px frames);
        art with no pixel grid (the DIM cards' eggs) cut to its ink."""
        if not frames:
            return []
        own = [pixel_art.native_pixels(f) for f in frames]
        if own[0].get_width() < frames[0].get_width() or frames[0].get_width() <= 24:
            return own
        ink = frames[0].get_bounding_rect().unionall([f.get_bounding_rect() for f in frames])
        return [f.subsurface(ink).copy() for f in frames] if ink.w and ink.h else frames

    def door_icon(self, name):
        """A door's picture for its 48x48 slot: the module's BattleIcon; its
        logo where the icon is missing or a flat placeholder (ACCEL, TWIN)."""
        if name not in self.icons:
            from utils.module_utils import get_module
            module = get_module(name)
            icon = _load(os.path.join(module.folder_path, "BattleIcon.png"))
            if icon is not None:
                colours = {tuple(icon.get_at((x, y))) for x in range(0, icon.get_width(), 3)
                           for y in range(0, icon.get_height(), 3)}
                if len(colours) <= 4:
                    icon = None
            if icon is not None:
                icon = fit(icon, SLOT, SLOT)
            else:
                logo = _load(os.path.join(module.folder_path, "logo.png"))
                icon = kit.scaled(logo, self._fit_size(logo, SLOT, SLOT)) if logo is not None else None
            self.icons[name] = icon
        return self.icons[name]

    @staticmethod
    def _fit_size(surface, w, h):
        r = min(w / surface.get_width(), h / surface.get_height())
        return max(1, int(surface.get_width() * r)), max(1, int(surface.get_height() * r))

    # ------------------------------------------------------------ state
    @property
    def deep(self):
        """BACK has somewhere to go: a module's page."""
        return self.page is not None

    @property
    def title(self):
        return self.page if self.page else "EGGS"

    def top(self):
        return PAGE_TOP if self.page else FRONT_TOP

    def egg(self, key=None):
        key = key or self.key
        if not key or key[0] != "egg":
            return None, None
        page = self.module(key[1])
        d = page["devices"][key[2]]
        return d, d["eggs"][key[3]]

    def busy(self, seconds=0.5):
        self._busy_until = max(self._busy_until, self.t + seconds)
        self.needs_redraw = True

    def sound(self, name="menu"):
        runtime_globals.game_sound.play(name)

    def say(self, line):
        self.line, self.line_t = line, self.t
        self.busy()

    def _lit(self):
        return self.focus_visible() or runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE

    def working(self):
        """RANDOM is turning or a hatch is waiting: input waits."""
        return bool(self.spin)

    # ------------------------------------------------------------ blocks: the content's layout
    def blocks(self):
        if self.notice:
            return []
        if self.page:
            return self._module_blocks(self.page)
        out, y = [], 0
        doors = self.doors()
        for k in range(0, len(doors), 4):
            cells = [(("door", name), pygame.Rect(4 + c * (DOOR_W + 2), y, DOOR_W, DOOR_H))
                     for c, name in enumerate(doors[k:k + 4])]
            out.append({"kind": "doors", "y": y, "h": DOOR_H, "cells": cells})
            y += DOOR_H + GAP
        return out

    def _module_blocks(self, name):
        page = self.module(name)
        out = [{"kind": "head", "y": 0, "h": HEAD_H, "cells": [], "page": page}]
        y = HEAD_H + GAP
        for di, d in enumerate(page["devices"]):
            n = len(d["eggs"])
            h = max(WELL[1] + 6, 16 + ((n + 2) // 3) * PITCH + 2)
            cells = [(("egg", name, di, k), pygame.Rect(EGG_X + (k % 3) * PITCH, y + 16 + (k // 3) * PITCH,
                                                         CELL, CELL)) for k in range(n)]
            out.append({"kind": "device", "y": y, "h": h, "cells": cells, "page": page, "d": di})
            y += h + GAP
        return out

    @staticmethod
    def lines(blocks):
        out = []
        for b in blocks:
            rows = {}
            for key, rect in b["cells"]:
                rows.setdefault(rect.y, []).append((key, rect))
            out.extend(rows[k] for k in sorted(rows))
        return out

    def where(self, lines):
        for li, line in enumerate(lines):
            for ci, (key, _r) in enumerate(line):
                if key == self.key:
                    return li, ci
        return None

    def follow(self, blocks):
        """Scroll so the focused cell shows with its whole row (a device row's
        plate, the list's end on its last line; the head with the first
        device). Only when the focus has moved: a drag or the wheel scrolls
        freely."""
        if self._followed == self.key:
            return
        self._followed = self.key
        h = BOTTOM - self.top()
        end = blocks[-1]["y"] + blocks[-1]["h"] + 2 if blocks else 0
        for b in blocks:
            for key, rect in b["cells"]:
                if key != self.key:
                    continue
                first = b["cells"][0][1].y
                last = max(c.y for _k, c in b["cells"])
                want_top = rect.y - 2
                if b["kind"] == "device" and rect.y == first:
                    want_top = b["y"] - (HEAD_H + GAP if b["d"] == 0 else 0)
                if b is blocks[0] and rect.y == first:
                    want_top = 0
                want_bottom = rect.bottom + 2
                if rect.y == last:
                    want_bottom = end if b is blocks[-1] else b["y"] + b["h"] + 2
                if want_bottom - want_top > h:
                    want_bottom = rect.bottom + 2
                if want_top < self.scroll_to:
                    self.scroll_to = float(max(0, want_top))
                if want_bottom - self.scroll_to > h:
                    self.scroll_to = float(want_bottom - h)
                self.scroll_to = max(0.0, min(self.scroll_to, float(max(0, end - h))))
                return

    def scroll_by(self, pixels):
        blocks = self.blocks()
        end = blocks[-1]["y"] + blocks[-1]["h"] + 2 if blocks else 0
        limit = max(0, end - (BOTTOM - self.top()))
        self.scroll_to = max(0.0, min(float(limit), self.scroll_to + pixels))
        self.busy()

    # ------------------------------------------------------------ moving about
    def set_cat(self, c, sound=True):
        if c == self.cat:
            return True
        if not self.cats[c]:
            rect = self.tab_rects()[c]
            press.refuse(self.manager, self._screen(rect))
            self.sound("cancel")
            what = "owned" if game_globals.is_progress_mode() else "installed"
            self.say(f"No {CATS[c][1].lower()} module {what}")
            return False
        self.tab_d = 1 if c > self.cat else -1
        self.cat, self.tab_t = c, self.t
        _memory["cat"] = c
        self.page = None
        self.key = ("door", self.doors()[0])
        self.scroll = self.scroll_to = 0.0
        self._followed = None
        self.arrive = self.t
        if sound:
            press.play(self.manager, self._screen(pygame.Rect(4 + c * (NARROW + 2), TABS_Y, WIDE, TABS_H)))
            self.sound()
        self.busy()
        return True

    def step_cat(self, d):
        c = self.cat
        for _ in range(len(CATS)):
            c = (c + d) % len(CATS)
            if self.cats[c]:
                return self.set_cat(c)
        return False

    def open(self, name, key=None, sound=True):
        """A module's page, its first egg (or *key*) focused."""
        page = self.module(name)
        self.load_art(page)
        self.page = name
        _memory["door"] = name
        first = next(((d, e) for d, dev in enumerate(page["devices"]) for e, egg in enumerate(dev["eggs"])
                      if not egg["locked"]), (0, 0))
        self.key = key or ("egg", name, first[0], first[1])
        self.scroll = self.scroll_to = 0.0
        self._followed = None
        self.arrive = self.t
        self.scene.page_changed()
        if sound:
            self.sound()
        self.busy()

    def back(self):
        """B / BACK: from a module's page to its door. False on the front."""
        if self.notice or not self.page:
            return False
        name = self.page
        self.page = None
        self.key = ("door", name)
        self.scroll = self.scroll_to = 0.0
        self._followed = None
        self.arrive = self.t - 1
        self.scene.page_changed()
        self.busy()
        return True

    def turn(self, d):
        """L / R: on a page the module before / after in its tab; on the
        front the tab before / after."""
        if self.notice or self.working():
            return False
        if self.page and TURN_MODULES:
            names = self.cats[self.cat]
            if self.page in names and len(names) > 1:
                self.tab_t, self.tab_d = self.t, d
                self.open(names[(names.index(self.page) + d) % len(names)])
            return True
        if self.page:
            self.back()
        return self.step_cat(d)

    def activate(self, key, sound=True):
        """A on a door (open it) or an egg (hatch it). *sound* False: the
        press already played it."""
        if key[0] == "door":
            if key[1] == "shop":
                if sound:
                    self.sound()
                self.scene.open_shop()
                return
            self.open(key[1], sound=sound)
            return
        d, e = self.egg(key)
        if e["locked"]:
            self.sound("cancel")
            press.refuse(self.manager, self._screen(self._cell_rect(key)))
            self.say(f"Locked. {e['why']}")
            return
        if sound:
            self.sound()
        self.scene.hatch(d["raw"], e["data"])

    def random(self):
        """RANDOM, the old scene's: a category with a module (never the
        Tutorial's), a module, a device with an egg to give, one of its eggs.
        The cursor runs over a few doors first and lands on the egg."""
        if self.notice or self.working():
            return False
        rules = self.rules
        cats = [i for i, c in enumerate(CATS) if rules._has_modules_for_category(c[0].lower(), exclude_tutorial=True)
                and self.cats[i]]
        if not cats:
            self.sound("cancel")
            self.say("No module to pick at random")
            return False
        from utils.module_utils import get_module

        def pick():
            c = random.choice(cats)
            names = [n for n in self.cats[c] if n.lower() != "tutorial"]
            if not names:
                return None
            name = random.choice(names)
            module = get_module(name)
            devices = rules._get_selectable_devices(module)
            device = random.choice(devices) if devices else None
            eggs = rules._get_device_eggs(module, device) if device is not None else rules._get_available_eggs(module)
            if not eggs:
                return None
            return c, name, device, random.choice(eggs)

        final = pick()
        if final is None:
            self.sound("cancel")
            return False
        t = self.t + 0.1
        for delay in (0.06, 0.06, 0.07, 0.08, 0.1, 0.12, 0.15, 0.19, 0.24):
            t += delay
            hop = pick()
            if hop:
                self.spin.append((t, hop, False))
        self.spin.append((t + 0.3, final, True))
        self.busy(3)
        return True

    def _land(self, hop, last):
        c, name, device, data = hop
        if c != self.cat:
            self.page = None
            self.cat, self.tab_t, self.tab_d = c, self.t, 0
            self.scroll = self.scroll_to = 0.0
            self.scene.page_changed()
        if not last:
            if self.page:
                self.back()
            self.key = ("door", name)
            self._followed = None
            self.sound()
            return
        page = self.module(name)
        key = None
        for di, d in enumerate(page["devices"]):
            if device is not None and d["raw"] is not device:
                continue
            for ei, e in enumerate(d["eggs"]):
                if self._egg_key(e["data"]) == self._egg_key(data):
                    key = ("egg", name, di, ei)
                    break
            if key:
                break
        self.open(name, key)
        egg = self.egg()[1]
        self.say(f"RANDOM: {egg['name']}. A {'hatches' if is_egg(egg['data']) else 'takes'} it")

    # ------------------------------------------------------------ what the bar says
    def describe(self):
        if self.line and self.t - self.line_t < 2.6:
            return self.line
        if self.notice:
            return "Install a module, or get one in the Shop"
        if self.key is None:
            return ""
        if getattr(self, "zone", "main") == "tabs":
            n = len(self.cats[self.cat])
            return f"{CATS[self.cat][1]}: {n} module{'s' if n != 1 else ''}, L/R the tab"
        if self.key[0] == "door":
            if self.key[1] == "shop":
                return "More devices in the Shop (its modules shelf)"
            page = self.module(self.key[1])
            n = len(page["devices"])
            devices = f"{n} device{'s' if n != 1 else ''}"
            if self.recommended and CATS[self.cat][0] == "Modern":
                return f"{self.key[1]}: {devices}. Recommended"
            n = page["n_eggs"]
            # a module whose devices give their first Digimon at once
            # (egg_rules.starting_forms) counts those, in its own words
            word = ("egg", "eggs") if page["has_eggs"] else pet_formats.module_words(self.key[1])
            return f"{self.key[1]} {page['version']}: {devices}, {n} {word[0] if n == 1 else word[1]}"
        _d, e = self.egg()
        if e["locked"]:
            return f"? ? ?  {e['why']}"
        party = len(game_globals.pet_list)
        verb = "hatch" if is_egg(e["data"]) else "join"
        return f"{e['name']}: {verb} as {party + 1} of {game_globals.configuration.max_pets}"

    # ------------------------------------------------------------ input
    zone = "main"                       # "main" or "tabs" (the front's tab row)

    def handle_event(self, event):
        if not self.visible or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if event_type == "LCLICK":
            if data and "pos" in data:
                return self.handle_mouse_click(data["pos"], event_type)
            return False
        if event_type == "SCROLL":
            return self.handle_scroll(event)
        if event_type in ("DRAG_START", "DRAG_MOTION", "DRAG_END"):
            return self.handle_drag(event)
        if not self.focused:
            return False
        if self.working():
            return event_type in ("LEFT", "RIGHT", "UP", "DOWN", "A", "ENTER", "L", "R")
        self.busy()
        if self.line and event_type not in ("A", "ENTER"):
            self.line = None
        if event_type in ("L", "R"):
            return self.turn(1 if event_type == "R" else -1)
        if self.notice:
            return self._notice_key(event_type)
        dx = {"LEFT": -1, "RIGHT": 1}.get(event_type, 0)
        dy = {"UP": -1, "DOWN": 1}.get(event_type, 0)
        if self.zone == "tabs":
            if dx:
                self.step_cat(dx)
                return True
            if dy > 0 or event_type in ("A", "ENTER"):
                self.zone = "main"
                self.sound()
                return True
            return False                        # UP: the header's buttons
        lines = self.lines(self.blocks())
        if not lines:
            return False
        pos = self.where(lines)
        if pos is None:
            self.key = lines[0][0][0]
            return True
        li, ci = pos
        if dy:
            nl = li + dy
            if nl < 0:
                if self.page:
                    return False                # the header's buttons (BACK, EXIT)
                self.zone = "tabs"
                self.sound()
                return True
            if nl >= len(lines):
                return True
            x = lines[li][ci][1].centerx
            self.key = min(lines[nl], key=lambda c: abs(c[1].centerx - x))[0]
            self.sound()
            return True
        if dx:
            flat = [c for line in lines for c in line]
            i = flat.index(lines[li][ci]) + dx
            if 0 <= i < len(flat):
                self.key = flat[i][0]
                self.sound()
            return True
        if event_type in ("A", "ENTER"):
            key = self.key
            if key[0] == "egg" and self.egg(key)[1]["locked"]:
                self.activate(key)              # the refusal's shake, no press
            else:
                self.sound()                    # at the press, as a button's; then what it does
                self._press_focus(lambda: self.activate(key, sound=False))
            return True
        return False

    def _notice_key(self, event_type):
        if event_type in ("LEFT", "RIGHT"):
            self.notice_i = 1 - self.notice_i
            self.sound()
            return True
        if event_type in ("A", "ENTER"):
            choice = self.notice_i
            self.sound()
            self._press_focus(lambda: self.scene.notice_choice(choice))
            return True
        return False

    def _press_focus(self, action, wait=True):
        """A: the press on what the cursor is on, then *action*."""
        focus = self.cursor.rect if self._lit() and self.cursor.rect is not None else None
        press.then(self, focus, action, wait=wait)

    def _screen(self, rect):
        scale = self.manager.ui_scale if self.manager else 1
        r = pygame.Rect(rect)
        return pygame.Rect(self.rect.x + r.x * scale, self.rect.y + r.y * scale, r.w * scale, r.h * scale)

    def _local(self, pos):
        scale = self.manager.ui_scale if self.manager else 1
        return (pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale

    def hit(self, rect, click=None, hover=None, wait=True):
        self.hits.append((pygame.Rect(rect), click, hover, wait))

    def pointer(self, x, y, click):
        for rect, on_click, on_hover, wait in reversed(self.hits):
            if rect.collidepoint(x, y):
                if on_hover:
                    on_hover()
                if click and on_click:
                    if wait is None:
                        on_click(rect)          # it presses (or refuses) by itself
                    else:
                        press.then(self, rect, on_click, wait=wait)
                return rect
        return None

    def handle_mouse_click(self, mouse_pos, action="LCLICK"):
        if action != "LCLICK" or not self.visible or not self.rect.collidepoint(mouse_pos) or self.working():
            return False
        x, y = self._local(mouse_pos)
        self.pointer(x, y, True)
        self.busy()
        return True

    def handle_scroll(self, event):
        _type, data = event
        if not self.visible or not data or self.notice:
            return False
        if not self.rect.collidepoint(runtime_globals.game_input.get_mouse_position()):
            return False
        self.scroll_by(-24 if data.get("direction") == "UP" else 24)
        return True

    def handle_drag(self, event):
        """A drag or swipe up or down the list scrolls it, pixel for pixel."""
        event_type, data = event
        pos = (data or {}).get("pos")
        if event_type == "DRAG_START":
            self._drag = None
            if not self.visible or not pos or not self.rect.collidepoint(pos) or self.notice:
                return False
            x, y = self._local(pos)
            if y < self.top():
                return False
            self._drag = [x, y]
            return True
        if self._drag is None:
            return False
        if event_type == "DRAG_MOTION" and pos:
            x, y = self._local(pos)
            dy = y - self._drag[1]
            if abs(dy) >= 1:
                self._drag = [x, y]
                self.scroll_by(-dy)
                self.scroll = self.scroll_to
        elif event_type == "DRAG_END":
            self._drag = None
        return True

    def get_mouse_sub_rect(self, mouse_pos):
        """Hovering moves the focus (UI coordinates, 1x)."""
        base = self.base_rect or self.rect
        if not base.collidepoint(mouse_pos):
            return None
        if runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE and self._drag is None and not self.working():
            before = (self.key, self.zone, self.notice_i)
            self.pointer(mouse_pos[0] - base.x, mouse_pos[1] - base.y, False)
            if (self.key, self.zone, self.notice_i) != before:
                self.busy(0.3)
        return pygame.Rect(base)

    def _hover(self, key):
        def go():
            self.zone = "main"
            if self.key != key:
                self.key = key
                self._followed = key           # hovering does not scroll
        return go

    def _click(self, key):
        """A click or tap on a door opens it; on an egg it chooses it, and on
        the chosen egg hatches it (a locked one shakes)."""
        def go(rect):
            self.zone = "main"
            again = key == self.key
            self.key = key
            self._followed = key
            if key[0] == "door" or again:
                if key[0] == "egg" and self.egg(key)[1]["locked"]:
                    self.activate(key)
                else:
                    self.sound()
                    press.then(self, rect, lambda: self.activate(key, sound=False))
            else:
                press.then(self, rect, self.sound, wait=False)
        return go

    def _click_tab(self, c):
        def go():
            self.zone = "main"
            if c != self.cat:
                self.set_cat(c, sound=False)
        return go

    # ------------------------------------------------------------ each frame
    def update(self):
        UIComponent.update(self)
        dt = 1.0 / max(1, constants.FRAME_RATE)
        self.t += dt
        moving = False
        for i in range(len(CATS)):
            target = WIDE if i == self.cat else NARROW
            if abs(self.widths[i] - target) > 0.5:
                self.widths[i] = kit.lerp(self.widths[i], target, min(1.0, dt * 18))
                moving = True
            else:
                self.widths[i] = float(target)
        if abs(self.scroll - self.scroll_to) > 0.5:
            self.scroll = kit.lerp(self.scroll, self.scroll_to, min(1.0, dt * 12))
            moving = True
        else:
            self.scroll = self.scroll_to
        while self.spin and self.spin[0][0] <= self.t:
            _t, hop, last = self.spin.pop(0)
            self._land(hop, last)
        key = (self.cat, self.page, self.key, self.zone, self.notice_i, self._lit(), int(self.t * 2),
               bool(self.line and self.t - self.line_t < 2.6),
               int(self.t * 12) if self._moving_text else 0)
        if moving or self.cursor.moving or self.t < self._busy_until or self.spin or key != self._key:
            self._key = key
            self.needs_redraw = True

    # ------------------------------------------------------------ drawing
    def tab_rects(self):
        out, x = [], 4.0
        for w in self.widths:
            out.append(pygame.Rect(int(round(x)), TABS_Y, int(round(w)), TABS_H))
            x += w + 2
        return out

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager:
            return pixel_art.upscale(canvas, scale)
        P = palette(self.manager)
        dt = 1.0 / max(1, constants.FRAME_RATE)
        live = self._lit()
        self.hits = []
        self._moving_text = False
        if self.notice:
            focus = self._draw_notice(canvas, P)
        else:
            focus = self._draw_content(canvas, P, live)
            if not self.page:
                tab = self._draw_tabs(canvas, P)
                if self.zone == "tabs":
                    focus = tab
        if focus is not None and live:
            self.cursor.draw(canvas, focus, P, self.t, dt)
        else:
            self.cursor.rect, self.cursor.moving = None, False
        picture = pixel_art.upscale(canvas, scale)
        ground = scene_backdrop.area(self)
        if ground is not None and ground.get_size() == picture.get_size():
            ground.blit(picture, (0, 0))
            picture = ground
        return picture

    def _draw_tabs(self, canvas, P):
        rects = self.tab_rects()
        for i, r in enumerate(rects):
            k = kit.ease((self.t - 0.05 - i * 0.04) / 0.18)
            r = r.move(0, -int((1 - k) * 8))
            on = i == self.cat
            has = bool(self.cats[i])
            kit.plate(canvas, r, P, dim=not on, cut=3)
            ink = P["title"] if on else (P["dim"] if has else kit.mix(P["dim"], P["background"], 0.5))
            sprite = pixel_art.base_sprite(CATS[i][2])
            if sprite is not None:
                pic = pixel_art.tint(sprite, ink)
                canvas.blit(pic, (r.x + 13 - pic.get_width() // 2, r.y + 9 - pic.get_height() // 2))
            if on:
                canvas.fill(P["title"], (r.x + 4, r.bottom, r.w - 8, 2))
                clip = canvas.get_clip()
                canvas.set_clip(r.inflate(-4, 0))
                kit.T(canvas, CATS[i][1], r.x + 24, r.y + 6, ink)
                canvas.set_clip(clip)
            if i == 1 and self.recommended:
                kit.put_icon(canvas, "star", r.right - 8 if on else r.x + 22, r.y + 5, GOLD)
            self.hit(rects[i], self._click_tab(i), wait=False)
        return rects[self.cat]

    def _draw_content(self, canvas, P, live):
        blocks = self.blocks()
        self.follow(blocks)
        top = self.top()
        old = canvas.get_clip()
        area = pygame.Rect(0, top - 1, canvas.get_width(), BOTTOM + 1 - top)
        canvas.set_clip(area)
        slide = int((1 - kit.ease((self.t - self.tab_t) / 0.16)) * 28) * self.tab_d
        oy = top - int(round(self.scroll))
        first = next((i for i, b in enumerate(blocks) if b["y"] + b["h"] >= self.scroll), 0)
        focus = None
        for i, b in enumerate(blocks):
            y = oy + b["y"]
            if y > BOTTOM + 1 or y + b["h"] < top - 2:
                continue
            since = self.arrive + max(0, i - first) * 0.05
            draw = {"doors": self._draw_doors, "head": self._draw_head, "device": self._draw_device}[b["kind"]]
            got = draw(canvas, P, b, slide, y, since, live, area)
            focus = got or focus
        end = blocks[-1]["y"] + blocks[-1]["h"] if blocks else 0
        view = BOTTOM - top
        if end > view:                          # the scroll bar at the right edge
            track = pygame.Rect(237, top, 2, view)
            canvas.fill(P["panel_shadow"], track)
            th = max(8, int(view * view / end))
            ty = top + int((view - th) * min(1.0, self.scroll / max(1, end - view)))
            canvas.fill(P["title"], (237, ty, 2, th))
        canvas.set_clip(old)
        if focus is not None:
            focus = focus.clip(area)
            if focus.h < 6:
                focus = None
        return focus

    def _draw_doors(self, canvas, P, b, slide, y, since, live, area):
        focus = None
        for c, (key, rect) in enumerate(b["cells"]):
            pop = kit.ease((self.t - since - c * 0.03) / 0.16)
            if pop <= 0:
                continue
            on = key == self.key and self.zone == "main"
            home = pygame.Rect(rect.x + slide, y, DOOR_W, DOOR_H)
            r = home.move(0, int((1 - pop) * 8) - (2 if on and live else 0))
            kit.plate(canvas, r, P, dim=not on)
            bob = -1 if on and live and int(self.t * 2) % 2 else 0
            if key[1] == "shop":
                art = pixel_art.base_sprite("Shop_Omninet")
                pic = fit(art, SLOT, SLOT) if art is not None else None
                label = "SHOP"
            else:
                pic = self.door_icon(key[1])
                label = key[1]
            if pic is not None:
                canvas.blit(pic, (r.x + 4 + (SLOT - pic.get_width()) // 2, r.y + 1 + (SLOT - pic.get_height()) // 2 + bob))
            if marquee(canvas, label, r.x + 2, r.y + 51, DOOR_W - 4, P["highlight"] if on and live else P["text"],
                       self.t, "c"):
                self._moving_text = True
            self.hit(home.clip(area), self._click(key), self._hover(key), wait=None)
            if on:
                focus = r
        return focus

    def _draw_head(self, canvas, P, b, slide, y, since, live, area):
        """A module's head: the logo and version, the four figures."""
        pop = kit.ease((self.t - since) / 0.16)
        if pop <= 0:
            return None
        page = b["page"]
        r = kit.plate(canvas, pygame.Rect(4 + slide + int((1 - pop) * 16), y, 232, HEAD_H), P)
        logo = page["logo"]
        if logo is not None:
            pic = kit.scaled(logo, self._fit_size(logo, 98, 30))
            canvas.blit(pic, (r.x + 53 - pic.get_width() // 2, r.y + 4 + (30 - pic.get_height()) // 2))
        if page["version"]:
            kit.L(canvas, page["version"], r.x + 53, r.y + 37, kit.mix(P["text"], P["background"], 0.35), "c")
        rows = page["stats"] or []
        top = 5 + (len(STATS) - len(rows)) * 5           # fewer figures: centred in the head
        for k, (word, v, color) in enumerate(rows):
            yy = r.y + top + k * 10
            kit.T(canvas, word, r.x + 103, yy, P["text"])
            bar = pygame.Rect(r.x + 184, yy + 3, 20, 2)
            canvas.fill(P["panel_shadow"], bar)
            if v:
                canvas.fill(color, (bar.x, bar.y, max(1, int(bar.w * min(100, v) / 100)), 2))
            kit.L(canvas, f"{v}%", r.right - 5, yy - 1, color if v else kit.mix(P["text"], P["background"], 0.45), "r")
        return None

    def _draw_device(self, canvas, P, b, slide, y, since, live, area):
        """A device: its art in a well with the egg on its screen, its name,
        its eggs beside it."""
        pop = kit.ease((self.t - since) / 0.16)
        if pop <= 0:
            return None
        page = b["page"]
        d = page["devices"][b["d"]]
        dx = slide + int((1 - pop) * 16)
        focused = self.key[0] == "egg" and self.key[1:3] == (page["name"], b["d"])
        r = kit.plate(canvas, pygame.Rect(4 + dx, y, 232, b["h"]), P, dim=not d["open"])
        box = kit.well(canvas, pygame.Rect(r.x + 4, r.y + 3, WELL[0], WELL[1]), P)
        shown = self.egg()[1] if focused else next((e for e in d["eggs"] if not e["locked"]), d["eggs"][0])
        art = d["art"] if d["art"] is not None else page["logo"]
        if art is not None:
            w, h = WELL[0] - 2, WELL[1] - 2
            if d["art"] is not None and not d["card"]:
                pic = fit(art, w, h)
            else:
                pic = kit.scaled(art, self._fit_size(art, w, h)) if (art.get_width() > w or art.get_height() > h) else art
            k = pic.get_width() / art.get_width()
            px, py = box.x + (box.w - pic.get_width()) // 2, box.y + (box.h - pic.get_height()) // 2
            canvas.blit(pic, (px, py))
            if d["screen"] is not None and d["art"] is not None:
                s = d["screen"]
                screen = pygame.Rect(px + int(s.x * k), py + int(s.y * k), int(s.w * k), int(s.h * k))
                old = canvas.get_clip()
                canvas.set_clip(screen.clip(old) if old else screen)
                self._egg(canvas, P, shown, screen, 32 if screen.h >= 34 else 16, focused and live)
                canvas.set_clip(old)
        ink = P["title"] if focused else (P["text"] if d["open"] else kit.mix(P["text"], P["background"], 0.4))
        n = len(d["eggs"])
        if marquee(canvas, d["name"], r.x + EGG_X - 4, r.y + 5, 114 - (24 if n > 1 else 0), ink, self.t):
            self._moving_text = True
        if n > 1:
            n_open = sum(1 for e in d["eggs"] if not e["locked"])
            kit.L(canvas, f"{n_open}/{n}", r.right - 5, r.y + 4, kit.mix(P["text"], P["background"], 0.3), "r")
        focus = None
        for key, rect in b["cells"]:
            cell = pygame.Rect(rect.x + dx, y + (rect.y - b["y"]), CELL, CELL)
            kit.well(canvas, cell, P)
            e = d["eggs"][key[3]]
            on = key == self.key
            self._egg(canvas, P, e, cell, 32, on and live)
            self.hit(cell.clip(area), self._click(key), self._hover(key), wait=None)
            if on:
                focus = cell
        return focus

    def _egg(self, canvas, P, e, rect, box, lively):
        """An egg centred in *rect* at the largest whole scale fitting *box*:
        the focused one wobbles and bobs; a locked one dark with a padlock;
        one with no sprite in its module an outline and a question mark."""
        frames = e["art"] or []
        if not frames:
            kit.put_icon(canvas, "egg_unknown", rect.centerx, rect.centery, P["panel_light"])
            return
        f = frames[int(self.t * 2) % len(frames)] if lively else frames[0]
        own = f.get_width() <= 24
        if own:
            pic = fit(f, box, box)
        else:
            pic = kit.scaled(f, self._fit_size(f, box, box))
        if e["locked"]:
            key = ("dark", id(pic))
            dark = _dark.get(key)
            if dark is None or dark[0] is not pic:
                dark = _dark[key] = (pic, pygame.mask.from_surface(pic).to_surface(
                    setcolor=(18, 16, 26, 255), unsetcolor=(0, 0, 0, 0)))
            pic = dark[1]
        dy = -1 - (1 if int(self.t * 2) % 2 else 0) if lively and not e["locked"] else 0
        canvas.blit(pic, (rect.centerx - pic.get_width() // 2, rect.centery - pic.get_height() // 2 + dy))
        if e["locked"]:
            kit.put_icon(canvas, "secrets", rect.centerx, rect.centery + 1, kit.mix(P["text"], P["background"], 0.25))

    def _cell_rect(self, key):
        """The cell of *key* on the canvas now (1x), or None."""
        top = self.top()
        for b in self.blocks():
            for k, rect in b["cells"]:
                if k == key:
                    return rect.move(0, top - int(round(self.scroll)))
        return None

    def _draw_notice(self, canvas, P):
        """No installed module has an egg: the old scene's message and its two
        buttons, TRY AGAIN and SHOP."""
        r = kit.plate(canvas, pygame.Rect(20, 40, 200, 110), P)
        lines = kit.wrap("No installed module has an egg to start with. Install one manually or download one "
                         "from the Shop.", r.w - 20)
        for k, line in enumerate(lines[:5]):
            kit.T(canvas, line, r.centerx, r.y + 12 + k * 12, P["text"], "c")
        focus = None
        for i, word in enumerate(("TRY AGAIN", "SHOP")):
            rect = pygame.Rect(r.x + 14 + i * 90, r.bottom - 30, 82, 21)
            kit.chip(canvas, P, rect.x, rect.y, word, lit=i == self.notice_i and self._lit(), width=rect.w)
            self.hit(rect, (lambda r, i=i: (self.sound(), press.then(self, r, lambda: self.scene.notice_choice(i)))),
                     (lambda i=i: setattr(self, "notice_i", i)), wait=None)
            if i == self.notice_i:
                focus = rect
        return focus


_dark = {}
kit.ICONS.setdefault("egg_unknown", (
    "....####....", "...#....#...", "..#......#..", ".#...##...#.", ".#..#..#..#.", "#......#...#",
    "#.....#....#", "#.....#....#", "#..........#", "#.....#....#", ".#........#.", "..##....##..",
    "....####...."))
