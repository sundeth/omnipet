"""
EventCommunicationView - the Digimon Twin's EVENT, opened from the Specials
hub (utils.specials_utils, kind "event").

What it does follows how the module's pets can link
(``utils.event_communication.mode``, owner 2026-11-06):

    local   two or more of the module's pets and no serial adapter: every
            one that can link takes part. START runs one Event for the group
            (utils.event_communication.run: rolled and applied at once, so
            leaving mid-animation loses nothing) and the screen plays it the
            way the Twins do (owner's video, 2026-11-06): ACCESS, OK!, the
            Digimon facing each other over the outcome, the result. The
            group stands in two sides (``events.sides``), a row a pair; an
            extra has no one opposite and plays its side's part on its row.
            AGAIN links them once more (no cooldown); BACK returns to the hub.
    serial  an adapter is connected: the player picks the one pet that links
            with a real Twin, and START opens the DCom view on it (the Battle
            scene's ``event_link``; a single pet goes there straight from the
            hub). The link comes back here with ``link`` = (pet, result,
            whether the Twin was an L) to be played: the pet on the left, the
            Twin as its device on the right.

The module's own art, in its ``animations/`` folder at 3 pixels a dot (a
pet's 16 dots are its 48-pixel sprite), each name with optional frames
``_1`` to ``_5``; anything missing is drawn with the generic art below:

    event_access, event_ok       the link screens, shown on each device's half
    event_food                   the Giant Meat between them, eaten down
    event_train                  the Sandbag, hit down
    event_special_egg            Azulongmon, its pieces left to right (the L's
                                 screen, the R's); a Special Digitama then
                                 drops beside each pet (its egg's sprite)
    event_drop_<item sprite>     what comes down in a Random Feed in place of
                                 the item (TWIN: Clockmon with the Timer)
    event_hit_<item sprite>      what plays where it lands, in place of the
                                 pet eating it (TWIN: the Bomb's explosion)
    event_after_<item sprite>    what is left after it (TWIN: the flat shape
                                 after the Bomb, not drawn yet: nothing shows)

Every step plays at the devices' pace (the timing constants below, measured
frame by frame on the owner's videos; utilities/TWIN/event_viewer.py plays
any Event beside those measurements).

A Feed item is the module's ``items/<sprite>.png``, eaten through its
``_anim`` strip when it has one. With any of the module's art the stage is
an LCD panel (the colour of the iC minigames'), dark while Azulongmon
crosses it as the Twin's screens are; black-dot art is lit there. Without
it: the meat is the Vitamin's strip, the Sandbag the bag, an item without a
picture the gift box, Azulongmon its monster sprite.

UI rework 3.0 (2026-11-21, battle_rest_mockups.py, EVENT): on the Battle
scene's frame, whose BACK leaves. The stage is a plate holding the LCD; the
result is written on a plate under it, AGAIN beside it.
"""
import os

import pygame

from core import game_globals, runtime_globals
import core.constants as constants
from models.animation import PetFrame
from ui import library_kit as kit
from ui import pixel_art
from ui.components.button import Button
from ui.components.frame_button import FrameButton
from ui.components.label import Label
from ui.components.pet_selector import PetSelector
from ui.components.versus_display import VersusDisplay
from ui.ui_constants import BASE_RESOLUTION
from utils import event_communication as events
from utils.asset_utils import image_load
from utils.module_utils import get_module
from utils.pygame_utils import blit_with_cache, rle_accelerate

#: The devices' pace, in seconds, measured frame by frame on the owner's two
#: videos (TWIN_RESEARCH, "Event timings, measured (2026-11-24)"; owner,
#: 2026-11-24: "in sync with the devices"). The device's ACCESS lasts until
#: the link is made (1.55-1.8 s after the second device's press); OK! 1.23.
ACCESS_SECONDS = 1.6
OK_SECONDS = 1.23
#: A Digimon's two frames alternate every half second, as the devices' do.
POSE_SECONDS = 0.5
#: The Giant Meat and the Sandbag: each step of the art (event_food_1..3,
#: event_train_1..3) and how long it stays. The Sandbag is punched three
#: times, (start, end) of each punch; the Meat eaten throughout.
FOOD_STEPS = (1.5, 2.0, 2.0)
TRAIN_STEPS = (1.5, 1.25, 2.0)
TRAIN_HITS = ((0.5, 0.75), (1.25, 1.5), (2.0, 2.75))
#: A Feed item eaten in place (the Apple, the Medicine...): it falls in three
#: places (each one's start), is bitten at each EAT_BITES, the Digimon
#: cheers from EAT_CHEER; EAT_SECONDS in all.
FALL_STEPS = (0.0, 0.27, 0.5)
EAT_BITES = (1.0, 2.0)
EAT_CHEER = 3.0
EAT_SECONDS = 3.5
#: An item with an event_drop art (the Timer: Clockmon) comes down in its
#: Digimon's place, a dot at a time, stays, then the Digimon cheers: CHEER
#: gives each pose's start.
DESCEND_SECONDS = 2.13
DESCEND_DOTS = 16
DROP_HOLD_SECONDS = 2.0
CHEER = ((0.0, "idle"), (0.5, "happy"), (1.13, "idle"), (1.63, "happy"), (2.27, "idle"),
         (2.77, "happy"))
