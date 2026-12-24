import os
import sys
import random
import weakref

# Defence-in-depth: on some Android emulators (notably Bluestacks) the
# entry-point script's ``sys.path.insert(0, '<app>/src')`` doesn't take
# effect before this module is imported, and the top-level
# ``from input.X import Y`` lines below fail with ModuleNotFoundError.
# Try several roots to locate the sibling ``input`` package and add its
# parent (i.e. ``src/``) to sys.path before the imports run.
def _ensure_src_on_path():
    candidates = []
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        # p4a may set __file__ to the .pyc inside __pycache__; walk up past it
        if os.path.basename(here) == "__pycache__":
            here = os.path.dirname(here)
        # here is now .../src/core/; parent is .../src/
        candidates.append(os.path.dirname(here))
        # also try grandparent in case we're nested one level deeper
        candidates.append(os.path.dirname(os.path.dirname(here)))
    except Exception:
        pass
    try:
        cwd = os.getcwd()
        candidates.append(os.path.join(cwd, "src"))
        candidates.append(cwd)
    except Exception:
        pass
    for src in candidates:
        try:
            if src and os.path.isdir(os.path.join(src, "input")) and src not in sys.path:
                sys.path.insert(0, src)
                return
        except Exception:
            continue

_ensure_src_on_path()

from models.game_console import GameConsole
from models.game_item import GameItem
from models.game_message import GameMessage
from models.game_sound import GameSound
from input.i2c_utils import I2CUtils
from input.input_manager import InputManager
from input.shake_detector import ShakeDetector

#=====================================================================
# Runtime (Non-Persistent) Global Variables
#=====================================================================

# --- Android Environment ---
APP_ROOT = ""  # Set to os.getcwd() on Android for absolute path building
# Auto-detected at import time: python-for-android always sets
# ANDROID_ARGUMENT in the process environment.  Detecting here (instead of
# relying on the entry point assigning it later) matters because module-level
# singletons below (e.g. InputManager, which enables the accelerometer on
# Android) are constructed during this import, before any entry-point code
# gets a chance to run.  The Android entry points still assign True
# explicitly, which is harmless.
IS_ANDROID = "ANDROID_ARGUMENT" in os.environ

KEYBOARD_MODE = 1
MOUSE_MODE = 2
TOUCH_MODE = 3
GPIO_MODE = 4
INPUT_MODE = KEYBOARD_MODE
INPUT_MODE_FORCED = False  # If True, INPUT_MODE won't auto-switch based on input device
#: Whether the last button pressed came from a gamepad (KEYBOARD_MODE covers
#: both): a gamepad has no keys to type with. A key or a typed character
#: from a real keyboard sets it back (input_manager.process_event).
GAMEPAD_INPUT = False

def use_virtual_keyboard() -> bool:
    """Return True when the on-screen virtual keyboard should be shown.

    Android relies on the native system keyboard (handled separately).
    Touch / GPIO modes have no physical keyboard; the virtual one is needed,
    and so is it in keyboard mode while the buttons come from a gamepad
    (a field focused by a pad); a real keyboard typing hides it again.
    Mouse mode and a real keyboard skip the overlay.
    """
    if IS_ANDROID:
        return False
    if INPUT_MODE == KEYBOARD_MODE:
        return GAMEPAD_INPUT
    return INPUT_MODE in (TOUCH_MODE, GPIO_MODE)

# --- Resolution and Scaling (Mutable) ---
SCREEN_WIDTH = 240
SCREEN_HEIGHT = 240
UI_SCALE = 1.0
# The internal canvas the scenes render to (SCREEN_WIDTH x SCREEN_HEIGHT).
# The main loop scales this onto the actual window each frame, so the render
# resolution and the window size can differ.  Set during display setup.
render_surface = None
# The render resolution the currently-loaded save was written at.  Pet/poop
# coordinates are absolute pixels, so when a save written at a different
# resolution is loaded they must be re-placed for the current dimensions.
# Set by game_globals.load(); consumed when the game scene is (re)entered.
save_render_resolution = None
PET_WIDTH = 48
PET_HEIGHT = 48
# How many Digimon the scene on screen fields (a battle's fighters), when it
# is not the whole party: PET_WIDTH/HEIGHT are sized for them instead
# (utils.pet_utils.set_field_scene). None: the party.
field_count = None
# Boss render size: PET size * BOSS_MULTIPLIER snapped to the pixel-perfect
# ladder (see utils.sprite_utils.snap_pet_sprite_size).
PET_WIDTH_BOSS = 96
PET_HEIGHT_BOSS = 96
MENU_ICON_SIZE = 24
OPTION_ICON_SIZE = 48
FONT_SIZE_SMALL = 24
FONT_SIZE_MEDIUM = 28
FONT_SIZE_LARGE = 40

