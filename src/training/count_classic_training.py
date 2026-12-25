#=====================================================================
# CountMatchClassicTraining (Shake-based Strength Bar Training)
#=====================================================================

import pygame

from core import runtime_globals
from training.training import Training, grade_banner
from ui.ui_manager import UIManager
from battle import combat_constants
import core.constants as constants
from ui.minigames.count_match_classic import CountMatchClassic, classic_scenery
from ui.minigames.minigame_session import minigame_result


class CountMatchClassicTraining(Training):
    """
    Count Match Classic training mode where players build up strength by shaking.
    Uses the CountMatchClassic minigame (shake to charge 0-40), graded on
    the battle charge's bands (`minigame_result`): one meter, one grading
    (owner, 2026-10-17; training used the old 0-14 bands, so 20 shakes
    were EXCELLENT here and BAD in a battle).

    Timing against the recording (penog_count, 0:27; owner, 2026-11-11: "its
    just usefull to check the timing, otherwise our implementation is good";
    nothing changed):

    | Moment | The device | Ours |
    |---|---|---|
    | READY! | 2.64 s (0:27.32 to 0:29.96), its screen still | 4.0 s, the READY sound's four beeps (Training, every minigame's) |
    | COUNT! | from 0:29.96; shaken out of the camera's view from 0:30.6, and the Digimon is back on the screen by 0:34.5: 4.5 s at most, not measurable closer | 5.0 s (2 x BAR_HOLD_TIME_MS) |
    | after | the Digimon stands 2.5 s, then throws its rounds 2.0 s apart (seen at 0:37, 0:39, 0:41, 0:43: a round is one shot, or two one above the other, a Super Hit), then "Super Hit x4" for 2.0 s | the same since 2026-11-11: five rounds off the left edge, a Super Hit two shots, the count in the LCD window ("Super Hit x4"), then the grade's banner |

    **The attack is the device's** (owner, 2026-11-11: "fix to work like the
    device"; until then one volley into a bag, a rock, a tree or bricks, the
    Dummy's old ending): the Pendulum throws five rounds, each weak or strong,
    and the shakes pick which (battle_utils.get_penog_pattern: the table the
    PENOG's wire and battles use, keyed on the raw count 0-40). A weak round
    is the Digimon's weak sprite once; a strong one, the device's Super Hit,
    two of its strong sprite (the device draws them one above the other, ours
    in a line: Training.shot). The counter counts the Super Hits as the
    rounds fly, as the device's result screen does. The grade is unchanged
    (the shakes' bands, minigame_result).
    """

    #: Played by shaking: A (or a tap) is the shake
    ACTION_EVENT = "SHAKE"
    #: The original Pendulum's READY!, results and MEGAHIT! (ui/banners/
    #: penog.py, the device's own screens); its COUNT! is the minigame's own
    #: (ui.minigames.count_match_classic, the device's COUNT!)
    BANNERS = "penog"
    #: The hit counter (Training.draw_hud): the device's own result, "Super
    #: Hit" and the number of strong rounds, counted as they fly; MEGAHIT! when
    #: all five are
    HUD_LABEL = "Super Hit"
    HUD_TIMES = True
    #: Rounds an attack (the Pendulum's five)
    ROUNDS = 5
    #: Its window in the PENOG LCD's own cream and navy
    HUD_COLORS = ((246, 240, 222), (18, 30, 78))

    def __init__(self, ui_manager: UIManager) -> None:
        super().__init__(ui_manager)
        # Don't create minigame yet - wait for charge phase
        # The animated_sprite will show Ready during alert phase (handled by base Training)
        self.minigame = None
        #: Whether the charge's clock (bar_timer) has started
        self._charge_clock = False
        # expose commonly accessed fields for compatibility
        self.strength = 0
        self.bar_level = 14
        self.bar_timer = 0
        self.attack_phase = 0
        self.flash_frame = 0
        #: The five rounds the shakes chose (1 weak, 2 strong: a Super Hit)
        self.pattern = []
        self.attack_positions = []

    def _ensure_minigame(self):
        """The minigame, made on the charge's first update or first draw
        (whichever comes first: the frame between READY and the first update
        used to show only the background)."""
        if self.minigame is None:
            self.minigame = CountMatchClassic(self.ui_manager, animated_sprite=self.animated_sprite)
            # Its COUNT! with its scenery (a battle's charge has none)
            self.minigame.scenery = True
        return self.minigame

    def update_charge_phase(self):
        # The charge's clock starts on its first update, as it always has
        if not self._charge_clock:
            self._charge_clock = True
            self.bar_timer = pygame.time.get_ticks()
        self._ensure_minigame()

        # Ensure minigame is updated and synced before checking phase
        self.minigame.update()
        self.strength = self.minigame.strength

        # Transition to wait_attack if hold time exceeded (double time for classic: 5000ms)
        if pygame.time.get_ticks() - self.bar_timer > combat_constants.BAR_HOLD_TIME_MS * 2:
            self.phase = "wait_attack"
            self.frame_counter = 0
            self.prepare_attacks()

    def move_attacks(self):
        """The five rounds fly off the left edge (Training.move_waves)."""
        self.move_waves()

    def grade(self):
        """The charge's 0-3 grade, as a battle charge grades the same meter."""
        if self.minigame:
            self.strength = self.minigame.strength
        return minigame_result("Count Match Classic", strength=self.strength)

    def check_victory(self):
        """Apply training results and return to game."""
        return self.grade() > 0

    def check_and_award_trophies(self):
        """Award a trophy for an Excellent charge (a full meter)."""
        if self.grade() == 3:
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Count Match Classic training perfect score achieved! Trophy awarded.")

    def draw_charge(self, surface):
        # The minigame's COUNT! fills the screen (the pets drawn under it
        # were never seen)
        self._ensure_minigame().draw(surface)

    def handle_event(self, event):
        """The play's shakes go to the minigame (A is the shake:
        Training.handle_input)."""
        if self.phase == "charge" and self.minigame:
            self.minigame.handle_event(event)

    def draw_attack_move(self, surface):
        self.draw_waves(surface)

    def draw_result(self, surface):
        grade = self.grade()
        # The banner of the grade paid, once, for longer than the phase
        # lasts (the phase ends it; a replay when it ran out before a slow
        # frame rate's phase started it over)
        if not getattr(self, "_result_banner_played", False):
            self._result_banner_played = True
            duration = combat_constants.RESULT_SCREEN_FRAMES / constants.FRAME_RATE
            getattr(self.animated_sprite, "play_" + grade_banner(grade))(3 * duration)
        self.animated_sprite.draw(surface)
        # Trophy notification on max (draw on top of animated sprite)
        if grade == 3:
            self.draw_trophy_notification(surface)

    def round_sprites(self, pet):
        """(*pet*'s weak sprite, its strong one): on the Pendulum a strong
        round draws ``atk_alt`` where the Digimon has one."""
        main = self.get_attack_sprite(pet, getattr(pet, "atk_main", 0))
        alt_id = getattr(pet, "atk_alt", 0) or 0
        alt = self.get_attack_sprite(pet, alt_id) if alt_id > 0 else None
        return main, alt or main

    def prepare_attacks(self):
        """The Pendulum's five rounds for the shakes, a wave each: every
        Digimon throws the same rounds on its own lane, in its own sprites."""
        from battle.sim.battle_utils import get_penog_pattern
        self.pattern = list(get_penog_pattern(self.strength))[:self.ROUNDS]
        self.attack_waves = [[] for _ in self.pattern]
        s = runtime_globals.UI_SCALE
        for i, pet in enumerate(self.pets):
            weak, strong = self.round_sprites(pet)
            if weak is None:
                continue
            for j, kind in enumerate(self.pattern):
                sprite = self.shot(strong, 2) if kind >= 2 else weak
                x = runtime_globals.SCREEN_WIDTH - runtime_globals.OPTION_ICON_SIZE - (20 * s)
                self.attack_waves[j].append((sprite, x, self.lane_y(i) - sprite.get_height() // 2))
        self.current_wave_index = 0
        self.frame_counter = 0
        # The hit counter: a Super Hit a strong round, MEGAHIT! for five
        self.hud_values = [1 if kind >= 2 else 0 for kind in self.pattern]
        self.hud_top = "Mega Hit!" if self.pattern and all(kind >= 2 for kind in self.pattern) else None
        # The attack's scenery, painted now (the charge has just ended)
        # rather than on its first frame
        self._backdrop = self.make_backdrop()
        self._backdrop.prepare()

    def get_attack_count(self):
        """The number of attacks: the charge's grade."""
        return self.grade()

    def make_backdrop(self):
        """Count Match Classic's own scenery under its attacks: the PENOG's
        sky and landscape (training only)."""
        return classic_scenery()