CHEER_SECONDS = 3.37
#: An item with an event_hit art (the Bomb): it flies in, explodes in its
#: Digimon's place, then what is left stays (event_after_<sprite>, if drawn).
FLIGHT_SECONDS = 2.05
HIT_SECONDS = 2.0
AFTER_SECONDS = 3.0
#: Azulongmon: its halves still, then the screens dark, where it shows lit
#: three times, rising (EGG_RISES), each after a dark pause; then the
#: Digimon come up from below as the Special Digitama comes down, in
#: EGG_ARRIVE_STEPS, and they cheer beside it.
EGG_HALVES = 2.0
EGG_DARK = 0.5
EGG_LIT = 1.0
EGG_RISES = (0.0, 0.6, 1.0)
EGG_ARRIVE = 2.0
EGG_ARRIVE_STEPS = 4
EGG_CHEER = 5.0
#: An Event with no outcome (no device draws one)
NOTHING_SECONDS = 2.0


def _frames(seconds):
    """*seconds* in frames at the current frame rate (a setting)."""
    return max(1, int(round(seconds * constants.FRAME_RATE)))


def _egg_dark_seconds():
    return EGG_DARK + len(EGG_RISES) * (EGG_LIT + EGG_DARK)


def _feed_seconds(kind):
    """How long one pet's part of a Random Feed lasts: *kind* "drop", "hit"
    or "eat"."""
    if kind == "drop":
        return DESCEND_SECONDS + DROP_HOLD_SECONDS + CHEER_SECONDS
    if kind == "hit":
        return FLIGHT_SECONDS + HIT_SECONDS + AFTER_SECONDS
    return EAT_SECONDS


def _show_seconds(outcome, kinds=()):
    """The outcome's animation; a Feed's is its longest part (*kinds*)."""
    if outcome == "fill_hunger":
        return sum(FOOD_STEPS)
    if outcome == "fill_strength":
        return sum(TRAIN_STEPS)
    if outcome == "item":
        return max([_feed_seconds(kind) for kind in kinds] or [EAT_SECONDS])
    if outcome == "egg":
        return EGG_HALVES + _egg_dark_seconds() + EGG_ARRIVE + EGG_CHEER
    return NOTHING_SECONDS


def _show_frames(outcome, kinds=()):
    return _frames(_show_seconds(outcome, kinds))


def _at(starts, seconds):
    """The index of the last of *starts* at or before *seconds*."""
    index = 0
    for number, start in enumerate(starts):
        if seconds >= start:
            index = number
    return index


def _step_at(lengths, seconds):
    """(index, seconds into it) of the step of *lengths* playing at *seconds*."""
    start = 0.0
    for index, length in enumerate(lengths):
        if seconds < start + length or index == len(lengths) - 1:
            return index, seconds - start
        start += length
    return 0, seconds

#: The stage, in base pixels: the two sides face each other over the
#: outcome, their halves standing for the two devices' screens. The front
#: row's feet are on GROUND; more rows stand behind it, up to STAGE_TOP.
PANEL_X, PANEL_W = 10, 220
PANEL_TOP, PANEL_BOTTOM = 31, 151
STAGE_TOP = 31
GROUND = 147
#: The plate round the LCD, the result's plate and AGAIN (1x)
STAGE_PLATE = (6, 27, 228, 128)
RESULT_PLATE = (6, 160, 150, 60)
AGAIN_RECT = (162, 180, 72)
ROW_STEP = 52
PET_BOX = 48
LEFT_X, RIGHT_X, MIDDLE_X = 48, 192, 120
#: Where each side's Feed item and Special Digitama land, beside its pet.
SPOT_X = (96, 144)
#: The centre of each device's half of the panel.
HALF_X = (65, 175)
#: The LCD the art is drawn on (training.ic_minigame.LCD_COLOUR), and the
#: Twin's screen when Azulongmon darkens it.
LCD_COLOUR = (224, 243, 237)
LCD_DARK = (24, 30, 29)
#: The buttons of the screen that picks who links.
BUTTON_W, BUTTON_H = 75, 20


def _load(path):
    try:
        if path and os.path.exists(path):
            return image_load(path).convert_alpha()
    except Exception as error:
        runtime_globals.game_console.log(f"[EventView] Could not load {path}: {error}")
    return None


def _strip(surface, frames):
    """A horizontal strip cut into *frames* equal frames."""
    if surface is None:
        return []
    width = surface.get_width() // frames
    return [surface.subsurface((i * width, 0, width, surface.get_height())) for i in range(frames)]


def _black_only(surface):
    """Whether every visible pixel is black (dot art, unlit on a dark LCD)."""
    w, h = surface.get_size()
    for y in range(h):
        for x in range(w):
            r, g, b, a = surface.get_at((x, y))
            if a and (r or g or b):
                return False
    return True


def _lit(surface):
    """*surface*'s black dots in the LCD colour, for the darkened screen."""
    lit = surface.copy()
    lit.fill(LCD_COLOUR + (0,), special_flags=pygame.BLEND_RGBA_ADD)
    return lit


def _step(frames, elapsed, length):
    """The frame of *frames* played once over *length* (*elapsed* in the same
    unit: frames or seconds)."""
    if length <= 0:
        return frames[-1]
    return frames[min(len(frames) - 1, int(max(0, elapsed) * len(frames) / length))]