# --- Scene and State Control ---
game_state = "boot"
game_state_update = False
# When set, SceneShop opens inside Omninet's shop on this shelf ("modules"):
# the egg selection with no module to hatch from. Consumed once.
shop_start = None
# When set, SceneBattle opens on this view instead of its main menu:
# (view name, kwargs), e.g. ("specials", {"module_name": "IC"}) as the
# training Bonus list's BACK leaves it.  Consumed once, then cleared.
scene_battle_initial_view = None
#: (module name, shop name): the Shop opens on this one-visit shop (the iC's
#: DigiShops after a connection) and leaving it closes it.
shop_visit = None
# "bonus": SceneTraining opens on the iC's first minigame (BONUS_MODES), and
# training_bonus_return is the SceneBattle view (as above) its EXIT returns
# to.  Both consumed once, then cleared.
scene_training_initial_view = None
training_bonus_return = None
# If set, SceneEggSelection jumps directly into that module's egg picker,
# bypassing the category selection step.  Cleared after consumption.
preselected_module = None

# --- Main Menu Navigation ---
main_menu_index = -1

# --- Menu Selections ---
strategy_index = 0   # legacy: the scenes keep their own (strategy_by_scene)
#: Each scene's ALL (0) / NEED (1) strategy, by scene ("training",
#: "inventory"): owner, 2026-11-08, "make it scene based not global";
#: read through utils.pet_utils.scene_strategy
strategy_by_scene = {}
training_focus = None  # the minigame (TRAINING_MODES or BONUS_MODES key) the menu reopens on

# --- Runtime-only Assets and Selections ---
selected_pets = []
misc_sprites = {}
pet_sprites = {}
# Each pet's right-facing frames, {left frame surface: right frame surface}
# (utils.sprite_utils.pair_right_frames); a frame without one is mirrored.
pet_sprites_right = {}
# The whole set of a pet drawn in a format of its device's own (`_kun`, `_chi`:
# utils.pet_formats), {pet: (format, {own frame: surface})} with every frame,
# for the poses beyond the `_dmc` 0-15 of pet_sprites.
# Weak keys: a pet a scene drops (an arena or friend's) takes its entry along.
pet_own_frames = weakref.WeakKeyDictionary()
# Burpmon changes waiting for the main screen, {pet: {"frames": the form it
# left, "module"}} (models.game_pet._keep_burpmon_change; ui.item_use_anim
# plays the Twin's shake and smoke).
burpmon_changes = {}
# Evolutions waiting for the evolution cutscene (records of
# utils.evolution_shows, or a demo's ui.evolution.EvolutionShow), played in
# order by scenes.scene_evolution.
evolution_shows = []
# Android: the evolutions the party took while the game was away (records of
# utils.evolution_shows, in the order they happened), offered before the main
# screen by scenes.scene_away_evolutions.
away_evolutions = []
last_headtohead_pattern = random.randint(0, 5)
special_encounter = []
# A C'mon Switch close-up on the main game screen: {"pet": ..., "start":
# monotonic seconds}, or None (utils.accessory_utils).
pet_closeup = None
# A battle-run event being started: {"name", "item", "item_quantity",
# "reward_round"}; the special encounter it starts takes it over
# (battle.battle_encounter). None otherwise.
special_run = None
# The event a battle being started belongs to: {"id", "encounter": [module,
# area, round]}; the special encounter it starts takes it over, so a win counts
# for the event chains (utils.event_utils). None otherwise.
special_event = None
# A card-battle event being started: {"module", "event_id", "name",
# "opponent", "opponent_version"}; the battle takes it over and fights that
# monster (battle.battle_encounter, utils.card_battle). None otherwise.
card_battle = None
# A Friend just won in a special encounter, waiting to be celebrated on the
# main game screen: {"name": ..., "module": ...}.  Runtime only — the Friend
# itself is already recorded in the save; this is just the little show.
friend_celebration = None
# The Care scene's CLEAN, waiting for the main screen: True starts the game's
# own flush there (scenes.scene_care, owner 2026-12-18: the poops are on the
# main screen, so the flush plays there).
care_flush = False

# --- Global Managers ---
game_sound = GameSound()
game_console = GameConsole()
game_message = GameMessage()
game_input = InputManager()
game_modules = {}
#: Installed modules this game is too old to run, by folder: {folder: the
#: Omnipet version module.json asks for} (utils.module_utils.load_modules).
blocked_modules = {}
game_pet_eating = {}

default_items = {
    # The id and sprite keep their original names: saved inventories reference
    # the id, and the artwork is shipped under the old filename. Only what the
    # player reads changed.
    "protein": GameItem(
        id="default-protein",
        name="Food",
        description="Basic food. Refills hunger.",
        sprite_name="protein.png",
        module="core",
        effect="status_change",
        status="hunger",
        amount=1,
        boost_time=0,
        component_item=""
    ),
    "vitamin": GameItem(
        id="default-vitamin",
        name="Vitamin",
        description="Basic food. Refills strength.",
        sprite_name="vitamin.png",
        module="core",
        effect="status_change",
        status="strength",
        amount=1,
        boost_time=0,
        component_item=""
    )
}

