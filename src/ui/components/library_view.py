"""
Library View - the Library's content (UI rework 3.0, the TABS mockup the
owner chose on 2026-11-20): six tabs under the title, QUESTS | CARDS | DIGIDEX
| SECRETS | FREEZER | SETTINGS, and the open tab's pane
(scenes.library_views). The open tab is wide and named, the others are their
icons; a dot on QUESTS says a reward waits.

Keys: L/R change the tab from anywhere; UP from a pane's top goes to the
tabs, where LEFT/RIGHT change the tab and DOWN or A go back in; the rest is
the pane's. Pointer: a tab opens on a click or tap; a pane takes hovering
(mouse) and clicks or taps on what it drew (``Pane.hit``); the wheel turns its
pages; a drag or swipe across the pane turns them too, a page every DRAG px
(``Pane.dragged``: sideways or up and down; the Secrets' list scrolls by rows).

Speed: a pane is built the first time its tab is shown. The picture is drawn
at 1x and scaled whole, and only when something changed: while a pane says it
is moving (a slide, a press) every frame, otherwise when the cursor breathes
(twice a second) or the pane's data changed (``Pane.state``). What is not
pixel art (card art) is drawn over the scaled picture at the screen's scale.
"""
import math

import pygame

from core import runtime_globals, constants
from ui import library_kit as kit
from ui import pixel_art, scene_backdrop
from ui import press
from ui.components.component import UIComponent

TAB_KEYS = ("quests", "cards", "dex", "secrets", "box", "set")
TAB_NAMES = {"quests": "QUESTS", "cards": "CARDS", "dex": "DIGIDEX", "secrets": "SECRETS", "box": "FREEZER",
             "set": "SETTINGS"}


def make_pane(view, key):
    if key == "quests":
        from scenes.library_views.quests import QuestPane as cls
    elif key == "cards":
        from scenes.library_views.cards import CardPane as cls
    elif key == "dex":
        from scenes.library_views.digidex import DexPane as cls
    elif key == "secrets":
        from scenes.library_views.secrets import SecretsPane as cls
    elif key == "box":
        from scenes.library_views.freezer import FreezerPane as cls
    else:
        from scenes.library_views.settings import SettingsPane as cls
    return cls(view)


