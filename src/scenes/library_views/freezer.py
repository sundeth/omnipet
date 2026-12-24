"""
The Library's FREEZER tab (scene_freezerbox before): the open box (5 x 5, its
Digimon at 1x) with an arrow button each side, and the party under it in the
scenes' hexagons.

A box keeps its places (owner, 2026-11-20): a Digimon stays where it was put,
taking one out leaves its place empty, and MOVE puts one anywhere (another
box too), changing places with whoever is there. So a box's list holds None
for an empty place (utils.freezer_utils).

A (a click, a tap) on a Digimon asks what to do with it, in a small menu:

    in a box      TAKE (to the party)   MOVE   STATUS
    in the party  STORE (the open box's first empty place)   STATUS
    gone          CLEAR (asks again)    STATUS

A on an empty party slot opens the egg selection. SELECT is STATUS at once.
A Digimon on an arena team stays in its box until the season ends.
One whose module is not loaded (made for a newer game, or gone) stays in its
box too, untouched: it can be moved, and the bar says what it needs.

LEFT/RIGHT past the box's edge, the arrow buttons, the wheel and L/R change
the box.
"""
import math

import pygame

from core import game_globals, runtime_globals, constants
from models.animation import PetFrame
from models.game_freezer import BOX_CAPACITY
from scenes.library_views.base import Pane
from ui import library_kit as kit
from ui import pixel_art
from utils import freezer_utils
from utils.module_utils import missing_module_text

WORDS = {"take": "TAKE", "store": "STORE", "move": "MOVE", "status": "STATUS", "clear": "CLEAR"}
NOTES = {"take": "To the party", "store": "Into this box", "move": "To another place: choose it, then A",
         "status": "Its status", "clear": "Clear it for good"}


