#=====================================================================
# ShakeTraining (Punch: shake to punch, up to 20)
#=====================================================================
"""
Punch: shake (A, Y, a click or a tap, a motion sensor) to throw punches into
the target, 20 at most in combat_constants.PUNCH_HOLD_TIME_MS; 10 wins.

Its screen (minigame rework, 2026-11-07) is the Vital Bracelet's
(ui.minigames.shake_punch: its training landscape, the target on the left
taking the punches, the ring of twenty round the count); the pets stand in
the training's column on the right, still while the shakes land. The volley
flies over the same landscape. READY and the results are the VBE set
(ui/banners/vbe.py: READY? then GO! on the beeps).
"""

from core import runtime_globals
from models.animation import PetFrame
from training.training import Training
from ui.ui_manager import UIManager
from utils.sprite_utils import resize_pet_frame
from ui.minigames.shake_punch import ShakePunch, training_picture
from battle import combat_constants
import core.constants as constants

class _Landscape:
    """Punch's backdrop: the VB's training landscape (made once a size by
    ui.minigames.shake_punch.landscape)."""

    def draw(self, surface):
        from ui.minigames.shake_punch import landscape
        surface.blit(landscape(runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT,
                               max(1, int(runtime_globals.UI_SCALE))), (0, 0))


class ShakeTraining(Training):
    """
    Shake training mode where players build up strength by holding a bar.
    """

    #: Played by shaking: A (or a tap) is the shake
    ACTION_EVENT = "SHAKE"
    #: Its own READY and results: the Vital Bracelet's (VBE)
    BANNERS = "vbe"

    def __init__(self, ui_manager: UIManager) -> None:
        super().__init__(ui_manager)
        self.strength = 0
        self.attack_phase = 1
        self.flash_frame = 0

        # Initialize the shake punch minigame early so it's available during alert phase
        self.shake_punch = None
        if self.pets:
            self.shake_punch = ShakePunch(self.ui_manager, self.pets)
            self.shake_punch.in_training = True         # its landscape: training's only
            self.shake_punch.own_pets = False       # the training's column
        
        # Keep references to bag sprites for attack/result phases
        self.bag1 = None
        self.bag2 = None
        if self.shake_punch:
            self.bag1 = self.shake_punch.bag1
            self.bag2 = self.shake_punch.bag2

    def update_charge_phase(self):
        if self.frame_counter == 1:
            self.start_punch_phase()
        
        # Check if punch phase is complete
        if self.shake_punch:
            strength = self.shake_punch.get_strength()
            if strength == 20 or self.shake_punch.is_time_up():
                self.strength = strength  # Store final strength
                self.phase = "wait_attack"
                self.frame_counter = 0
                self.prepare_attacks()
    
    def start_punch_phase(self):
        """Start the punch minigame phase."""
        self.phase = "charge"
        if self.shake_punch:
            self.shake_punch.reset_strength()
            self.shake_punch.set_phase("punch")

    def move_attacks(self):
        """The volley, off the left edge and into the target
        (Training.move_volley)."""
        self.move_volley()

    def check_victory(self):
        """Apply training results and return to game."""
        return self.strength >= 10

    def update(self):
        """Override base update to include minigame updates."""
        # Call parent update
        super().update()
        
        # Update minigame
        if self.shake_punch:
            self.shake_punch.update()

    def check_and_award_trophies(self):
        """Award trophy if strength reaches maximum (20)"""
        if self.strength == 20:
            for pet in self.pets:
                pet.award_trophies(2)
            runtime_globals.game_console.log("[TROPHY] Shake training excellent score achieved! Trophy awarded.")
        elif self.strength >= 15:
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Shake training great score achieved! Trophy awarded.")

    def charge_picture(self, pet):
        """A Vital Bracelet Digimon trains on its card's own two drawings."""
        picture = training_picture(pet)
        return picture and resize_pet_frame(picture, self._pet_sprite_size)

    def draw_charge(self, surface):
        if self.shake_punch:
            self.shake_punch.draw(surface)
        self.draw_pets(surface)

    def make_backdrop(self):
        """The VB's landscape under the attack, the hit and the result
        (Training.draw_backdrop: every phase after the play, unless a banner
        covers it). It was drawn by the attack's two phases only, so a frame
        with no banner on it -- the old impact pictures run out before their
        phase does when frames run slow, Flashy Effects off -- showed the
        scene's own background."""
        return _Landscape()

    def draw_attack_ready(self, surface):
        self.draw_pets(surface, PetFrame.IDLE1)

    def draw_attack_move(self, surface):
        self.draw_volley(surface, self.bag1)

    def draw_result(self, surface):
        # Use AnimatedSprite component with predefined result animations
        if not self.animated_sprite.is_animation_playing():
            duration = combat_constants.RESULT_SCREEN_FRAMES / constants.FRAME_RATE
            
            # Choose which result animation to play based on strength
            if self.strength < 10:
                self.animated_sprite.play_bad(duration)
            elif self.strength < 15:
                self.animated_sprite.play_good(duration)
            elif self.strength < 20:
                self.animated_sprite.play_great(duration)
            else:
                self.animated_sprite.play_excellent(duration)
        
        # Draw the animated sprite
        self.animated_sprite.draw(surface)

        # Trophy notification on top of animated sprite
        trophy_qty = 0
        if self.strength == 20:
            trophy_qty = 2
        elif self.strength >= 15:
            trophy_qty = 1
            
        if trophy_qty > 0:
            self.draw_trophy_notification(surface, quantity=trophy_qty)

    def prepare_attacks(self):
        """Prepare multiple attacks from each pet based on strength level."""
        attack_count = self.get_attack_count()
        targets = self.pets
        total_pets = len(targets)
        if total_pets == 0:
            return
        # Training.prepare_volley: a Bad's weak shot falls short, a Great is
        # two strong ones, the top a critical
        self.prepare_volley(attack_count)

    def get_attack_count(self):
        """Returns the number of attacks based on strength."""
        if self.strength < 10:
            return 0
        elif self.strength < 15:
            return 1
        elif self.strength < 20:
            return 2
        else:
            return 3
        
    def handle_event(self, event):
        """The play's shakes go to the minigame (A is the shake:
        Training.handle_input)."""
        if self.phase == "charge" and event[0] == "SHAKE" and self.shake_punch:
            self.shake_punch.handle_event(event)
