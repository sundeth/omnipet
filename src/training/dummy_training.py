#=====================================================================
# DummyTraining (the Ver.20th's Dummy: the strength bar and the wall)
#=====================================================================

import pygame

from core import runtime_globals
from training.dm20_wall import WallAttack
from training.training import Training
from ui.ui_manager import UIManager
from battle import combat_constants
from ui.minigames.dummy_charge import DummyCharge


class DummyTraining(WallAttack, Training):
    """
    The Dummy: the Ver.20th's training with one Digimon (owner, 2026-11-10:
    "we want to finally add the proper minigames to their respective
    owners"; until then it was a mix of the DMC's and the Ver.20th's, the
    first minigame the game ever had).

    READY, then the strength bar (ui.minigames.dummy_charge: fourteen
    presses, the device's seven arrows of two), then the device's attack
    (training.dm20_wall): the Digimon throws the first attack of the pattern
    the bar chose, and on the wall's screen all five come in and hit it. The
    pattern is the Ver.20th's own for that many presses, measured on the
    device (battle_utils.get_dm20_single_battle_attack_pattern). What is left
    of the wall is the result: standing (10 presses or fewer: a loss),
    broken (11-12: GOOD), rubble (13: GREAT, 14: EXCELLENT).
    """

    #: Its own READY and results: ours, the Dummy has no words on the device
    BANNERS = "dm20_oem"
    BACKDROP_PHASES = ("charge", "wait_attack", "attack_move", "impact", "result")

    def make_backdrop(self):
        """Its own background (training only): the DM20's Ver.1 background,
        its grassland, in pixels (training.dm20_dmgz_backdrops)."""
        stage = self.__dict__.get("_stage")
        if stage is None:
            from training.dm20_dmgz_backdrops import Grassland
            stage = self._stage = Grassland().prepare()
        return stage

    def __init__(self, ui_manager: UIManager) -> None:
        super().__init__(ui_manager)
        # Its background painted now, with the rest of the loading, not on
        # the play's first frame (a Pi takes a moment)
        self.make_backdrop()
        # Delegate charge/attack logic to the DummyCharge minigame
        self.minigame = DummyCharge(ui_manager)
        # expose commonly accessed fields for compatibility
        self.strength = self.minigame.strength
        self.bar_level = self.minigame.bar_level
        self.bar_timer = 0
        self.attack_phase = 1
        self.flash_frame = 0
        self.attack_positions = []

    def update_charge_phase(self):
        # Ensure minigame is updated and synced before checking phase
        self.minigame.update()
        self.strength = self.minigame.strength

        # Transition to wait_attack if hold time exceeded
        if pygame.time.get_ticks() - self.bar_timer > combat_constants.BAR_HOLD_TIME_MS:
            self.phase = "wait_attack"
            self.frame_counter = 0
            self.prepare_attacks()

    def check_victory(self):
        """Apply training results and return to game."""
        # sync strength from minigame
        self.strength = self.minigame.strength
        return self.strength > 10

    def check_and_award_trophies(self):
        """Award trophy if strength reaches maximum (14)"""
        self.strength = self.minigame.strength

        if self.strength == 14:
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Dummy training perfect score achieved! Trophy awarded.")

    def draw_charge(self, surface):
        self.minigame.draw(surface)
        self.draw_pets(surface)

    def handle_event(self, event):
        """The play's presses go to the bar (A and B: Training.handle_input)."""
        if self.phase == "charge":
            self.minigame.handle_event(event)

    def draw_result(self, surface):
        self.strength = self.minigame.strength

        if self.wall_outcome_showing():
            self.draw_wall_outcome(surface)
        else:
            # The banner of the grade the training pays: 10 or less is a
            # loss (BAD), 11-12 GOOD, 13 GREAT, 14 EXCELLENT. Played once (it
            # started again when it ended before the result did).
            if not getattr(self, "_banner_started", False):
                self._banner_started = True
                self.play_grade_banner(self.get_attack_count())
            if self.animated_sprite.is_animation_playing():
                self.animated_sprite.draw(surface)

            # Trophy notification on max (draw on top of animated sprite)
            if self.strength >= 14:
                self.draw_trophy_notification(surface)

    def prepare_attacks(self):
        """The Ver.20th's five attacks for the bar's presses, and the wall
        they leave for its grade (WallAttack.prepare_wall_attack)."""
        from battle.sim.battle_utils import get_dm20_single_battle_attack_pattern
        self.strength = self.minigame.strength
        self.prepare_wall_attack(get_dm20_single_battle_attack_pattern(self.strength),
                                 self.get_attack_count())

    def get_attack_count(self):
        """Returns the number of attacks based on strength."""
        self.strength = self.minigame.strength
        if self.strength <= 10:
            return 0
        elif self.strength < 13:
            return 1
        elif self.strength < 14:
            return 2
        else:
            return 3