class LibraryView(UIComponent):
    #: The component in the scene (1x), and inside it the tabs' row and the pane
    RECT = (0, 24, 240, 200)
    TABS_Y, TABS_H = 2, 19
    PANE = (4, 24, 232, 174)
    NARROW = 26

    def __init__(self, scene, tab="quests"):
        super().__init__(*self.RECT)
        self.scene = scene
        self.focusable = True
        self.is_dynamic = True
        self.description = ""
        self.tab = TAB_KEYS.index(tab) if tab in TAB_KEYS else 0
        self.zone = "pane"
        self.panes = {}
        self.widths = [float(self.NARROW)] * len(TAB_KEYS)
        self.widths[self.tab] = float(self.wide())
        self.swap_t, self.swap_d = -9.0, 0
        self.cursor = kit.Cursor()
        self.t = 0.0
        self.art = {}                  # pictures the panes keep (hexagons)
        self.room = False              # the main screen's background shows behind (the Settings' picker)
        self._key = None
        self._busy_until = 0.6
        self._drag = None              # [x, y] of the drag's anchor (1x), while the pane is dragged
        #: ui.press: the panes press their own plates, the tabs are pressed in open_tab
        self.own_press = True

    # ------------------------------------------------------------ state
    def wide(self):
        return 232 - (len(TAB_KEYS) - 1) * (self.NARROW + 2)

    @property
    def key(self):
        return TAB_KEYS[self.tab]

    @property
    def pane(self):
        key = self.key
        if key not in self.panes:               # built the first time its tab is shown
            self.panes[key] = make_pane(self, key)
            self.panes[key].shown()
        return self.panes[key]

    @property
    def deep(self):
        return self.pane.deep

    def describe(self):
        if self.zone == "tabs" and self._lit():
            return f"{TAB_NAMES[self.key]}: LEFT/RIGHT or L/R the tab"
        return self.pane.describe()

    def open_tab(self, index, sound=True):
        index %= len(TAB_KEYS)
        if index == self.tab:
            return
        d = 1 if index > self.tab else -1
        self.pane.hidden()
        self.tab = index
        self.swap_t, self.swap_d = self.t, d
        if self.manager and sound:
            # ui.press: the tab that opens (its wide place once it has grown)
            scale = self.manager.ui_scale
            x = 4 + index * (self.NARROW + 2)
            press.play(self.manager, pygame.Rect(self.rect.x + x * scale, self.rect.y + self.TABS_Y * scale,
                                                 self.wide() * scale, self.TABS_H * scale))
        self.pane.shown()
        self.pane.busy()
        self._busy_until = self.t + 0.5
        if sound:
            runtime_globals.game_sound.play("menu")
        self.needs_redraw = True

    def back(self):
        """B / BACK: a step back inside the pane. False at its first level."""
        self.needs_redraw = True
        return self.pane.back()

    def leave(self):
        for pane in self.panes.values():
            pane.hidden()

    def _lit(self):
        return self.focus_visible() or runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE

    # ------------------------------------------------------------ input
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
        if event_type in ("L", "R"):
            self.open_tab(self.tab + (1 if event_type == "R" else -1))
            return True
        if not self.focused:
            return False
        dx = {"LEFT": -1, "RIGHT": 1}.get(event_type, 0)
        dy = {"UP": -1, "DOWN": 1}.get(event_type, 0)
        pane = self.pane
        self.needs_redraw = True
        if self.zone == "tabs":
            if dx:
                self.open_tab(self.tab + dx)
                return True
            if dy > 0 or event_type in ("A", "ENTER"):
                self.zone = "pane"
                runtime_globals.game_sound.play("menu")
                return True
            return False                         # UP: the header's buttons
        if dx or dy:
            if not pane.move(dx, dy) and dy < 0:
                self.zone = "tabs"
                runtime_globals.game_sound.play("menu")
            pane.busy()
            return True
        if event_type in ("A", "ENTER"):
            # the press on what the cursor is on, then what it does
            focus = pane.cursor.rect if self._lit() and pane.cursor.rect is not None else None
            press.then(self, focus, pane.press, wait=pane.waits())
            return True
        if event_type == "START":
            pane.start()
            pane.busy()
            return True
        if event_type == "SELECT":
            pane.select()
            pane.busy()
            return True
        return False

    def handle_mouse_click(self, mouse_pos, action="LCLICK"):
        """A click or a tap anywhere on the view (the manager calls this for
        a component that does not have the focus)."""
        if action != "LCLICK" or not self.visible or not self.rect.collidepoint(mouse_pos):
            return False
        x, y = self._local(mouse_pos)
        self.needs_redraw = True
        index = self._tab_at(x, y)
        self.zone = "pane"
        if index is not None:
            self.open_tab(index)
        else:
            self.pane.pointer(x, y, True)
            self.pane.busy()
        return True

    def handle_scroll(self, event):
        """The wheel turns the pane's pages (or scrolls its list)."""
        _type, data = event
        if not self.visible or not data or not self.rect.collidepoint(runtime_globals.game_input.get_mouse_position()):
            return False
        self.pane.page(-1 if data.get("direction") == "UP" else 1)
        self.pane.busy()
        self.needs_redraw = True
        return True

    def handle_drag(self, event):
        """A drag or swipe that starts on the pane turns its pages."""
        event_type, data = event
        pos = (data or {}).get("pos")
        if event_type == "DRAG_START":
            self._drag = None
            if not self.visible or not pos or not self.rect.collidepoint(pos):
                return False
            x, y = self._local(pos)
            if y < self.PANE[1]:
                return False                         # the tabs: taps only
            self._drag = [x, y]
            return True
        if self._drag is None:
            return False
        if event_type == "DRAG_MOTION" and pos:
            x, y = self._local(pos)
            pane = self.pane
            sx = int((x - self._drag[0]) / pane.DRAG_X)
            sy = int((y - self._drag[1]) / pane.DRAG_Y)
            if sx or sy:
                self._drag[0] += sx * pane.DRAG_X
                self._drag[1] += sy * pane.DRAG_Y
                pane.dragged(sx, sy)
                pane.busy()
                self.needs_redraw = True
        elif event_type == "DRAG_END":
            self._drag = None
        return True

    def _local(self, pos):
        scale = self.manager.ui_scale if self.manager else 1
        return (pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale

    def _tab_at(self, x, y):
        if not self.TABS_Y - 2 <= y < self.TABS_Y + self.TABS_H + 2:
            return None
        for i, rect in enumerate(self.tab_rects()):
            if rect.x - 1 <= x <= rect.right:
                return i
        return None

    def get_mouse_sub_rect(self, mouse_pos):
        """Hovering moves the pane's cursor (UI coordinates, 1x)."""
        base = self.base_rect or self.rect
        if not base.collidepoint(mouse_pos):
            return None
        x, y = mouse_pos[0] - base.x, mouse_pos[1] - base.y
        index = self._tab_at(x, y)
        if index is not None:
            return self.tab_rects()[index].move(base.x, base.y)
        if runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE and self._drag is None:
            before = self.pane.describe()
            if self.pane.pointer(x, y, False) is not None:
                self.zone = "pane"
                if self.pane.describe() != before:
                    self.needs_redraw = True
        # The whole view keeps the focus under the pointer: a tap, the wheel
        # or a drag between two controls is still the view's
        return pygame.Rect(base)

    # ------------------------------------------------------------ each frame
    def update(self):
        UIComponent.update(self)
        dt = 1.0 / max(1, constants.FRAME_RATE)
        self.t += dt
        pane = self.pane
        pane.step(dt)
        moving = False
        for i in range(len(TAB_KEYS)):
            target = self.wide() if i == self.tab else self.NARROW
            if abs(self.widths[i] - target) > 0.5:
                self.widths[i] = kit.lerp(self.widths[i], target, min(1.0, dt * 18))
                moving = True
            else:
                self.widths[i] = float(target)
        key = (self.tab, self.zone, self._lit(), self.room, pane.state(), int(self.t * 2),
               math.sin(self.t * math.pi * 2) > 0, bool(self.scene.claimable()))
        if moving or pane.animating() or self.cursor.moving or self.t < self._busy_until or key != self._key:
            self._key = key
            self.needs_redraw = True

    def tab_rects(self):
        out, x = [], 4.0
        for w in self.widths:
            out.append(pygame.Rect(int(round(x)), self.TABS_Y, int(round(w)), self.TABS_H))
            x += w + 2
        return out

    # ------------------------------------------------------------ drawing
    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager:
            return pixel_art.upscale(canvas, scale)
        P = kit.palette(self.manager)
        dt = 1.0 / max(1, constants.FRAME_RATE)
        lit = self._lit()
        rects = self.tab_rects()
        for i, (key, r) in enumerate(zip(TAB_KEYS, rects)):
            k = kit.ease((self.t - 0.05 - i * 0.04) / 0.18)
            r = r.move(0, -int((1 - k) * 8))
            on = i == self.tab
            kit.plate(canvas, r, P, dim=not on, cut=3)
            ink = P["title"] if on else P["dim"]
            kit.put_icon(canvas, key, r.x + 13, r.y + 9, ink)
            if on:
                canvas.fill(P["title"], (r.x + 4, r.bottom, r.w - 8, 2))
                clip = canvas.get_clip()
                canvas.set_clip(r.inflate(-4, 0))
                kit.T(canvas, TAB_NAMES[key], r.x + 24, r.y + 6, ink)
                canvas.set_clip(clip)
            if key == "quests" and self.scene.claimable():
                canvas.fill(kit.QUEST_COLORS["claim"], (r.x + 20, r.y + 3, 3, 3))
        pane = self.pane
        pane.hits.clear()
        pane.overlays.clear()
        x, y, w, h = self.PANE
        slide = int((1 - kit.ease((self.t - self.swap_t) / 0.16)) * 28) * self.swap_d
        clip = canvas.get_clip()
        canvas.set_clip(pygame.Rect(x - 3, y - 3, w + 6, h + 5))
        pane.draw(canvas, x + slide, y, P, dt, lit and self.zone == "pane")
        canvas.set_clip(clip)
        if slide:
            pane.hits.clear()                    # nothing to press while the pane slides in
        if lit and self.zone == "tabs":
            self.cursor.draw(canvas, rects[self.tab], P, self.t, dt)
        else:
            self.cursor.rect, self.cursor.moving = None, False
        picture = pixel_art.upscale(canvas, scale)
        ground = None if self.room else scene_backdrop.area(self)
        if ground is not None and ground.get_size() == picture.get_size():
            ground.blit(picture, (0, 0))
            picture = ground
        if not slide:
            for draw in pane.overlays:
                draw(picture, scale)
        return picture
