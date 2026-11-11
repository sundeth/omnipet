#=====================================================================
# CountBarTraining (Press-count Training, Digimon Mini)
#=====================================================================

from core import runtime_globals
from training.training import Training
from ui.ui_manager import UIManager
from ui.minigames.count_bar import CountBar
from battle.sim.battle_utils import get_dmm_grade, get_dmm_pattern, get_dmm_score, is_dmm_megahit
from battle import combat_constants
import core.constants as constants


class CountBarTraining(Training):
    """
    Count Bar training: press for five seconds, and the count picks the five
    shots each pet throws, from the Digimon Mini's table.
    """

    #: Its own READY and results, in the Mini's motifs (ui.banners.dmm)
    BANNERS = "dmm"
    #: The Mini's own READY and press (owner, 2026-11-11, round 13: "see if
    #: you manage to get the sounds from the DMM"; utilities/DMM/
    #: make_dmm_sounds.py)
    READY_TUNE = "dmm_ready"
    PRESS_SOUND = "dmm_press"
    #: Its shots (round 15, owner: "the mini has all 3 battle sounds (single
    #: shot, non single, critical)"): a Single, a Double or Triple, a Hyper
    ATTACK_SOUND = "dmm_shot"
    DOUBLE_SOUND = "dmm_shot2"
    CRIT_SOUND = "dmm_crit"
    #: The round's end, won or lost (round 14: "we're not using the attack
    #: sounds happy/lose"); all lifted from the owner's recording
    #: (utilities/claude/device_sound_extract.py)
    WIN_SOUND = "dmm_happy"
    LOSE_SOUND = "dmm_lose"

    def attack_sound(self):
        """The wave's strongest shot sounds (as each pet throws its own:
        owner, round 14, "if at least one of them is shooting a crit, then we
        should play the crit sound"): a Hyper the critical, a Double or a
        Triple the non-single shot, else the Single."""
        index = self.current_wave_index
        strongest = max((row[index] for row in (self.patterns.get(pet, []) for pet in self.pets)
                         if index < len(row)), default=1)
        if strongest >= 4:
            return self.CRIT_SOUND
        return self.DOUBLE_SOUND if strongest >= 2 else self.ATTACK_SOUND
    #: The hit counter (Training.draw_hud): the row's score, a shot's points
    #: as it flies (Single 0, Double 1, Triple 2, Hyper 4); five Hypers are
    #: the Megahit
    HUD_LABEL = "Score"
    #: Its window in the Mini LCD's ink (ui.minigames.count_bar.INK)
    HUD_COLORS = ((214, 220, 206), (22, 26, 46))

    def __init__(self, ui_manager: UIManager):
        super().__init__(ui_manager)
        self.count_bar = CountBar(ui_manager)
        self.count_bar.in_training = True           # the Mini's picture: training's only
        self.count_bar.press_sound = self.PRESS_SOUND
        self.count = 0
        #: Each pet's five rounds, already shuffled.
        self.patterns = {}
        self.megahit = False

    def update_charge_phase(self):
        if self.count_bar.start_ticks is None:
            self.count_bar.start()
        self.count_bar.update()
        self.count = self.count_bar.get_count()
        if self.count_bar.is_time_up():
            self.phase = "wait_attack"
            self.frame_counter = 0
            self.calculate_results()
            self.prepare_attack()

    def handle_event(self, event):
        """The play's presses go to the bar (A and B: Training.handle_input).
        RPM training is this class too."""
        if self.phase == "charge":
            self.count_bar.handle_event(event)

    def calculate_results(self):
        """Deal each pet its own shuffled row for the shared count.

        The count is one player's presses, so it is shared; the row is each
        pet's own, read from its stage and attribute, and the order the device
        plays it in is dealt fresh every time.
        """
        self.count = self.count_bar.get_count()
        # Each pet's own column: the table is keyed on stage and attribute.
        self.patterns = {pet: get_dmm_pattern(self.count, stage=getattr(pet, "stage", None),
                                              attribute=getattr(pet, "attribute", None))
                         for pet in self.pets}
        if self.pets:
            self.megahit = is_dmm_megahit(self.patterns[self.pets[0]])

    def count_ladder_sprite(self, pet, value):
        """The sprite a Count Bar round draws.

        1, 2 and 3 (the Mini's Single, Double and Triple) are that many
        `atk_main`, one behind the other at the sprite's own size
        (`Training.shot`: the Triple is the device's own attack, so it stays,
        as a line of three no taller than one). 4, the Hyper, is the
        training's critical (`Training.critical`): `atk_alt` grown and
        rimmed, `atk_main` for a pet without one (owner, 2026-11-10; it was
        the sprite at double size, as the battle screen still draws it).
        """
        main = self.get_attack_sprite(pet, getattr(pet, "atk_main", 0))
        if not main:
            return None
        if value >= 4:
            alt_id = getattr(pet, "atk_alt", 0) or 0
            alt = self.get_attack_sprite(pet, alt_id) if alt_id > 0 else None
            return self.critical(alt if alt else main)
        return self.shot(main, max(1, value))

    def prepare_attack(self):
        self.attack_phase = 0
        self.attack_waves = [[] for _ in range(5)]
        pets = self.pets
        total_pets = len(pets)
        if total_pets == 0:
            return

        s = runtime_globals.UI_SCALE
        for i, pet in enumerate(pets):
            main_sprite = self.get_attack_sprite(pet, pet.atk_main)
            if not main_sprite:
                continue
            slot_center_y = self.pet_slot(i)[1] + runtime_globals.OPTION_ICON_SIZE // 2
            for j, value in enumerate(self.patterns.get(pet, [])[:5]):
                sprite = self.count_ladder_sprite(pet, value)
                if sprite is None:
                    continue
                x = runtime_globals.SCREEN_WIDTH - runtime_globals.OPTION_ICON_SIZE - (20 * s)
                y = slot_center_y - sprite.get_height() // 2
                self.attack_waves[j].append((sprite, x, y))
        self.frame_counter = 0
        # The hit counter: the first pet's shots' points, a wave at a time
        lead = self.patterns.get(pets[0], [])[:5]
        self.hud_values = [self.shot_score(value) for value in lead]
        self.hud_top = "Mega Hit!" if self.megahit else None
        # The attack's backdrop, made now (the charge has just ended) rather
        # than on its first frame
        self.count_bar.scenery()

    @staticmethod
    def shot_score(value):
        """What one shot of the row adds to its score (the Mini's points)."""
        return get_dmm_score([value])

    def move_attacks(self):
        """The five waves fly off the left edge (Training.move_waves)."""
        self.move_waves()

    def draw_charge(self, surface):
        self.count_bar.draw(surface)

    def draw_scenery(self, surface):
        """The device's own picture behind the attack (the Mini's for Count
        Bar, the iC's LCD for RPM: the charge component's `scenery`)."""
        picture = self.count_bar.scenery() if hasattr(self.count_bar, "scenery") else None
        if picture is not None:
            surface.blit(picture, (0, 0))

    def draw_attack_ready(self, surface):
        self.draw_scenery(surface)
        super().draw_attack_ready(surface)

    def draw_attack_move(self, surface):
        self.draw_scenery(surface)
        self.draw_waves(surface)

    def draw_result(self, screen):
        if not self.animated_sprite.is_animation_playing():
            duration = combat_constants.RESULT_SCREEN_FRAMES / constants.FRAME_RATE
            grade = self.get_attack_count()
            if self.megahit:
                self.animated_sprite.play_megahit(duration)
            elif grade == 3:
                self.animated_sprite.play_excellent(duration)
            elif grade == 2:
                self.animated_sprite.play_great(duration)
            elif grade == 1:
                self.animated_sprite.play_good(duration)
            else:
                self.animated_sprite.play_bad(duration)

        self.animated_sprite.draw(screen)

        if self.megahit:
            self.draw_trophy_notification(screen, quantity=1)

    def check_victory(self):
        """A success is a score of 6 or more; 0-5 only sheds weight."""
        return self.get_attack_count() > 0

    def check_and_award_trophies(self):
        """Award a trophy for a Megahit."""
        if self.megahit:
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Count Bar training Megahit! Trophy awarded.")

    def get_attack_count(self):
        """Outcome level 0-3 for the result screen: the first pet's grade."""
        return self.grade_for(self.pets[0]) if self.pets else 0

    def grade_for(self, pet):
        """*pet*'s grade, from the score of its own row (`get_dmm_grade`).

        One count throws a different row at each stage, so a Baby II and an
        Ultimate trained together are graded apart.
        """
        return get_dmm_grade(self.patterns.get(pet, []))

    def won_for(self, pet, won):
        return self.grade_for(pet) > 0
