"""
The Library's CARDS tab (the card collection, scene_collection before): a
device's cards on a paged grid, two rows a page (five tall plates or four
wider cards a row). The art is not pixel art: it is drawn over the scaled
canvas at the screen's own scale (``over``), so a larger screen shows it finer.

Only the cards obtained show at first; ALL (under the cards, or SELECT) shows
every card, the missing ones by their backs. Under the cards too: the device
(A or a click: the next one), and READ (or START) for a physical card.

A opens a card: its name (??? until obtained), number and copies, and its
buttons (UP/DOWN choose, A presses): how it is used, TURN (its back) and X
(back to the grid, as B and BACK do). A card read lately shows the time left
on it, in the grid too, under a shade that follows its shape.

A device with charge menus (the Digivice iC: cards.json effects with a
``tool``) reads a card two ways, PLATE (Plate Charge) and SOUL (DigiSoul
Charge), and plays the device's own screens for it (``Charge``; the owner's
recording of 2026-11-20, utilities/IC): the plate read with three pips while
rows of 0 and 1 run up and down, then OK! or ERROR, then what was got, by
name. A physical card plays the whole of it: CHARGE! (or, for DigiSoul, the
five pins, lit as the plate's own once it is read) waits for the card and
for A. Other devices' cards are read at once (USE), or looked at closely when
they are Collectibles (VIEW: full screen, A turns it).

A card is read for one Digimon of its own module: with one in the party it is
chosen without asking, with several the pane asks which.
"""
import os

import pygame

from core import runtime_globals
from models.animation import PetFrame
from scenes.library_views.base import Pane
from scenes.library_views.digidex import DexPane
from services.nfc_service import nfc_service
from ui import card_holo
from ui import library_kit as kit
from ui import pixel_art
from utils import card_utils
from utils.asset_utils import image_load
from utils.pygame_utils import rle_accelerate

#: The iC's LCD (training.ic_minigame.LCD_COLOUR) and its ink
LCD_COLOUR = (224, 243, 237)
LCD_INK = (24, 28, 30)
#: The charge's steps in seconds (the recording: the pips at 0.73 s, OK! at
#: 2.97 s, the item at 4.19 s)
CHARGING, RESULT, GOT = 2.35, 1.05, 2.4
#: The five pins of the DigiSoul Charge screen: their rows on the 32 x 32 LCD
PIN_ROWS = (4, 10, 17, 23, 28)
TOOL_WORDS = {card_utils.CARD_TOOL_PLATE: "PLATE", card_utils.CARD_TOOL_DIGISOUL: "SOUL"}


def card_number(card):
    label = card.get("number_label")
    if label not in (None, ""):
        return f"#{label}"
    number = card.get("number")
    if card.get("type") == "Soul Plate" or number in (None, ""):
        return ""
    return f"#{number}"


def owned_total(module, card):
    owned = card_utils.get_owned(module, card.get("id"))
    return owned["digital"] + owned["physical"]


