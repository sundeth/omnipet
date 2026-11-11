#=====================================================================
# CountMatchZTraining (Arrow-based Attribute Match Training)
#=====================================================================

from core import runtime_globals
from training.training import Training
from ui.ui_manager import UIManager
from ui.minigames.count_match_z import CountMatchZ, score_arrows, z_scenery
from battle import combat_constants
import core.constants as constants


class CountMatchZTraining(Training):
    """
    Count Match Z training mode where players match arrows based on attribute.
    Uses the CountMatchZ minigame (arrow-based counting).
    """

    #: Played by shaking: A (or a tap) is the shake
    ACTION_EVENT = "SHAKE"
    #: The Pendulum Z's results (ui/banners/penz.py); its READY! and COUNT
    #: are the minigame's own (ui.minigames.count_match_z)
    BANNERS = "penz"
    #: The hit counter (Training.draw_hud; owner, 2026-11-10: every minigame
    #: with several waves of shots has one). The Pendulum Z scores the arrows
    #: filled against the count asked for, not hits, so what its five shots
    #: add up is their damage: the PENZ table's shots cost what the DMX's do
    #: (battle_utils.get_attack_damage: 2, 3, 4, 6, a critical 10; measured
    #: on a Pendulum Z), the first pet's, wave by wave
    HUD_LABEL = "Damage"

    def __init__(self, ui_manager: UIManager):
        super().__init__(ui_manager)
        self.press_counter = 0
        self.start_time = 0
        #: The 0-3 each pet trains at. Not super hits -- this game has
        #: none; the arrow counter is the whole score.
        self.charge_result = {}
        self.result_text = None
        self.flash_frame = 0
        self.anim_counter = -1
        
        # Initialize the count match Z minigame with our AnimatedSprite component
        self.count_match_z = None
        pet = self.pets[0]
        self.count_match_z = CountMatchZ(self.ui_manager, pet, self.animated_sprite)
        # Its READY and COUNT with their scenery (a battle's charge has none)
        self.count_match_z.scenery = True

    def update(self):
        """Override base update to include minigame updates."""
        # Call parent update
        super().update()
        
        # Update minigame and sync counters
        if self.count_match_z:
            self.count_match_z.update()
            self.press_counter = self.count_match_z.get_press_counter()

    def update_charge_phase(self):
        if self.count_match_z.phase != "count":
            self.start_count_phase()
        # Use frame-rate independent timing (3 seconds)
        if self.frame_counter > int(3 * constants.FRAME_RATE):
            self.phase = "wait_attack"
            self.calculate_results()
            self.prepare_attack()

    def start_count_phase(self):
        self.phase = "charge"
        self.press_counter = 0
        
        # Set minigame to count phase
        self.count_match_z.set_phase("count")

    def handle_event(self, event):
        """The play's shakes go to the minigame (A is the shake:
        Training.handle_input)."""
        if self.phase == "charge" and event[0] == "SHAKE" and self.count_match_z \
                and self.count_match_z.handle_event(event):
            self.press_counter = self.count_match_z.get_press_counter()

    def calculate_results(self):
        """Calculate training results based on minigame result."""
        pets = self.pets
        if not pets:
            return

        # Straight off the arrow counter: the player was asked for a number
        # of arrows and either filled it or did not, and the distance from
        # that number is the whole result. One ready screen means one target
        # and so one result, shared by everyone training -- the device raises
        # one Digimon and shows one row of arrows.
        result = score_arrows(self.count_match_z.get_press_counter(),
                              self.count_match_z.pet)

        # Store strength result for result screen
        self.strength_result = result

        for p in pets:
            self.charge_result[p] = result

    def prepare_attack(self):
        """Prepare each pet's five attacks, from that pet's own table row.

        Count Match Z is the Pendulum Z's charge, so this plays the **PENZ**
        table -- its own file, sharing not a row with the DMX's -- read for
        each Digimon's stage and level. The four hardcoded rows this replaces
        were the DMX training screen's, shared by every pet in the party and
        belonging to neither device.
        """
        self.attack_phase = 0
        self.attack_waves = [[] for _ in range(5)]
        pets = self.pets
        lead = None

        # Per-wave maximum kind across all pets -- drives crit-slide detection.
        wave_kinds_max = [0] * 5

        s = runtime_globals.UI_SCALE
        for i, pet in enumerate(pets):
            main_sprite = self.get_attack_sprite(pet, pet.atk_main)
            if not main_sprite:
                continue
            # The minigame's own 0-3 is the charge every row is keyed on.
            pattern = self.line_pattern(pet, self.charge_result.get(pet, 0), "PENZ")
            if lead is None:
                lead = list(pattern[:5])
            for j, kind in enumerate(pattern[:5]):
                wave_kinds_max[j] = max(wave_kinds_max[j], kind)
            if 5 in pattern and self._is_critical_attack(pet, 5):
                self.special_attack_active = True

            pet_y = self.pet_slot(i)[1] + runtime_globals.OPTION_ICON_SIZE // 2 - main_sprite.get_height() // 2
            slot_center_y = pet_y + main_sprite.get_height() // 2
            for j, kind in enumerate(pattern[:5]):
                sprite, is_crit = self.ladder_sprite(pet, kind)
                if sprite is None:
                    continue
                if is_crit:
                    # Crit sprites start at the visibility threshold rather
                    # than past it, so they stay hidden through the slide-in
                    # and only appear when move_attacks() fires them.
                    x = runtime_globals.SCREEN_WIDTH - int(90 * s)
                    y = slot_center_y - sprite.get_height() // 2
                else:
                    x = runtime_globals.SCREEN_WIDTH - runtime_globals.OPTION_ICON_SIZE - (20 * s)
                    y = slot_center_y - sprite.get_height() // 2       # a double or triple is taller: centred
                self.attack_waves[j].append((sprite, x, y))

        # Set attack_wave_kinds to the per-wave maximum kind across all pets
        self.attack_wave_kinds = wave_kinds_max
        self.frame_counter = 0
        # The hit counter: the first pet's shots' damage, wave by wave
        from battle.sim.battle_utils import get_attack_damage
        self.hud_values = [get_attack_damage(kind, "PENZ") if kind else 0 for kind in (lead or [])]
        self.hud_top = None
        # The attack's scenery, painted now (the charge has just ended)
        # rather than on its first frame
        self._backdrop = self.make_backdrop()
        self._backdrop.prepare()

    def make_backdrop(self):
        """Count Match Z's own scenery under its attacks (training only)."""
        return z_scenery()

    def move_attacks(self):
        """The five waves fly off the left edge (Training.move_waves)."""
        self.move_waves()

    def draw_alert(self, surface):
        # Use the count match Z minigame to handle ready sprite drawing
        self.count_match_z.draw(surface)

    def hold_ready(self):
        """READY held at its first moment until its sound starts: the
        minigame draws READY on its own clock, which starts with the sound
        (the first beep's step is shown while held, and only once)."""
        super().hold_ready()
        if self.count_match_z:
            self.count_match_z.view.restart()

    def draw_charge(self, surface):
        # Use the count match Z minigame to handle count sprite drawing
        self.count_match_z.draw(surface)

    def draw_attack_move(self, surface):
        self.draw_waves(surface)

    def draw_result(self, screen):
        pets = self.pets
        pet = pets[0]
        hits = self.charge_result.get(pet, 0)
        
        # The count is over: the minigame draws nothing more
        if self.count_match_z and self.count_match_z.phase is not None:
            self.count_match_z.set_phase(None)

        # The result banner, played once for longer than the phase lasts
        # (the phase ends it; stopping and replaying it every frame held an
        # animated banner on its first frame, and a replay when it ran out
        # before a slow frame rate's phase did started it over)
        if not getattr(self, "_result_banner_played", False):
            self._result_banner_played = True
            self.animated_sprite.stop()
            duration = 3 * combat_constants.RESULT_SCREEN_FRAMES / constants.FRAME_RATE
            
            if hits == 3:
                self.animated_sprite.play_megahit(duration)
            elif hits == 2:
                self.animated_sprite.play_great(duration)
            elif hits == 1:
                self.animated_sprite.play_good(duration)
            else:
                self.animated_sprite.play_bad(duration)
        
        # Draw the animated sprite
        self.animated_sprite.draw(screen)
        
        # Trophy notification for megahit
        if hits == 3:
            self.draw_trophy_notification(screen, quantity=1)

    def check_victory(self):
        """Apply training results and return to game."""
        return self.charge_result.get(self.pets[0], 0) > 0

    def check_and_award_trophies(self):
        """Award trophy if strength result reaches maximum (3)"""
        if self.charge_result.get(self.pets[0], 0) == 3:
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Count Match Z training perfect score achieved! Trophy awarded.")

    def get_attack_count(self):
        """
        Determine attack count based on strength result:
          3 (megahit) -> 3
          2 (great) -> 2
          1 (good) -> 1
          0 (bad/fail) -> 0
        """
        return self.charge_result.get(self.pets[0], 0)
