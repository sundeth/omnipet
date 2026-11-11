#=====================================================================
# TwinTraining (the Digimon Twin's training: a charge for every attack)
#=====================================================================
"""
The Digimon Twin's training (owner, 2026-11-11: "it has a "charge" phase for
every attack, training has 3 waves, we already have the attack patterns and
plenty of sprites plus the score so use them").

**The device** (utilities/TWIN/TWIN_RESEARCH.md, "Training, read off the
device"; the owner's recording of 2026-11-01, 25 s, read frame by frame):

    0.5-2.4 s    READY (three short beeps)
    2.5-3.6 s    START (one long tone)
    three rounds, 6.9 s apart (the call at 3.97, 10.87 and 17.63 s), each:
        the call      the alert mark beside the Digimon, a quarter second
        the window    2.0 s of mashing; an arrow every 3 presses, 4 at most
        the pause     the arrows go; the Digimon stands 0.5 s, then turns
                      for 0.9 s
        the attack    the Digimon fires what the presses chose and the shots
                      fly off the left of the screen (0.5 s): one or two of
                      its weak or its strong sprite, two of them one above
                      the other
        a rest        about 2.5 s, then the next call
    24.5-25.0 s  the result: the Digimon and the sun mark beside it

**Ours** (its name is Command: the guide's word for what the mashing enters, コマンド, under its
heading 《トレーニングコマンド》): READY (the normal banner in the Twin's letters and colours,
ui.banners.twin), then three rounds
of the charge (ui.minigames.twin_charge, the component a battle will use
before each of its turns) and the attack it gives, on the shared lanes; the
score in the LCD window; the result banner; the reward. Each round's call sounds
the game's alert (twin_charge.CALL_SOUND), cut when the window closes.
Every Digimon of the party throws on its own lane, and each is read its own
shot: the presses are the player's, the Hyper's threshold the Digimon's
(``twin_charge.hyper_presses``), so a Baby and an Ultimate trained together
are graded apart, as Count Bar's are.

**The grading** is the device's (nhoko's guide, TWIN_RESEARCH "Care and battle
constants"): Single 0, Super 1, Double 2, Hyper 4 points a shot; the three
added up pay by band, 0-2, 3-5, 6-8 and 9 or more, which are Omnipet's grades
0-3 (BAD, GOOD, GREAT, EXCELLENT) and the rows of the module's training
tables (TWIN: Strength +0/+2/+3/+4, weight -1/-2/-3/-4). The device's three
rows beyond them (three Supers, three Doubles, three Hypers: +6/-10, +10/-20,
a full meter and the minimum weight) have no slot in the tables and pay their
band's row. A **success** is the owner's reading ("at least 1 shot with 1
arrow seems to result in success": three presses in one window) or a paid
band; INFERRED where the two meet (three Supers of two presses each: 3 points,
no arrow) -- the paid band is taken as a success.

Ours, not the device's: a trophy for three Hypers (its top row), as the other
minigames give one for their top result.

Buttons: A (a click, a tap) mashes, B leaves. The play lasts until the third
window closes, so until then B leaves for the menu from the attacks between
the charges too (``PLAY_PHASES``); after it B steps through the show.
"""
from battle.sim import protocol_constants
from core import runtime_globals
import core.constants as constants
from models.animation import PetFrame
from training.training import Training
from ui.fx_settings import flashy
from ui.minigames import twin_charge
from ui.minigames.twin_charge import TwinCharge
from ui.ui_manager import UIManager
from utils.module_utils import get_module


