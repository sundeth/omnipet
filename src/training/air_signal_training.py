#=====================================================================
# AirSignalTraining (the Digivice Burst's Air Signal, エアシグナル)
#=====================================================================

from core import runtime_globals
from training.rpm_training import RPMTraining
from ui.minigames.air_signal import AirSignal
from ui.ui_manager import UIManager
from utils import burst_utils


class AirSignalTraining(RPMTraining):
    """The Burst's Air Signal from its training menu (the owner's
    recordings, 2026-12-02: the menu item エアシグナル, each play ending on the
    BP screen). The iC's READY, the Air Signal (ui.minigames.air_signal),
    then the result's own five shots (burst_utils.PATTERNS: the minigame's
    rows, which only this plays) on the iC's LCD.

    It earns Burst Points (burst_utils.earn: the owner's readings, 0 blocks
    0 BP, 1 and 6 5, 8 10, 9 and 11 15, 14 20, the F-Burst's 15 50; between
    them ASSUMED) and nothing
    else: no training counted, no weight, no Reliability (the device shows
    only the BP screen after it). Only Digimon with Burst Points play it
    (its BONUS_MODES ``takes``). No prompt: the training is the Air Signal."""

    #: The hit counter's name
    HUD_LABEL = "Score"

    def __init__(self, ui_manager: UIManager):
        super().__init__(ui_manager)
        self.pets = [pet for pet in self.pets if burst_utils.has_bp(pet)]
        self.count_bar = AirSignal(ui_manager, self.pets[0] if self.pets else None, own_ready=False)
        self.count_bar.in_training = True
        self.result = 0

    def update_charge_phase(self):
        if self.count_bar.start_ticks is None:
            self.count_bar.start()
        self.count_bar.update()
        self.count = self.count_bar.get_result()
        if self.count_bar.is_time_up():
            self.phase = "wait_attack"
            self.frame_counter = 0
            self.calculate_results()
            self.prepare_attack()

    def calculate_results(self):
        """Every pet throws the result's own row (the device's minigame
        rows, the same for every Digimon)."""
        self.result = self.count_bar.get_result()
        self.count = self.result
        row = burst_utils.pattern(self.result)
        self.patterns = {pet: list(row) for pet in self.pets}
        self.megahit = False

    def check_victory(self):
        return self.result > 0

    def apply_training_results(self):
        """The BP the result earns, for each pet that played; nothing else."""
        runtime_globals.game_sound.play(self.WIN_SOUND if self.result else self.LOSE_SOUND)
        for pet in self.pets:
            gained = burst_utils.earn(pet, self.result)
            runtime_globals.game_console.log(
                f"[AirSignal] {pet.name}: {self.result} block(s), +{gained} BP "
                f"({burst_utils.bp(pet)}/{burst_utils.burst_points(pet)})")
        return []
