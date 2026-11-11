"""
Scene Training (UI rework 3.0) - the training menu rebuilt on
scenes.base_scene.

Started 2026-11-07 beside the old scene_training.py (backed up under
utilities/backups/src/scenes/), which stays for the tutorial's
TutorialTraining until this one is finished; the game's "training" opens this
one. The minigames themselves, and their tables (TRAINING_MODES, BONUS_MODES,
the shop ids, order_training_modes), are the old scene's, unchanged.

The menu (owner, 2026-11-07: not a plain grid; the party's minigames first;
a loop; the iC's Bonus games among the others):

    header     TRAINING, LOOP (on: a finished training starts again instead
               of going back to the main screen; leaving one with B or its
               exit button returns to the menu as ever), EXIT
    grid       MinigameGrid (a Grid): eight minigame tiles a page, every one
               whole on screen; first the party's own (a gold star and their
               Digimon in the footer: the ones the party's modules battle
               with and, with an iC Digimon, the iC's games), then the rest
               alphabetically, last RANDOM; pips under the tiles for the
               pages; a tile with an icon strip (ui.minigame_icons) plays its
               animation while focused. A, a click or a tap starts a tile;
               arrows past the edge, L/R, a swipe or the wheel turn the page
               (owner, 2026-11-07: the wheel before it cut icons at the edges
               and cost too many presses)
    minigame   fills the screen; the frame's EXIT in the screen's top-right
               corner, every input mode, is B; A plays and B cancels in every
               minigame (training.Training.handle_input)
    strip      the Digimon strip (scenes.party_strip): the Digimon that would
               play the chosen minigame lit (the iC's games: iC Digimon only),
               under each its Strength hearts, or its Reliability gauge (the
               iC, Digimon World); a Digimon whose module charges training as
               a battle and that cannot pay shows the food it needs, blinking,
               plays its lose animation and is dimmed
    bar        the chosen minigame's description, or why it cannot be played

ONLY (the NEED selection) lights those with an empty Strength heart or
Reliability below its maximum (pet_utils.needs_training).
"""
import os

import pygame

from battle.ic_attacks import is_ic_native
from core import game_globals, runtime_globals
from core import constants
from models.animation import PetFrame
from scenes.base_scene import BaseScene
from scenes.party_strip import PartyStrip, chosen_pets, living_pets
from scenes.scene_training import (BONUS_MODES, TRAINING_GAMEPLAY_IDS, TRAINING_MODES, module_trains,
                                   order_training_modes)
from ui import pixel_art
from ui.components.frame_button import FrameButton
from ui.components.header_button import HeaderButton
from ui.components.minigame_grid import Card, MinigameGrid
from ui.minigame_icons import load_icon
from ui.scene_palette import scene_palette
from ui.ui_constants import TEXT_FONT
from utils.asset_utils import base_font, image_load
from utils.pet_utils import (field_limit_note, needs_training, over_field_limit, scene_strategy, stat_hearts,
                             training_cost_short, training_stat, training_targets)

#: What the description bar says of each minigame
CARD_TEXT = {
    "dummy": "Charge the bar, then break the training wall",
    "head": "Two of your Digimon charge at each other: time your press",
    "tag": "Stop the tag meter, charge the bar, then break the wall in turns",
    "classic_shuffle": "One of the Digital Monster's trainings, picked at random",
    "twin": "Mash to enter the command before each of three attacks",
    "count": "Shake to the colour that suits your Digimon's attribute",
    "count_classic": "Shake as many times as you can",
    "count_z": "Fill the meter up to your Digimon's target",
    "count_bar": "Press as fast as you can for five seconds",
    "rpm": "Press in a steady rhythm, at your Digimon's own pace",
    "excite": "Stop the Xai roll on red, then charge the bar",
    "punch": "Shake to throw punches",
    "mogera": "Counter Mogera's attacks, then charge and strike back",
    "building_smash": "iC: stop the cursor to smash the building, for Fight Money",
    "poop_dodge": "iC: dodge Sukamon's poop on the way to the goal",
    "shuffle": "iC: find Chuumon under the buckets",
    "digi_whack": "iC: stop the cursor, then whack the Digimon",
    "digi_mash": "iC: mash A as fast as you can",
    "gotcha": "iC: drop the trap on Chuumon",
    "random": "A training chosen for you",
}
#: The food that buys back a training's cost (assets/items)
COST_ITEMS = {"Hunger": "Protein.png", "DP": "Vitamin.png"}


