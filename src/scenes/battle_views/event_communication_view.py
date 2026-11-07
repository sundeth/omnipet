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

A Feed item is the module's ``items/<sprite>.png``, eaten through its
``_anim`` strip when it has one. With any of the module's art the stage is
an LCD panel (the colour of the iC minigames'), dark while Azulongmon
crosses it as the Twin's screens are; black-dot art is lit there. Without
it: the meat is the Vitamin's strip, the Sandbag the bag, an item without a
picture the gift box, Azulongmon its monster sprite.
"""
import os

import pygame

from core import game_globals, runtime_globals
import core.constants as constants
from models.animation import PetFrame
from ui.components.background import Background
from ui.components.button import Button
from ui.components.label import Label
from ui.components.pet_selector import PetSelector
from ui.components.title_scene import TitleScene
from ui.components.versus_display import VersusDisplay
from ui.ui_constants import BASE_RESOLUTION
from utils import event_communication as events
from utils.asset_utils import image_load
from utils.module_utils import get_module
from utils.pygame_utils import blit_with_cache

#: Phase lengths in seconds (the device's: ACCESS ~3 s, OK! ~1 s, Meat and
#: Sandbag ~4.5 s, a Feed 5-7, Azulongmon ~13; shortened here).
ACCESS_SECONDS = 1.5
OK_SECONDS = 0.8
SHOW_SECONDS = {"item": 5.0, "egg": 7.5}
DEFAULT_SHOW_SECONDS = 4.0
#: A Feed: the item comes down, then is eaten (or its hit frames play).
DROP_SECONDS = 1.2
EAT_SECONDS = 2.4
HIT_SECONDS = 2.0


def _frames(seconds):
    """*seconds* in frames at the current frame rate (a setting)."""
    return max(1, int(seconds * constants.FRAME_RATE))


def _show_frames(outcome):
    return _frames(SHOW_SECONDS.get(outcome, DEFAULT_SHOW_SECONDS))

#: The stage, in base pixels: the two sides face each other over the
#: outcome, their halves standing for the two devices' screens. The front
#: row's feet are on GROUND; more rows stand behind it, up to STAGE_TOP.
PANEL_X, PANEL_W = 12, 216
PANEL_TOP, PANEL_BOTTOM = 70, 150    # one row
STAGE_TOP = 34
GROUND = 144
ROW_STEP = 52
PET_BOX = 48
LEFT_X, RIGHT_X, MIDDLE_X = 48, 192, 120
#: Where each side's Feed item and Special Digitama land, beside its pet.
SPOT_X = (96, 144)
#: The centre of each device's half of the panel.
HALF_X = (66, 174)
#: The LCD the art is drawn on (training.ic_minigame.LCD_COLOUR), and the
#: Twin's screen when Azulongmon darkens it.
LCD_COLOUR = (224, 243, 237)
LCD_DARK = (24, 30, 29)
#: Result lines and the buttons under them.
RESULT_Y = 162
BUTTON_W, BUTTON_H, BUTTON_Y = 75, 20, 220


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
    """The frame of *frames* played once over *length* frames."""
    return frames[min(len(frames) - 1, max(0, elapsed) * len(frames) // max(1, length))]


class EventCommunicationView:
    def __init__(self, ui_manager, change_view_callback, module_name=None, link=None):
        self.ui_manager = ui_manager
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

        self.background = None
        self.title_scene = None
        self.versus_display = None
        self.pet_selector = None
        self.info_label = None
        self.start_button = None
        self.back_button = None
        self.again_button = None
        self.big_label = None
        self.result_labels = []

        self._props = {}
        self._art = {}
        self._scaled = {}
        self._dark_art = set()
        if link:
            self._setup_link(*link)
        else:
            self._setup_ui()

    # ------------------------------------------------------------------ setup

    def _setup_frame(self):
        size = BASE_RESOLUTION
        self.background = Background(size, size)
        self.background.set_regions([(0, size, "black")])
        self.ui_manager.add_component(self.background)
        self.title_scene = TitleScene(0, 9, "EVENT")
        self.ui_manager.add_component(self.title_scene)

    def _eligible(self):
        return [i for i, pet in enumerate(self.pets) if events.block_reason(pet) is None]

    def _setup_ui(self):
        size = BASE_RESOLUTION
        self._setup_frame()
        self.versus_display = VersusDisplay((size - 160) // 2, 40, 160, 80)
        self.ui_manager.add_component(self.versus_display)

        buttons_y = 130
        gap = 10
        left = (size - 2 * BUTTON_W - gap) // 2
        self.back_button = Button(left, buttons_y, BUTTON_W, BUTTON_H + 5, "BACK", self._on_back)
        self.start_button = Button(left + BUTTON_W + gap, buttons_y, BUTTON_W, BUTTON_H + 5,
                                   "START", self._on_start, enabled=False)
        self.ui_manager.add_component(self.back_button)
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
        self._setup_frame()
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
                     self.back_button, self.again_button, self.big_label, *self.result_labels)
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
        lines = events.describe(self.result, self.group)
        # Up to six lines or so (a Feed of several, a sickness, a Burpmon)
        # above the buttons.
        step = 14 if len(lines) <= 3 else max(8, (BUTTON_Y - 4 - RESULT_Y) // len(lines))
        for line_no, line in enumerate(lines):
            label = Label(BASE_RESOLUTION // 2, RESULT_Y + line_no * step, line, center=True)
            self.result_labels.append(label)
            self.ui_manager.add_component(label)
        gap = 10
        left = (BASE_RESOLUTION - 2 * BUTTON_W - gap) // 2
        self.again_button = Button(left, BUTTON_Y, BUTTON_W, BUTTON_H, "AGAIN", self._on_again,
                                   enabled=self._again_enabled())
        self.back_button = Button(left + BUTTON_W + gap, BUTTON_Y, BUTTON_W, BUTTON_H,
                                  "BACK", self._on_back)
        self.ui_manager.add_component(self.again_button)
        self.ui_manager.add_component(self.back_button)
        self.ui_manager.set_focused_component(
            self.again_button if self.again_button.enabled else self.back_button)

    def _on_again(self):
        if self.phase != "result":
            return
        if self.link:
            self._open_link(self.group[0])
        else:
            self._run()

    def _on_back(self):
        runtime_globals.game_sound.play("cancel")
        self.change_view("specials", module_name=self.module_name)

    # ------------------------------------------------------------------ art

    def _load_props(self):
        """The pictures the outcomes need, loaded once per view."""
        if self._props:
            return
        for name in ("event_access", "event_ok", "event_food", "event_train", "event_special_egg"):
            self._art[name] = self._named_frames(name)
        self._props["meat"] = _strip(_load(os.path.join("assets", "items", "Vitamin_anim.png")), 4)
        self._props["bag"] = [s for s in (_load(os.path.join("assets", "Bag1.png")),
                                          _load(os.path.join("assets", "Bag2.png"))) if s]
        self._props["gift"] = _load(os.path.join("assets", "Gift.png"))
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
        """A Feed item's pictures: {"icon", "eat" (frames), "drop", "hit"}."""
        key = ("item", name)
        if key not in self._props:
            feed = {"icon": None, "eat": [], "drop": [], "hit": []}
            from utils.inventory_utils import get_item_by_name
            item = get_item_by_name(self.module_name, name) if name else None
            sprite = os.path.splitext(item.sprite_name)[0] if item is not None and item.sprite_name else ""
            if sprite:
                folder = os.path.join(self.module.folder_path, "items")
                feed["icon"] = _load(os.path.join(folder, sprite + ".png"))
                feed["eat"] = _strip(_load(os.path.join(folder, sprite + "_anim.png")), 4)
                feed["drop"] = self._named_frames(f"event_drop_{sprite}")
                feed["hit"] = self._named_frames(f"event_hit_{sprite}")
            feed["icon"] = feed["icon"] or self._props.get("gift")
            self._props[key] = feed
        return self._props[key]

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
        top = min(PANEL_TOP, self._ground(self._rows() - 1) - PET_BOX - 6)
        return PANEL_X, top, PANEL_W, PANEL_BOTTOM - top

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

    def draw(self, surface):
        if self.phase == "select" or not self.group:
            return
        if self.phase in ("access", "ok"):
            screen = self._art.get("event_access" if self.phase == "access" else "event_ok")
            if screen:
                self._draw_panel(surface)
                x, y, w, h = self._panel()
                for half in HALF_X:
                    self._blit(surface, screen[0], (half, y + h // 2))
            return
        outcome = self.result.outcome if self.result else "nothing"
        t = self.timer if self.phase == "show" else 10 ** 6
        beat = (t // _frames(0.25)) % 2
        frames = {
            "idle": PetFrame.IDLE1.value if beat == 0 else PetFrame.IDLE2.value,
            "happy": PetFrame.HAPPY.value if beat == 0 else PetFrame.IDLE1.value,
            "eat": PetFrame.EAT1.value if beat == 0 else PetFrame.EAT2.value,
            "hit": PetFrame.ATK1.value if beat == 0 else PetFrame.ATK2.value,
        }

        if self.phase == "result":
            if self.lcd:
                self._draw_panel(surface)
            self._draw_everyone(surface, frames["happy"])
            return

        clip = surface.get_clip()
        if self.lcd:
            # What falls in comes from above the LCD's edge.
            surface.set_clip(self._panel_rect())
        try:
            self._draw_show(surface, outcome, t, _show_frames(outcome), beat, frames)
        finally:
            surface.set_clip(clip)

    def _draw_show(self, surface, outcome, t, show, beat, frames):
        if outcome == "egg":
            self._draw_egg(surface, t, show, frames)
            return
        if self.lcd:
            self._draw_panel(surface)
        rows = range(self._rows() - 1, -1, -1)
        if outcome in ("fill_hunger", "fill_strength"):
            art = self._art.get("event_food" if outcome == "fill_hunger" else "event_train")
            for row in rows:
                ground = self._ground(row)
                if art:
                    self._blit(surface, _step(art, t, show), (MIDDLE_X, ground), bottom=True)
                elif outcome == "fill_hunger" and self._props.get("meat"):
                    self._blit(surface, _step(self._props["meat"], t, show),
                               (MIDDLE_X, ground - 24), 40)
                elif outcome == "fill_strength" and self._props.get("bag"):
                    bags = self._props["bag"]
                    self._blit(surface, bags[beat % len(bags)], (MIDDLE_X, ground - 24), 48)
            self._draw_everyone(surface, frames["eat" if outcome == "fill_hunger" else "hit"])
        elif outcome == "item":
            hidden = []
            poses = {}
            for pet, side, row in self._members():
                pose, shown = self._draw_feed(surface, pet, side, row, t, beat, frames)
                poses[id(pet)] = pose
                if not shown:
                    hidden.append(pet)
            for pet, side, row in self._members():
                if pet not in hidden:
                    self._draw_pet(surface, pet, side, row, poses[id(pet)])
            self._draw_partner(surface)
        else:
            self._draw_everyone(surface, frames["idle"])

    def _draw_feed(self, surface, pet, side, row, t, beat, frames):
        """One pet's part of a Random Feed; returns its frame and whether it
        shows (an explosion hides it)."""
        feed = self._feed(self._item_of(pet))
        drop_length = _frames(DROP_SECONDS)
        spot = (SPOT_X[side], self._ground(row))
        if feed["drop"]:
            # It comes down and stays (Clockmon), in its own steps.
            y = self._falling(row, min(1.0, t / drop_length))
            self._blit(surface, feed["drop"][beat % len(feed["drop"])], (spot[0], y),
                       PET_BOX, bottom=True)
            return (frames["happy"] if t >= drop_length else frames["idle"]), True
        if t < drop_length:
            self._blit(surface, feed["icon"], (spot[0], self._falling(row, t / drop_length)),
                       PET_BOX, bottom=True)
            return frames["idle"], True
        landed = t - drop_length
        if feed["hit"]:
            if landed < _frames(HIT_SECONDS):
                picture = _step(feed["hit"], landed, _frames(HIT_SECONDS))
                self._blit(surface, picture, (HALF_X[side], self._ground(row)), bottom=True)
                return frames["idle"], False
            return frames["happy"], True
        if landed < _frames(EAT_SECONDS):
            picture = (_step(feed["eat"], landed, _frames(EAT_SECONDS)) if feed["eat"]
                       else feed["icon"])
            self._blit(surface, picture, spot, PET_BOX, bottom=True)
            return frames["eat"], True
        return frames["happy"], True

    def _draw_egg(self, surface, t, show, frames):
        """Azulongmon over both screens, the screens dark while it crosses,
        then a Special Digitama beside each pet."""
        dragon = self._art.get("event_special_egg")
        third = max(1, show // 3)
        x, y, w, h = self._panel()
        middle = y + h // 2
        if dragon:
            width = sum(piece.get_width() for piece in dragon)
            if t < third:
                # Its pieces still, one on each device's screen.
                self._draw_panel(surface)
                self._draw_dragon(surface, dragon, MIDDLE_X - width // 2, middle)
                return
            if t < 2 * third:
                # The screens go dark and it crosses them.
                self._draw_panel(surface, dark=True)
                travel = (t - third) / third
                left = x + w - (w + width) * travel
                self._draw_dragon(surface, dragon, left, middle, dark=True)
                return
            self._draw_panel(surface)
        elif t < show // 2:
            shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            shade.fill((0, 0, 40, min(200, t * 12)))
            surface.blit(shade, (0, 0))
            across = 280 - (360 * t) // max(1, show // 2)
            self._blit(surface, self._props.get("dragon"), (across, 80), 96)
            self._draw_everyone(surface, frames["idle"])
            return
        start = 2 * third if dragon else show // 2
        drop = min(1.0, (t - start) / _frames(1.0))
        for pet, side, row in self._members():
            self._blit(surface, self._special_egg(pet), (SPOT_X[side], self._falling(row, drop)),
                       PET_BOX, bottom=True)
        self._draw_everyone(surface, frames["happy"] if drop >= 1 else frames["idle"])

    def _draw_dragon(self, surface, pieces, left, middle, dark=False):
        """Azulongmon's pieces side by side from *left* (base pixels; art is
        drawn at its own pixels); black dots are lit on the dark screen."""
        x = int(left)
        for piece in pieces:
            self._blit(surface, piece, (x + piece.get_width() // 2, middle),
                       lit=dark and piece in self._dark_art)
            x += piece.get_width()

    # ------------------------------------------------------------- view hooks

    def update(self):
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
            outcome = self.result.outcome if self.result else "nothing"
            if self.timer >= _show_frames(outcome):
                self._show_result()

    def cleanup(self):
        self._remove(self.background, self.title_scene, self.versus_display, self.pet_selector,
                     self.info_label, self.start_button, self.back_button, self.again_button,
                     self.big_label, *self.result_labels)

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return
        event_type, _ = event
        if event_type == "B":
            if self.phase in ("select", "result"):
                self._on_back()
            return True
        if event_type == "A" and self.phase in ("access", "ok", "show"):
            # A skips to the result: the Event has already happened.
            self._show_result()
            return True
