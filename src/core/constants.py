import pygame

#=====================================================================
# Pygame Version Compatibility
#=====================================================================
PYGAME_VERSION = tuple(map(int, pygame.version.ver.split('.')))
IS_PYGAME2 = PYGAME_VERSION >= (2, 0, 0)
# Use SRCALPHA for both versions - it's compatible
COMPATIBLE_SRCALPHA = pygame.SRCALPHA

#=====================================================================
# Configuration Accessor Properties
# These provide backwards-compatible access to configuration values
# The actual values are stored in game_globals.configuration
#=====================================================================

_game_globals = None


def _get_frame_rate():
    """Get frame rate from game_globals.configuration. Read many times a frame
    (each Digimon's update): the import statement cost more than the value."""
    global _game_globals
    if _game_globals is None:
        from core import game_globals
        _game_globals = game_globals
    return _game_globals.configuration.frame_rate

def _get_max_pets():
    """Get max pets from game_globals.configuration (1 to PARTY_LIMIT)."""
    from core import game_globals
    return max(1, min(PARTY_LIMIT, game_globals.configuration.max_pets))

def _get_debug_mode():
    """Get debug mode from game_globals.configuration."""
    from core import game_globals
    return game_globals.configuration.debug_mode

def _get_debug_file_logging():
    """Get debug file logging from game_globals.configuration."""
    from core import game_globals
    return game_globals.configuration.debug_file_logging

def _get_show_fps():
    """Get show fps from game_globals.configuration."""
    from core import game_globals
    return game_globals.configuration.show_fps

def _get_debug_blit_logging():
    """Get debug blit logging from game_globals.configuration."""
    from core import game_globals
    return game_globals.configuration.debug_blit_logging

def _get_debug_battle_info():
    """Get debug battle info from game_globals.configuration."""
    from core import game_globals
    return game_globals.configuration.debug_battle_logging


# Module-level class to make constants behave like a module with properties
class _ConfigProxy:
    """Proxy class that provides property access to configuration values."""
    
    @property
    def FRAME_RATE(self):
        return _get_frame_rate()
    
    @property
    def MAX_PETS(self):
        return _get_max_pets()
    
    @property
    def DEBUG_MODE(self):
        return _get_debug_mode()
    
    @property
    def DEBUG(self):
        return _get_debug_mode()
    
    @property
    def DEBUG_FILE_LOGGING(self):
        return _get_debug_file_logging()
    
    @property
    def LOGGING(self):
        return _get_debug_file_logging()
    
    @property
    def SHOW_FPS(self):
        return _get_show_fps()
    
    @property
    def DEBUG_BLIT_LOGGING(self):
        return _get_debug_blit_logging()
    
    @property
    def LOG_BLITS(self):
        return _get_debug_blit_logging()
    
    @property
    def DEBUG_BATTLE_INFO(self):
        return _get_debug_battle_info()


# Global instance for property access
_config = _ConfigProxy()

# Dynamic attribute access for backwards compatibility
def __getattr__(name):
    """Provide dynamic access to configuration values."""
    if name in ('FRAME_RATE', 'MAX_PETS', 'DEBUG_MODE', 'DEBUG', 
                'DEBUG_FILE_LOGGING', 'LOGGING', 'SHOW_FPS',
                'DEBUG_BLIT_LOGGING', 'LOG_BLITS', 'DEBUG_BATTLE_INFO'):
        return getattr(_config, name)
    raise AttributeError(f"module 'core.constants' has no attribute '{name}'")


#=====================================================================
# Static Constants (not configurable)
#=====================================================================

FRAME_SIZE = 48  # Original pet sprite frame size

#=====================================================================
# Screen and Window Constants
#=====================================================================
# SCREEN_WIDTH, SCREEN_HEIGHT = 240, 240
# FRAME_SIZE = 48  # Original pet sprite frame size
# FRAME_RATE = 30  # Frames per second

#=====================================================================
# Pet Constants
#=====================================================================
# MAX_PETS = 4
# Note: PET_WIDTH, PET_HEIGHT now in runtime_globals
#: The most Digimon a party holds, on every device and screen (owner,
#: 2026-11-11: twice the four the 240x240 screen is drawn for); the Max Pets
#: setting stops here and the rest live in the freezer.
PARTY_LIMIT = 8
#: The most Digimon that train or battle at once: one lane each, at 48 px up
#: to four and 32 px for five and six (runtime_globals.field_pet_size). With
#: more, the player chooses who takes part.
FIELD_LIMIT = 6
STAGES = [
    "0-Egg", "I-Fresh", "II-In-Training", "III-Rookie",
    "IV-Champion", "V-Ultimate", "VI-Mega", "VII-Super Ultimate",
    # Stage 8 (module-rules: Super Ultimate+): DMX's Jesmon GX and Ogudomon
    # (X Antibody). Without it their Status and Digidex rows raised IndexError.
    "VIII-Super Ultimate+",
]


