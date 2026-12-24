"""
Party Strip - the reworked scenes' Digimon strip (UI rework 3.0): a
PetSelector along the bottom of the content (the inventory's, the
training's), the party at 2x in hexagons with a selection-mode cell, wired to
the game's shared selection:

    ALL   no hand selection, NEED off: every Digimon takes part
    ONLY  no hand selection, NEED on (the scene's own strategy, 1:
          utils.pet_utils.scene_strategy; each scene keeps its own): only
          those that need it
    SEL   runtime_globals.selected_pets, chosen by hand (shared with the main
          screen, so a selection made there opens as SEL)

A or a tap on a Digimon leaves it out or takes it back: the mode becomes SEL,
starting from the Digimon that were lit (everyone in ALL, those taking part
in ONLY). The mode cell or SELECT switches ALL and ONLY (from SEL: ALL), the
cells reacting one after another from the mode cell's end. At least one
Digimon stays chosen; a lone Digimon has no mode cell and stays chosen.

What a scene brings (one strip, no copy of this logic per scene):
    takers(chosen)  who of *chosen* takes part now (an item's takers, the
                    Digimon that can train); they are lit, the rest dimmed
    hearts(pet)     the heart fill under a Digimon, or None (optional)
    heart_art(pet)  its module's own pictures of that meter, or None for
                    hearts (optional; utils.art_overrides.meter_art)
    meter(pet)      instead of hearts, what goes under a Digimon: ("hearts",
                    fill), ("gauge", 0..1) or ("badge", picture), or None
    pose(pet)       frames a Digimon plays instead of its idle ones, or None
    theme(pet)      a theme name to draw its cell in, or None (optional)
    note(pet)       the description bar's line for a focused Digimon that is
                    hatched, alive and chosen (optional); the strip says the
                    rest itself, with *verb* ("take items", "train")
    mode_notes      the bar's line for each mode while the mode cell has focus

The scene adds ``strip.selector`` to its UI manager, calls ``start()`` once
built, ``update()`` every frame (the bar's line, and a refresh when a Digimon
falls asleep, evolves...) and ``switch_mode()`` for SELECT. ``paused`` keeps
the strip as the scene left it (the inventory's choosing of one Digimon).
"""
import os

from core import game_globals, runtime_globals
from ui.components.pet_selector import PetSelector
from utils import pet_formats
from utils.pet_utils import get_selected_pets, scene_strategy, set_scene_strategy

#: Where the strip stands (1x): five pets and the mode cell fit; more scroll.
RECT = (4, 182, 232, 42)
#: Frames between the cells' reactions when the mode changes
STAGGER = 3
#: How often (frames) the strip checks whether the party changed on its own
CHECK_EVERY = 6


#: The food that buys back a cost a Digimon cannot pay (assets/items): the
#: badge under it (training's cost, battle's)
COST_ITEMS = {"Hunger": "protein.png", "DP": "vitamin.png"}
_cost_icons = {}


def cost_icon(cost):
    """The food a cost ("Hunger", "DP") asks for, at its own pixels (the
    default Food and Vitamin are 8 px art: as tall as the hearts), or None."""
    if cost not in _cost_icons:
        icon = None
        if cost in COST_ITEMS:
            try:
                from ui import pixel_art
                from utils.asset_utils import image_load
                art = image_load(os.path.join("assets", "items", COST_ITEMS[cost])).convert_alpha()
                small = pixel_art.native_pixels(art, tolerance=0.01)
                bounds = small.get_bounding_rect(min_alpha=1)
                icon = small.subsurface(bounds).copy() if bounds.width else None
            except Exception:
                icon = None
        _cost_icons[cost] = icon
    return _cost_icons[cost]


def chosen_pets():
    """The Digimon a scene acts on: the hand selection, or every one."""
    return get_selected_pets()


def living_pets():
    """The party's hatched, living Digimon."""
    return [p for p in game_globals.pet_list if p.state != "dead" and p.stage > 0]


def selection_mode(scene):
    """"sel" while Digimon are chosen by hand, else "only" with *scene*'s
    NEED strategy, else "all". A single Digimon is always "all"."""
    if len(living_pets()) <= 1:
        return "all"
    get_selected_pets()                      # drops a stale selection
    if runtime_globals.selected_pets:
        return "sel"
    return "only" if scene_strategy(scene) != 0 else "all"


def _has(pets, pet):
    return any(pet is p for p in pets)