def lock_time(seconds):
    """Time left on an arena lock, short enough for the bar."""
    minutes = int(seconds // 60)
    if minutes >= 24 * 60:
        return f"{minutes // (24 * 60)}d{(minutes // 60) % 24}h"
    if minutes >= 60:
        return f"{minutes // 60}h{minutes % 60}m"
    return f"{max(1, minutes)}m"


class FreezerPane(Pane):
    CW, CH = 30, 26
    SLOTS = 6                   # party cells on screen; more scroll

    def __init__(self, view):
        super().__init__(view)
        self.boxes = freezer_utils.load_freezer()
        self.box = 0
        self.zone, self.col, self.row, self.slot = "box", 0, 0, 0
        self.first = 0
        self.fly = None
        self.turn_t, self.turn_d = -9.0, 0
        self.gx = (self.w - 5 * self.CW) // 2
        #: The menu on a Digimon: pet, its keys, the one chosen, CLEAR asked once
        self.menu = None
        #: A Digimon being moved: (box, place, pet)
        self.moving = None
        if view.scene.party_excess():
            self.zone = "party"

    @property
    def deep(self):
        return self.menu is not None or self.moving is not None

    # ------------------------------------------------------------ data
    def pets(self):
        return self.boxes[self.box].pets

    def party(self):
        return game_globals.pet_list

    def slots(self):
        return max(game_globals.configuration.max_pets, len(self.party()))

    def state(self):
        return (len(self.party()), game_globals.configuration.max_pets)

    def art(self, pet, alt=False):
        if pet not in runtime_globals.pet_sprites:
            try:
                pet.load_sprite()
            except Exception as exc:
                runtime_globals.game_console.log(f"[Library] sprite of {pet.name}: {exc}")
                return None
        try:
            return pet.get_sprite(PetFrame.IDLE2.value if alt else PetFrame.IDLE1.value)
        except (IndexError, TypeError, AttributeError, KeyError):
            return None

    def place(self):
        """The focused place of the open box."""
        return self.row * 5 + self.col

    def focused_pet(self):
        if self.zone == "box":
            index = self.place()
            pets = self.pets()
            return pets[index] if index < len(pets) else None
        party = self.party()
        return party[self.slot] if self.slot < len(party) else None

    # ------------------------------------------------------------ input
    def page(self, d):
        if self.menu is not None:
            return
        self.box = (self.box + d) % len(self.boxes)
        self.turn_t, self.turn_d, self.line = self.t, d, None
        self.sound()
        self.busy()

    def move(self, dx, dy):
        self.line = None
        if self.menu is not None:
            if dx:
                self.menu["i"] = (self.menu["i"] + dx) % len(self.menu["keys"])
                self.menu["sure"] = False
                self.sound()
            return True
        if self.zone == "box":
            if dx:
                if not 0 <= self.col + dx < 5:
                    self.page(dx)
                    self.col = 0 if dx > 0 else 4
                else:
                    self.col += dx
                    self.sound()
                return True
            if dy < 0 and self.row == 0:
                return False
            if dy > 0 and self.row == 4:
                self.zone = "party"
                self.slot = min(self.slots() - 1, self.first + self.col * self.SLOTS // 5)
                self.sound()
                return True
            self.row += dy
            self.sound()
            return True
        if dx:
            if 0 <= self.slot + dx < self.slots():
                self.slot += dx
                self.sound()
            return True
        if dy < 0:
            self.zone, self.row = "box", 4
            self.col = min(4, (self.slot - self.first) * 5 // self.SLOTS)
            self.sound()
            return True
        return False

    def dragged(self, sx, sy):
        if sx:
            self.page(-sx)                       # sideways: the next box

    def go_cell(self, col, row):
        if (self.zone, self.col, self.row) != ("box", col, row):
            self.zone, self.col, self.row, self.line = "box", col, row, None

    def go_slot(self, slot):
        if (self.zone, self.slot) != ("party", slot):
            self.zone, self.slot, self.line = "party", slot, None

    def go_option(self, index):
        if self.menu is not None and self.menu["i"] != index:
            self.menu["i"], self.menu["sure"] = index, False

    def scroll_party(self, d):
        self.first = max(0, min(self.first + d, self.slots() - self.SLOTS))
        self.slot = max(self.first, min(self.slot, self.first + self.SLOTS - 1))
        self.sound()

    def select(self):
        pet = self.menu["pet"] if self.menu is not None else self.focused_pet()
        if pet is not None:
            self.menu = None
            missing = missing_module_text(pet.module)
            if missing:                          # its stats are its module's to read
                return self.nope(f"{pet.name}: {missing}")
            self.sound()
            self.view.scene.show_stats(pet)

    def back(self):
        self.busy()
        if self.menu is not None:
            self.menu = None
        elif self.moving is not None:
            self.moving, self.line = None, None
        else:
            return False
        self.sound("cancel")
        return True

    def _changed(self):
        """A Digimon moved: the boxes saved, the party's sizes anew."""
        for box in self.boxes:
            box.pets = freezer_utils.tidy(box.pets)
            box.rebuild()
        freezer_utils.save_freezer(self.boxes)
        from utils.pet_utils import refresh_pet_sizes
        refresh_pet_sizes()
        self.view.scene.party_changed()

    def press(self):
        self.busy()
        if self.menu is not None:
            return self.choose(self.menu["keys"][self.menu["i"]])
        if self.moving is not None:
            return self.put_down()
        pet = self.focused_pet()
        if pet is None:
            if self.zone == "party":
                self.sound()
                self.view.scene.new_egg()
            else:
                self.nope("An empty place")
            return
        if getattr(pet, "state", None) == "dead":
            keys = ["clear", "status"]
        elif missing_module_text(pet.module):
            keys = ["move"]
        elif self.zone == "box":
            keys = ["take", "move", "status"]
        else:
            keys = ["store", "status"]
        self.menu = {"pet": pet, "keys": keys, "i": 0, "sure": False, "t": self.t}
        self.sound()

    def choose(self, key):
        """A button of the menu."""
        menu = self.menu
        pet = menu["pet"]
        if key == "x":
            return self.back()
        if key == "status":
            return self.select()
        if key == "clear":
            if not menu["sure"]:
                menu["sure"] = True
                self.line = f"Again clears {pet.name} for good"
                return self.sound()
            self.menu = None
            if self.zone == "box":
                freezer_utils.put(self.pets(), self.place(), None)
            else:
                self.party().remove(pet)
            self.line = f"{pet.name} cleared"
            runtime_globals.game_console.log(f"[Library] Cleared {pet.name}.")
            self.sound()
            return self._changed()
        self.menu = None
        if key == "move":
            self.moving = (self.box, self.place(), pet)
            self.line = f"Where does {pet.name} go? A puts it down"
            return self.sound()
        pets, party = self.pets(), self.party()
        if key == "take":
            if game_globals.is_pet_arena_locked(pet):
                return self.nope(f"On an arena team for {lock_time(game_globals.arena_lock_remaining(pet))}")
            if len(party) >= game_globals.configuration.max_pets:
                return self.nope("The party is full")
            source = self.cell(self.col, self.row).center
            freezer_utils.put(pets, self.place(), None)          # its place stays empty
            pet.arena_lock = None                 # a lock that has run out has no further use
            pet.patch()
            pet.begin_position()
            party.append(pet)
            self.slot_into_view(len(party) - 1)
            self.fly = (self.t, pet, source, self.hex(len(party) - 1).center)
            self.line = f"{pet.name} joins the party"
            runtime_globals.game_console.log(f"[Library] Moved {pet.name} to the party.")
        else:
            index = freezer_utils.first_free(pets, BOX_CAPACITY)
            if index is None:
                return self.nope(f"Box {self.box + 1} is full")
            source = self.hex(self.slot).center
            party.remove(pet)
            freezer_utils.put(pets, index, pet)
            self.fly = (self.t, pet, source, self.cell(index % 5, index // 5).center)
            self.line = f"{pet.name} stored in box {self.box + 1}"
            runtime_globals.game_console.log(f"[Library] Stored {pet.name}.")
        self.sound()
        self._changed()

    def put_down(self):
        """A while a Digimon is being moved: it goes to the focused place,
        changing places with whoever is there."""
        if self.zone != "box":
            return self.nope("Into a place of a box")
        box, index, pet = self.moving
        target = self.place()
        source_pets, pets = self.boxes[box].pets, self.pets()
        if index >= len(source_pets) or source_pets[index] is not pet:
            self.moving = None                    # it is not there any more
            return self.nope()
        other = pets[target] if target < len(pets) else None
        if other is pet:
            self.moving, self.line = None, None
            return self.sound()
        freezer_utils.put(pets, target, pet)
        freezer_utils.put(source_pets, index, other)
        self.moving = None
        self.line = f"{pet.name} moved" + (f", {other.name} to its place" if other is not None else "")
        runtime_globals.game_console.log(f"[Library] {pet.name} to box {self.box + 1}, place {target + 1}.")
        self.sound()
        self._changed()

    def describe(self):
        if self.line:
            return self.line
        if self.menu is not None:
            key = self.menu["keys"][self.menu["i"]]
            return f"{self.menu['pet'].name}: {NOTES[key]}"
        if self.moving is not None:
            return f"Where does {self.moving[2].name} go? A puts it down"
        excess = self.view.scene.party_excess()
        pet = self.focused_pet()
        if self.zone == "box":
            if pet is None:
                return f"Store {excess} more to leave" if excess else f"Box {self.box + 1}: an empty place"
            if getattr(pet, "state", None) == "dead":
                return f"{pet.name} is gone: A to clear it"
            if game_globals.is_pet_arena_locked(pet):
                return f"{pet.name}: arena team, {lock_time(game_globals.arena_lock_remaining(pet))}"
            missing = missing_module_text(pet.module)
            if missing:
                return f"{pet.name} ({pet.module}): {missing}"
            return f"{pet.name} ({pet.module}): A take, move, status"
        if pet is None:
            return "An empty party slot: A for a new egg"
        if getattr(pet, "state", None) == "dead":
            return f"{pet.name} is gone: A to clear it"
        if excess:
            return f"Store {excess} more: A on {pet.name}"
        return f"{pet.name} ({pet.module}): A store, status"

    # ------------------------------------------------------------ drawing
    def cell(self, col, row):
        return pygame.Rect(self.gx + col * self.CW, row * self.CH, self.CW - 1, self.CH - 1)

    def slot_into_view(self, slot):
        self.first = max(min(self.first, slot), slot - self.SLOTS + 1)
        self.first = max(0, min(self.first, self.slots() - self.SLOTS))

    def hex(self, slot):
        shown = min(self.SLOTS, self.slots())
        x0 = (self.w - (shown * 35 - 1)) // 2
        return pygame.Rect(x0 + (slot - self.first) * 35, self.h - 40, 34, 40)

    def draw(self, canvas, ox, oy, P, dt, active):
        pets, party = self.pets(), self.party()
        self.slot = min(self.slot, self.slots() - 1)
        self.slot_into_view(self.slot if self.zone == "party" else self.first)
        flying = self.fly[1] if self.fly and self.t - self.fly[0] < 0.25 else None
        free = self.menu is None                 # the menu takes every click while it is open
        # the pager: an arrow button each side of the box, its number above the left one
        for side, x in ((-1, self.gx - 24), (1, self.gx + 5 * self.CW + 5)):
            button = kit.arrow_button(canvas, P, pygame.Rect(ox + x, oy + 50, 18, 30), side)
            if free:
                self.hit(button, lambda side=side: self.page(side), wait=False)
        kit.T(canvas, "BOX", ox + self.gx - 15, oy + 4, P["dim"], "c")
        kit.L(canvas, f"{self.box + 1}", ox + self.gx - 15, oy + 16, P["title"], "c", dot=2)
        slide = int((1 - kit.ease((self.t - self.turn_t) / 0.16)) * 20) * self.turn_d
        clip = canvas.get_clip()
        canvas.set_clip(pygame.Rect(ox + self.gx, oy, 5 * self.CW, 5 * self.CH))
        dark = kit.mix(P["panel_shadow"], P["background"], 0.5)
        focus_rect = None
        moved = self.moving[2] if self.moving is not None else None
        for index in range(BOX_CAPACITY):
            col, row = index % 5, index // 5
            home = self.cell(col, row).move(ox, oy)
            c = home.move(slide, 0)
            pet = pets[index] if index < len(pets) else None
            focused = active and self.zone == "box" and (col, row) == (self.col, self.row)
            canvas.fill(P["panel"] if pet else P["panel_shadow"], c)
            if pet is not None and pet is not flying:
                self.draw_pet(canvas, pet, c, 27, focused, P, lifted=pet is moved)
            if pet is not None and pet is moved:
                pygame.draw.rect(canvas, P["title"], c, 1)       # the one being moved
            if free:
                self.hit(home, self.press, lambda col=col, row=row: self.go_cell(col, row),
                         wait=self.moving is None)
            if focused:
                focus_rect = home.move(self.shake(), 0)
        canvas.set_clip(clip)
        # the party: the scenes' strip, a cell a slot
        colors = (P["yellow"], P["panel_light"], P["panel"], P["panel_shadow"])
        slots = self.slots()
        for slot in range(self.first, min(slots, self.first + self.SLOTS)):
            home = self.hex(slot).move(ox, oy)
            focused = active and self.zone == "party" and slot == self.slot
            pet = party[slot] if slot < len(party) else None
            over = slot >= constants.PARTY_LIMIT
            key = ("hex", bool(pet), focused, over)
            if key not in self.view.art:
                line = P["highlight"] if focused else ((226, 84, 84) if over else kit.mix(colors[0], P["background"], 0.4))
                self.view.art[key] = pixel_art.hexagon_shape(
                    34, 40, (line,) + colors[1:] if pet else (kit.mix(P["line"], P["background"], 0.3), dark, dark, dark))
            canvas.blit(self.view.art[key], home.topleft)
            if pet is not None and pet is not flying:
                self.draw_pet(canvas, pet, home.inflate(0, -4), 32, focused, P, phase=slot * 0.3, middle=True)
            elif pet is None:
                kit.put_icon(canvas, "plus", home.centerx, home.centery, P["dim"])
            if free:
                self.hit(home, self.press, lambda slot=slot: self.go_slot(slot))
            if focused:
                focus_rect = home.inflate(-2, -2).move(self.shake(), 0)
        # more party than fits: an arrow button each end
        if self.first > 0:
            button = kit.arrow_button(canvas, P, pygame.Rect(ox, oy + self.h - 28, 11, 15), -1)
            if free:
                self.hit(button, lambda: self.scroll_party(-1), wait=False)
        if self.first + self.SLOTS < slots:
            button = kit.arrow_button(canvas, P, pygame.Rect(ox + self.w - 11, oy + self.h - 28, 11, 15), 1)
            if free:
                self.hit(button, lambda: self.scroll_party(1), wait=False)
        if flying is not None:
            q = kit.ease((self.t - self.fly[0]) / 0.25)
            (x0, y0), (x1, y1) = self.fly[2], self.fly[3]
            art = self.art(flying)
            if art is not None:
                pic = kit.fitted(art, 32)
                canvas.blit(pic, (ox + int(kit.lerp(x0, x1, q)) - pic.get_width() // 2,
                                  oy + int(kit.lerp(y0, y1, q) - math.sin(q * math.pi) * 8) - pic.get_height() // 2))
            self.busy(0.1)
        if self.menu is not None:
            self.draw_menu(canvas, ox, oy, P, dt, active)
        elif active and focus_rect is not None:
            self.cursor.draw(canvas, focus_rect, P, self.t, dt)

    def draw_menu(self, canvas, ox, oy, P, dt, active):
        """What to do with the Digimon: its picture and name, a button each."""
        menu = self.menu
        pet, keys = menu["pet"], menu["keys"]
        # a click beside the menu closes it (no press shown for it)
        self.hit(pygame.Rect(ox, oy, self.w, self.h), self.back, press=False, wait=False)
        k = kit.ease((self.t - menu["t"]) / 0.12)
        width = 20 + 22 + 6 + len(keys) * 49 + 4
        width = max(width, 150)
        r = pygame.Rect(0, 0, width, 52)
        r.center = (ox + self.w // 2, oy + 62 + int((1 - k) * 6))
        canvas.fill(P["background"], r.inflate(4, 4))
        kit.plate(canvas, r, P)
        self.hit(r, None)                                    # the menu itself: not beside it
        kit.well(canvas, (r.x + 6, r.y + 5, 20, 20), P)
        art = self.art(pet)
        if art is not None:
            pic = kit.fitted(art, 16)
            if getattr(pet, "state", None) == "dead":
                pic = kit.darkened(pic, 90)
            canvas.blit(pic, (r.x + 16 - pic.get_width() // 2, r.y + 15 - pic.get_height() // 2))
        kit.T(canvas, pet.name, r.x + 31, r.y + 7, P["title"], maxw=r.w - 31 - 28)
        kit.T(canvas, f"{pet.module}", r.x + 31, r.y + 17, P["dim"], maxw=r.w - 31 - 28)
        close = kit.chip(canvas, P, r.right - 25, r.y + 4, "X", width=20)
        self.hit(close, self.back)
        x = r.x + (r.w - (len(keys) * 49 - 3)) // 2
        focus = None
        for n, key in enumerate(keys):
            lit = n == menu["i"]
            text = "SURE?" if key == "clear" and menu["sure"] and lit else WORDS[key]
            chip = kit.chip(canvas, P, x + n * 49, r.bottom - 25, text, lit=lit and active, width=46)
            self.hit(chip, lambda key=key, n=n: (self.go_option(n) if key == "clear" and not menu["sure"] else None,
                                                self.choose(key))[1],
                     lambda n=n: self.go_option(n), wait=key != "clear" or menu["sure"])
            if lit:
                focus = chip.inflate(-2, -2)
        if active and focus is not None:
            self.cursor.draw(canvas, focus, P, self.t, dt)

    def draw_pet(self, canvas, pet, cell, box, focused, P, phase=0.0, middle=False, lifted=False):
        dead = getattr(pet, "state", None) == "dead"
        art = self.art(pet, alt=bool(int(self.t * 2 + phase) % 2) and (focused or middle) and not dead)
        if art is not None:
            pic = kit.fitted(art, box)
            if dead or lifted:
                pic = kit.darkened(pic, 90 if dead else 140)
            y = cell.centery - pic.get_height() // 2 if middle else cell.bottom - 1 - pic.get_height()
            canvas.blit(pic, (cell.centerx - pic.get_width() // 2, y))
        else:
            kit.T(canvas, pet.name[:3], cell.centerx, cell.centery - 3, P["text"], "c")
        if dead:
            kit.put_icon(canvas, "skull", cell.right - 5, cell.y + 5, (226, 84, 84))
        elif game_globals.is_pet_arena_locked(pet):
            kit.put_icon(canvas, "lock", cell.right - 5, cell.y + 5, P["title"])
