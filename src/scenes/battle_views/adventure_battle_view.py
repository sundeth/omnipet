"""
AdventureBattleView - the adventure battle encounter: its loop (the
encounter's update, draw and input) and the moments between rounds where the
player chooses ('feeding', 'battle_items', 'retire_check').

Only the base of AdventureFightView (adventure_fight_view.py, the Battle
scene's "adventure_battle"), which draws those choices as its prompts. The
1.0 Menu lists this view drew itself were removed on 2026-11-24 (the UI
audit: the fight view overrode every one of them); the hooks below are what
the fight view fills in.

Battle items (utils.battle_items) are offered before the battle starts, when
the player has any of the module's, and again before every round where the
module uses them every round (the Digivice iC's coliseum).
"""
import pygame
from ui.ui_manager import UIManager
from core import runtime_globals
from battle.battle_encounter import BattleEncounter
from utils import battle_items
from utils.pet_utils import get_battle_targets

#: The encounter's phases where the player chooses (the subclass's prompts)
_MENU_PHASES = ("feeding", "battle_items", "retire_check")


class AdventureBattleView:
    """Adventure battle encounter view."""

    def __init__(self, ui_manager: UIManager, change_view_callback, module, area, round_num,
                 is_special_encounter=False, encounter_name=None, journey=None):
        self.ui_manager = ui_manager
        self.change_view = change_view_callback
        self.module = module
        self.area = area
        self.round_num = round_num
        self.is_special_encounter = is_special_encounter
        self.encounter_name = encounter_name
        #: The journey's id (models.journey), or None for the default.
        self.journey = journey

        self.battle_encounter = None
        #: The encounter's phase last seen (_sync_phase)
        self._tracked_phase: str = None

        if battle_items.offers_items_now(self.module, True, get_battle_targets()):
            self._open_pre_battle_items()
        else:
            self._start_battle()

    def _start_battle(self):
        """Start the adventure battle."""
        runtime_globals.game_console.log(
            f"[AdventureBattleView] Starting battle: {self.module.name} Area {self.area}, Round {self.round_num}"
        )
        self.battle_encounter = BattleEncounter(
            self.module.name,
            self.area,
            self.round_num,
            1,
            is_special_encounter=self.is_special_encounter,
            encounter_name=self.encounter_name,
            journey=self.journey,
        )
        # A battle wakes a sleeping pet in every mode, as training and versus
        # already did; check_disturbed_sleep does nothing to one awake.
        for pet in self.battle_encounter.pets_in_battle():
            pet.check_disturbed_sleep()
        runtime_globals.game_console.log("[AdventureBattleView] Battle encounter created")

    # ------------------------------------------------------------------
    # The choices: hooks the fight view fills with its prompts. Here
    # nothing is asked and the battle goes on.
    # ------------------------------------------------------------------

    def _item_rows(self, pets):
        return battle_items.battle_items(self.module, pets)

    def _open_pre_battle_items(self):
        """Before the first battle, when the module has items to offer."""
        self._start_battle()

    def _enter_feeding(self):
        self.battle_encounter.end_feeding_and_proceed()

    def _enter_battle_items(self):
        self.battle_encounter.end_battle_items_and_proceed()

    def _enter_retire_check(self):
        self.battle_encounter.do_continue_battle()

    def _close_menu(self):
        """The choice's phase is over."""

    # ------------------------------------------------------------------
    # Phase tracking
    # ------------------------------------------------------------------

    def _sync_phase(self):
        """Detect phase transitions and open/close the choices accordingly."""
        if not self.battle_encounter:
            return
        phase = self.battle_encounter.phase
        if phase == self._tracked_phase:
            return

        prev = self._tracked_phase
        self._tracked_phase = phase

        if prev in _MENU_PHASES:
            self._close_menu()

        if phase == "feeding":
            self._enter_feeding()
        elif phase == "battle_items":
            self._enter_battle_items()
        elif phase == "retire_check":
            self._enter_retire_check()

    # ------------------------------------------------------------------
    # View interface
    # ------------------------------------------------------------------

    def cleanup(self):
        self._close_menu()

    def update(self):
        if self.battle_encounter:
            self.battle_encounter.update()
            self._sync_phase()

    def draw(self, surface: pygame.Surface):
        if self.battle_encounter:
            self.battle_encounter.draw(surface)

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return
        if self.battle_encounter:
            self.battle_encounter.handle_event(event)