class PartyStrip:
    def __init__(self, takers, hearts=None, theme=None, note=None, mode_notes=None,
                 verb="take part", rect=RECT, meter=None, pose=None, scene="training", need=True,
                 heart_art=None):
        #: The scene whose ALL / NEED strategy the strip shows and sets
        self.scene = scene
        #: Whether the scene has the NEED mode (ONLY); a battle has not
        self.need = need
        self.takers = takers
        self.hearts = hearts
        self.heart_art = heart_art
        self.meter = meter
        self.pose = pose
        self.theme = theme
        self.note = note
        self.mode_notes = dict(mode_notes or {})
        self.verb = verb
        #: True: refresh() and the mode cell leave the strip alone.
        self.paused = False
        #: Called after every refresh (the inventory's rows dim with it).
        self.on_refresh = None
        self._tick = 0
        self._seen = None

        selector = PetSelector(*rect)
        selector.pet_scale = 2
        selector.mode_cell = True
        selector.show_hearts_row = hearts is not None or meter is not None
        selector.animate = True
        # Its idle frames change twice a second per pet: drawn on its own,
        # each change would rebuild the scene's whole cached UI layer.
        selector.is_dynamic = True
        selector.mode_callback = self.switch_mode
        selector.set_pets(game_globals.pet_list)
        self.selector = selector
        self.arm()

    # ------------------------------------------------------------ setup
    def arm(self):
        """A or a tap on a Digimon leaves it out or takes it back."""
        selector = self.selector
        selector.set_interactive(True)
        selector.max_selection = None
        selector.activation_callback = self._activated
        selector.disabled_callback = self.toggle

    def start(self):
        """Show the party once the scene is built. A selection made elsewhere
        (the main screen) is the SEL mode, which never filters by NEED."""
        if self.mode() == "sel":
            set_scene_strategy(self.scene, 0)
        self.refresh()
        self.selector.settle()

    # ------------------------------------------------------------ state
    def mode(self):
        """This scene's mode: sel, only or all (selection_mode)."""
        return selection_mode(self.scene)

    def refresh(self, stagger=0, from_right=False):
        """Show the mode, who is left out, who takes part, the hearts and the
        cells' colours."""
        if self.paused:
            return
        party = game_globals.pet_list
        chosen = chosen_pets()
        takers = self.takers(chosen)
        selector = self.selector
        selector.set_mode(self.mode())
        selector.set_excluded_pets([i for i, pet in enumerate(party) if not _has(chosen, pet)],
                                   stagger=stagger, from_right=from_right)
        selector.set_enabled_pets([i for i, pet in enumerate(party) if _has(takers, pet)],
                                  stagger=stagger, from_right=from_right)
        if self.meter is not None:
            meters = {i: self.meter(pet) or (None, None) for i, pet in enumerate(party)}
            selector.set_hearts({i: m[1] for i, m in meters.items() if m[0] == "hearts"})
            selector.set_gauges({i: m[1] for i, m in meters.items() if m[0] == "gauge"})
            selector.set_badges({i: m[1] for i, m in meters.items() if m[0] == "badge"})
        elif self.hearts is not None:
            selector.set_hearts({i: self.hearts(pet) for i, pet in enumerate(party)},
                                {i: self.heart_art(pet) for i, pet in enumerate(party)} if self.heart_art else None)
        if self.pose is not None:
            selector.set_poses({i: self.pose(pet) for i, pet in enumerate(party)})
        if self.theme is not None:
            selector.set_cell_themes({i: self.theme(pet) for i, pet in enumerate(party)})
        self._seen = self._party_key(takers)
        if self.on_refresh:
            self.on_refresh()

    @staticmethod
    def _party_key(takers):
        # Asleep or dead, the stage and the form: what changes who takes part
        # or how a cell looks (not walking about).
        return (tuple((id(p), p.state in ("nap", "dead"), p.stage, p.name) for p in game_globals.pet_list),
                tuple(id(p) for p in takers))

    def _activated(self):
        self.toggle(self.selector.get_activation_cell())
        return True

    def toggle(self, cell):
        """Leave the Digimon at *cell* out, or take it back (SEL)."""
        party = game_globals.pet_list
        if not 0 <= cell < len(party):
            return
        pet = party[cell]
        living = living_pets()
        if pet.stage <= 0 or pet.state == "dead" or len(living) <= 1:
            runtime_globals.game_sound.play("cancel")
            self.selector.react(cell, "nope")
            return
        mode = self.mode()
        if mode == "sel":
            chosen = chosen_pets()
        elif mode == "only":
            chosen = self.takers(living)
        else:
            chosen = living
        if _has(chosen, pet):
            chosen = [c for c in chosen if c is not pet]
            if not chosen:
                runtime_globals.game_sound.play("cancel")
                self.selector.react(cell, "nope")
                return
        else:
            chosen = chosen + [pet]
        runtime_globals.selected_pets = [p for p in party if _has(chosen, p)]
        set_scene_strategy(self.scene, 0)
        runtime_globals.game_sound.play("menu")
        self.refresh()

    def switch_mode(self):
        """The mode cell (or SELECT): ALL and ONLY switch; from SEL the hand
        selection is dropped for ALL. Without ONLY (``need`` False: a battle
        has no "need"), the cell only brings SEL back to ALL."""
        if self.paused or len(living_pets()) <= 1:
            runtime_globals.game_sound.play("cancel")
            return
        mode = self.mode()
        if not self.need and mode != "sel":
            runtime_globals.game_sound.play("cancel")
            return
        runtime_globals.game_sound.play("menu")
        runtime_globals.selected_pets = []
        set_scene_strategy(self.scene, 1 if mode == "all" else 0)
        self.refresh(stagger=STAGGER, from_right=True)

    # ------------------------------------------------------------ each frame
    def pet_note(self, pet):
        """The bar's line for a focused Digimon."""
        name = pet.name
        if pet.state == "dead":
            return f"{name} cannot {self.verb}"
        if pet.stage <= 0:
            return f"{name} is still an egg"
        if not _has(chosen_pets(), pet):
            return f"{name} is left out"
        return self.note(pet) if self.note else name

    def update(self):
        """The bar's line for the focused cell; now and then a refresh when
        the party changed by itself (a Digimon fell asleep, evolved)."""
        selector = self.selector
        if selector.pets:
            if selector.focused_cell == selector.mode_index:
                # {one}/{many}: Digimon, Tamagotchi, DinoKun or pets (utils.pet_formats)
                selector.description = pet_formats.worded(self.mode_notes.get(selector.mode, ""), selector.pets)
            elif 0 <= selector.focused_cell < len(selector.pets):
                selector.description = self.pet_note(selector.pets[selector.focused_cell])
        self._tick += 1
        if not self.paused and self._tick % CHECK_EVERY == 0:
            if self._party_key(self.takers(chosen_pets())) != self._seen:
                self.refresh()
