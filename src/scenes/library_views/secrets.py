"""
The Library's SECRETS tab (out of the Settings: owner, 2026-11-20, "we want
secrets as another main tab"): a device's unlocks, the unlocked ones by name,
the rest as "? ? ?" with their kind. LEFT/RIGHT (or the arrows beside the
device's name) change the device, UP/DOWN and the wheel scroll.

A device with codes (PEN20's Copymon, the D-3's) has a button under its list
while one of its Digimon is in the party, as a code needs (owner, 2026-11-21:
a little hidden, here): DOWN past the list, A, a click or a tap opens
scenes.scene_codes.
"""
import pygame

from core import runtime_globals
from scenes.library_views.base import Pane
from ui import library_kit as kit
from utils import password_utils
from utils.specials_utils import password_title
from utils.utils_unlocks import is_unlocked


class SecretsPane(Pane):
    ROW = 14
    DRAG_Y = 14              # a drag scrolls the list a row a row
    HEAD = 23
    #: The codes' button under the list, and the gap above it
    DOOR, DOOR_GAP = 20, 2

    def __init__(self, view):
        super().__init__(view)
        self.mods = [m for m in runtime_globals.game_modules.values()
                     if getattr(m, "unlocks", None) or password_utils.modules_with_passwords(m.name)]
        party = [p.module for p in view.scene.party_modules()]
        self.mods.sort(key=lambda m: party.index(m.name) if m.name in party else 99)
        self.m = 0
        back = view.scene.memory.pop("secrets_module", None)    # back from its codes
        names = [m.name for m in self.mods]
        if back in names:
            self.m = names.index(back)
        self.top = 0
        self.on_door = False
        self.swap_t, self.swap_d = -9.0, 0
        self._rows = {}
        self._icons = {}
        self._fit()

    def has_codes(self):
        return bool(self.mods) and bool(password_utils.modules_with_passwords(self.mods[self.m].name))

    def _fit(self):
        """Rows that show: one or two fewer on a device with the button."""
        room = self.h - self.HEAD - (self.DOOR + self.DOOR_GAP if self.has_codes() else 0)
        self.vis = room // self.ROW
        self.top = max(0, min(self.top, len(self.rows()) - self.vis))
        if not self.has_codes():
            self.on_door = False

    def open_codes(self):
        """The device's code entry; BACK there comes back to this page."""
        if not self.has_codes():
            return
        from scenes.scene_codes import SceneCodes
        name = self.mods[self.m].name
        SceneCodes.module_name = name
        self.view.scene.memory["secrets_module"] = name
        self.sound()
        self.view.scene.leave("codes")

    def press(self):
        if self.on_door:
            self.open_codes()

    def rows(self):
        """(label, kind, unlocked) of the device's unlocks."""
        if not self.mods:
            return []
        mod = self.mods[self.m]
        if mod.name not in self._rows:
            self._rows[mod.name] = [
                (u.get("label") or u.get("name", "?"), u.get("type", ""),
                 is_unlocked(mod.name, u.get("type", ""), u.get("name", "")))
                for u in mod.unlocks if isinstance(u, dict)]
        return self._rows[mod.name]

    def shown(self):
        self._rows.clear()                    # unlocked since the tab was last open

    def change(self, d):
        if len(self.mods) > 1:
            self.m = (self.m + d) % len(self.mods)
            self.top = 0
            self.on_door = False
            self._fit()
            self.swap_t, self.swap_d = self.t, d
            self.sound()
            self.busy()

    def scroll(self, d):
        top = max(0, min(self.top + d, len(self.rows()) - self.vis))
        if top == self.top:
            return False
        self.top = top
        return True

    def move(self, dx, dy):
        if dx:
            self.change(dx)
            return True
        if self.on_door:
            if dy < 0:                          # back to the list's last rows
                self.on_door = False
                self.sound()
            return True
        if dy and not self.scroll(dy):
            if dy > 0 and self.has_codes():
                self.on_door = True
                self.sound()
                return True
            return False
        self.sound()
        return True

    def page(self, d):
        self.scroll(d * 3)

    def dragged(self, sx, sy):
        if sy:
            self.scroll(-sy)
        elif sx:
            self.change(-sx)

    def describe(self):
        if not self.mods:
            return "No secrets"
        if self.on_door:
            return f"{password_title(self.mods[self.m])}: enter a code from this device"
        rows = self.rows()
        return f"{self.mods[self.m].name}: {sum(1 for r in rows if r[2])} of {len(rows)} secrets unlocked"

    def _icon(self, mod):
        """The device's icon, as the other tabs show it."""
        return self.view.scene.module_icon(mod.name, 14)

    def draw(self, canvas, ox, oy, P, dt, active):
        if not self.mods:
            kit.T(canvas, "No secrets", ox + self.w // 2, oy + self.h // 2 - 4, P["dim"], "c")
            return
        mod, rows = self.mods[self.m], self.rows()
        # the device in the middle, a button each side (arrows read as buttons)
        several = len(self.mods) > 1
        side = 21 if several else 0
        head = kit.plate(canvas, (ox + side, oy, self.w - 2 * side, 19), P, cut=3)
        pic = self._icon(mod)
        if pic is not None:
            canvas.blit(pic, (head.x + 6, head.y + 2))
        kit.T(canvas, mod.name, head.x + 24, head.y + 6, P["title"])
        kit.L(canvas, f"{sum(1 for r in rows if r[2])}/{len(rows)}", head.right - 8, head.y + 6, P["text"], "r")
        if several:
            for d, x in ((-1, ox), (1, ox + self.w - 19)):
                button = kit.arrow_button(canvas, P, pygame.Rect(x, oy, 19, 19), d)
                self.hit(button, lambda d=d: self.change(d), wait=False)
        slide = int((1 - kit.ease((self.t - self.swap_t) / 0.16)) * 16) * self.swap_d
        y = oy + self.HEAD
        for n, (label, kind, on) in enumerate(rows[self.top:self.top + self.vis]):
            k = self.pop(n, 0.03)
            x = ox + 4 + int((1 - k) * 12) + slide
            canvas.fill(P["title"] if on else P["panel_light"], (x, y + 3, 4, 4))
            kit.T(canvas, label if on else "? ? ?", x + 9, y + 1, P["text"] if on else P["dim"], maxw=self.w - 90)
            kit.T(canvas, kind, ox + self.w - 7, y + 1, P["dim"], "r")
            y += self.ROW
        if len(rows) > self.vis:
            track = pygame.Rect(ox + self.w - 2, oy + self.HEAD, 1, self.vis * self.ROW)
            canvas.fill(P["panel_light"], track)
            th = max(6, track.h * self.vis // len(rows))
            canvas.fill(P["title"], (track.x - 1, track.y + (track.h - th) * self.top // max(1, len(rows) - self.vis), 3, th))
        if self.has_codes():
            door = pygame.Rect(ox, oy + self.h - self.DOOR, self.w, self.DOOR)
            kit.plate(canvas, door, P, focused=self.on_door and active, cut=3)
            kit.put_icon(canvas, "lock", door.x + 11, door.centery, P["title"])
            kit.T(canvas, password_title(mod).upper(), door.x + 21, door.y + 7, P["title"], maxw=self.w - 100)
            kit.T(canvas, "ENTER CODE", door.right - 7, door.y + 7, P["text"], "r")
            self.hit(door, self.open_codes, self._hover_door)
        if self.on_door and active:
            self.cursor.draw(canvas, (ox, oy + self.h - self.DOOR, self.w, self.DOOR), P, self.t, dt)
        else:
            self.cursor.rect, self.cursor.moving = None, False

    def _hover_door(self):
        self.on_door = True