def stage_name(stage):
    """The screen name of an Evolution Stage number; never raises (a stage
    past the table reads as its number)."""
    try:
        stage = int(stage)
    except (TypeError, ValueError):
        return str(stage)
    return STAGES[stage] if 0 <= stage < len(STAGES) else str(stage)
ATTR_COLORS = {
            "Da": (66, 165, 245),
            "Va": (102, 187, 106),
            "Vi": (237, 83, 80),
            "": (171, 71, 188),
            "???": (0, 0, 0)
        }
#=====================================================================
# Game Mechanics
#=====================================================================
MOVE_SPEED = 0.5  # Movement speed in subpixels/frame
IDLE_PROBABILITY = 0.2  # 20% chance of idle vs. moving
CLEANING_SPEED = 6  # Speed of cleaning animation
RELIABILITY_MIN = 0
RELIABILITY_MAX = 31
#: How many DigiSoul DNA feeds a Digimon remembers, newest last; an older one
#: falls out when another is fed. Evolution routes add these up by group,
#: the group fed most leading (evolution_rules.dna_route_leads). The owner
#: is still measuring the window on the devices (2026-10-05); one feed is
#: already enough to take a route.
DNA_QUEUE_SIZE = 16

DIGISOUL_DNA_TYPES = (
    "Beast", "Bird", "Machine", "Water",
    "Dragon", "Insect", "Holy", "Dark",
)
SLEEP_RECOVERY_HOURS = 8  # Hours needed to fully recover
SLEEP_MANUAL_DURATION_HOURS = 1  # Duration when manually sleeping
SLEEP_DISTURBANCE_THRESHOLD_SECONDS = 7200  # 2 hours threshold for disturbance detection
# BOOT_TIMER_FRAMES is calculated dynamically based on frame_rate 

# MAX_LEVEL and HP_LEVEL live in core.pet_stats, which the arena engine runs
# without pygame on the Omninet server.
from core.pet_stats import MAX_LEVEL, HP_LEVEL  # noqa: E402
EXPERIENCE_LEVEL = {0: 0, 1: 0, 2: 50, 3: 150, 4: 500, 5: 800, 6: 1000, 7: 1500, 8: 2000, 9: 3000, 10:5000}
ATK_LEVEL = {
    0: 0,   # Egg
    1: 0,   # Fresh
    2: 2,   # In-Training (10 // 4 = 2)
    3: 2,   # Rookie      (10 // 4 = 2)
    4: 3,   # Champion    (12 // 4 = 3)
    5: 3,   # Ultimate    (15 // 4 = 3)
    6: 4,   # Mega        (18 // 4 = 4)
    7: 5,   # Super Ultimate (20 // 4 = 5)
    8: 5    # Extra stage (20 // 4 = 5)
}

# Digimon Mini "terahit": the B-button count that produces the strongest
# attack pattern, out of a maximum of 31. The Mini's whole battle is a mash
# whose count picks Single (attack 1), Double (2), Triple (3) or Hyper (6);
# with every Digimon on a flat 6 HP a Hyper lands as a one-shot kill, so this
# is the device's skill ceiling, and it climbs with stage.
#
# Source: the official Ver.2.0+3.0 playbook, printed page 102, which gives the
# threshold per stage. Individual Digimon sit at or above their stage's figure
# - the per-form values are tabulated in utilities/DMM/DMM_RESEARCH.md - and the
# guide stops at LEVEL 6, so stage 7 is taken from the two hidden forms, which
# both read 29.
#
# NOT WIRED UP. get_minigame_strength grades the Dummy Bar on fixed 5/10/14
# cutoffs shared by every module; honouring this table means scaling those
# cutoffs by the pet's stage. Recorded now so the values are not lost.
TERAHIT_COUNT = {
    0: 0,    # Egg              - cannot battle
    1: 0,    # Fresh            - cannot battle
    2: 21,   # In-Training
    3: 21,   # Rookie
    4: 25,   # Champion
    5: 27,   # Ultimate
    6: 30,   # Mega
    7: 29,   # Super Ultimate   - the hidden LEVEL 7 forms
    8: 29    # Extra stage
}
TERAHIT_MAX_COUNT = 31  # the highest count the Mini's meter reads

# Weight at which the "Burpmon" 99g effect turns the pet into Burpmon, and the
# weight it has to fall back to before the pet returns to its own form. The
# Digimon Twin - the only device with this effect - turns a pet into it over
# 80 G (an Event sets the other pet to exactly 80), so the trigger is not the
# 99 g the field name suggests, and lets it out at 65 G or below (nhoko).
BURPMON_WEIGHT = 80
BURPMON_RECOVER_WEIGHT = 65
#=====================================================================
# UI Settings
#=====================================================================
# UI scaling values moved to runtime_globals (mutable at runtime)
# Font and background colors remain constant