class TwinTraining(Training):
    """Three rounds of the Twin's charge and attack (see the module docstring)."""

    BANNERS = "twin"
    BACKDROP_PHASES = ("charge", "wait_attack", "attack_move", "impact", "result")
    #: The score, a shot's points as it flies, in the Twin LCD's glass and ink
    HUD_LABEL = "Score"
    HUD_COLORS = ((206, 230, 222), (28, 38, 86))
    HUD_PHASES = ("charge", "wait_attack", "attack_move", "impact")
    #: Rounds a training
    ROUNDS = 3
    #: Each wave leaves with the Twin's own shot: its single shot for one
    #: sprite (Single, Super), its double for two (Double, Hyper) (owner,
    #: 2026-11-11: "single shot sound", "double attack shot"; lifted from his
    #: recording by utilities/claude/device_sound_extract.py)
    ATTACK_SOUND = "twin_shot"
    DOUBLE_SOUND = "twin_shot2"
    #: The Twin's own READY and results (owner, 2026-11-11: "add the ready
    #: ... sounds"; utilities/TWIN/make_twin_sounds.py). Its recording plays
    #: lose after a training of three Singles and happy after one that scored
    #: (INFERRED from the one of each it holds)
    READY_TUNE = "twin_ready"
    WIN_SOUND = "twin_happy"
    LOSE_SOUND = "twin_lose"

    def attack_sound(self):
        """The double shot when any pet throws two sprites in this wave (as
        RPM's critical, round 14: "each character does its own shot"); the
        single otherwise."""
        index = self.current_wave_index
        for pet in self.pets:
            row = self.shots.get(pet, [])
            if index < len(row) and row[index] >= twin_charge.DOUBLE:
                return self.DOUBLE_SOUND
        return self.ATTACK_SOUND
    #: The top row's name on the counter: three Hypers
    TOP_NAME = "Hyper x3"

    def __init__(self, ui_manager: UIManager) -> None:
        super().__init__(ui_manager)
        self.make_backdrop()
        self.charge = TwinCharge(ui_manager)
        self.charge.in_training = True
        #: The round being played, 0-2
        self.round = 0
        #: The presses of each round played, and each pet's shots (0-3)
        self.round_presses = []
        self.shots = {pet: [] for pet in self.pets}
        self.attack_waves = [[] for _ in range(self.ROUNDS)]
        #: True once the third window has closed: the play is over
        self.play_over = False
        self._charging = False
        # The art is read now, not on the first charge's first frame
        for name in ("alert", "arrow_1", "arrow_2", "arrow_3", "arrow_4"):
            twin_charge.dots(name)

    @property
    def PLAY_PHASES(self):
        """The play runs through the attacks between the charges: B leaves
        from them as it does from a charge, until the last window closes."""
        if self.play_over:
            return ("charge",)
        return ("charge", "wait_attack", "attack_move")

    def make_backdrop(self):
        """Its own background (training only): the TWIN's beach in pixels
        (training.twin_backdrop)."""
        stage = self.__dict__.get("_stage")
        if stage is None:
            from training.twin_backdrop import Beach
            stage = self._stage = Beach().prepare()
        return stage

    # ------------------------------------------------------------ the play
    def update_charge_phase(self):
        charge = self.charge
        if not self._charging:
            self._charging = True
            charge.start(self.lead_hyper())
        charge.update()
        if charge.is_done():
            self.end_charge()

    def handle_event(self, event):
        """The play's presses go to the charge (A and B: Training.handle_input)."""
        if self.phase == "charge" and self._charging:
            self.charge.handle_event(event)

    def lead_hyper(self):
        return twin_charge.hyper_presses(self.pets[0]) if self.pets else twin_charge.DEFAULT_HYPER

    def end_charge(self):
        """A window has closed: every Digimon's shot for its presses, queued
        as this round's wave; then the attack."""
        presses = self.charge.presses
        index = self.round
        self._charging = False
        self.round_presses.append(presses)
        s = runtime_globals.UI_SCALE
        wave = []
        for i, pet in enumerate(self.pets):
            shot = twin_charge.shot_for(presses, twin_charge.hyper_presses(pet))
            self.shots.setdefault(pet, []).append(shot)
            sprite = self.twin_shot(pet, shot)
            if sprite is None:
                continue
            x = runtime_globals.SCREEN_WIDTH - runtime_globals.OPTION_ICON_SIZE - (20 * s)
            wave.append((sprite, x, self.lane_y(i) - sprite.get_height() // 2))
        self.attack_waves[index] = wave
        self.current_wave_index = index
        # The counter: the first Digimon's points, a wave at a time
        lead = self.shots.get(self.pets[0], []) if self.pets else []
        self.hud_values = [twin_charge.SHOT_SCORE[shot] for shot in lead] + [0] * (self.ROUNDS - len(lead))
        if index >= self.ROUNDS - 1:
            self.play_over = True
            if lead and all(shot == twin_charge.HYPER for shot in lead):
                self.hud_top = self.TOP_NAME
        self.phase = "attack_move"
        self.frame_counter = 0
        self._wave_in_prep = True

    def weak_and_strong(self, pet):
        """(*pet*'s weak sprite, its strong one). On the Twin the weak shot
        is ``atk_main`` and the strong ``atk_alt`` (measured: Gaomon, Agumon,
        YukimiBotamon); a Digimon of a line that keeps them the other way
        round (the Ver.20th's) is read its own way."""
        main = self.get_attack_sprite(pet, getattr(pet, "atk_main", 0))
        alt_id = getattr(pet, "atk_alt", 0) or 0
        alt = self.get_attack_sprite(pet, alt_id) if alt_id > 0 else None
        if main is None or alt is None:
            return main or alt, main or alt
        module = get_module(getattr(pet, "module", None))
        limits = protocol_constants.get_constants(getattr(module, "battle_protocol", None) or "")
        if getattr(limits, "WEAK_SHOT_FIELD", "atk_main") == "atk_alt":
            return alt, main
        return main, alt

    def twin_shot(self, pet, shot):
        """The picture of *pet*'s *shot* (0-3): one weak (Single), one strong
        (Super), two weak (Double), two strong (Hyper). The device flies two
        one above the other; ours are a line along the lane, as every
        training's (Training.shot: one sprite size, never a stack)."""
        weak, strong = self.weak_and_strong(pet)
        sprite = strong if shot in (twin_charge.SUPER, twin_charge.HYPER) else weak
        if sprite is None:
            return None
        return self.shot(sprite, 2 if shot >= twin_charge.DOUBLE else 1)

    def move_attacks(self):
        """This round's wave flies off the left edge; then the next charge,
        or after the third the result."""
        index = self.current_wave_index
        if index >= self.ROUNDS:
            self.phase = "result"
            self.frame_counter = 0
            return
        speed = self._shot_speed()
        wave = []
        for sprite, x, y in self.attack_waves[index]:
            x -= speed
            if x + sprite.get_width() > 0:
                wave.append((sprite, x, y))
        self.attack_waves[index] = wave
        if not wave and self.frame_counter >= int(4 * (constants.FRAME_RATE / 30)):
            self.current_wave_index += 1
            self.round += 1
            self.frame_counter = 0
            self.phase = "result" if self.round >= self.ROUNDS else "charge"

    # ------------------------------------------------------------ the result
    def score_for(self, pet):
        """*pet*'s score: its three shots' points."""
        return twin_charge.score_of(self.shots.get(pet, []))

    def grade_for(self, pet):
        """*pet*'s grade, from its own shots (``twin_charge.grade_of``)."""
        return twin_charge.grade_of(self.score_for(pet))

    def get_attack_count(self):
        """The 0-3 grade on the result screen: the first Digimon's."""
        return self.grade_for(self.pets[0]) if self.pets else 0

    def won_for(self, pet, won=None):
        """A success: an arrow in any window (three presses: the owner's
        reading of the device) or a paid band (see the module docstring)."""
        arrow = any(twin_charge.arrows_for(presses) >= 1 for presses in self.round_presses)
        return arrow or self.grade_for(pet) > 0

    def check_victory(self):
        return self.won_for(self.pets[0]) if self.pets else False

    def three_hypers(self, pet):
        shots = self.shots.get(pet, [])
        return len(shots) >= self.ROUNDS and all(shot == twin_charge.HYPER for shot in shots)

    def check_and_award_trophies(self):
        """A trophy for three Hypers, the device's top row (ours)."""
        awarded = False
        for pet in self.pets:
            if self.three_hypers(pet):
                pet.award_trophies(1)
                awarded = True
        if awarded:
            runtime_globals.game_console.log("[TROPHY] Twin training: three Hypers! Trophy awarded.")

    # ------------------------------------------------------------ drawing
    def draw_charge(self, surface):
        stage = self.charge.stage() if self._charging else "idle"
        if stage == "alert":
            frame = PetFrame.ANGRY                      # the call: the Digimon roused
        elif stage == "window" and self.charge.presses and flashy():
            frame = PetFrame.TRAIN1                     # mashing: it gathers itself
        else:
            frame = PetFrame.IDLE1
        self.draw_pets(surface, frame)
        if not self._charging:
            return
        # A stack a lane, beside its Digimon as on the device's screen; the
        # button and the timer by the first
        size = self._pet_sprite_size
        off = self._pet_slot_offset
        for i in range(len(self.pets)):
            x, y = self.pet_slot(i)
            place = self.charge.beside((x + off, y + off, size, size))
            self.charge.draw(surface, place, helpers=(i == 0))

    def draw_attack_ready(self, surface):
        self.draw_pets(surface, PetFrame.IDLE1)

    def draw_attack_move(self, surface):
        self.draw_waves(surface)

    def draw_result(self, surface):
        """The grade's banner, as every training's (the device's own result,
        the Digimon and its sun mark, is not drawn: owner, 2026-11-11, "use
        normal sprites like the rest of the game")."""
        if not getattr(self, "_banner_started", False):
            self._banner_started = True
            self.play_grade_banner(self.get_attack_count())
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(surface)
        if self.pets and self.three_hypers(self.pets[0]):
            self.draw_trophy_notification(surface)

    def cancel(self):
        """B or EXIT (Training.cancel); the call's sound is cut with it."""
        self.charge.stop_sound()
        super().cancel()