def clock(seconds):
    seconds = int(seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"


class Charge:
    """One card being read on a device with charge menus: the device's
    screens, step by step."""

    def __init__(self, pane, module, tool, card=None, effects=None, physical=False, cooldown=False, back="view"):
        self.pane, self.module, self.tool, self.card = pane, module, tool, card
        self.effects = effects
        self.physical, self.cooldown, self.back = physical, cooldown, back
        self.pet = None
        # scan: waiting for a physical card; wait: the card is in, A reads it;
        # idle: a digital card, read as soon as its Digimon is known
        self.phase = "scan" if physical and card is None and effects is None else ("wait" if physical else "idle")
        self.t0 = pane.t
        self.outcome = None
        self.rewards = []
        self.got = 0

    def age(self):
        return self.pane.t - self.t0

    def to(self, phase):
        self.phase, self.t0 = phase, self.pane.t
        self.pane.busy(0.3)

    def begin(self):
        """A on the waiting screen: the plate is read."""
        if self.phase == "wait":
            runtime_globals.game_sound.play("ic_charge")
            self.to("charging")

    def step(self):
        if self.phase == "charging" and self.age() >= CHARGING:
            self.read()
        elif self.phase in ("ok", "error") and self.age() >= RESULT:
            self.after_result()
        elif self.phase == "got" and self.age() >= GOT:
            self.next_reward()

    def read(self):
        """The rows have run: what the plate gives, or ERROR."""
        effects = self.effects or []
        if effects:
            if self.cooldown and self.card is not None:
                card_utils.start_cooldown(self.card.get("id"))
            self.outcome = card_utils.apply_card_effects(self.module, effects, self.pet)
            self.rewards = list(self.outcome["rewards"])
            runtime_globals.game_console.log(
                f"[Library] {(self.card or {}).get('name', 'a card')} read ({self.tool}) for "
                f"{self.pet.name if self.pet is not None else 'no Digimon'} ({self.module})")
        good = bool(self.outcome and (self.rewards or self.outcome["encounter"] or self.outcome["unlock"] == "done"))
        if not good:
            runtime_globals.game_sound.play("ic_fail")
        self.to("ok" if good else "error")

    def after_result(self):
        if self.phase == "ok" and self.rewards:
            runtime_globals.game_sound.play("ic_get")
            self.got = 0
            self.to("got")
        else:
            self.finish()

    def next_reward(self):
        if self.got + 1 < len(self.rewards):
            self.got += 1
            runtime_globals.game_sound.play("ic_get")
            self.to("got")
        else:
            self.finish()

    def skip(self):
        """A: on with it."""
        if self.phase == "wait":
            self.begin()
        elif self.phase in ("ok", "error"):
            self.after_result()
        elif self.phase == "got":
            self.next_reward()

    def finish(self):
        pane = self.pane
        pane.charge = None
        pane.level = self.back
        pane.view_t = pane.t - 1
        pane.busy()
        if self.outcome:
            # What was got has been shown here: the scene takes the rest (a battle, an unlock)
            pane.view.scene.card_outcome(dict(self.outcome, rewards=[]))


class CardPane(Pane):
    BAR_H = 21
    ROWS = 2

    def __init__(self, view):
        super().__init__(view)
        party = [p.module for p in view.scene.party_modules()]
        self.mods = [name for name, _data in card_utils.modules_with_cards()]
        self.mods.sort(key=lambda m: party.index(m) if m in party else 99)
        self.m = 0
        self.ch = (self.h - self.BAR_H) // self.ROWS
        self.sel = 0
        self.level = "grid"                # grid, bar, view, pick, tool, charge, read, closeup
        self.bar = 0                       # the control under the cards: device, ALL, READ
        self.vb = 0                        # the button on a card's page
        self.tool_at = 0
        self.side = "front"
        self.obtained_only = True          # owner, 2026-11-20: "only obtained cards as default"
        self.turn_t, self.turn_d = -9.0, 0
        self.view_t = 0.0
        self.charge = None
        self._rows = {}
        self._cols = {}
        self._dark = {}
        self._rle = set()
        self._holo = self._cooling = False
        self._pick = None                  # (candidates, index, then, return level, title)
        self._read_done = False
        self._nfc = None
        self._closeup_rect = None
        self._screens = {}

    # ------------------------------------------------------------ data
    @property
    def deep(self):
        return self.level in ("view", "pick", "tool", "charge", "read", "closeup")

    @property
    def module(self):
        return self.mods[self.m] if self.mods else None

    @property
    def rows(self):
        """The device's cards (only the obtained ones unless ALL)."""
        key = (self.module, self.obtained_only)
        if key not in self._rows:
            data = card_utils.get_module_cards(self.module) or {"cards": []}
            cards = card_utils.ordered_cards(data["cards"])
            if self.obtained_only:
                cards = [c for c in cards if owned_total(self.module, c) > 0]
            self._rows[key] = cards
        return self._rows[key]

    def stats(self, module):
        data = card_utils.get_module_cards(module) or {"cards": []}
        total, unique, _copies = card_utils.module_collection_stats(module, data["cards"])
        return unique, total

    def tools(self, module=None):
        """The device's charge menus (none: its cards are simply used)."""
        data = card_utils.get_module_cards(module or self.module) or {"effects": []}
        found = {g.get("tool") for g in data["effects"]}
        return [t for t in card_utils.CARD_TOOLS if t in found]

    def shown(self):
        self._rows.clear()

    def hidden(self):
        if self.level in ("read", "tool") or (self.charge and self.charge.phase in ("scan", "wait")):
            nfc_service.stop()
            self.charge = None
            self.level = "grid"

    def state(self):
        if self.level in ("read", "charge"):
            return int(self.t * 5)
        if self.level in ("grid", "bar", "view"):
            return int(self.t) if self._cooling else None
        return None

    def animating(self):
        return super().animating() or self._holo

    @property
    def cols(self):
        """Tall plates five a row, wider cards four."""
        if self.module not in self._cols:
            cards = (card_utils.get_module_cards(self.module) or {"cards": []})["cards"]
            pic = card_utils.load_card_sprite(self.module, cards[0], "front", 400, 400) if cards else None
            tall = pic is None or pic.get_width() / pic.get_height() < 0.7
            self._cols[self.module] = max(2, self.w // (46 if tall else 58))
        return self._cols[self.module]

    @property
    def per(self):
        return self.cols * self.ROWS

    def pages(self):
        return max(1, -(-len(self.rows) // self.per))

    def card(self):
        rows = self.rows if self.mods else []
        return rows[self.sel] if 0 <= self.sel < len(rows) else None

    def has_back(self, card):
        return card_utils.load_card_sprite(self.module, card, "back", 8, 8) is not None

    # ------------------------------------------------------------ a card's buttons
    def buttons(self, card):
        """(key, label, enabled) of the buttons on *card*'s page."""
        out = []
        owned = card_utils.get_owned(self.module, card.get("id"))
        total = owned["digital"] + owned["physical"]
        ready = card_utils.cooldown_remaining(card.get("id")) <= 0
        if card_utils.is_collectible(card):
            if total:
                out.append(("closeup", "VIEW", True))
        elif owned["digital"]:
            tools = self.tools()
            if tools:
                out += [(tool, TOOL_WORDS[tool], ready) for tool in tools]
            elif card_utils.resolve_card_effects(self.module, card):
                out.append(("use", "USE", ready))
        if total and self.has_back(card):
            out.append(("turn", "TURN", True))
        out.append(("x", "X", True))
        return out

    def press_button(self, key):
        card = self.card()
        self.press_t = self.t
        self.busy()
        enabled = {k: e for k, _l, e in self.buttons(card)}
        if key == "x":
            return self.back()
        if key == "turn":
            self.side = "back" if self.side == "front" else "front"
            return self.sound()
        if key == "closeup":
            self.level = "closeup"
            return self.sound()
        if not enabled.get(key, False):
            return self.nope(f"Ready again in {clock(card_utils.cooldown_remaining(card.get('id')))}")
        module = self.module
        self.sound()
        if key == "use":
            effects = card_utils.resolve_card_effects(module, card)
            return self.choose_pet(module, card.get("name") or "Card",
                                   lambda pet: self.apply(module, card, effects, pet, start_cooldown=True), "view")
        # a charge menu: the device's own screens
        effects = card_utils.resolve_card_effects(module, card, key)
        charge = Charge(self, module, key, card, effects, cooldown=True)

        def go(pet):
            charge.pet = pet
            self.charge, self.level = charge, "charge"
            runtime_globals.game_sound.play("ic_charge")
            charge.to("charging")
        self.choose_pet(module, card.get("name") or "Card", go, "view")

    # ------------------------------------------------------------ input
    def page(self, d):
        if self.level not in ("grid", "bar") or not self.rows:
            return
        page = (self.sel // self.per + d) % self.pages()
        self.sel = min(page * self.per + self.sel % self.per, len(self.rows) - 1)
        self.turn_t, self.turn_d, self.line = self.t, d, None
        self.sound()
        self.busy()

    def change_module(self, d=1):
        if len(self.mods) > 1:
            self.m = (self.m + d) % len(self.mods)
            self.sel = 0
            self.turn_t, self.turn_d = self.t, d
            self.sound()
            self.busy()

    def dragged(self, sx, sy):
        if self.level != "view":
            self.page(-sx if sx else -sy)

    def bar_controls(self):
        return ["device", "all", "read"]

    def move(self, dx, dy):
        self.line = None
        if not self.mods:
            return False
        if self.level == "closeup":
            if dx:
                self.turn()
            return True
        if self.level in ("read", "charge"):
            return True
        if self.level == "tool":
            if dx:
                self.tool_at = (self.tool_at + dx) % len(self.tools())
                self.sound()
            return True
        if self.level == "pick":
            candidates, index, then, back, title = self._pick
            if dx:
                self._pick = (candidates, (index + dx) % len(candidates), then, back, title)
                self.sound()
            return True
        if self.level == "view":
            # one card a page: another is opened from the grid (owner,
            # 2026-11-20: arrows beside the card read as turning it)
            if dx or dy:
                self.vb = (self.vb + (dx or dy)) % len(self.buttons(self.card()))
                self.sound()
            return True
        if self.level == "bar":
            if dx:
                self.bar = (self.bar + dx) % len(self.bar_controls())
                self.sound()
                return True
            if dy < 0 and self.rows:
                self.level = "grid"
                self.sound()
                return True
            return dy < 0 and False
        if not self.rows:
            self.level = "bar"
            return True
        new, left = DexPane._grid_move(self.sel, len(self.rows), self.cols, self.per, dx, dy)
        if left:
            if dy > 0:
                self.level = "bar"
                self.sound()
                return True
            return False
        if new // self.per != self.sel // self.per:
            self.turn_t, self.turn_d = self.t, dx
        self.sel = new
        self.sound()
        return True

    def go(self, index):
        if self.level in ("grid", "bar") and (index != self.sel or self.level != "grid"):
            self.sel, self.level, self.line = index, "grid", None

    def go_bar(self, index):
        if self.level in ("grid", "bar") and (self.level, self.bar) != ("bar", index):
            self.level, self.bar, self.line = "bar", index, None

    def go_button(self, index):
        if self.vb != index:
            self.vb, self.line = index, None

    def press(self):
        self.press_t = self.t
        self.busy()
        if not self.mods:
            return
        if self.level == "bar":
            control = self.bar_controls()[self.bar]
            if control == "device":
                self.change_module()
            elif control == "all":
                self.select()
            else:
                self.start()
        elif self.level == "grid":
            if self.card() is None:
                return self.nope()
            self.level, self.side, self.view_t, self.vb = "view", "front", self.t, 0
            self.sound()
        elif self.level == "view":
            buttons = self.buttons(self.card())
            self.vb = min(self.vb, len(buttons) - 1)
            self.press_button(buttons[self.vb][0])
        elif self.level == "pick":
            candidates, index, then, back, _title = self._pick
            self._pick = None
            self.level = back
            then(candidates[index])
        elif self.level == "tool":
            self.scan(self.tools()[self.tool_at])
        elif self.level == "charge":
            self.charge.skip()
        elif self.level == "closeup":
            self.turn()

    def turn(self):
        card = self.card()
        if card is not None and self.has_back(card):
            self.side = "back" if self.side == "front" else "front"
            self.sound()
        else:
            self.level = "view"
            self.sound("cancel")
        self.busy()

    def back(self):
        self.busy()
        if self.level == "closeup":
            self.level = "view"
        elif self.level == "pick":
            self.level, self._pick = self._pick[3], None
        elif self.level in ("read", "tool"):
            nfc_service.stop()
            self.level = "grid"
        elif self.level == "charge":
            if self.charge.phase not in ("scan", "wait"):
                return True                   # the plate is being read: nothing to step back from
            nfc_service.stop()
            self.level, self.charge = "grid", None
        elif self.level == "view":
            self.level, self.line = "grid", None
        else:
            return False
        self.sound("cancel")
        return True

    def select(self):
        """SELECT / ALL: every card, or only the ones obtained."""
        if self.level in ("grid", "bar") and self.mods:
            self.obtained_only = not self.obtained_only
            self.sel = 0
            self.line = "Only the cards obtained" if self.obtained_only else "Every card"
            self.sound()
            self.busy()

    def start(self):
        """START / READ: a physical card."""
        if self.level not in ("grid", "bar"):
            return
        if not nfc_service.available():
            return self.nope("No card reader connected")
        self.sound()
        self.busy()
        if len(self.tools()) > 1:
            self.level, self.tool_at = "tool", 0
        elif self.tools():
            self.scan(self.tools()[0])
        else:
            self._read_done = False
            nfc_service.start()
            self.level = "read"

    def scan(self, tool):
        """A charge menu chosen: its screen waits for the card."""
        self._read_done = False
        nfc_service.start()
        self.charge = Charge(self, self.module, tool, physical=True, back="grid")
        self.level = "charge"
        self.sound()

    # ------------------------------------------------------------ using a card
    def choose_pet(self, module, title, then, back):
        """Ask which of the module's Digimon a card is read for, then call
        *then(pet)*: at once with the only one there is, or None when the
        party has none of the module's."""
        candidates = card_utils.party_pets_of(module)
        if len(candidates) <= 1:
            then(candidates[0] if candidates else None)
            return
        self._pick = (candidates, 0, then, back, title)
        self.level = "pick"
        self.busy()

    def apply(self, module, card, effects, pet, start_cooldown=False):
        """A card of a device without charge menus: read at once."""
        if start_cooldown:
            card_utils.start_cooldown(card.get("id"))
        runtime_globals.game_sound.play("happy")
        runtime_globals.game_console.log(
            f"[Library] {card.get('name')} read for {pet.name if pet is not None else 'no Digimon'} ({module})")
        self.line = f"Read for {pet.name}" if pet is not None else "Read"
        self.view.scene.card_outcome(card_utils.apply_card_effects(module, effects, pet))

    def step(self, dt):
        super().step(dt)
        scanning = self.level == "read" or (self.charge is not None and self.charge.phase == "scan")
        if scanning and not self._read_done:
            result = nfc_service.get_result()
            if result:
                self._read_done = True
                self.scanned(result)
        if self.charge is not None and self.level == "charge":
            self.charge.step()

    def scanned(self, result):
        """A tag was scanned: register and read a known card, or a random
        effect from an unknown one (scene_collection's rules)."""
        nfc_service.stop()
        self.busy()
        charge = self.charge
        payload = result.get("card")
        module = card = None
        if payload:
            module, card = card_utils.find_card_by_id(payload.get("id"))
            if card is None and payload.get("value"):
                value = str(payload["value"]).split("-")[0]
                module, card = card_utils.find_card_by_value(value, payload.get("number"))
        if card is not None and module in self.mods:
            card_utils.add_card_copy(module, card.get("id"), physical=True)
            self._rows.clear()
            self.m, self.obtained_only = self.mods.index(module), True
            self.sel = next((i for i, c in enumerate(self.rows) if c.get("id") == card.get("id")), 0)
            self.side, self.view_t, self.vb = "front", self.t, 0
            if charge is not None and self.tools(module):
                # the device's screen: the plate is in, A reads it
                charge.module, charge.card, charge.back = module, card, "view"
                charge.effects = card_utils.resolve_card_effects(module, card, charge.tool)

                def ready(pet):
                    charge.pet = pet
                    self.level = "charge"
                    charge.to("wait")
                self.choose_pet(module, card.get("name") or "Card", ready, "grid")
                return
            self.charge, self.level = None, "view"
            effects = card_utils.resolve_card_effects(module, card)
            if effects:
                self.choose_pet(module, card.get("name") or "Card",
                                lambda pet: self.apply(module, card, effects, pet), "view")
            else:
                runtime_globals.game_sound.play("happy")
            return
        module, effects = card_utils.random_effect_group()
        if charge is not None and effects:
            charge.module, charge.effects = module, effects

            def ready(pet):
                charge.pet = pet
                self.level = "charge"
                charge.to("wait")
            self.choose_pet(module, "Card", ready, "grid")
            return
        self.charge, self.level = None, "grid"
        if effects:
            runtime_globals.game_sound.play("happy")
            self.choose_pet(module, "Card", lambda pet: self.view.scene.card_outcome(
                card_utils.apply_card_effects(module, effects, pet)), "grid")
        else:
            self.nope("Nothing on that card")

    # ------------------------------------------------------------ words
    def describe(self):
        if self.line:
            return self.line
        if not self.mods:
            return "No cards available"
        if self.level == "read":
            return "Hold a card near the reader"
        if self.level == "tool":
            return f"{self.tools()[self.tool_at]}: A, then the card"
        if self.level == "charge":
            c = self.charge
            if c.phase == "scan":
                return "Hold the card near the reader"
            if c.phase == "wait":
                return f"{c.tool}: A reads it"
            if c.phase == "got" and c.rewards:
                r = c.rewards[c.got]
                return f"Got {r['reward_value']} x{r['reward_quantity']}"
            return {"ok": "OK!", "error": "Nothing for this plate here"}.get(c.phase, f"{c.tool}...")
        if self.level == "pick":
            pet = self._pick[0][self._pick[1]]
            return f"Read for {pet.name}? LEFT/RIGHT, A"
        own, total = self.stats(self.module)
        if self.level == "bar":
            control = self.bar_controls()[self.bar]
            if control == "device":
                return f"{self.module} cards {own}/{total}" + (": A the next" if len(self.mods) > 1 else "")
            if control == "all":
                return "Showing every card" if not self.obtained_only else "A shows the missing cards too"
            return "Read a physical card" if nfc_service.available() else "No card reader connected"
        card = self.card()
        if card is None:
            return "No cards obtained yet: ALL shows them" if self.obtained_only else "No cards"
        owned = card_utils.get_owned(self.module, card.get("id"))
        total = owned["digital"] + owned["physical"]
        number = card_number(card)
        if not total:
            return f"{self.module} {number}: not obtained yet".replace("  ", " ")
        if self.level == "closeup":
            return "A turns it over"
        if self.level == "view":
            buttons = self.buttons(card)
            key, _label, enabled = buttons[min(self.vb, len(buttons) - 1)]
            if not enabled:
                return f"Ready again in {clock(card_utils.cooldown_remaining(card.get('id')))}"
            return {"closeup": "Look at it closely", "use": "Read it for a Digimon", "turn": "Its other side",
                    "x": "Back to the cards"}.get(key, key)
        extra = (" shiny" if owned["shiny"] else "") + (" physical" if owned["physical"] else "")
        return f"{card.get('name') or '?'} x{total}{extra}"

    # ------------------------------------------------------------ art
    def face(self, card, side, max_w, max_h):
        """The card's art for a box at screen scale: the front of an owned
        card (or the side asked for); the back, or the front darkened, of one
        not obtained."""
        module = self.module
        if owned_total(module, card) > 0:
            pic = card_utils.load_card_sprite(module, card, side, max_w, max_h)
            if pic is None and side == "back":
                pic = card_utils.load_card_sprite(module, card, "front", max_w, max_h)
        else:
            pic = card_utils.load_card_sprite(module, card, "back", max_w, max_h)
            if pic is None:
                key = (module, card.get("id"), int(max_w), int(max_h))
                if key not in self._dark:
                    front = card_utils.load_card_sprite(module, card, "front", max_w, max_h)
                    if front is not None:
                        front = front.copy()
                        front.fill((45, 45, 45, 255), special_flags=pygame.BLEND_RGBA_MULT)
                    self._dark[key] = front
                pic = self._dark[key]
        if pic is not None and id(pic) not in self._rle:
            self._rle.add(id(pic))
            rle_accelerate(pic)                 # per-pixel alpha blits are what the Pi pays most for
        return pic

    def put_card(self, card, side, box, lift=0, timer=True):
        """Draw *card* centred in *box* (canvas coordinates) at screen scale,
        over the scaled canvas. Its holo and the shade of a card read lately
        are painted on a copy of the art, so both keep the card's own shape
        (its cut corner)."""
        box = pygame.Rect(box)
        owned = card_utils.get_owned(self.module, card.get("id"))
        left = card_utils.cooldown_remaining(card.get("id")) if owned["digital"] > 0 else 0
        part = card_utils.cooldown_fraction(card.get("id")) if left > 0 else 0
        shiny = side == "front" and owned["shiny"] > 0
        if left > 0:
            self._cooling = True

        def draw(picture, scale):
            pic = self.face(card, side, box.w * scale, box.h * scale)
            if pic is None:
                return
            x = box.centerx * scale - pic.get_width() // 2
            y = box.y * scale + (box.h * scale - pic.get_height()) // 2 - lift * scale
            if shiny or part > 0:
                pic = pic.copy()
                if shiny:
                    card_holo.draw_holo(pic, card, pic.get_rect(), scale)
                if part > 0:
                    pic.fill((70, 70, 70, 255), (0, 0, pic.get_width(), max(1, int(pic.get_height() * part))),
                             special_flags=pygame.BLEND_RGBA_MULT)
            picture.blit(pic, (x, y))
            if left > 0 and timer:
                text = kit.lcd(clock(left), (255, 255, 255), dot=max(1, scale))
                plate = pygame.Rect(0, 0, text.get_width() + 4 * scale, text.get_height() + 2 * scale)
                plate.center = (x + pic.get_width() // 2, y + pic.get_height() // 2)
                picture.fill((0, 0, 0), plate)
                picture.blit(text, (plate.x + 2 * scale, plate.y + scale))
        self.over(draw)

    def screen(self, name):
        """One of the device's 32 x 32 screens at 3x (ink on nothing)."""
        if name not in self._screens:
            try:
                art = image_load(f"assets/ui/card_charge/ic_{name}.png").convert_alpha()
                self._screens[name] = pygame.transform.scale(pixel_art.tint(art, LCD_INK), (96, 96))
            except (pygame.error, FileNotFoundError):
                self._screens[name] = None
        return self._screens[name]

    # ------------------------------------------------------------ drawing
    def cell(self, i):
        k = i % self.per
        cw = self.w // self.cols
        x0 = (self.w - self.cols * cw) // 2
        return pygame.Rect(x0 + (k % self.cols) * cw, (k // self.cols) * self.ch, cw - 2, self.ch - 2)

    def draw(self, canvas, ox, oy, P, dt, active):
        self._holo = self._cooling = False
        if not self.mods:
            kit.T(canvas, "No cards available", ox + self.w // 2, oy + self.h // 2 - 4, P["dim"], "c")
            return
        self.sel = max(0, min(self.sel, len(self.rows) - 1))
        if self.level in ("view", "closeup"):
            return self.draw_view(canvas, ox, oy, P, dt, active)
        if self.level == "pick":
            return self.draw_pick(canvas, ox, oy, P, dt)
        if self.level == "read":
            return self.draw_read(canvas, ox, oy, P)
        if self.level == "tool":
            return self.draw_tool(canvas, ox, oy, P, dt)
        if self.level == "charge":
            return self.draw_charge(canvas, ox, oy, P)
        rows = self.rows
        page, pages = self.sel // self.per, self.pages()
        slide = int((1 - kit.ease((self.t - self.turn_t) / 0.16)) * 24) * self.turn_d
        first = page * self.per
        focus_rect = None
        if not rows:
            kit.T(canvas, "No cards obtained yet" if self.obtained_only else "No cards", ox + self.w // 2,
                  oy + self.h // 2 - 20, P["text"], "c")
            if self.obtained_only:
                kit.T(canvas, "ALL shows every card", ox + self.w // 2, oy + self.h // 2 - 4, P["dim"], "c")
        for i in range(first, min(first + self.per, len(rows))):
            card = rows[i]
            k = self.pop(i - first, 0.03)
            home = self.cell(i).move(ox, oy)
            c = home.move(slide, int((1 - k) * 8))
            focused = active and self.level == "grid" and i == self.sel
            lift = (2 + int(self.t * 2) % 2) if focused else 0
            owned = card_utils.get_owned(self.module, card.get("id"))
            total = owned["digital"] + owned["physical"]
            self._holo = self._holo or owned["shiny"] > 0
            self.put_card(card, "front", (c.x + 2, c.y + 2, c.w - 4, c.h - 14), lift=lift)
            ink = P["text"] if total else P["dim"]
            number = card_number(card)
            marks = ((f"x{total}" if total > 1 else "") + (" P" if owned["physical"] else "")
                     + (" S" if owned["shiny"] else "")).strip()
            if marks:
                wide = (kit.lcd(number, ink).get_width() + 4 if number else 0) + kit.lcd(marks, kit.GOLD).get_width()
                x = c.centerx - wide // 2
                if number:
                    x += kit.L(canvas, number, x, c.bottom - 10, ink) + 4
                kit.L(canvas, marks, x, c.bottom - 10, kit.GOLD)
            elif number:
                kit.L(canvas, number, c.centerx, c.bottom - 10, ink, "c")
            self.hit(home, self.press, lambda i=i: self.go(i))
            if focused:
                focus_rect = home.inflate(-2, 0)
        focus_rect = self.draw_bar(canvas, ox, oy, P, active, page, pages) or focus_rect
        if focus_rect is not None:
            self.cursor.draw(canvas, focus_rect, P, self.t, dt)

    def draw_bar(self, canvas, ox, oy, P, active, page, pages):
        """Under the cards: the device, the pages, ALL and READ. Returns the
        focused control's rect."""
        y = oy + self.h - 19
        on = active and self.level == "bar"
        focus = None
        own, total = self.stats(self.module)
        text = f"{self.module} {own}/{total}"
        device = pygame.Rect(ox, y, 4 + 14 + 4 + kit.twidth(text) + 6, 19)
        lit = on and self.bar == 0
        kit.plate(canvas, device, P, cut=3, pressed=lit and self.pressed())
        pic = self.view.scene.module_icon(self.module, 14)
        if pic is not None:
            canvas.blit(pic, (device.x + 4, device.y + 2))
        kit.T(canvas, text, device.x + 22, device.y + 6, P["highlight"] if lit else P["title"])
        self.hit(device, self.change_module, lambda: self.go_bar(0))
        if lit:
            focus = device
        x = ox + self.w
        reader = nfc_service.available()
        for index, label, width, active_chip, enabled, click in (
                (2, "READ", 36, False, reader, self.start),
                (1, "ALL", 28, not self.obtained_only, True, self.select)):
            x -= width
            lit = on and self.bar == index
            key = ("barchip", label, lit, active_chip, enabled, lit and self.pressed())
            if key not in self.view.art:
                from ui.components import frame_button
                self.view.art[key] = frame_button.compose(P, width, label, lit=lit, pressed=lit and self.pressed(),
                                                          enabled=enabled, centered=True, active=active_chip)
            if self.view.art[key] is not None:
                canvas.blit(self.view.art[key], (x, y - 1))
            r = pygame.Rect(x, y - 1, width, 21)
            self.hit(r, click, lambda index=index: self.go_bar(index))
            if lit:
                focus = r.inflate(-2, -2)
            x -= 3
        room = x - device.right - 28
        self.pager(canvas, P, device.right + 14 + room // 2, y + 8, pages, page, width=max(12, min(90, room)))
        return focus

    def draw_view(self, canvas, ox, oy, P, dt, active):
        card = self.card()
        if card is None:
            self.level = "grid"
            return
        owned = card_utils.get_owned(self.module, card.get("id"))
        total = owned["digital"] + owned["physical"]
        self._holo = owned["shiny"] > 0
        k = kit.ease((self.t - self.view_t) / 0.18)
        r = kit.plate(canvas, (ox, oy + int((1 - k) * 10), self.w, self.h), P)
        bw = self.w // 2
        box = pygame.Rect(r.x + 8, r.y + 6, bw - 12, self.h - 12)
        self.put_card(card, self.side, box)
        cap = kit.cap_height()
        x, y = r.x + bw + 4, r.y + 9
        width = r.right - x - 8
        name = (card.get("name") or "?") if total else "???"
        for line in kit.wrap(name, width)[:2]:
            kit.T(canvas, line, x, y, P["title"], maxw=width)
            y += cap + 4
        y += 2
        kit.T(canvas, f"{self.module}  {card_number(card)}".strip(), x, y, P["text"])
        y += cap + 5
        if total:
            parts = [f"x{total}"] + ([f"{owned['physical']} physical"] if owned["physical"] else [])
            kit.T(canvas, "  ".join(parts), x, y, P["text"], maxw=width)
            y += cap + 4
            if owned["shiny"]:
                kit.put_icon(canvas, "star", x + 2, y + 3, kit.GOLD)
                kit.T(canvas, f"{owned['shiny']} shiny", x + 9, y, kit.GOLD)
                y += cap + 4
            left = card_utils.cooldown_remaining(card.get("id")) if owned["digital"] else 0
            if left > 0:
                self._cooling = True
                kit.T(canvas, "ready in", x, y, P["dim"])
                kit.L(canvas, clock(left), x + kit.twidth("ready in") + 5, y - 1, P["title"])
        else:
            kit.T(canvas, "not obtained", x, y, P["dim"])
        # the buttons: how it is used on one row, TURN and X under them
        buttons = self.buttons(card)
        self.vb = min(self.vb, len(buttons) - 1)
        uses = [b for b in buttons if b[0] not in ("turn", "x")]
        rows = [uses, [b for b in buttons if b[0] in ("turn", "x")]]
        by = r.bottom - 6 - 22 * sum(1 for row in rows if row)
        focus = None
        for row in rows:
            if not row:
                continue
            bx = x
            for key, label, enabled in row:
                w = 20 if key == "x" else (width - 3) // 2 if len(row) > 1 and key != "turn" else min(width - 23, 52)
                index = buttons.index((key, label, enabled))
                lit = active and index == self.vb
                b = kit.chip(canvas, P, bx, by, label, lit=lit, pressed=lit and self.pressed(), width=w, enabled=enabled)
                self.hit(b, lambda key=key: self.press_button(key), lambda index=index: self.go_button(index))
                if lit:
                    focus = b.inflate(-2, -2)
                bx += w + 3
            by += 22
        if total and self.has_back(card):
            # a click on the card turns it (no press on the art itself)
            self.hit(box, lambda: self.press_button("turn"), press=False)
        if focus is not None:
            self.cursor.draw(canvas, focus, P, self.t, dt)

    def draw_pick(self, canvas, ox, oy, P, dt):
        candidates, index, _then, _back, title = self._pick
        r = kit.plate(canvas, (ox, oy, self.w, self.h), P)
        kit.T(canvas, "Read for which Digimon?", r.centerx, r.y + 14, P["title"], "c")
        kit.T(canvas, title, r.centerx, r.y + 30, P["text"], "c", maxw=self.w - 20)
        step = min(44, (self.w - 16) // len(candidates))
        x0 = r.centerx - (len(candidates) * step) // 2
        focus = None
        for i, pet in enumerate(candidates):
            cell = pygame.Rect(x0 + i * step, r.y + 60, step - 4, 40)
            kit.well(canvas, cell, P)
            try:
                art = pet.get_sprite(PetFrame.IDLE1.value if int(self.t * 2 + i * 0.3) % 2 else PetFrame.IDLE2.value)
            except (IndexError, TypeError, AttributeError, KeyError):
                art = None
            if art is not None:
                pic = kit.fitted(art, 32)
                canvas.blit(pic, (cell.centerx - pic.get_width() // 2, cell.bottom - 4 - pic.get_height()))
            self.hit(cell, self.press, lambda i=i: self._pick_go(i))
            if i == index:
                focus = cell
        pet = candidates[index]
        kit.T(canvas, f"{pet.name} ({pet.module} v{getattr(pet, 'version', '?')})", r.centerx, r.y + 112, P["text"], "c",
              maxw=self.w - 20)
        b = kit.chip(canvas, P, r.right - 28, r.y + 6, "X", width=20)
        self.hit(b, self.back)
        if focus is not None:
            self.cursor.draw(canvas, focus, P, self.t, dt)
        self.busy(0.1)

    def _pick_go(self, i):
        candidates, _index, then, back, title = self._pick
        self._pick = (candidates, i, then, back, title)

    def draw_read(self, canvas, ox, oy, P):
        r = kit.plate(canvas, (ox, oy, self.w, self.h), P)
        kit.T(canvas, "SCAN CARD", r.centerx, r.y + 22, P["title"], "c")
        if self._nfc is None:
            self._nfc = []
            for i in (1, 2, 3):
                try:
                    art = image_load(f"assets/ui/library/nfc{i}.png").convert_alpha()
                    self._nfc.append(pixel_art.tint(pygame.transform.scale(art, (48, 48)), P["title"]))
                except (pygame.error, FileNotFoundError):
                    pass
        if self._nfc:
            canvas.blit(self._nfc[int(self.t * 3) % len(self._nfc)], (r.centerx - 24, r.y + 50))
        kit.T(canvas, "Hold a card near the reader", r.centerx, r.y + 116, P["text"], "c", maxw=self.w - 12)
        b = kit.chip(canvas, P, r.right - 28, r.y + 6, "X", width=20)
        self.hit(b, self.back)

    def draw_tool(self, canvas, ox, oy, P, dt):
        """Before a physical card: which charge menu."""
        tools = self.tools()
        r = kit.plate(canvas, (ox, oy, self.w, self.h), P)
        kit.T(canvas, "CHARGE", r.centerx, r.y + 18, P["title"], "c")
        focus = None
        for i, tool in enumerate(tools):
            b = pygame.Rect(r.centerx - 70, r.y + 48 + i * 30, 140, 24)
            lit = i == self.tool_at
            kit.plate(canvas, b, P, cut=3, pressed=lit and self.pressed())
            kit.T(canvas, tool, b.centerx, b.y + 8, P["highlight"] if lit else P["text"], "c")
            self.hit(b, self.press, lambda i=i: setattr(self, "tool_at", i))
            if lit:
                focus = b
        b = kit.chip(canvas, P, r.right - 28, r.y + 6, "X", width=20)
        self.hit(b, self.back)
        if focus is not None:
            self.cursor.draw(canvas, focus, P, self.t, dt)

    def draw_charge(self, canvas, ox, oy, P):
        """The device's own screens, on its LCD."""
        c = self.charge
        r = kit.plate(canvas, (ox, oy, self.w, self.h), P)
        lcd = pygame.Rect(0, 0, 96, 96)
        lcd.midtop = (r.centerx, r.y + 12)
        canvas.fill(P["panel_shadow"], lcd.inflate(8, 8))
        canvas.fill(LCD_COLOUR, lcd)
        soul = c.tool == card_utils.CARD_TOOL_DIGISOUL
        age = c.age()
        if c.phase in ("scan", "wait"):
            if soul:
                self.draw_pins(canvas, lcd, (c.card or {}).get("value") if c.phase == "wait" else None)
            else:
                pic = self.screen("charge_start")
                if pic is not None:
                    canvas.blit(pic, lcd.topleft)
        elif c.phase == "charging":
            self.draw_rows(canvas, lcd, age)
        elif c.phase in ("ok", "error"):
            pic = self.screen(c.phase)
            if pic is not None:
                canvas.blit(pic, lcd.topleft)
        elif c.phase == "got" and c.rewards:
            reward = c.rewards[c.got]
            pic = self.reward_icon(c.module, reward)
            # the device shows what was got, then its name, in turn (0.6 s each)
            if pic is not None and int(age / 0.6) % 2 == 0:
                canvas.blit(pic, (lcd.centerx - pic.get_width() // 2, lcd.centery - pic.get_height() // 2))
            else:
                words = kit.wrap(str(reward["reward_value"]).upper(), lcd.w - 8)[:4]
                top = lcd.centery - (len(words) * 14) // 2
                for n, word in enumerate(words):
                    pic_word = kit.lcd(word, LCD_INK, 2)
                    if pic_word.get_width() > lcd.w - 4:
                        pic_word = kit.lcd(word, LCD_INK, 1)
                    canvas.blit(pic_word, (lcd.centerx - pic_word.get_width() // 2, top + n * 14))
        self.hit(lcd, self.press)
        cap = kit.cap_height()
        y = lcd.bottom + 12
        if c.phase == "got" and c.rewards:
            reward = c.rewards[c.got]
            kit.T(canvas, f"GOT {reward['reward_value']}", r.centerx, y, P["title"], "c", maxw=self.w - 16)
            kit.T(canvas, f"x{reward['reward_quantity']}", r.centerx, y + cap + 5, P["text"], "c")
        else:
            kit.T(canvas, c.tool.upper(), r.centerx, y, P["title"], "c")
            name = (c.card or {}).get("name")
            line = {"scan": "Hold the card near the reader", "wait": "A reads the plate"}.get(c.phase, name or "")
            kit.T(canvas, line, r.centerx, y + cap + 5, P["text"], "c", maxw=self.w - 16)
        if c.phase in ("scan", "wait"):
            b = kit.chip(canvas, P, r.right - 28, r.y + 6, "X", width=20)
            self.hit(b, self.back)
        self.busy(0.2)

    def charge_columns(self):
        """The charging screen as its columns of digits, each a strip that
        repeats without a seam: [(x, picture)] at 3x. The screen is 32 rows
        but a digit and its gap are 6, so the picture itself cannot wrap (a
        digit's top met another's bottom), and a column is as wide as its
        digits (cut at fixed places, the 1s lost a side). A column's strip is
        four whole digits, from the row after a gap."""
        if "columns" not in self._screens:
            columns = []
            pic = self.screen("charging")
            try:
                art = image_load("assets/ui/card_charge/ic_charging.png").convert_alpha()
            except (pygame.error, FileNotFoundError):
                art = None
            if pic is not None and art is not None:
                w, h = art.get_size()
                ink = [[art.get_at((x, y))[3] > 0 for x in range(w)] for y in range(h)]
                # the black between two columns; the screen's last column of
                # pixels is the edge of a digit that is not on it: black too
                solid = [sum(not ink[y][x] for y in range(h)) <= 4 for x in range(w)]
                # the picture's own black (a pixel of the column that is black all the way)
                black = pic.get_at((solid.index(True) * 3, 0)) if True in solid else LCD_INK
                groups, x = [], 0
                while x < w:
                    if solid[x]:
                        x += 1
                        continue
                    x1 = x
                    while x1 + 1 < w and not solid[x1 + 1]:
                        x1 += 1
                    groups.append((x, x1))
                    x = x1 + 1
                for n, (x0, x1) in enumerate(groups):
                    # the strip takes the black up to half way to its neighbours
                    left = 0 if n == 0 else (groups[n - 1][1] + x0 + 1) // 2
                    right = w if n == len(groups) - 1 else (x1 + groups[n + 1][0] + 1) // 2
                    gap = next((y for y in range(h) if all(ink[y][c] for c in range(x0, x1 + 1))), 0)
                    rows = min(24, ((h - gap - 1) // 6) * 6)
                    if rows <= 0:
                        continue
                    strip = pic.subsurface((left * 3, (gap + 1) * 3, (right - left) * 3, rows * 3)).copy()
                    for c in range(left, right):
                        if solid[c]:
                            strip.fill(black, ((c - left) * 3, 0, 3, rows * 3))
                    columns.append((left * 3, strip))
            self._screens["columns"] = columns
        return self._screens["columns"]

    def draw_rows(self, canvas, lcd, age):
        """The plate being read: the screen's columns of 0 and 1, one running
        up and the next down, a row every tenth of a second."""
        columns = self.charge_columns()
        if not columns:
            return
        step = int(age / 0.1) * 3
        clip = canvas.get_clip()
        canvas.set_clip(lcd.clip(clip) if clip else lcd)
        for n, (x, strip) in enumerate(columns):
            height = strip.get_height()
            shift = (step if n % 2 else -step) % height
            y = lcd.y + shift - height
            while y < lcd.bottom:
                canvas.blit(strip, (lcd.x + x, y))
                y += height
        canvas.set_clip(clip)

    def draw_pins(self, canvas, lcd, value):
        """DigiSoul Charge: the five pins, lit as the plate's own (its binary
        value) once it is read; the device's frame around them."""
        pic = self.screen("charge_bars")
        if pic is not None:
            canvas.blit(pic, lcd.topleft)
            canvas.fill(LCD_COLOUR, (lcd.x + 6 * 3, lcd.y, 19 * 3, 96))       # the sprite's own three pins
        bits = str(value or "")
        for i, row in enumerate(PIN_ROWS):
            lit = i < len(bits) and bits[i] == "1"
            ink = LCD_INK if lit else kit.mix(LCD_COLOUR, LCD_INK, 0.12)
            canvas.fill(ink, (lcd.x + 7 * 3, lcd.y + row * 3, 16 * 3, 3))
            canvas.fill(ink, (lcd.x + 8 * 3, lcd.y + (row + 1) * 3, 16 * 3, 3))

    def reward_icon(self, module, reward):
        """What was got, for the LCD (an item's own picture; None for the rest)."""
        key = ("reward", module, str(reward.get("reward_value")))
        if key not in self._screens:
            pic = None
            try:
                from utils.inventory_utils import get_item_by_name
                name = str(reward.get("reward_value") or "")
                item = get_item_by_name(module, name)
                if item is None and name.endswith(" DigiSoul"):
                    # DigiSoul fed by a plate: its item's picture ("DigiSoul (Beast)")
                    item = get_item_by_name(module, f"DigiSoul ({name[:-len(' DigiSoul')]})")
                path = f"modules/{module}/items/{item.sprite_name}.png" if item else ""
                if path and os.path.exists(path):
                    pic = pixel_art.fit_icon(image_load(path).convert_alpha(), 72)
            except (pygame.error, FileNotFoundError, AttributeError):
                pic = None
            self._screens[key] = pic
        return self._screens[key]

    def draw_closeup(self, surface):
        """A Collectible up close: the whole screen, front or back."""
        card = self.card()
        if card is None:
            return
        width, height = surface.get_size()
        surface.fill((0, 0, 0))
        margin = max(4, height // 40)
        side = self.side
        pic = card_utils.load_card_sprite(self.module, card, side, width - 2 * margin, height - 2 * margin)
        if pic is None:
            side = "front"
            pic = card_utils.load_card_sprite(self.module, card, "front", width - 2 * margin, height - 2 * margin)
        if pic is None:
            return
        pos = ((width - pic.get_width()) // 2, (height - pic.get_height()) // 2)
        self._closeup_rect = pygame.Rect(pos, pic.get_size())
        if side == "front" and card_utils.get_owned(self.module, card.get("id"))["shiny"] > 0:
            pic = pic.copy()
            card_holo.draw_holo(pic, card, pic.get_rect(), self.view.manager.ui_scale)
        surface.blit(pic, pos)
        # X: the way back for the pointer (a card as large as the screen
        # leaves nothing beside it to click)
        from ui.components import frame_button
        scale = self.view.manager.ui_scale
        key = ("closeup-x", scale)
        if key not in self._screens:
            chip = frame_button.compose(kit.palette(self.view.manager), 20, "X", centered=True)
            self._screens[key] = pixel_art.upscale(chip, scale) if chip is not None else None
        chip = self._screens[key]
        if chip is not None:
            self._closeup_x = pygame.Rect(width - chip.get_width() - 2 * scale, 2 * scale, *chip.get_size())
            surface.blit(chip, self._closeup_x.topleft)
