#=====================================================================
# HeadToHeadTraining (Reaction Timing and Coordination)
#=====================================================================

import random
import pygame

from core import runtime_globals
import core.constants as constants
from training.training import Training
from ui.ui_manager import UIManager
from ui.minigames.head_charge import HeadCharge
from utils.pet_utils import get_training_targets


class HeadToHeadTraining(Training):
    """
    Head-to-Head training mode where two pets face off based on player's timing.
    Now uses the HeadCharge minigame for cleaner separation of concerns.

    READY and the result are the DM20_OEM set (ours: Head to Head, like the
    Dummy, is an OEM minigame on the DM20 with no device screen), played
    through ``animated_sprite``: READY on the sound's beats (Training), the
    result as the score card (the heads, the strikes won VS lost) and then
    the banner of the grade paid with the score under it.
    """

    #: Its own READY and results: the Dummy's set
    BANNERS = "dm20_oem"
    BACKDROP_PHASES = ("charge", "wait_attack", "attack_move", "impact", "result")

    def make_backdrop(self):
        """Its own background (training only): the DM20's Ver.2 background,
        its desert, in pixels (training.dm20_dmgz_backdrops; owner,
        2026-11-10: the arena it had read as another module's)."""
        stage = self.__dict__.get("_stage")
        if stage is None:
            from training.dm20_dmgz_backdrops import Desert
            stage = self._stage = Desert().prepare()
        return stage
    #: The score card before the grade's banner (seconds)
    SCORE_SECONDS = 0.45

    def __init__(self, ui_manager: UIManager) -> None:
        super().__init__(ui_manager)
        # Its background painted now, with the rest of the loading, not on
        # the play's first frame (a Pi takes a moment)
        self.make_backdrop()
        self.left_pet = None
        self.right_pet = None
        self.head_charge = None
        self._banner_started = False

        self.select_pets()

        # Initialize the head charge minigame if we have pets, passing attack
        # sprites and the training's effects (its strikes' flashes and hits)
        self.head_charge = HeadCharge(ui_manager, self.left_pet, self.right_pet,
                                      self.get_attack_sprite(self.left_pet, self.left_pet.atk_main),
                                      self.get_attack_sprite(self.right_pet, self.right_pet.atk_main),
                                      fx=self.fx)

    def select_pets(self):
        """Select two pets for head-to-head combat"""
        candidates = get_training_targets()
        self.left_pet, self.right_pet = random.sample(candidates, 2)

    def update(self):
        """Update training state and minigame"""
        super().update()
        if self.phase != "alert":
            self.head_charge.update()

        # Check if minigame is complete. Only from the charge: after the result
        # the phase moves on to the currency screen, which this used to undo.
        if self.head_charge.is_complete() and self.phase == "charge":
            self.head_charge.release()
            self.phase = "result"
            self.frame_counter = 0

    def cancel(self):
        """B or EXIT (Training.cancel); leaving the strikes takes their
        on-screen arrows out of the scene."""
        super().cancel()
        if self.phase == "exit" and self.head_charge:
            self.head_charge.release()

    def draw_charge(self, surface: pygame.Surface):
        """Draw the head-to-head training"""
        if not (self.left_pet and self.right_pet) or not self.head_charge:
            return
        self.head_charge.draw(surface)

    def draw_result(self, surface):
        """The score card, then the grade's banner (the DM20_OEM set) with the
        score under its band; the trophy on a win."""
        score_frames = int(self.SCORE_SECONDS * constants.FRAME_RATE)
        if self.frame_counter >= score_frames and not self._banner_started:
            self._banner_started = True
            self.play_grade_banner(self.get_attack_count())
        if self._banner_started and self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(surface)
            row = self.head_charge.score_picture(False)
            s = max(1, int(runtime_globals.UI_SCALE))
            y = runtime_globals.SCREEN_HEIGHT // 2 + (32 + 14) * s
            surface.blit(row, (runtime_globals.SCREEN_WIDTH // 2 - row.get_width() // 2, y))
        else:
            self.head_charge.draw(surface)

        # Trophy notification on a win
        if self.phase == "result" and self.check_victory():
            self.draw_trophy_notification(surface)

    def handle_event(self, event):
        """The play's lanes go to the minigame (UP, DOWN, and a click or a
        tap on its arrows; A and B: Training.handle_input). Nothing reaches
        the scene's UIManager: a key there moved the focus to the EXIT
        button and A then pressed it."""
        if self.phase != "charge":
            return
        if self.head_charge:
            self.head_charge.handle_event(event)

    def check_victory(self):
        """Check if player won the training"""
        if self.head_charge:
            return self.head_charge.check_victory()
        return False

    def check_and_award_trophies(self):
        """Award trophy on winning head-to-head training"""
        if self.check_victory():
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Head-to-head training won! Trophy awarded.")

    def get_attack_count(self):
        """Get attack count from minigame results"""
        if self.head_charge:
            return self.head_charge.get_attack_count()
        return 0
