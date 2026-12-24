import pygame
import os
from core import game_globals
from utils.asset_utils import sound_load
import core.constants as constants

#=====================================================================
# GameSound - Sound management (loading and playing sounds)
#=====================================================================

class GameSound:
    """
    Handles loading and playing of game sounds.
    """

    def __init__(self, base_path: str = constants.DMC_SOUNDS_PATH) -> None:
        """
        Initializes the sound system. Sounds are loaded lazily on first access.

        Args:
            base_path (str): Path where sound files are located.
        """
        self.base_path = base_path
        self.sounds = {}
        # Every play() request, muted or not: input dispatch reads it to tell
        # whether a press already answered with a sound (vpet.dispatch_input).
        self.play_requests = 0
        self.sounds_loaded = False
        self.sound_labels = {
            1: "noise_beep",
            2: "cancel",
            3: "menu",
            4: "evolution",
            5: "battle",
            6: "attack",
            7: "attack_hit",
            8: "attack_fail",
            9: "fail_long",
            10: "need_attention",
            11: "success",
            12: "happy",
            13: "alarm",
            14: "battle_online",
            15: "fail",
            16: "death",
            17: "happy2",
            20: "training_ready",
            21: "xros_start",
            22: "xros_animation",
            23: "xros_evolution",
            # The Digivice iC's own minigame sounds (utilities/IC/make_ic_sounds.py).
            24: "ic_shuffle",
            25: "ic_fail",
            26: "ic_success",
            27: "ic_building_break",
            28: "ic_poop_start",
            29: "ic_poop_stage",
            30: "ic20_ready",
            31: "ic20_start",
            32: "ic_press",
            # A card pack opening (utilities/claude/make_card_sounds.py).
            33: "card_pack_open",
            34: "card_reveal",
            35: "card_shiny",
            # The Digimon Twin's call before a charge (utilities/TWIN/make_twin_sounds.py).
            36: "twin_call",
            37: "twin_shot",
            # The iC's key chirp and its shot (utilities/IC/make_ic_sounds.py).
            38: "ic_menu",
            39: "ic_shot",
            40: "ic_crit",
            # The Twin's double shot (utilities/claude/device_sound_extract.py).
            41: "twin_shot2",
            # The Twin's READY, press, window closing, happy and lose
            # (utilities/TWIN/make_twin_sounds.py).
            42: "twin_ready",
            43: "twin_press",
            44: "twin_charged",
            45: "twin_happy",
            46: "twin_lose",
            # The Digimon Mini's READY, press, a round won and lost, its
            # Single, Double/Triple and Hyper shots (lifted from a recording:
            # utilities/claude/device_sound_extract.py).
            47: "dmm_ready",
            48: "dmm_press",
            49: "dmm_happy",
            50: "dmm_lose",
            51: "dmm_shot",
            52: "dmm_shot2",
            53: "dmm_crit",
            # The iC's Plate Charge: the plate read, the item got (lifted from
            # the owner's recording: utilities/claude/device_sound_extract.py).
            54: "ic_charge",
            55: "ic_get",
            # The Twin's Event Communication: ACCESS and each outcome, lifted
            # from the owner's video of 2026-11-06 (device_sound_extract.py).
            56: "twin_event_access",
            57: "twin_event_meat",
            58: "twin_event_sandbag",
            59: "twin_event_eat",
            60: "twin_event_clockmon",
            61: "twin_event_bomb",
            62: "twin_event_egg",
            # The Digivice Burst, lifted from the owner's Air Signal
            # recordings of 2026-12-02 (device_sound_extract.py): its Burst
            # Evolution, and a point (the 1st to 8th; from the 9th, high).
            63: "burst_evolution",
            64: "air_signal_hit",
            65: "air_signal_high",
            # The Twin's Banana (its slip, in an Event and fed), rendered from
            # the owner's video of 2026-12-04 (clean_event_sounds_20261125.py).
            66: "twin_event_slip",
            # The Twin's Burpmon change, into it or out of it (the same both
            # ways), rendered from the owner's video of 2026-12-06
            # (clean_event_sounds_20261125.py).
            67: "twin_burpmon",
            # The RakuRaku DinoKun's key and its Jokenpo tunes (a hand to
            # choose, the pet's hand, the pet wins, the pet loses), made
            # clean from the notes measured on the owner's recording of
            # 2026-12-19 (utilities/DINOKUN/tools/make_kun_sounds.py).
            68: "kun_press",
            69: "kun_choose",
            70: "kun_hand",
            71: "kun_win",
            72: "kun_lose",
            # The original Tamagotchi's scolding, made from its notes read
            # off its running program (2026-12-21,
            # utilities/TAMAGOTCHI/tools/make_chi_sounds.py): the Care
            # scene's SCOLD (owner: only Tamagotchis are scolded).
            73: "chi_scold",
            # Its game, "Look This Way!" (training.look_training), from the
            # same program: the key, the pet's sway one way and the other,
            # a round right, a round wrong, and the five-note count after
            # the fifth round (then right = won, wrong = lost).
            74: "chi_press",
            75: "chi_tick",
            76: "chi_tock",
            77: "chi_right",
            78: "chi_wrong",
            79: "chi_count",
            # The original Tamagotchi's death tone, played by the `_chi`
            # death show (same program, same tool).
            80: "chi_death",
            # Its evolution tune and its egg cracking, played by the `_chi`
            # evolution show (ui.evolution.chi_evolution) the device's way.
            81: "chi_evolution",
            82: "chi_hatch",
        }

        # Initialize pygame mixer with a small buffer to minimise playback latency.
        # 512 samples @ 44100 Hz ≈ 12 ms latency; safe on both desktop and Pi Zero 2W.
        # Guarded: SDL_Init(AUDIO) hard-fails in processes without the SDL
        # bootstrap (for example headless tests) -- sound is simply disabled.
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
        except pygame.error as exc:
            print(f"[GameSound] mixer unavailable, sound disabled: {exc}")

        # NOTE: do NOT eager-load here.  This instance is constructed
        # while ``runtime_globals`` is being imported, which on Android
        # happens BEFORE ``main_android.py`` sets IS_ANDROID / APP_ROOT.
        # An eager load at this point silently mis-resolves every path
        # and marks ``sounds_loaded = True`` with an empty dict, so play()
        # never retries.  Lazy-load in play() runs after the scene loop
        # has started — IS_ANDROID + APP_ROOT are set by then — and is
        # cheap enough that the first press won't stutter noticeably,
        # even on Pi.
    
    def load_sounds(self) -> None:
        """
        Loads all sounds defined in sound_labels into memory.
        Called lazily on first play() to ensure Android environment is set.
        """
        if self.sounds_loaded:
            return
        
        for index, label in self.sound_labels.items():
            filename = f"{index}.wav"
            # Build relative path from workspace root for asset_utils functions
            rel_path = os.path.join(self.base_path, filename)
            try:
                self.sounds[label] = sound_load(rel_path)
            except pygame.error as e:
                print(f"[!] Failed to load sound '{filename}': {e}")
        
        self.sounds_loaded = True

    

    def play(self, name: str, loops: int = 0):
        """
        Plays a sound by its label.

        Args:
            name (str): The sound label to play (e.g., 'menu', 'fail', 'evolution').
            loops (int): Times it repeats after the first; -1 until stopped.

        Returns:
            The pygame Channel used for a sound effect, or None when playback
            could not be started (including when sound is muted).
        """
        self.play_requests += 1
        #: The last sound asked for (ui.press: a press answered with "cancel")
        self.last_request = name
        if not game_globals.configuration.sound_volume:
            return None
        
        # Lazy load sounds on first access (ensures Android environment is set)
        if not self.sounds_loaded:
            self.load_sounds()

        if name in self.sounds:
            if isinstance(self.sounds[name], pygame.mixer.Sound):
                self.sounds[name].set_volume(game_globals.configuration.sound_volume / 10)
                return self.sounds[name].play(loops=loops)
        else:
            print(f"[!] Sound '{name}' not found.")
        return None

    def is_playing(self, name: str) -> bool:
        """Return whether a named sound effect is actively using a mixer channel."""
        if not self.sounds_loaded:
            self.load_sounds()

        sound = self.sounds.get(name)
        return isinstance(sound, pygame.mixer.Sound) and sound.get_num_channels() > 0

    def stop(self, name: str) -> None:
        """Stop a named sound effect without interrupting unrelated sounds."""
        if not self.sounds_loaded:
            return

        sound = self.sounds.get(name)
        if isinstance(sound, pygame.mixer.Sound):
            sound.stop()

    def get_duration(self, name: str) -> float:
        """Return a named sound effect's duration in seconds, or zero if unavailable."""
        if not self.sounds_loaded:
            self.load_sounds()

        sound = self.sounds.get(name)
        if isinstance(sound, pygame.mixer.Sound):
            return sound.get_length()
        return 0.0