# --- Pet/Gameplay Flags ---
pet_alert = False
show_hearts = False

# --- Hardware/Input ---
i2c = I2CUtils()
shake_detector = ShakeDetector(i2c)
last_input_frame = 0

#=====================================================================
# Resolution Update Helper
#=====================================================================
def party_pet_size(count: int) -> int:
    """The size (px, square) a party of *count* is drawn at on the main
    screen, where the Digimon share one row (owner, 2026-11-11, from the
    240x240 screen: one at 96 "a little too big", two at 48 "too small",
    three "ok", four "fantastic", five at 32 "too small, a lot of empty
    space", six "good"). At 1x:

        1      80
        2      64
        3-5    48
        6 on   32

    Always a multiple of 16, the Dot and Color art's own pixel; HD art takes
    the nearest proportional size (sprite_utils.scale_sprite_pixel_perfect).
    Scaled by UI_SCALE and snapped to that ladder."""
    from utils.sprite_utils import snap_pet_sprite_size
    base = 80 if count <= 1 else 64 if count == 2 else 48 if count <= 5 else 32
    return snap_pet_sprite_size(int(base * UI_SCALE))


def field_pet_size(count: int) -> int:
    """The size (px, square) *count* Digimon are drawn at where each has a
    lane of its own, one under the other (a battle, a training): 48 up to
    four, 32 for five and six (constants.FIELD_LIMIT); never 16, which ruins
    the HD sprites. A lone fighter stays at 48: its opponents share the
    screen. Scaled by UI_SCALE and snapped to the ladder."""
    from utils.sprite_utils import snap_pet_sprite_size
    return snap_pet_sprite_size(int((48 if count <= 4 else 32) * UI_SCALE))


def update_resolution_constants(width: int = None, height: int = None) -> None:
    """
    Update resolution-dependent runtime values.
    Call this after display setup to scale UI elements.
    
    If width/height not provided, uses values from game_globals.configuration.
    """
    global SCREEN_WIDTH, SCREEN_HEIGHT, UI_SCALE
    global MENU_ICON_SIZE, OPTION_ICON_SIZE
    global FONT_SIZE_SMALL, FONT_SIZE_MEDIUM, FONT_SIZE_LARGE
    global PET_WIDTH, PET_HEIGHT, PET_WIDTH_BOSS, PET_HEIGHT_BOSS

    # Get resolution from configuration if not provided
    if width is None or height is None:
        try:
            from core import game_globals
            config = game_globals.configuration
            width = config.screen_width
            height = config.screen_height
        except (ImportError, AttributeError):
            width = width or 240
            height = height or 240

    SCREEN_WIDTH = width
    SCREEN_HEIGHT = height
    UI_SCALE = height / 240.0

    MENU_ICON_SIZE = int(24 * UI_SCALE)
    OPTION_ICON_SIZE = int(48 * UI_SCALE)

    FONT_SIZE_SMALL = int(24 * UI_SCALE)
    FONT_SIZE_MEDIUM = int(28 * UI_SCALE)
    FONT_SIZE_LARGE = int(40 * UI_SCALE)

    # The slot a pet is drawn in, from how many pets are actually in the party
    # rather than the Max Pets setting — a party of two on a device configured
    # for six was being drawn at the six-pet size for no reason. The divisor
    # still floors at 4 so a lone pet does not fill the screen. The result is
    # snapped to the pixel-perfect ladder (16/32/48*k); the boss size gets its
    # own snap since BOSS_MULTIPLIER (1.5x) lands between ladder steps.
    from utils.sprite_utils import snap_pet_sprite_size
    try:
        from core import game_globals
        if field_count:
            # A battle: the Digimon that fight, one lane each.
            PET_WIDTH = PET_HEIGHT = field_pet_size(field_count)
        else:
            party = len([p for p in game_globals.pet_list
                         if getattr(p, "state", None) != "dead"])
            # Before a save is loaded the party is empty; Max Pets is the best
            # guess available then, and load() recomputes once the pets exist.
            slots = party or max(game_globals.configuration.max_pets, 2)
            PET_WIDTH = PET_HEIGHT = party_pet_size(slots)
    except Exception:
        PET_WIDTH = PET_HEIGHT = snap_pet_sprite_size(height // 2)
    # The boss is sized from the standard Digimon (48 px at 1x), whatever the
    # party's own size.
    standard = snap_pet_sprite_size(int(48 * UI_SCALE))
    try:
        from core import constants
        boss_target = standard * constants.BOSS_MULTIPLIER
    except Exception:
        boss_target = standard * 1.5
    # A whole multiple of the standard Digimon, rounded up (1.5x is 2x: 96)
    import math
    PET_WIDTH_BOSS = PET_HEIGHT_BOSS = max(PET_WIDTH, int(math.ceil(boss_target / standard)) * standard)

    # Also update combat constants if available
    try:
        import battle.combat_constants as battle_constants
        if hasattr(battle_constants, "update_combat_constants"):
            battle_constants.update_combat_constants()
    except Exception:
        pass