FONT_COLOR_DEFAULT = (255, 255, 255)
FONT_COLOR_GRAY = (150, 150, 150)
FONT_COLOR_GREEN = (0, 231, 58)
FONT_COLOR_RED = (237, 83, 80)
FONT_COLOR_YELLOW = (255, 255, 0)
FONT_COLOR_BLUE = (0, 0, 255)
FONT_COLOR_ORANGE = (255, 200, 50)
#: The status power's colour by effort tiers reached (power_bonus_rule
#: "Effort Tiers"): none yet is the usual yellow; the last repeats past it.
EFFORT_TIER_COLORS = ((255, 255, 0), (150, 235, 90), (70, 225, 200), (90, 160, 255),
                      (190, 120, 255), (255, 120, 210), (255, 150, 50), (255, 80, 80))
BACKGROUND_COLOR = (198, 203, 173)

#=====================================================================
# Paths: General Resources
#=====================================================================
MODULES_FOLDER = "modules"
ATK_FOLDER = "assets/atk"
ATK_CRIT_FOLDER = "assets/atk_crit"

#=====================================================================
# Paths: UI Sprites
#=====================================================================
GIFT_PATH = "assets/pet/gift.png"
ALERT_ICON_PATH = "assets/pet/alert.png"
CALL_SIGN_INVERSE_PATH = "assets/pet/call_sign_inverted.png"

#=====================================================================
# Paths: Battle & Training Sprites
#=====================================================================
BOSS_MULTIPLIER = 1.5 

#=====================================================================
# Paths: Pet Sprites
#=====================================================================
DEAD_FRAME_PATH = "assets/pet/dead.png"
XAI_ICON_PATH = "assets/minigames/excite/xai.png"
TROPHIES_ICON_PATH = "assets/pet/trophies.png"


#=====================================================================
# Paths: UI Icons
#=====================================================================
HEART_EMPTY_ICON_PATH = "assets/pet/heart_empty.png"
HEART_HALF_ICON_PATH = "assets/pet/heart_half.png"
HEART_FULL_ICON_PATH = "assets/pet/heart_full.png"

#=====================================================================
# Paths: Scene Backgrounds
#=====================================================================
SPLASH_PATH = "assets/brand/splash.png"
MAIN_MENU_PATH = "assets/system/menu.png"

#=====================================================================
# Paths: Battle Scene Sprites
#=====================================================================

# Themed dummy charge bar sprites

# Head training specific sprites

BAG1_PATH = "assets/minigames/common/bag1.png"
BAG2_PATH = "assets/minigames/common/bag2.png"
BRICK1_PATH = "assets/minigames/punch/brick1.png"
BRICK2_PATH = "assets/minigames/punch/brick2.png"
ROCK1_PATH = "assets/minigames/punch/rock1.png"
ROCK2_PATH = "assets/minigames/punch/rock2.png"
TREE1_PATH = "assets/minigames/punch/tree1.png"
TREE2_PATH = "assets/minigames/punch/tree2.png"

#=====================================================================
# Paths: Training Sprites
#=====================================================================
HIT_ANIMATION_PATH = "assets/battle/hit.png"
KO_PATH = "assets/battle/ko.png"

#=====================================================================
# Paths: Additional Resources (previously hardcoded)
#=====================================================================
FONT_TTF_PATH = "assets/fonts/vpet_font.ttf"
FONT_ALT_TTF_PATH = "assets/fonts/vpet_font_alt.ttf"

#: The adapter icon, shown in the jogress slot a real device occupies.
SERIAL_PATH = "assets/system/serial.png"
UNKNOWN_SPRITE_PATH = "assets/pet/unknown.png"
OMNIPET_LOGO_PATH = "assets/brand/omnipet_logo.png"
DMC_SOUNDS_PATH = "assets/dmc_sounds"


#=====================================================================
# Discord / Online Settings
#=====================================================================
# Discord bot connection: the relay runs inside Omninet (owner, 2026-10-17)
# at <Omninet>/api/v1/discord, where the server has a bot token; the game
# takes Omninet's address (omninet_service, OMNIPET_OMNINET_URL overrides it)
DISCORD_API_PATH = "/api/v1/discord"
DISCORD_ENABLED = True
DISCORD_DEBUG = False  # Enable detailed Discord logging

# WiFi-Com battles are held back for 1.0 (owner, 2026-10-13): the Connect
# menu offers them only in debug mode, like the upcoming protocol lines
WIFICOM_BATTLES_RELEASED = False

# Discord UI
DISCORD_ROOM_REFRESH_RATE = 5  # Seconds between room list refreshes
DISCORD_POLL_RATE = 1  # Seconds between status polls

OMNINET_LOCAL_URL = "https://dev.omnipet.app.br/"
OMNINET_MAIN_URL = "https://omnipet.app.br"