class SceneTrainingNew(BaseScene):
    """The training menu on the reworked frame."""

    THEME = "GREEN"
    TITLE = "TRAINING"
    MOTIF = "hatch"
    HAS_BACK = False

    #: The minigame tiles (1x): four columns of three rows above the strip
    GRID_RECT = (4, 24, 232, 156)
    #: What the description bar says of each selection mode
    MODE_NOTES = {
        "all": "ALL: every Digimon trains",
        "only": "ONLY: the Digimon that need training train",
        "sel": "SEL: the Digimon you chose train",
    }
    #: LOOP (this session): a finished training starts again
    _loop = False

    def __init__(self) -> None:
        self.bonus_return = None
        self.strip = None
        self.pet_selector = None
        self.grid = None
        self.loop_button = None
        self.mode = None
        self.mode_key = None
        self.phase = "menu"
        self.training_exit_button = None
        self._hidden = []
        self._cost_icons = {}
        #: The scene's game_state name, to come back to when LOOP keeps it
        self._state = runtime_globals.game_state
        super().__init__()
        runtime_globals.game_console.log("[SceneTrainingNew] Training (UI rework) initialized.")

    # ------------------------------------------------------------ building
    def header_buttons(self):
        self.loop_button = FrameButton(0, 0, HeaderButton.WIDTH, "LOOP", icon="Icon_Loop",
                                       callback=self.toggle_loop)
        self.loop_button.description = "LOOP: a finished training starts again"
        self.loop_button.active = type(self)._loop
        return (self.loop_button,)

    def setup_content(self):
        # Opened from the Battle scene's Specials (the iC's Minigames): the
        # wheel opens on the iC's first game, and EXIT goes back there.
        opened_for_bonus = runtime_globals.scene_training_initial_view == "bonus"
        self.bonus_return = runtime_globals.training_bonus_return
        runtime_globals.scene_training_initial_view = None
        runtime_globals.training_bonus_return = None

        self.grid = MinigameGrid(*self.GRID_RECT)
        self.grid.on_change = self._on_card
        self.grid.on_start = self._on_start
        cards = self._cards()
        remembered = runtime_globals.training_focus
        index = next((i for i, c in enumerate(cards) if c.key == remembered), 0)
        if opened_for_bonus:
            index = next((i for i, c in enumerate(cards) if c.key in BONUS_MODES), index)
        self.grid.set_cards(cards, index)
        self.ui_manager.add_component(self.grid)

        self.strip = PartyStrip(takers=self._takers, meter=self._meter, pose=self._pose,
                                note=self._pet_note, mode_notes=self.MODE_NOTES, verb="train",
                                scene="training")
        self.strip.on_refresh = self._refresh_cards
        self.pet_selector = self.strip.selector
        self.ui_manager.add_component(self.pet_selector)
        self.strip.start()

    # ------------------------------------------------------------ the cards
    @staticmethod
    def owns_training_mode(key):
        """Dummy always; every minigame in Free Mode; else the bought ones."""
        if key == "dummy" or game_globals.is_free_mode():
            return True
        gameplay_id = TRAINING_GAMEPLAY_IDS.get(key)
        return bool(gameplay_id) and game_globals.purchases.owns_gameplay(gameplay_id)

    def _art(self, decorators, label, lit):
        """A card's art (MinigameGrid.ART square): its decorators' sprites in
        layers (lit: the _Highlight ones), or its label when they are not drawn."""
        layers = []
        for name in decorators:
            sprite = pixel_art.base_sprite(f"Training_{name}_Highlight" if lit else f"Training_{name}")
            if sprite is None and lit:
                sprite = pixel_art.base_sprite(f"Training_{name}")
            if sprite is None:
                layers = []
                break
            layers.append(sprite)
        size = MinigameGrid.ART
        out = pygame.Surface((size, size), pygame.SRCALPHA)
        if layers:
            for sprite in layers:
                out.blit(sprite, ((size - sprite.get_width()) // 2, (size - sprite.get_height()) // 2))
            return out
        palette = scene_palette(self.THEME, self.ui_manager.get_theme_colors())
        color = palette["highlight"] if lit else palette["title"]
        font = base_font(TEXT_FONT, 16)
        lines = [font.render(line, False, color) for line in (label or "?").split("\n")]
        top = (size - sum(pixel_art.ink_rect(t).height + 2 for t in lines)) // 2
        for text in lines:
            ink = pixel_art.ink_rect(text)
            out.blit(text, ((size - ink.width) // 2 - ink.x, top - ink.y))
            top += ink.height + 2
        return out

    def _random_art(self, lit):
        palette = scene_palette(self.THEME, self.ui_manager.get_theme_colors())
        color = palette["highlight"] if lit else palette["title"]
        size = MinigameGrid.ART
        out = pygame.Surface((size, size), pygame.SRCALPHA)
        mark = pixel_art.upscale(base_font(TEXT_FONT, 16).render("?", False, color), 3)
        ink = pixel_art.ink_rect(mark)
        out.blit(mark, ((size - ink.width) // 2 - ink.x, 6 - ink.y))
        word = base_font(TEXT_FONT, 16).render("RANDOM", False, color)
        ink = pixel_art.ink_rect(word)
        out.blit(word, ((size - ink.width) // 2 - ink.x, size - 4 - ink.height - ink.y))
        return out

    def _cards(self):
        """The tiles: the party's own minigames, the rest, RANDOM."""
        party = living_pets()
        modules = runtime_globals.game_modules
        owned = [key for key in TRAINING_MODES if self.owns_training_mode(key)]
        ordered = order_training_modes(owned, party, modules)

        def players(spec):
            return [pet for pet in party if module_trains(spec, pet.module, modules.get(pet.module))]

        cards, rest = [], []
        for key in ordered:
            spec = TRAINING_MODES[key]
            decorators = list(spec["decorators"]) + (["Xai_%d" % game_globals.xai] if key == "excite" else [])
            pets = players(spec)
            card = Card(key, spec["name"], self._art(decorators, spec.get("label"), False),
                        self._art(decorators, spec.get("label"), True), CARD_TEXT.get(key, ""),
                        featured=bool(pets), pets=pets)
            (cards if pets else rest).append(card)
        ic_party = [pet for pet in party if is_ic_native(pet)]
        if ic_party:
            # The iC's own games, beside its RPM: played by iC Digimon only.
            for key, spec in BONUS_MODES.items():
                if spec["cls"] is None:
                    continue
                cards.append(Card(key, spec["name"], self._art(spec["decorators"], spec.get("label"), False),
                                  self._art(spec["decorators"], spec.get("label"), True),
                                  CARD_TEXT.get(key, ""), featured=True, pets=ic_party))
        random_card = Card("random", "Random", self._random_art(False), self._random_art(True),
                           CARD_TEXT["random"])
        return [self._animate(card) for card in cards + rest + [random_card]]

    def _animate(self, card):
        """A minigame with an icon strip (ui.minigame_icons): its still icon,
        its lit still and the animation its tile plays under the cursor, in
        the minigame's own colours."""
        icon = load_icon(card.key)
        if icon is not None:
            card.art, card.art_lit, card.frames, card.frame_ms = icon
        return card

    @staticmethod
    def _spec(key):
        return TRAINING_MODES.get(key) or BONUS_MODES.get(key)

    def _current_key(self):
        card = self.grid.current() if self.grid else None
        return card.key if card else None

    def _takers(self, chosen, key=None):
        """Who of *chosen* would play minigame *key* (the chosen card's): the
        iC's games only iC Digimon."""
        key = key or self._current_key()
        targets = training_targets(chosen)
        if key in BONUS_MODES:
            targets = [pet for pet in targets if is_ic_native(pet)]
        return targets

    def _playable(self, key, targets=None):
        """Why minigame *key* cannot start with the chosen Digimon, or None."""
        if key == "random":
            if self._random_pool():
                return None
            if over_field_limit(training_targets(chosen_pets())):
                return field_limit_note("train")
            return "No training can start now"
        spec = self._spec(key)
        if spec is None or spec.get("cls") is None:
            return "Not playable yet"
        targets = self._takers(chosen_pets(), key) if targets is None else targets
        if not targets:
            return "No Digimon can play it now" if key in BONUS_MODES else "No Digimon can train now"
        if len(targets) < spec["min_targets"]:
            return f"Needs {spec['min_targets']} Digimon"
        if over_field_limit(targets):
            # One lane each on the screen: the player leaves some out on the
            # strip (A or a tap on a Digimon), which is the SEL selection.
            return field_limit_note("train")
        return None

    def _random_pool(self):
        return [c.key for c in (self.grid.cards if self.grid else [])
                if c.key != "random" and self._playable(c.key) is None]

    def _refresh_cards(self):
        """After the strip changes: which cards can start now."""
        if not self.grid:
            return
        for card in self.grid.cards:
            card.disabled = self._playable(card.key)
        self.grid.needs_redraw = True
        self._sync_description()

    def _sync_description(self):
        """The bar's own line (shown when no focus shows, as with touch): the
        middle card's description, or why it cannot start."""
        if self.grid:
            self.set_description(self.grid.description)

    def _on_card(self, card):
        runtime_globals.training_focus = card.key
        if self.strip:
            self.strip.refresh()
        self._sync_description()

    # ------------------------------------------------------------ the strip
    def _cost_icon(self, cost):
        """The food a cost asks for, at its own pixels (the default Food and
        Vitamin are 8 px art: as tall as the hearts)."""
        icon = self._cost_icons.get(cost)
        if icon is None and cost in COST_ITEMS:
            try:
                art = image_load(os.path.join("assets", "items", COST_ITEMS[cost])).convert_alpha()
                small = pixel_art.native_pixels(art, tolerance=0.01)
                bounds = small.get_bounding_rect(min_alpha=1)
                icon = small.subsurface(bounds).copy() if bounds.width else None
            except Exception:
                icon = None
            self._cost_icons[cost] = icon
        return icon

    def _meter(self, pet):
        if getattr(pet, "stage", 0) <= 0 or pet.state == "dead":
            return None
        cost = training_cost_short(pet)
        if cost:
            return ("badge", self._cost_icon(cost))
        stat = training_stat(pet)
        if stat == "strength":
            hearts = stat_hearts(pet, "strength")
            return ("hearts", hearts) if hearts else None
        if stat == "reliability":
            return ("gauge", (getattr(pet, "reliability", 0) or 0) / constants.RELIABILITY_MAX)
        return None

    @staticmethod
    def _pose(pet):
        """A Digimon that cannot pay for training plays its lose animation."""
        if getattr(pet, "stage", 0) > 0 and pet.state != "dead" and training_cost_short(pet):
            return [PetFrame.LOSE, PetFrame.ANGRY]
        return None

    def _pet_note(self, pet):
        """The bar's line for a focused Digimon that is hatched, alive and
        chosen."""
        name = pet.name
        cost = training_cost_short(pet)
        if cost:
            return f"{name} needs {'food' if cost == 'Hunger' else 'DP'} to train"
        key = self._current_key()
        if key in BONUS_MODES and not is_ic_native(pet):
            return f"Only iC Digimon play {self._spec(key)['name']}"
        if pet.can_train():
            if scene_strategy("training") != 0 and not needs_training(pet):
                return f"{name} does not need training"
            return f"{name} trains"
        if pet._is_blocked_by_sleep():
            return f"{name} is asleep"
        return f"{name} cannot train now"

    # ------------------------------------------------------------ LOOP
    def toggle_loop(self):
        type(self)._loop = not type(self)._loop
        self.loop_button.active = type(self)._loop
        self.loop_button.needs_redraw = True
        runtime_globals.game_sound.play("menu")

    # ------------------------------------------------------------ starting
    def _on_start(self, card):
        key = card.key
        if key == "random":
            import random
            pool = self._random_pool()
            if not pool:
                runtime_globals.game_sound.play("cancel")
                return
            key = random.choice(pool)
            self.grid.go_to(next(i for i, c in enumerate(self.grid.cards) if c.key == key))
        self.start_training(key)

    def select_training(self, key):
        """Turn the wheel to minigame *key* and start it (tests, the
        tutorial)."""
        if self.grid:
            index = next((i for i, c in enumerate(self.grid.cards) if c.key == key), None)
            if index is not None:
                self.grid.go_to(index)
        return self.start_training(key)

    def start_training(self, key):
        """Hand the screen to minigame *key* (the old scene's start)."""
        spec = self._spec(key)
        targets = self._takers(chosen_pets(), key)
        why = self._playable(key, targets)
        if why:
            runtime_globals.game_sound.play("cancel")
            self.set_description(why)
            return False
        self.mode_key = key
        self.phase = spec.get("phase", key)
        self._hide_menu()
        self.mode = spec["cls"](self.ui_manager)
        # The play's cost, where the module charges training as a battle
        self.mode.pay_training_costs()
        self._create_training_exit_button()
        runtime_globals.game_console.log(f"Starting {spec['name']} Training.")
        for pet in targets:
            pet.check_disturbed_sleep()
        # Entering a training moves the Godzilla devices' encounter rotation on.
        from utils.event_utils import advance_rotation
        advance_rotation(targets)
        return True

    def _hide_menu(self):
        """The menu out of the way of a minigame (and of the focus)."""
        self._hidden = [(c, c.focusable) for c in self.ui_manager.components if c.visible]
        for component, _focusable in self._hidden:
            component.visible = False
            component.focusable = False

    def _show_menu(self):
        for component, focusable in self._hidden:
            component.visible = True
            component.focusable = focusable
        self._hidden = []
        self.ui_manager.master_ui_dirty = True
        if self.grid:
            self.ui_manager.set_focused_component(self.grid)
        if self.strip:
            self.strip.refresh()

    def _training_done(self):
        """A minigame was left (B, the exit button): back to the menu."""
        self.mode = None
        self.phase = "menu"
        self._remove_training_exit_button()
        self._show_menu()

    def _check_finished(self):
        """A minigame that finished leaves for the main screen by itself
        (Training.leave_training changes the scene). With LOOP, and when the
        same minigame can start again, the scene stays and starts it again:
        the change is taken back before the game makes it."""
        mode = self.mode
        if mode is None or not getattr(mode, "_left", False):
            return False
        key = self.mode_key
        if not (type(self)._loop and key and runtime_globals.game_state_update
                and runtime_globals.game_state == "game"):
            return False
        self.mode = None
        self.phase = "menu"
        self._remove_training_exit_button()
        self._show_menu()
        if self._playable(key) is not None:
            return False                    # cannot go again: on to the main screen
        runtime_globals.game_state_update = False
        runtime_globals.game_state = self._state
        runtime_globals.game_console.log(f"[SceneTrainingNew] LOOP: {key} again")
        return self.start_training(key)

    def _create_training_exit_button(self):
        """A minigame's EXIT (B, Training.cancel): the frame's EXIT button, in
        the screen's top-right corner as the frame has it in the UI's square
        (a minigame fills the whole screen; owner, 2026-11-07). Shown in every
        input mode, pressed when B is."""
        if self.training_exit_button:
            return
        button = HeaderButton(0, 0, "exit", self._on_training_exit)
        self.ui_manager.add_component(button)
        scale = self.ui_manager.ui_scale
        # Placed on the screen by hand: set_screen_coordinates would drop the
        # 1x size the frame button is drawn from.
        button.use_screen_coordinates = True
        button.rect.topleft = (runtime_globals.SCREEN_WIDTH - (self.EDGE_MARGIN + HeaderButton.WIDTH) * scale, 0)
        self.training_exit_button = button

    def _press_exit(self):
        """B shows on the EXIT button as a press."""
        button = self.training_exit_button
        if button:
            button.clicked = True
            button.click_time = pygame.time.get_ticks()
            button.needs_redraw = True

    def _remove_training_exit_button(self):
        button = self.training_exit_button
        if button:
            # Through the manager, which keeps its focus index in range
            # (removed from its lists directly, the menu's focus could crash)
            self.ui_manager.remove_component(button)
            self.training_exit_button = None

    def _on_training_exit(self):
        """The minigame's EXIT: B (Training.cancel)."""
        if self.mode:
            self.mode.cancel()
            self._check_finished()

    def plays_own_input_sounds(self):
        """A running minigame reads presses as play (dispatch_input leaves it be)."""
        return self.mode is not None

    # ------------------------------------------------------------ loop
    def update(self):
        if self.mode:
            self.mode.update()
            if self.training_exit_button:
                self.training_exit_button.update()
            if self._check_finished():
                return
            if self.mode and getattr(self.mode, "phase", None) == "exit":
                self._training_done()
            return
        if self.strip:
            self.strip.update()
        super().update()

    def draw(self, surface: pygame.Surface):
        if self.mode:
            surface.fill((0, 0, 0))
            self.window_background.draw(surface)
            self.mode.draw(surface)
            if self.training_exit_button and self.mode.phase not in ("alert", "exit"):
                self.training_exit_button.draw(surface)
            return
        super().draw(surface)

    def handle_event(self, event) -> bool:
        if self.mode:
            phase = getattr(self.mode, "phase", None)
            if phase == "alert":
                return True             # READY is not skippable
            pointer = runtime_globals.INPUT_MODE in (runtime_globals.MOUSE_MODE, runtime_globals.TOUCH_MODE)
            event_type, data = event
            if (self.training_exit_button and pointer and event_type == "LCLICK" and data
                    and "pos" in data and self.training_exit_button.rect.collidepoint(data["pos"])):
                self._press_exit()
                self._on_training_exit()
                return True
            # A plays, B cancels, nothing else reaches the minigame or the
            # menu under it (Training.handle_input)
            if event_type == self.mode.CANCEL:
                self._press_exit()
            self.mode.handle_input(event)
            self._check_finished()
            return True
        if event[0] == "SELECT" and self.strip:
            self.strip.switch_mode()
            return True
        if event[0] in ("L", "R") and self.grid:
            # The shoulder buttons turn the page from anywhere.
            if not self.grid.turn_page(-1 if event[0] == "L" else 1):
                runtime_globals.game_sound.play("cancel")
            return True
        return super().handle_event(event)

    def on_exit(self):
        """EXIT: back to the Battle scene's Specials when it opened this
        scene, else to the main screen."""
        if self.bonus_return:
            runtime_globals.game_sound.play("cancel")
            runtime_globals.scene_battle_initial_view = self.bonus_return
            self.leave("battle")
            return
        super().on_exit()

    def on_leave(self):
        card = self.grid.current() if self.grid else None
        if card is not None and card.key != "random":
            runtime_globals.training_focus = card.key