class EventCommunicationView:
    TITLE = "EVENT"
    HAS_BACK = True

    def __init__(self, scene, change_view_callback, module_name=None, link=None, start_with=None):
        self.scene = scene
        self.ui_manager = scene.ui_manager
        self.change_view = change_view_callback
        self.module_name = module_name
        self.module = get_module(module_name) if module_name else None

        self.pets = events.candidates(game_globals.pet_list, self.module)
        #: A link with a real Twin to play: (pet, result, Twin is an L).
        self.link = link
        self.mode = events.SERIAL if link else events.mode(game_globals.pet_list, self.module)
        self.selected = []
        self.phase = "select"
        self.timer = 0
        self.result = None
        self.group = []
        self.left, self.right = [], []

        self.versus_display = None
        self.pet_selector = None
        self.info_label = None
        self.start_button = None
        self.again_button = None
        self.big_label = None
        #: The result's lines (events.describe), written on their plate
        self.result_labels = []
        self._plates = None
        self._plate_key = None

        self._props = {}
        self._art = {}
        self._scaled = {}
        self._dark_art = set()
        if link:
            self._setup_link(*link)
        else:
            self._setup_ui()
            # From the LINK tab's EVENT screen (link_event_view, UI rework
            # 3.0): the group is chosen there; the Event plays at once
            if start_with:
                self.group = [pet for pet in start_with if pet in self.pets]
                self._run()

    # ------------------------------------------------------------------ setup

    @property
    def back_button(self):
        """The frame's BACK."""
        return self.scene.back_button

    def _eligible(self):
        return [i for i, pet in enumerate(self.pets) if events.block_reason(pet) is None]

    def _setup_ui(self):
        size = BASE_RESOLUTION
        self.versus_display = VersusDisplay((size - 160) // 2, 40, 160, 80)
        self.ui_manager.add_component(self.versus_display)

        buttons_y = 130
        self.start_button = Button((size - BUTTON_W) // 2, buttons_y, BUTTON_W, BUTTON_H + 5,
                                   "START", self._on_start, enabled=False)
        self.ui_manager.add_component(self.start_button)

        self.pet_selector = PetSelector(10, buttons_y + BUTTON_H + 10, size - 20, 50)
        self.pet_selector.set_pets(self.pets)
        enabled = self._eligible()
        self.pet_selector.set_enabled_pets(enabled)
        serial = self.mode == events.SERIAL
        # Every pet that can link takes part locally; with an adapter the
        # player picks the one that links.
        self.pet_selector.set_interactive(serial)
        self.pet_selector.activation_callback = self._on_pet_activated
        self.ui_manager.add_component(self.pet_selector)

        self.info_label = Label(size // 2, 216, "", center=True)
        self.ui_manager.add_component(self.info_label)

        for index in (enabled[:1] if serial else enabled):
            self._toggle(index, silent=True)
        self.ui_manager.set_focused_component(
            self.start_button if self.start_button.enabled else self.pet_selector)
        for pet in self.pets:
            reason = events.block_reason(pet)
            if reason:
                runtime_globals.game_console.log(f"[EventView] {pet.name} cannot link: {reason}")

    def _setup_link(self, pet, result, twin_is_l):
        """A link with a real Twin, done in the DCom view: play it."""
        self.group = [pet]
        self.left, self.right = [pet], []
        self.result = result
        self._load_props()
        self._partner = self._device_picture(twin_is_l)
        self.phase, self.timer = "ok", 0
        if not self._art.get("event_ok"):
            self.big_label = Label(BASE_RESOLUTION // 2, 70, "OK!", is_title=True, center=True)
            self.ui_manager.add_component(self.big_label)

    def _toggle(self, index, silent=False):
        serial = self.mode == events.SERIAL
        if index in self.selected:
            if not serial:
                return False
            self.selected.remove(index)
            sound = "cancel"
        else:
            if serial:
                self.selected = []
            self.selected.append(index)
            sound = "menu"
        if not silent:
            runtime_globals.game_sound.play(sound)
        self.versus_display.clear_all_slots()
        chosen = [self.pets[i] for i in self.selected]
        if serial:
            if chosen:
                self.versus_display.set_pet_slot(0, chosen[0])
            self.info_label.set_text("Link with a real device")
        else:
            left, right = events.sides(chosen, self.module)
            for slot, side in enumerate((left, right)):
                if side:
                    self.versus_display.set_pet_slot(slot, side[0])
            self.info_label.set_text(f"{len(chosen)} Digimon link" if len(chosen) > 2 else "")
        self.pet_selector.selected_pets = self.selected[:]
        self.pet_selector.needs_redraw = True
        self.start_button.set_enabled(len(self.selected) == 1 if serial else len(self.selected) >= 2)
        return True

    def _on_pet_activated(self):
        index = self.pet_selector.get_activation_cell()
        if 0 <= index < len(self.pets) and index in self.pet_selector.enabled_pets:
            return self._toggle(index)
        return False

    def _remove(self, *components):
        for component in components:
            if component is not None and component in self.ui_manager.components:
                self.ui_manager.remove_component(component)
        # The static UI is cached as one surface; removing a component does
        # not rebuild it, so the "OK!" stayed on screen (as scene_login does).
        self.ui_manager.master_ui_dirty = True

    # ---------------------------------------------------------------- the event

    def _on_start(self):
        chosen = [self.pets[i] for i in self.selected]
        if self.mode == events.SERIAL:
            self._open_link(chosen[0] if chosen else None)
            return
        if len(chosen) < 2:
            runtime_globals.game_sound.play("cancel")
            return
        self.group = chosen
        self._run()

    def _open_link(self, pet):
        """The pet links with a real Twin through the adapter."""
        reason = events.link_reason(pet, self.module)
        if reason:
            runtime_globals.game_console.log(f"[EventView] {reason}")
            runtime_globals.game_sound.play("cancel")
            return
        runtime_globals.game_sound.play("menu")
        self.change_view("event_link", selected_pets=[pet], event_module=self.module_name)

    def _run(self):
        reason = events.group_reason(self.group, self.module)
        if reason:
            runtime_globals.game_console.log(f"[EventView] {reason}")
            runtime_globals.game_sound.play("cancel")
            return
        runtime_globals.game_sound.play("menu")
        self.result = events.run(self.group, self.module, log=runtime_globals.game_console.log)
        self.left, self.right = events.sides(self.group, self.module)
        self._remove(self.versus_display, self.pet_selector, self.info_label, self.start_button,
                     self.again_button, self.big_label)
        self.again_button = None
        self.big_label = None
        self.result_labels = []
        self._load_props()
        if not self._art.get("event_access"):
            self.big_label = Label(BASE_RESOLUTION // 2, 70, "ACCESS", is_title=True, center=True)
            self.ui_manager.add_component(self.big_label)
        self.phase = "access"
        self.timer = 0

    def _again_enabled(self):
        if self.link:
            return events.link_reason(self.group[0], self.module) is None
        return events.group_reason(self.group, self.module) is None

    def _show_result(self):
        self.phase = "result"
        self._remove(self.big_label)
        self.big_label = None
        runtime_globals.game_sound.play("happy" if self.result and self.result.outcome != "nothing"
                                        else "menu")
        self.result_labels = events.describe(self.result, self.group)
        x, y, width = AGAIN_RECT
        self.again_button = FrameButton(x, y, width, "AGAIN", callback=self._on_again)
        self.again_button.centered = True
        self.again_button.label_role = "icon"
        self.again_button.description = "Link them once more"
        self.again_button.set_enabled(self._again_enabled())
        self.ui_manager.add_component(self.again_button)
        self.ui_manager.set_focused_component(
            self.again_button if self.again_button.enabled else self.back_button)

    def _on_again(self):
        if self.phase != "result":
            return
        if self.link:
            self._open_link(self.group[0])
        else:
            self._run()

    def on_back(self):
        """The frame's BACK: to the EVENT screen (link_event_view), where it
        is chosen. The Event has already happened, so leaving loses nothing."""
        self.change_view("event", module_name=self.module_name)
        return True

    # ------------------------------------------------------------------ art

    def _load_props(self):
        """The pictures the outcomes need, loaded once per view."""
        if self._props:
            return
        for name in ("event_access", "event_ok", "event_food", "event_train", "event_special_egg"):
            self._art[name] = self._named_frames(name)
        self._props["meat"] = _strip(_load(os.path.join("assets", "items", "vitamin_anim.png")), 4)
        self._props["bag"] = [s for s in (_load(os.path.join("assets", "minigames", "common", "bag1.png")),
                                          _load(os.path.join("assets", "minigames", "common", "bag2.png"))) if s]
        self._props["gift"] = _load(os.path.join("assets", "pet", "gift.png"))
        if not self._art["event_special_egg"]:
            self._props["dragon"] = self._monster_frame("Azulongmon")
        self._props["eggs"] = {}
        for egg in (self.module.get_monsters_by_stage(0) if self.module else []) or []:
            if egg.get("special_key"):
                self._props["eggs"][egg.get("version")] = self._monster_frame(egg["name"])

    def _named_frames(self, name):
        """The module's ``animations/<name>_1..5.png`` in order, or
        ``<name>.png`` alone; [] when it has neither."""
        if not self.module:
            return []
        folder = os.path.join(self.module.folder_path, "animations")
        frames = []
        for number in range(1, 6):
            picture = _load(os.path.join(folder, f"{name}_{number}.png"))
            if picture is None:
                break
            frames.append(picture)
        if not frames:
            single = _load(os.path.join(folder, f"{name}.png"))
            frames = [single] if single else []
        for picture in frames:
            if _black_only(picture):
                self._dark_art.add(picture)
        return frames

    @property
    def lcd(self):
        """Whether the module brought its own art (drawn on the LCD)."""
        return any(self._art.values())

    def _monster_frame(self, name):
        try:
            from utils.sprite_utils import load_pet_sprites
            sprites = load_pet_sprites(
                name, self.module.folder_path, getattr(self.module, "name_format", "$_dmc"),
                primary_sprite_format=getattr(self.module, "primary_sprite_format", "Color"),
                secondary_sprite_format=getattr(self.module, "secondary_sprite_format", "HD"))
            return sprites.get(0) if sprites else None
        except Exception as error:
            runtime_globals.game_console.log(f"[EventView] No sprite for {name}: {error}")
            return None

    def _device_picture(self, is_l):
        """The real Twin, as its device: devices.json's L or R picture."""
        from battle.dcom.twin_event import is_l as device_is_l
        for device in getattr(self.module, "devices", None) or []:
            if device_is_l(self.module, device.get("device_version")) == bool(is_l):
                sprite = device.get("sprite") or device.get("name")
                picture = _load(os.path.join(self.module.folder_path, "devices", f"{sprite}.png"))
                if picture is not None:
                    return picture
        return None

    def _feed(self, name):
        """A Feed item's pictures: {"icon", "eat" (frames), "drop", "hit",
        "after"} and its "kind": "drop" (it comes down in the Digimon's
        place), "hit" (it explodes there) or "eat" (eaten in place)."""
        key = ("item", name)
        if key not in self._props:
            feed = {"icon": None, "eat": [], "drop": [], "hit": [], "after": []}
            from utils.inventory_utils import get_item_by_name
            item = get_item_by_name(self.module_name, name) if name else None
            sprite = os.path.splitext(item.sprite_name)[0] if item is not None and item.sprite_name else ""
            if sprite:
                folder = os.path.join(self.module.folder_path, "items")
                feed["icon"] = _load(os.path.join(folder, sprite + ".png"))
                feed["eat"] = _strip(_load(os.path.join(folder, sprite + "_anim.png")), 4)
                feed["drop"] = self._named_frames(f"event_drop_{sprite}")
                feed["hit"] = self._named_frames(f"event_hit_{sprite}")
                feed["after"] = self._named_frames(f"event_after_{sprite}")
            feed["icon"] = feed["icon"] or self._props.get("gift")
            feed["kind"] = "drop" if feed["drop"] else ("hit" if feed["hit"] else "eat")
            self._props[key] = feed
        return self._props[key]

    def _feed_kinds(self):
        """The kind of each pet's part of this Feed."""
        if not self.result or self.result.outcome != "item":
            return ()
        return tuple(self._feed(self._item_of(pet))["kind"] for pet in self.group)

    def _show_seconds(self):
        outcome = self.result.outcome if self.result else "nothing"
        return _show_seconds(outcome, self._feed_kinds())

    def timeline(self):
        """The outcome's steps, seconds from its start: a list of rows, each
        [(name, start, end)] (a Feed: a row a kind of part). Read by the Event
        viewer (utilities/TWIN/event_viewer.py); the drawing keeps the same
        constants."""
        outcome = self.result.outcome if self.result else "nothing"
        if outcome in ("fill_hunger", "fill_strength"):
            lengths = FOOD_STEPS if outcome == "fill_hunger" else TRAIN_STEPS
            row, start = [], 0.0
            for number, length in enumerate(lengths, 1):
                row.append((f"step {number}", start, start + length))
                start += length
            rows = [row]
            if outcome == "fill_strength":
                rows.append([("punch", a, b) for a, b in TRAIN_HITS])
            return rows
        if outcome == "item":
            rows = []
            for name in dict.fromkeys(self._item_of(pet) for pet in self.group):
                kind = self._feed(name)["kind"]
                if kind == "drop":
                    a, b = DESCEND_SECONDS, DESCEND_SECONDS + DROP_HOLD_SECONDS
                    rows.append([(f"{name}: comes down", 0.0, a), ("stays", a, b),
                                 ("cheer", b, b + CHEER_SECONDS)])
                elif kind == "hit":
                    a, b = FLIGHT_SECONDS, FLIGHT_SECONDS + HIT_SECONDS
                    rows.append([(f"{name}: flies in", 0.0, a), ("explodes", a, b),
                                 ("after", b, b + AFTER_SECONDS)])
                else:
                    rows.append([(f"{name}: falls", 0.0, FALL_STEPS[-1]), ("lies", FALL_STEPS[-1], EAT_BITES[0]),
                                 ("eaten", EAT_BITES[0], EAT_CHEER), ("cheer", EAT_CHEER, EAT_SECONDS)])
            return rows
        if outcome == "egg":
            dark = EGG_HALVES + _egg_dark_seconds()
            row = [("halves", 0.0, EGG_HALVES)]
            start = EGG_HALVES + EGG_DARK
            for number in range(len(EGG_RISES)):
                row.append((f"lit {number + 1}", start, start + EGG_LIT))
                start += EGG_LIT + EGG_DARK
            row += [("arrive", dark, dark + EGG_ARRIVE), ("cheer", dark + EGG_ARRIVE, dark + EGG_ARRIVE + EGG_CHEER)]
            return [row]
        return [[("idle", 0.0, NOTHING_SECONDS)]]

    def _special_egg(self, pet):
        """The Special Digitama of *pet*'s device (TWIN: L 3, R 4)."""
        eggs = self._props.get("eggs") or {}
        device = events.device_version(pet, self.module)
        for version, picture in eggs.items():
            if picture is not None and events.device_for_version(self.module, version) == device:
                return picture
        return next((p for p in eggs.values() if p is not None), None)

    def _item_of(self, pet):
        if not self.result:
            return ""
        for member, item in zip(self.group, self.result.items):
            if member is pet:
                return item
        return ""

    # --------------------------------------------------------------- layout

    def _rows(self):
        return max(1, len(self.left), len(self.right))

    def _row_step(self):
        rows = self._rows()
        if rows <= 1:
            return ROW_STEP
        return min(ROW_STEP, (GROUND - PET_BOX - STAGE_TOP - 4) // (rows - 1))

    def _ground(self, row):
        """Row *row*'s feet: 0 the front."""
        return GROUND - row * self._row_step()

    def _panel(self):
        """The LCD's (x, y, w, h) in base pixels."""
        return PANEL_X, PANEL_TOP, PANEL_W, PANEL_BOTTOM - PANEL_TOP

    def _panel_rect(self):
        x, y, w, h = self._panel()
        sx, sy = self.ui_manager.scale_position(x, y)
        scale = self.ui_manager.ui_scale
        return pygame.Rect(int(sx), int(sy), w * scale, h * scale)

    def _falling(self, row, progress):
        """A falling picture's feet: from the panel's top (out of sight on
        the LCD) down to row *row*'s ground."""
        top = self._panel()[1]
        return int(top + (self._ground(row) - top) * progress)

    def _members(self):
        """(pet, side 0/1, row) for every pet on the stage, back rows first."""
        members = []
        for side, pets in enumerate((self.left, self.right)):
            for row, pet in enumerate(pets):
                members.append((pet, side, row))
        return sorted(members, key=lambda m: -m[2])

    # --------------------------------------------------------------- drawing

    def _fitted(self, picture, box, flip=False, lit=False):
        """*picture* at screen scale: art at its own pixels (3 a dot), a
        larger one fitted into *box* base pixels. Cached: the Pi redraws
        every frame."""
        key = (picture, box, flip, lit)
        cached = self._scaled.get(key)
        if cached is None:
            scale = self.ui_manager.ui_scale
            w, h = picture.get_size()
            fit = min(scale, box * scale / w, box * scale / h) if box else scale
            if fit >= 1:
                fit = int(fit)          # whole pixels for dot art
            size = (max(1, int(w * fit)), max(1, int(h * fit)))
            cached = pygame.transform.scale(picture, size)
            if flip:
                cached = pygame.transform.flip(cached, True, False)
            if lit:
                cached = _lit(cached)
            self._scaled[key] = cached
        return cached

    def _blit(self, surface, picture, center, box=None, flip=False, lit=False, bottom=False):
        """*picture* centred on *center* (base pixels); with *bottom*, its
        feet on that point instead."""
        if picture is None:
            return
        picture = self._fitted(picture, box, flip, lit)
        x, y = self.ui_manager.scale_position(*center)
        w, h = picture.get_size()
        blit_with_cache(surface, picture, (int(x) - w // 2, int(y) - (h if bottom else h // 2)))

    def _draw_panel(self, surface, dark=False):
        pygame.draw.rect(surface, LCD_DARK if dark else LCD_COLOUR, self._panel_rect(),
                         border_radius=3 * self.ui_manager.ui_scale)

    def _pet_frame(self, pet, frame, facing_right):
        try:
            if facing_right:
                return pet.get_right_sprite(frame)
            return pet.get_sprite(frame)
        except Exception:
            return None

    def _draw_pet(self, surface, pet, side, row, frame):
        x = LEFT_X if side == 0 else RIGHT_X
        self._blit(surface, self._pet_frame(pet, frame, side == 0), (x, self._ground(row)),
                   PET_BOX, bottom=True)

    def _draw_partner(self, surface):
        """The real Twin, opposite the pet, when the Event was a link."""
        if self.link and getattr(self, "_partner", None) is not None:
            self._blit(surface, self._partner, (RIGHT_X, self._ground(0)), PET_BOX, bottom=True)

    def _draw_everyone(self, surface, frame, skip=()):
        for pet, side, row in self._members():
            if pet not in skip:
                self._draw_pet(surface, pet, side, row, frame)
        self._draw_partner(surface)

    def _draw_plates(self, surface):
        """The stage's and the result's plates: what the result says, or how
        far the Event is. Composed at 1x, only when that changes."""
        total = _frames(ACCESS_SECONDS) + _frames(OK_SECONDS) + _frames(self._show_seconds())
        done = {"access": 0, "ok": _frames(ACCESS_SECONDS),
                "show": _frames(ACCESS_SECONDS) + _frames(OK_SECONDS)}.get(self.phase, total) + (
            self.timer if self.phase != "result" else 0)
        step = min(8, done * 8 // max(1, total))
        key = (self.phase == "result", step, tuple(self.result_labels))
        if key != self._plate_key:
            self._plate_key = key
            P = kit.palette(self.ui_manager)
            canvas = pygame.Surface((BASE_RESOLUTION, RESULT_PLATE[1] + RESULT_PLATE[3]), pygame.SRCALPHA)
            kit.plate(canvas, STAGE_PLATE, P)
            result = kit.plate(canvas, RESULT_PLATE, P)
            if self.phase == "result":
                lines = self.result_labels
                pitch = min(14, (result.h - 8) // max(1, len(lines)))
                y = result.y + (result.h - pitch * len(lines)) // 2 + 2
                for number, line in enumerate(lines):
                    kit.T(canvas, line, result.x + 8, y + number * pitch, P["title"] if number == 0 else P["text"],
                          maxw=result.w - 14)
            else:
                kit.segments(canvas, result.x + 10, result.centery - 2, result.w - 20, 4, 8, step, P, P["title"])
            self._plates = rle_accelerate(pixel_art.upscale(canvas, max(1, int(self.ui_manager.ui_scale))))
        x, y = self.ui_manager.scale_position(0, 0)
        surface.blit(self._plates, (int(x), int(y)))

    @staticmethod
    def _pose(name, seconds):
        """The pet frame of pose *name* at *seconds*: the two frames of a pose
        alternate every POSE_SECONDS, as the devices' do; "happy" and "still"
        hold one."""
        beat = int(seconds / POSE_SECONDS) % 2
        if name == "eat":
            return PetFrame.EAT1.value if beat == 0 else PetFrame.EAT2.value
        if name == "hit":
            return PetFrame.ATK1.value
        if name == "happy":
            return PetFrame.HAPPY.value
        if name == "still":
            return PetFrame.IDLE1.value
        return PetFrame.IDLE1.value if beat == 0 else PetFrame.IDLE2.value

    def draw(self, surface):
        if self.phase == "select" or not self.group:
            return
        self._draw_plates(surface)
        if self.phase in ("access", "ok"):
            screen = self._art.get("event_access" if self.phase == "access" else "event_ok")
            if screen:
                self._draw_panel(surface)
                x, y, w, h = self._panel()
                for half in HALF_X:
                    self._blit(surface, screen[0], (half, y + h // 2))
            return
        outcome = self.result.outcome if self.result else "nothing"
        if self.phase == "result":
            if self.lcd:
                self._draw_panel(surface)
            self._draw_everyone(surface, self._pose("happy", 0))
            return

        seconds = self.timer / constants.FRAME_RATE
        clip = surface.get_clip()
        if self.lcd:
            # What falls in comes from above the LCD's edge.
            surface.set_clip(self._panel_rect())
        try:
            self._draw_show(surface, outcome, seconds)
        finally:
            surface.set_clip(clip)

    def _draw_show(self, surface, outcome, seconds):
        if outcome == "egg":
            self._draw_egg(surface, seconds)
            return
        if self.lcd:
            self._draw_panel(surface)
        if outcome in ("fill_hunger", "fill_strength"):
            self._draw_fill(surface, outcome, seconds)
        elif outcome == "item":
            hidden, poses = [], {}
            for pet, side, row in self._members():
                pose = self._draw_feed(surface, pet, side, row, seconds)
                poses[id(pet)] = pose
                if pose is None:
                    hidden.append(pet)
            for pet, side, row in self._members():
                if pet not in hidden:
                    self._draw_pet(surface, pet, side, row, poses[id(pet)])
            self._draw_partner(surface)
        else:
            self._draw_everyone(surface, self._pose("idle", seconds))

    def _draw_fill(self, surface, outcome, seconds):
        """The Giant Meat or the Sandbag between the two sides, a step of its
        art at a time; the Meat is eaten throughout, the Sandbag punched three
        times. At the last step one side has gone, the other cheers beside
        what is left (the devices: one screen keeps both, the other shows only
        the edge; which one keeps them varies: the left side here)."""
        hunger = outcome == "fill_hunger"
        lengths = FOOD_STEPS if hunger else TRAIN_STEPS
        index, _ = _step_at(lengths, seconds)
        last = index == len(lengths) - 1
        art = self._art.get("event_food" if hunger else "event_train")
        for row in range(self._rows() - 1, -1, -1):
            ground = self._ground(row)
            if art:
                picture = art[min(index, len(art) - 1)] if len(art) == len(lengths) else \
                    _step(art, seconds, sum(lengths))
                self._blit(surface, picture, (MIDDLE_X, ground), bottom=True)
            elif hunger and self._props.get("meat"):
                meat = self._props["meat"]
                self._blit(surface, meat[min(len(meat) - 1, index * len(meat) // len(lengths))],
                           (MIDDLE_X, ground - 24), 40)
            elif not hunger and self._props.get("bag"):
                bags = self._props["bag"]
                punched = any(a <= seconds < b for a, b in TRAIN_HITS)
                self._blit(surface, bags[1 if punched and len(bags) > 1 else 0], (MIDDLE_X, ground - 24), 48)
        if last:
            pose = self._pose("happy", seconds)
            for pet, side, row in self._members():
                if side == 0:
                    self._draw_pet(surface, pet, side, row, pose)
            return
        if hunger:
            pose = self._pose("eat", seconds)
        else:
            pose = self._pose("hit" if any(a <= seconds < b for a, b in TRAIN_HITS) else "still", seconds)
        self._draw_everyone(surface, pose)

    def _draw_feed(self, surface, pet, side, row, seconds):
        """One pet's part of a Random Feed, by its item's kind; returns the
        pet's frame, None when the pet is not shown (Clockmon or the explosion
        in its place). A part over before the others leaves the pet idle (its
        device is back at the menu)."""
        feed = self._feed(self._item_of(pet))
        kind = feed["kind"]
        ground = self._ground(row)
        spot = (SPOT_X[side], ground)
        if seconds >= _feed_seconds(kind):
            return self._pose("idle", seconds)
        if kind == "drop":
            # Clockmon comes down in the Digimon's place a dot at a time,
            # stays, then the Digimon cheers.
            if seconds < DESCEND_SECONDS + DROP_HOLD_SECONDS:
                steps = int(min(seconds, DESCEND_SECONDS) / DESCEND_SECONDS * DESCEND_DOTS)
                self._blit(surface, feed["drop"][0], (HALF_X[side], self._falling(row, steps / DESCEND_DOTS)),
                           PET_BOX, bottom=True)
                return None
            cheer = seconds - DESCEND_SECONDS - DROP_HOLD_SECONDS
            return self._pose(CHEER[_at([start for start, _ in CHEER], cheer)][1], cheer)
        if kind == "hit":
            # The Bomb flies in, explodes in the Digimon's place, then what is
            # left stays.
            if seconds < FLIGHT_SECONDS:
                self._blit(surface, feed["icon"], (spot[0], self._falling(row, seconds / FLIGHT_SECONDS)),
                           PET_BOX, bottom=True)
                return self._pose("idle", seconds)
            if seconds < FLIGHT_SECONDS + HIT_SECONDS:
                picture = _step(feed["hit"], seconds - FLIGHT_SECONDS, HIT_SECONDS)
                self._blit(surface, picture, (HALF_X[side], ground), bottom=True)
                return None
            if feed["after"]:
                self._blit(surface, feed["after"][0], (HALF_X[side], ground), bottom=True)
            return None
        # Eaten in place: it falls in three places, is bitten, the Digimon cheers.
        place = _at(FALL_STEPS, seconds)
        y = self._falling(row, (place + 1) / len(FALL_STEPS))
        if seconds < EAT_BITES[0]:
            self._blit(surface, feed["icon"], (spot[0], y), PET_BOX, bottom=True)
            return self._pose("still", seconds)
        if feed["eat"]:
            bites = [0.0] + list(EAT_BITES) + [(EAT_BITES[-1] + EAT_SECONDS) / 2]
            picture = feed["eat"][min(len(feed["eat"]) - 1, _at(bites, seconds))]
            self._blit(surface, picture, spot, PET_BOX, bottom=True)
        elif seconds < EAT_BITES[-1]:
            self._blit(surface, feed["icon"], spot, PET_BOX, bottom=True)
        return self._pose("happy" if seconds >= EAT_CHEER else "eat", seconds)

    def _draw_egg(self, surface, seconds):
        """Azulongmon: its halves still on the two screens; the screens dark,
        where it shows lit three times, rising; then the Digimon come up from
        below as the Special Digitama comes down between them, and cheer."""
        dragon = self._art.get("event_special_egg")
        x, y, w, h = self._panel()
        middle = y + h // 2
        dark_end = EGG_HALVES + _egg_dark_seconds()
        if seconds < dark_end:
            if dragon:
                width = sum(piece.get_width() for piece in dragon)
                height = max(piece.get_height() for piece in dragon)
                if seconds < EGG_HALVES:
                    self._draw_panel(surface)
                    self._draw_dragon(surface, dragon, MIDDLE_X - width // 2, middle)
                    return
                self._draw_panel(surface, dark=True)
                into = seconds - EGG_HALVES - EGG_DARK
                if into >= 0:
                    number, within = divmod(into, EGG_LIT + EGG_DARK)
                    if within < EGG_LIT and number < len(EGG_RISES):
                        # From the middle up to its last rows at the top edge
                        top = y - height // 2 + 9
                        centre = middle - EGG_RISES[int(number)] * (middle - top)
                        self._draw_dragon(surface, dragon, MIDDLE_X - width // 2, centre, dark=True)
                return
            # No art: the monster flies over a darkened stage.
            if self.lcd:
                self._draw_panel(surface)
            shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            shade.fill((0, 0, 40, min(200, int(seconds * 60))))
            surface.blit(shade, (0, 0))
            across = 280 - 360 * seconds / dark_end
            self._blit(surface, self._props.get("dragon"), (across, 80), 96)
            self._draw_everyone(surface, self._pose("idle", seconds))
            return
        if self.lcd:
            self._draw_panel(surface)
        into = seconds - dark_end
        arrived = min(EGG_ARRIVE_STEPS, int(into / (EGG_ARRIVE / EGG_ARRIVE_STEPS)))
        away = 1.0 - arrived / EGG_ARRIVE_STEPS
        pose = self._pose("idle" if into < EGG_ARRIVE else ("happy" if int(into / POSE_SECONDS) % 2 else "still"),
                          into)
        first = self.left[0] if self.left else (self.group[0] if self.group else None)
        for row in range(self._rows() - 1, -1, -1):
            ground = self._ground(row)
            top = self._panel()[1]
            egg_y = int(ground - away * (ground - top + PET_BOX))
            self._blit(surface, self._special_egg(first) if first else None, (MIDDLE_X, egg_y),
                       PET_BOX, bottom=True)
        for pet, side, row in self._members():
            x_pet = LEFT_X if side == 0 else RIGHT_X
            self._blit(surface, self._pet_frame(pet, pose, side == 0),
                       (x_pet, int(self._ground(row) + away * PET_BOX)), PET_BOX, bottom=True)
        self._draw_partner(surface)

    def _draw_dragon(self, surface, pieces, left, middle, dark=False):
        """Azulongmon's pieces side by side from *left* (base pixels; art is
        drawn at its own pixels); black dots are lit on the dark screen."""
        x = int(left)
        for piece in pieces:
            self._blit(surface, piece, (x + piece.get_width() // 2, middle),
                       lit=dark and piece in self._dark_art)
            x += piece.get_width()

    # ------------------------------------------------------------- view hooks

    def _bar_words(self):
        if self.phase == "access":
            return "Linking..."
        if self.phase == "ok":
            return "OK!"
        if self.phase == "show":
            lines = events.describe(self.result, self.group)
            return lines[0] if lines else ""
        if self.phase == "result":
            return " ".join(self.result_labels)
        return "Choose who links"

    def update(self):
        self.scene.set_description(self._bar_words())
        if self.phase in ("select", "result"):
            return
        self.timer += 1
        if self.phase == "access" and self.timer >= _frames(ACCESS_SECONDS):
            self.phase, self.timer = "ok", 0
            if self.big_label:
                self.big_label.set_text("OK!")
            runtime_globals.game_sound.play("menu")
        elif self.phase == "ok" and self.timer >= _frames(OK_SECONDS):
            self.phase, self.timer = "show", 0
            self._remove(self.big_label)
            self.big_label = None
        elif self.phase == "show":
            if self.timer >= _frames(self._show_seconds()):
                self._show_result()

    def cleanup(self):
        self._remove(self.versus_display, self.pet_selector, self.info_label, self.start_button,
                     self.again_button, self.big_label)

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, _ = event
        if event_type == "B":
            # On the picking and result screens B is the frame's BACK
            return self.phase not in ("select", "result")
        if event_type == "A" and self.phase in ("access", "ok", "show"):
            # A skips to the result: the Event has already happened.
            self._show_result()
            return True
        return False
