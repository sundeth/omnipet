"""
Scene Tutorial
Interactive tutorial scene that guides players through game mechanics.
Uses embedded scenes and custom dialog/focus overlays.

Reworked for UI rework 3.0 (2026-11-29), after every scene it shows: the
dialog is a plate in the frame's look whose lines arrive in turn
(ui.components.tutorial_dialog), the highlight is a hole with cut corners and
the standard cursor's corners sliding from one part to the next
(tutorial_focus), SKIP is a frame plate in the dialog's corner or a free
corner of the screen (ui.components.skip_overlay; ui.press's press, START
too). Every step names what the 1.1 scenes show (their titles, tabs, buttons
and icons) and points at it; the words that depend on the input (press A,
click, tap) are read when shown (``_by_input``).

The owner's answers of 2026-12-01: SKIP reads "SKIP" in every input mode
(START still skips); B does nothing in the dialog; the player's own party is
put aside from the start (a Replay showed it walking round the professor
until the egg came); and the tutorial leaves the save as it found it. As the
game's scene it holds the player's progress (core.game_globals.progress_hold:
nothing is saved, recorded in the Digidex or claimed from Omninet while it
runs) and keeps a copy of it (PROGRESS_KEYS), put back when it is finished or
skipped, before its one save. What it gives is kept: show_tutorial off, and
on a fresh build the module bought in its shop, installed and owned.
"""

import copy
import os
import pickle

import pygame

from ui.windows.window_background import WindowBackground
from ui.ui_manager import UIManager
from ui.components.tutorial_dialog import TutorialDialog
from ui.components.skip_overlay import SkipOverlay
from core import game_globals, runtime_globals
from models.game_pet import GamePet
from models.game_module import GameModule
from utils import navigation_utils
from scenes.tutorial_scenes.tutorial_focus import TutorialFocus
from scenes.tutorial_scenes.tutorial_sprite import TutorialSprite

#: The 240 square's edge gap of SKIP when it stands alone (1x)
SKIP_EDGE = 4

#: The save's keys that hold the player's progress (core.game_globals.save):
#: the tutorial puts each back as it found it, finished or skipped (owner,
#: 2026-12-01). Its Digimon would leave their quests, victories, unlocks,
#: journey places and the day's item check in them. The party and its poop
#: are put back apart (the same lists); show_tutorial is the tutorial's
#: outcome; the account (purchases, coins, contribution points, the shop's
#: caches) is Omninet's and the settings are the player's: the tutorial
#: changes neither (a module bought in its shop is the player's to keep).
PROGRESS_KEYS = ("traited", "generations", "gcell_fragments", "items_day", "battle_area", "battle_round",
                 "last_adventure_module", "unlocks", "xai", "xai_date", "inventory", "battle_effects",
                 "redeemed_codes", "quests", "event", "event_time", "total_victories", "versus_progress",
                 "friends", "event_progress", "friend_event_pending", "card_collection", "card_cooldowns",
                 "currency", "shop_access")

#: The presses the game answers with a sound (vpet.VirtualPetGame.SOUNDED_INPUTS):
#: while a dialog shows the tutorial answers them itself
SOUNDED_INPUTS = frozenset({"UP", "DOWN", "LEFT", "RIGHT", "A", "B", "START", "SELECT",
                            "X", "Y", "L", "R", "LCLICK", "RCLICK"})


class SceneTutorial:
    """
    Interactive tutorial scene that guides players through game mechanics.

    Uses a step-based system where each step can:
    - Display dialog messages
    - Show/animate sprites
    - Focus on UI elements
    - Embed and control other game scenes
    - Wait for specific player actions
    """

    # Tutorial step types
    STEP_DIALOG = "dialog"
    STEP_DIALOG_TOP = "dialog_top"  # Dialog at top of screen
    STEP_SPRITE_SHOW = "sprite_show"
    STEP_SPRITE_HIDE = "sprite_hide"
    STEP_SPRITE_MOVE = "sprite_move"
    STEP_SPRITE_REPLACE = "sprite_replace"
    STEP_FOCUS_ON = "focus_on"
    STEP_FOCUS_OFF = "focus_off"
    STEP_FOCUS_WAIT = "focus_wait"  # Focus and wait for fade-in before continuing
    STEP_SCENE_SWITCH = "scene_switch"
    STEP_BLOCK_INPUT = "block_input"
    STEP_UNBLOCK_INPUT = "unblock_input"
    STEP_WAIT_ACTION = "wait_action"
    STEP_WAIT_FRAMES = "wait_frames"
    STEP_CALLBACK = "callback"
    STEP_PET_CREATE = "pet_create"
    STEP_PET_EVOLVE = "pet_evolve"
    STEP_PLAY_SOUND = "play_sound"
    STEP_SET_CALL_SIGN = "set_call_sign"
    STEP_ADD_COINS = "add_coins"  # Add coins to player

    def __init__(self) -> None:
        """Initialize the tutorial scene."""
        self.background = WindowBackground(True)

        # UI Manager with GRAY theme for main game
        self.ui_manager = UIManager(theme="GRAY")
        # Disable external border for tutorial - we need to see the scene below
        self.ui_manager.show_external_border = False

        # The SKIP plate - a visible way out in every input mode ("SKIP"; a
        # click or a tap on it skips, START presses it). It skips as START
        # does: it used to leave the tutorial's Digimon in the party and the
        # Tutorial module loaded.
        self._skip_overlay = SkipOverlay(on_skip=self.skip_tutorial)

        # The words: along the bottom (default) and along the top; SKIP sits
        # in the corner of the one that shows
        self.dialog = TutorialDialog(anchor="bottom")
        self.dialog_top = TutorialDialog(anchor="top")
        for dialog in (self.dialog, self.dialog_top):
            dialog.corner_size = self._skip_overlay.size
            self.ui_manager.add_component(dialog)
        self.ui_manager.add_component(self._skip_overlay)

        self.focus = TutorialFocus()
        self.professor_sprite = TutorialSprite()
        self.extra_sprite = TutorialSprite()  # For Agumon, egg, etc.

        # UI scaling
        self.ui_scale = runtime_globals.UI_SCALE

        # Embedded scene
        self.embedded_scene = None
        self.embedded_scene_name = None
        self.block_scene_input = True

        # Tutorial state
        self.current_step_index = 0
        self.steps = []
        self.waiting_for_action = None  # Action name we're waiting for
        self.wait_frames = 0
        self.tutorial_complete = False

        # Focus timing - wait for focus fade-in before showing dialog
        self.focus_delay_frames = int(game_globals.configuration.frame_rate * 0.4)  # 0.4 second delay
        self.waiting_for_focus = False  # True when waiting for focus animation

        # Tutorial module and pet
        self.tutorial_module = None
        self.tutorial_pet = None
        self.original_pet_list = None  # Store original pets
        self.original_poop_list = None  # and their poop: the tutorial makes and cleans its own

        # The player's game, as the tutorial found it. As the game's scene
        # (vpet changed to "tutorial") it holds the player's progress until
        # it is finished or skipped (nothing saved, recorded or claimed;
        # core.game_globals.progress_hold) and puts the party aside at once,
        # so a Replay's introduction shows the professor alone. One built on
        # its own (a test, a scene sweep) leaves the game's state be until
        # its egg comes, as before.
        self._released = False
        self._found = self._take_progress()
        self._modules_found = set(runtime_globals.game_modules)
        if runtime_globals.game_state == "tutorial":
            game_globals.progress_hold = self._holds_progress
            self._put_party_aside()

        # Build tutorial steps
        self._build_tutorial_steps()
        self._place_skip()

        runtime_globals.game_console.log("[SceneTutorial] Initialized with step-based system")

    # =========================================================================
    # WORDS
    # =========================================================================

    @staticmethod
    def _by_input(buttons, mouse=None, touch=None):
        """Words read when they are shown: *buttons* with keys, a pad or the
        GamePi's buttons, *mouse* with the mouse, *touch* by touch (Android)."""
        def say():
            mode = runtime_globals.INPUT_MODE
            if getattr(runtime_globals, "IS_ANDROID", False) or mode == runtime_globals.TOUCH_MODE:
                return touch or mouse or buttons
            if mode == runtime_globals.MOUSE_MODE:
                return mouse or buttons
            return buttons
        return say

    def _build_tutorial_steps(self):
        """Build the list of tutorial steps."""
        self.steps = []
        add = self.steps.append
        fps = game_globals.configuration.frame_rate
        half = self.focus_delay_frames // 2

        # ===== PART 1: Introduction with Professor =====
        add((self.STEP_SCENE_SWITCH, "maingame"))
        add((self.STEP_BLOCK_INPUT, None))

        # Show professor at center, bottom aligned with pet area
        add((self.STEP_CALLBACK, self._show_professor_intro))
        add((self.STEP_DIALOG, ["Hello there! Welcome to the world of VPets!",
                                "My name is Shrub! People call me the VPET PROF!"]))

        # Professor walks left, swaps sprite, Agumon appears
        add((self.STEP_CALLBACK, self._move_professor_left))
        add((self.STEP_WAIT_FRAMES, int(fps * 1.5)))
        add((self.STEP_SPRITE_REPLACE, ("professor", "assets/ui/tutorial/professor2.png")))
        add((self.STEP_CALLBACK, self._show_agumon))
        add((self.STEP_DIALOG, ["This world is inhabited mostly by creatures called *Digimon*!",
                                "For some people, Digimon are virtual pets. Others are watching anime too much.",
                                "Myself... I study Digimon as a profession.",
                                "Don't worry, I don't need your name, for now."]))
        add((self.STEP_SPRITE_HIDE, "extra"))
        add((self.STEP_DIALOG, ["Let's play a little tutorial to get things started."]))

        # Load tutorial module and create egg pet
        add((self.STEP_CALLBACK, self._load_tutorial_module))
        add((self.STEP_PET_CREATE, None))
        add((self.STEP_CALLBACK, self._show_tutorial_pet))
        add((self.STEP_DIALOG, ["Here's an egg I'm taking care of. Isn't it pretty? Ohh, it's moving!"]))

        # Force egg to hatch
        add((self.STEP_CALLBACK, self._force_egg_hatch))
        add((self.STEP_PET_EVOLVE, 1))  # Wait for evolution to stage 1 (Botamon)

        # The call sign lights: the highlight on it, then on Status
        add((self.STEP_SET_CALL_SIGN, True))
        add((self.STEP_PLAY_SOUND, "call"))
        add((self.STEP_FOCUS_WAIT, self._focus_call_sign))
        add((self.STEP_DIALOG_TOP, ["Botamon has hatched! The *call sign*, bottom right, lit up: it needs "
                                    "something."]))
        add((self.STEP_FOCUS_WAIT, self._focus_status_menu))
        add((self.STEP_DIALOG, ["Let's find out what. Open *STATUS*: the first icon at the top."]))
        add((self.STEP_CALLBACK, self._enable_status_menu_selection))
        add((self.STEP_WAIT_ACTION, "enter_status"))

        # ===== PART 2: Status Scene =====
        add((self.STEP_SCENE_SWITCH, "status"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, half))
        add((self.STEP_DIALOG, ["This is *STATUS*: everything about your Digimon."]))

        # The plate under the title, its two columns, the strip, EXIT: the
        # highlight slides from one to the next
        add((self.STEP_FOCUS_WAIT, self._focus_basic_info))
        add((self.STEP_DIALOG, ["At the top: its name, Evolution Stage, Attribute, age and weight."]))
        add((self.STEP_FOCUS_WAIT, self._focus_care_info))
        add((self.STEP_DIALOG_TOP, ["On the left, its care: *HUNGER*, *STRENGTH* and *EFFORT*.",
                                    "All empty: Botamon is hungry, its Strength is low and it has no Effort "
                                    "yet."]))
        add((self.STEP_FOCUS_WAIT, self._focus_battle_info))
        add((self.STEP_DIALOG_TOP, ["On the right, its battle record: *POWER*, *BATTLES*, its win rates and "
                                    "*DP*."]))
        add((self.STEP_FOCUS_WAIT, self._focus_pet_list))
        add((self.STEP_DIALOG_TOP, ["Along the bottom, your Digimon: with more than one, pick whose status "
                                    "to see."]))
        add((self.STEP_FOCUS_WAIT, self._focus_exit_button))
        add((self.STEP_DIALOG, ["We know what Botamon needs: it's hungry!",
                                "Press *EXIT*, top right, to go back."]))
        add((self.STEP_CALLBACK, self._enable_status_exit))
        add((self.STEP_WAIT_ACTION, "exit_status"))

        # ===== PART 3: Back to Main Game, Open Inventory =====
        add((self.STEP_SCENE_SWITCH, "maingame"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, half))
        add((self.STEP_FOCUS_WAIT, self._focus_inventory_menu))
        add((self.STEP_DIALOG, ["Let's feed it. Open the *INVENTORY*: the meat, second at the top."]))
        add((self.STEP_CALLBACK, self._enable_inventory_menu_selection))
        add((self.STEP_WAIT_ACTION, "enter_inventory"))

        # ===== PART 4: Inventory Scene =====
        add((self.STEP_SCENE_SWITCH, "inventory"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, half))
        add((self.STEP_DIALOG, ["This is the *INVENTORY*: the items you have."]))

        add((self.STEP_FOCUS_WAIT, self._focus_item_list))
        add((self.STEP_DIALOG, ["Your items, a row each. Food and Vitamin never run out."]))
        add((self.STEP_FOCUS_WAIT, self._focus_filter_tabs))
        add((self.STEP_DIALOG, ["The tabs on the left sort them: all, food, care, battle, evolution, "
                                "other."]))
        add((self.STEP_FOCUS_WAIT, self._focus_inventory_strip))
        add((self.STEP_DIALOG_TOP, ["Below the list, who takes the item: Botamon, with the hearts it fills."]))
        add((self.STEP_FOCUS_WAIT, self._focus_description_panel))
        add((self.STEP_DIALOG_TOP, ["And along the bottom, what the chosen item does."]))

        # USE on the Food's row
        add((self.STEP_FOCUS_WAIT, self._focus_first_item_and_use))
        add((self.STEP_DIALOG, ["Let's give Botamon some Food.",
                                self._by_input("The Food is chosen: press *A* to use it.",
                                               "Click *USE* on the Food's row.",
                                               "Tap *USE* on the Food's row.")]))
        add((self.STEP_CALLBACK, self._enable_inventory_use_protein))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "use_item"))

        # ===== PART 5: Feed Vitamin =====
        add((self.STEP_SCENE_SWITCH, "maingame"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, fps))  # Botamon eats
        add((self.STEP_FOCUS_WAIT, self._focus_inventory_menu))
        add((self.STEP_DIALOG, ["Its *Strength* is still low: a Vitamin fills it. Open the *INVENTORY* again."]))
        add((self.STEP_CALLBACK, self._enable_inventory_menu_selection))
        add((self.STEP_WAIT_ACTION, "enter_inventory"))

        add((self.STEP_SCENE_SWITCH, "inventory"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, half))
        # The Vitamin chosen, so its row shows USE
        add((self.STEP_CALLBACK, self._select_second_inventory_item))
        add((self.STEP_FOCUS_WAIT, self._focus_second_item_and_use))
        add((self.STEP_DIALOG, [self._by_input("Now the Vitamin: press *A* to use it.",
                                               "Now click *USE* on the Vitamin's row.",
                                               "Now tap *USE* on the Vitamin's row.")]))
        add((self.STEP_CALLBACK, self._enable_inventory_use_vitamin))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "use_item"))

        # ===== PART 6: Evolution to Koromon =====
        add((self.STEP_SCENE_SWITCH, "maingame"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, fps))  # Botamon takes the Vitamin

        add((self.STEP_SET_CALL_SIGN, False))
        add((self.STEP_FOCUS_WAIT, self._focus_call_sign))
        add((self.STEP_DIALOG_TOP, ["Botamon has all it needs: the call sign went out."]))
        add((self.STEP_FOCUS_OFF, None))

        # Force evolution to Koromon
        add((self.STEP_PLAY_SOUND, "evolution"))
        add((self.STEP_CALLBACK, self._force_evolution_to_koromon))
        add((self.STEP_PET_EVOLVE, 2))  # Wait for evolution to stage 2 (Koromon)

        # ===== PART 6.5: Poop Tutorial =====
        add((self.STEP_DIALOG, ["Look, it evolved into Koromon! But wait, something happened..."]))
        add((self.STEP_CALLBACK, self._force_poop))
        add((self.STEP_WAIT_FRAMES, fps))  # the poop lands
        add((self.STEP_DIALOG, ["Oh no! Koromon made a mess!",
                                "Digimon poop now and then. Left there, it can make them sick!"]))
        add((self.STEP_FOCUS_WAIT, self._focus_poop_button))
        add((self.STEP_DIALOG, ["Let's clean up: press the *poop* icon, top right."]))
        add((self.STEP_CALLBACK, self._enable_poop_cleaning))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "clean_poop"))

        # Wait for cleaning animation to complete
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "cleaning_complete"))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_DIALOG, ["Good job! Keep an eye on your Digimon and clean up often.",
                                "A happy, healthy Digimon is a strong Digimon!"]))

        # ===== PART 7: Training =====
        add((self.STEP_FOCUS_WAIT, self._focus_training_menu))
        add((self.STEP_DIALOG, ["Now it's the perfect time to train!",
                                "Open *TRAINING*: the punching bag, third at the top."]))
        add((self.STEP_CALLBACK, self._enable_training_menu_selection))
        add((self.STEP_WAIT_ACTION, "enter_training"))

        # ===== Training Scene =====
        add((self.STEP_SCENE_SWITCH, "training"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, half))
        add((self.STEP_DIALOG, ["This is *TRAINING*. Each tile is a minigame."]))

        # Setup training mode BEFORE user clicks - this enables TutorialDummyTraining
        add((self.STEP_CALLBACK, self._setup_training_phase))
        add((self.STEP_FOCUS_WAIT, self._focus_dummy_training))
        add((self.STEP_DIALOG, ["Let's start with the first one: *DUMMY*."]))
        add((self.STEP_CALLBACK, self._enable_training_button_selection))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "enter_dummy_training"))

        # The Dummy started: READY, then the charge
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "training_charge_phase"))
        add((self.STEP_DIALOG, [self._by_input("Press *A* again and again to fill the bar!",
                                               "Click again and again to fill the bar!",
                                               "Tap again and again to fill the bar!")]))
        add((self.STEP_CALLBACK, self._enable_training_charging))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "training_complete"))
        # Wait for training animation to finish (attack, impact, result phases)
        add((self.STEP_WAIT_ACTION, "training_animation_done"))

        # ===== Back to Main Game after Training =====
        add((self.STEP_SCENE_SWITCH, "maingame"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_DIALOG, ["Well done! Training well gives a Digimon *Effort*.",
                                "Effort makes it stronger, and it can change what it evolves into."]))
        add((self.STEP_FOCUS_WAIT, self._focus_status_menu))
        add((self.STEP_DIALOG, ["Let's look at its *STATUS* again."]))
        add((self.STEP_CALLBACK, self._enable_status_menu_selection))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "enter_status"))

        # ===== Status Scene - Check Stats =====
        add((self.STEP_SCENE_SWITCH, "status"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, half))
        add((self.STEP_FOCUS_WAIT, self._focus_care_info))
        add((self.STEP_DIALOG_TOP, ["Koromon's hearts are filling up!",
                                    "Training raised its *Strength* and gave it *Effort*."]))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, half))

        # Auto-return to main game
        add((self.STEP_SCENE_SWITCH, "maingame"))

        # ===== PART 8: Evolution to Agumon =====
        add((self.STEP_PLAY_SOUND, "evolution"))
        add((self.STEP_CALLBACK, self._force_evolution_to_agumon))
        add((self.STEP_PET_EVOLVE, 3))  # Wait for evolution to stage 3 (Agumon)
        add((self.STEP_DIALOG, ["Koromon evolved into Agumon!",
                                "A Digimon can evolve into many forms, by how it is cared for.",
                                "Feeding, training, battling: everything counts!",
                                "Some forms even need a certain time of day!"]))

        # ===== PART 9: Battling =====
        add((self.STEP_FOCUS_WAIT, self._focus_battle_menu))
        add((self.STEP_DIALOG, ["Agumon is strong enough to battle!",
                                "Open *BATTLE*: the trophy, fourth at the top."]))
        add((self.STEP_CALLBACK, self._enable_battle_menu_selection))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "enter_battle"))

        # ===== Battle Scene: the tabs =====
        add((self.STEP_SCENE_SWITCH, "battle"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, half))
        add((self.STEP_FOCUS_WAIT, self._focus_battle_tabs))
        add((self.STEP_DIALOG, ["This is *BATTLE*. Its tabs hold every kind of battle:",
                                "*ADVENTURE*, your modules' journeys; *ARENA*, the online seasons;",
                                "*LINK*, battles with friends and real devices."]))
        add((self.STEP_FOCUS_WAIT, self._focus_adventure_mode))
        add((self.STEP_DIALOG, ["Open the Tutorial's adventure."]))
        add((self.STEP_CALLBACK, self._enable_adventure_selection))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "select_adventure"))

        # ===== The adventure's screen: FIGHT =====
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_WAIT, self._focus_fight_button))
        add((self.STEP_DIALOG_TOP, ["Each area of the trail holds its battles. Press *FIGHT*!"]))
        add((self.STEP_CALLBACK, self._enable_fight_selection))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "select_fight"))

        # The battle plays out (the Tutorial's has no charge)
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_ACTION, "battle_complete"))

        # ===== Back to Main Game after Battle =====
        add((self.STEP_SCENE_SWITCH, "maingame"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_DIALOG, ["Here comes the winner!",
                                "Battles can unlock evolutions and earn special items!",
                                "I think you are ready to begin your own journey!"]))

        # ===== PART 10: Module Shop (if needed) =====
        add((self.STEP_CALLBACK, self._check_modules_for_shop))

    def _build_shop_tutorial_steps(self):
        """Build shop tutorial steps if player has no modules."""
        add = self.steps.append
        half = self.focus_delay_frames // 2
        add((self.STEP_DIALOG, ["It seems you don't have any modules yet.",
                                "Modules are the core of *Omnipet*.",
                                "They hold everything needed to play!",
                                "Let's get your first module from the Shop."]))

        # The Shop's icon is at the bottom: the words at the top
        add((self.STEP_FOCUS_WAIT, self._focus_shop_menu))
        add((self.STEP_DIALOG_TOP, ["Open the *SHOP*: the fourth icon at the bottom."]))
        add((self.STEP_CALLBACK, self._enable_shop_menu_selection))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "enter_shop"))

        # ===== Shop Scene: the front =====
        add((self.STEP_SCENE_SWITCH, "shop"))
        add((self.STEP_BLOCK_INPUT, None))
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_WAIT_FRAMES, half))
        add((self.STEP_DIALOG, ["This is the *SHOP*.",
                                "Omninet sells modules, items, minigames and backgrounds."]))
        if game_globals.is_free_mode():
            add((self.STEP_DIALOG, ["In Free Mode every module is free!"]))
        else:
            add((self.STEP_DIALOG, ["Your first module is free!",
                                    "After that, you earn Coins by battling, evolving Digimon and finding "
                                    "secrets!"]))

        # Omninet's door
        add((self.STEP_FOCUS_WAIT, self._focus_omninet_door))
        add((self.STEP_DIALOG, ["Enter *Omninet*'s shop."]))
        add((self.STEP_CALLBACK, self._enable_omninet_door))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "enter_omninet"))

        # ===== Omninet's MODULES shelf =====
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_BLOCK_INPUT, None))

        # The module bought downloads at once: the player stays in the shop
        # (the way out is refused) until it is installed.
        add((self.STEP_FOCUS_WAIT, self._focus_module_shelf))
        add((self.STEP_DIALOG_TOP, ["Choose your first module, pick wisely!",
                                    "Then press *GET* on its card. It installs right away."]))
        add((self.STEP_CALLBACK, self._enable_module_choice))
        add((self.STEP_UNBLOCK_INPUT, None))
        add((self.STEP_WAIT_ACTION, "install_module"))

        # Turn off focus after the install
        add((self.STEP_FOCUS_OFF, None))
        add((self.STEP_BLOCK_INPUT, None))
        self._build_tutorial_ending_steps()

    def _build_tutorial_ending_steps(self):
        """Build the ending steps for the tutorial."""
        self.steps.append((self.STEP_DIALOG, ["You did it! Your first module is installed!",
                                              "You are ready to start your own journey!"]))
        self._build_common_ending_steps()

    def _build_common_ending_steps(self):
        """Build common ending steps."""
        self.steps.append((self.STEP_DIALOG, ["Replay this tutorial any time from the *LIBRARY*'s *SETTINGS* tab, "
                                              "under Gameplay.",
                                              "Guides are in the Documentation folder, beside the game.",
                                              "Keep caring, exploring and evolving!",
                                              "Take care, and see you in the arena!"]))
        self.steps.append((self.STEP_CALLBACK, self._complete_tutorial))

    # =========================================================================
    # THE PLAYER'S GAME (owner, 2026-12-01: the tutorial leaves it untouched)
    # =========================================================================

    def _holds_progress(self):
        """core.game_globals.progress_hold: while this tutorial is the game's
        scene and not finished or skipped. Leaving it by any other way lets
        go too (the game changed scene: game_state is no longer "tutorial")."""
        return not self._released and runtime_globals.game_state == "tutorial"

    def _put_party_aside(self):
        """The player's party and its poop off the screen, kept to be put
        back as they are (the same lists of the same pets), finished or
        skipped. Once: the egg's step finds them already aside."""
        if self.original_pet_list is not None:
            return
        self.original_pet_list = list(game_globals.pet_list or [])
        self.original_poop_list = list(game_globals.poop_list or [])
        game_globals.pet_list = []
        game_globals.poop_list = []

    @staticmethod
    def _take_progress():
        """A copy of the player's progress (PROGRESS_KEYS) as save() would
        write it: what the tutorial's Digimon change in place (a quest's
        count, the victories) stays as it was in the copy."""
        found = {}
        for key in PROGRESS_KEYS:
            value = getattr(game_globals, key, None)
            try:
                found[key] = pickle.loads(pickle.dumps(value))
            except Exception:
                try:
                    found[key] = copy.deepcopy(value)
                except Exception as exc:
                    runtime_globals.game_console.log(f"[SceneTutorial] cannot keep {key} aside: {exc}")
        return found

    def _put_back_progress(self):
        """The player's progress as the tutorial found it. What installing a
        module bought in the tutorial's shop wrote (its own entries, keyed by
        its name) is the player's and stays."""
        found, self._found = getattr(self, "_found", None), None
        if not found:
            return
        before = getattr(self, "_modules_found", None) or set()
        bought = {name for name in runtime_globals.game_modules
                  if name not in before and name.lower() != "tutorial"}
        for key, value in found.items():
            now = getattr(game_globals, key, None)
            if bought and isinstance(value, dict) and isinstance(now, dict):
                value.update({name: entry for name, entry in now.items() if name in bought})
            setattr(game_globals, key, value)

    # =========================================================================
    # CALLBACK FUNCTIONS
    # =========================================================================

    def _show_professor_intro(self):
        """Show professor sprite at center bottom."""
        # Professor appears at center, bottom aligned with pet area (around y=160 in base)
        self.professor_sprite.show_at_bottom_aligned(
            "assets/ui/tutorial/professor1.png",
            center_x=120,
            bottom_y=180,
            scale=1.0
        )

    def _move_professor_left(self):
        """Move professor to the left side."""
        sprite_rect = self.professor_sprite.get_rect()
        target_x = 20
        target_y = sprite_rect.y
        self.professor_sprite.move_to(target_x, target_y, speed=2.0)

    def _show_agumon(self):
        """Show Agumon sprite to the right of professor."""
        # Agumon appears to the right of professor, bottom aligned
        prof_rect = self.professor_sprite.get_rect()
        prof_bottom_y = prof_rect.y + prof_rect.height

        # Load Agumon temporarily to get its height
        from utils.asset_utils import image_load
        agumon_img = image_load("assets/ui/tutorial/agumon.png")
        if agumon_img:
            agumon_height = agumon_img.get_height()
            agumon_y = prof_bottom_y - agumon_height
        else:
            agumon_y = 120

        self.extra_sprite.show(
            "assets/ui/tutorial/agumon.png",
            x=140,
            y=agumon_y,
            scale=1.0,
            anchor="topleft"
        )

    def _load_tutorial_module(self):
        """Load the tutorial module from assets/tutorial."""
        try:
            module_folder = "assets/tutorial"
            if os.path.exists(os.path.join(module_folder, "module.json")):
                self.tutorial_module = GameModule(module_folder)
                # Register the module in the global registry
                runtime_globals.game_modules[self.tutorial_module.name] = self.tutorial_module
                runtime_globals.game_console.log("[SceneTutorial] Tutorial module loaded and registered")
            else:
                runtime_globals.game_console.log("[SceneTutorial] Warning: Tutorial module not found")
        except Exception as e:
            runtime_globals.game_console.log(f"[SceneTutorial] Error loading tutorial module: {e}")

    def _create_tutorial_pet(self):
        """Create a tutorial pet from stage 0 (egg)."""
        if self.tutorial_module:
            # The player's party and poop, unless already put aside
            self._put_party_aside()

            # Get stage 0 pets (eggs) - returns a list
            eggs = self.tutorial_module.get_monsters_by_stage(0)
            if eggs:
                egg_data = eggs[0]  # Get the first egg
                # GamePet expects a dictionary with all pet data
                self.tutorial_pet = GamePet(egg_data)
                # Set up pet in game globals
                game_globals.pet_list = [self.tutorial_pet]
                runtime_globals.game_console.log(f"[SceneTutorial] Tutorial pet created: {self.tutorial_pet.name}")
            else:
                runtime_globals.game_console.log("[SceneTutorial] No egg found in Tutorial module")

    def _show_tutorial_pet(self):
        """Show the tutorial pet in place of extra sprite."""
        # Hide professor and agumon sprites so pet is visible
        self.professor_sprite.hide()
        self.extra_sprite.hide()

        # Create the pet if not already
        if not self.tutorial_pet:
            self._create_tutorial_pet()

    def _force_evolution(self, stage, name):
        """Evolve the tutorial's Digimon of *stage* to its first route."""
        if self.tutorial_pet and self.tutorial_pet.stage == stage:
            if self.tutorial_pet.evolve and len(self.tutorial_pet.evolve) > 0:
                target = self.tutorial_pet.evolve[0]
                target_name = target.get("to")
                target_version = target.get("version", 1)
                runtime_globals.game_console.log(f"[SceneTutorial] Forcing {name} to evolve to {target_name}")
                # No coin reward: a scripted tutorial
                self.tutorial_pet.evolve_to(target_name, target_version, reward=False)

    def _force_egg_hatch(self):
        """Force the egg to hatch immediately."""
        self._force_evolution(0, "the egg")

    def _force_evolution_to_koromon(self):
        """Force Botamon to evolve to Koromon."""
        self._force_evolution(1, "Botamon")

    def _force_evolution_to_agumon(self):
        """Force Koromon to evolve to Agumon."""
        self._force_evolution(2, "Koromon")

    def _force_poop(self):
        """Force the tutorial pet to poop."""
        if self.tutorial_pet:
            runtime_globals.game_console.log("[SceneTutorial] Forcing pet to poop")
            self.tutorial_pet.force_poop()

    def _get_menu_top_y(self):
        """Get the Y position of the top menu row in base 240 coordinates."""
        # If clock is shown, menu is lower
        return 20 if game_globals.showClock else 5

    def _get_menu_bottom_y(self):
        """Get the Y position of the bottom menu row in base 240 coordinates."""
        # Bottom row: 240 - 48 (icon height) - 10 (margin) = 182
        return 182

    def _focus_menu_icon(self, index):
        """Focus main-menu icon *index* where the main game draws it.

        WindowMenu spreads its five icons over the screen's whole width
        (calculate_spacing); fixed 48-px slots of the 240 square agree with
        them only on a square screen. The icon's screen rect is turned back
        into the overlay's base coordinates (global mode: the 240 square
        centred on the screen)."""
        rects = getattr(getattr(self.embedded_scene, "menu", None), "icon_rects", None) or []
        if index < len(rects):
            rect = rects[index]
            scale = runtime_globals.UI_SCALE
            offset_x = (runtime_globals.SCREEN_WIDTH - int(240 * scale)) // 2
            offset_y = (runtime_globals.SCREEN_HEIGHT - int(240 * scale)) // 2
            self.focus.focus_on((rect.x - offset_x) / scale, (rect.y - offset_y) / scale,
                                rect.w / scale, rect.h / scale)
        else:
            y = self._get_menu_top_y() if index < 5 else self._get_menu_bottom_y()
            self.focus.focus_on((index % 5) * 48, y, 48, 48)

    def _focus_call_sign(self):
        """Focus on the call sign icon (menu item 9, bottom row far right)."""
        self._focus_menu_icon(9)

    def _focus_status_menu(self):
        """Focus on the Status menu icon (menu item 0, top row first)."""
        self._focus_menu_icon(0)

    def _focus_inventory_menu(self):
        """Focus on the Inventory/Feeding menu icon (menu item 1, top row second)."""
        self._focus_menu_icon(1)

    def _focus_training_menu(self):
        """Focus on the Training menu icon (menu item 2, top row third)."""
        self._focus_menu_icon(2)

    def _focus_poop_button(self):
        """Focus on the Poop cleaning button (menu item 4, top row last)."""
        self._focus_menu_icon(4)

    def _focus_pet_list(self):
        """Focus on the party strip in Status scene."""
        self.focus.focus_on(*self._scene_rect("get_pet_list_rect", fallback=(4, 182, 232, 42)))

    def _focus_basic_info(self):
        """Focus on the plate with the name, stage and age in Status scene."""
        self.focus.focus_on(*self._scene_rect("get_basic_info_rect", fallback=(4, 26, 232, 54)))

    def _focus_care_info(self):
        """Focus on the care column in Status scene."""
        self.focus.focus_on(*self._scene_rect("get_care_info_rect", fallback=(4, 84, 116, 96)))

    def _focus_battle_info(self):
        """Focus on the battle column in Status scene."""
        self.focus.focus_on(*self._scene_rect("get_battle_info_rect", fallback=(120, 84, 116, 96)))

    def _focus_exit_button(self):
        """Focus on the frame's EXIT button in Status scene."""
        self.focus.focus_on(*self._scene_rect("get_exit_button_rect", fallback=(188, 0, 48, 20)))

    def _scene_rect(self, getter, *args, fallback=None):
        """A part of the embedded scene where it is drawn, in base 240
        coordinates (the tutorial subclasses' get_*_rect: the reworked
        scenes, UI rework 3.0), else *fallback*."""
        method = getattr(self.embedded_scene, getter, None)
        rect = method(*args) if method else None
        return tuple(rect) if rect else fallback

    # The inventory's (TutorialInventory)
    _inventory_rect = _scene_rect

    def _focus_item_list(self):
        """Focus on the item list's rows in Inventory scene."""
        self.focus.focus_on(*self._inventory_rect("get_item_list_rect", fallback=(30, 24, 206, 156)))

    def _focus_filter_tabs(self):
        """Focus on the item list's filter tabs."""
        self.focus.focus_on(*self._inventory_rect("get_filter_tabs_rect", fallback=(4, 24, 22, 154)))

    def _focus_inventory_strip(self):
        """Focus on the Digimon strip under the item list."""
        self.focus.focus_on(*self._inventory_rect("get_strip_rect", fallback=(4, 182, 232, 42)))

    def _focus_description_panel(self):
        """Focus on the description (the bar along the bottom)."""
        self.focus.focus_on(*self._inventory_rect("get_description_panel_rect", fallback=(0, 227, 240, 13)))

    def _focus_first_item_and_use(self):
        """Focus on the Food's USE in Inventory scene."""
        self.focus.focus_on(*self._inventory_rect("get_use_button_rect", 0, fallback=(30, 24, 206, 50)))

    def _focus_second_item_and_use(self):
        """Focus on the Vitamin's USE in Inventory scene."""
        self.focus.focus_on(*self._inventory_rect("get_use_button_rect", 1, fallback=(30, 77, 206, 50)))

    def _focus_dummy_training(self):
        """Focus on the Dummy's tile in the Training scene (TutorialTraining)."""
        self.focus.focus_on(*self._scene_rect("get_dummy_training_rect", fallback=(8, 28, 53, 74)))

    def _focus_battle_menu(self):
        """Focus on the Battle menu icon (menu item 3, top row fourth)."""
        self._focus_menu_icon(3)

    def _focus_battle_tabs(self):
        """Focus on the Battle scene's tabs (ADVENTURE, ARENA, LINK)."""
        self.focus.focus_on(*self._scene_rect("get_tabs_rect", fallback=(4, 26, 232, 24)))

    def _focus_adventure_mode(self):
        """Focus on the Tutorial's card on the Battle scene's ADVENTURE tab."""
        self.focus.focus_on(*self._scene_rect("get_adventure_button_rect", fallback=(4, 97, 115, 62)))

    def _focus_fight_button(self):
        """Focus on FIGHT on the Tutorial's adventure screen."""
        self.focus.focus_on(*self._scene_rect("get_fight_button_rect", fallback=(4, 142, 232, 36)))

    def _focus_shop_menu(self):
        """Focus on the Shop icon (menu item 8, bottom row fourth)."""
        self._focus_menu_icon(8)

    def _focus_omninet_door(self):
        """Focus on Omninet's door on the Shop's front."""
        self.focus.focus_on(*self._scene_rect("get_omninet_door_rect", fallback=(8, 26, 228, 42)))

    def _focus_module_shelf(self):
        """Focus on the MODULES shelf inside: the chosen module's card (its
        GET) and the list under it."""
        self.focus.focus_on(*self._scene_rect("get_goods_rect", fallback=(4, 49, 232, 173)))

    def _setup_training_phase(self):
        """Setup training phase callbacks."""
        if self.embedded_scene:
            if hasattr(self.embedded_scene, 'set_on_charge_phase_started'):
                self.embedded_scene.set_on_charge_phase_started(self._on_charge_phase_started)
            if hasattr(self.embedded_scene, 'set_tutorial_training_mode'):
                self.embedded_scene.set_tutorial_training_mode(True, target_strength=14)
            if hasattr(self.embedded_scene, 'set_tutorial_controlled'):
                self.embedded_scene.set_tutorial_controlled(True)
            if hasattr(self.embedded_scene, 'set_on_training_animation_complete'):
                self.embedded_scene.set_on_training_animation_complete(self._on_training_animation_complete)
        runtime_globals.game_console.log("[SceneTutorial] Training phase setup complete")

    def _on_charge_phase_started(self):
        """Called when the charge phase starts."""
        runtime_globals.game_console.log("[SceneTutorial] Charge phase started")
        self.notify_action("training_charge_phase")

    def _enable_training_charging(self):
        """Enable charging during training and set completion callback."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_on_training_complete'):
            self.embedded_scene.set_on_training_complete(self._on_training_complete)
        runtime_globals.game_console.log("[SceneTutorial] Training charging enabled")

    def _on_training_complete(self):
        """Called when training target strength is reached."""
        runtime_globals.game_console.log("[SceneTutorial] Training complete!")
        self.notify_action("training_complete")

    def _on_training_animation_complete(self):
        """Called when training animation is done (result phase ended)."""
        runtime_globals.game_console.log("[SceneTutorial] Training animation complete!")
        self.notify_action("training_animation_done")

    # =========================================================================
    # EMBEDDED SCENE CONTROL CALLBACKS
    # =========================================================================

    def _enable_status_exit(self):
        """Enable exiting the status scene."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_exit'):
            self.embedded_scene.set_allow_exit(True, callback=self._on_status_exited)

    def _on_status_exited(self):
        """Called when status scene is exited."""
        self.notify_action("exit_status")

    def _enable_inventory_menu_selection(self):
        """Enable selecting the inventory menu from main game."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_menu_selection'):
            self.embedded_scene.set_allow_menu_selection(True, allowed_index=1, callback=self._on_inventory_menu_selected)

    def _on_inventory_menu_selected(self, index):
        """Called when inventory menu is selected."""
        self.notify_action("enter_inventory")

    def _select_second_inventory_item(self):
        """Choose the second item (the Vitamin): its row shows USE."""
        scene = self.embedded_scene
        if scene is not None and hasattr(scene, "choose"):
            scene.choose(1)
            runtime_globals.game_console.log("[SceneTutorial] Selected second inventory item (vitamin)")
        elif scene is not None and getattr(scene, "item_list", None):
            scene.item_list.selected_index = 1

    def _enable_inventory_use_protein(self):
        """Enable using the first item (protein) in inventory scene."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_use_item'):
            self.embedded_scene.set_allow_use_item(True, callback=self._on_item_used, required_index=0)

    def _enable_inventory_use_vitamin(self):
        """Enable using the second item (vitamin) in inventory scene."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_use_item'):
            self.embedded_scene.set_allow_use_item(True, callback=self._on_item_used, required_index=1)

    def _on_item_used(self):
        """Called when an item is used."""
        self.notify_action("use_item")

    def _enable_training_menu_selection(self):
        """Enable selecting the training menu from main game."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_menu_selection'):
            self.embedded_scene.set_allow_menu_selection(True, allowed_index=2, callback=self._on_training_menu_selected)

    def _on_training_menu_selected(self, index):
        """Called when training menu is selected."""
        self.notify_action("enter_training")

    def _enable_poop_cleaning(self):
        """Enable cleaning poop from main game."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_menu_selection'):
            self.embedded_scene.set_allow_menu_selection(True, allowed_index=4, callback=self._on_poop_cleaned)
        # Also set up callback for when cleaning animation completes
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_on_cleaning_complete'):
            self.embedded_scene.set_on_cleaning_complete(self._on_cleaning_complete)

    def _on_poop_cleaned(self, index):
        """Called when poop cleaning menu is selected (animation starts)."""
        self.notify_action("clean_poop")

    def _on_cleaning_complete(self):
        """Called when poop cleaning animation completes."""
        self.notify_action("cleaning_complete")

    def _enable_training_button_selection(self):
        """Enable selecting training buttons in training scene."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_button_selection'):
            self.embedded_scene.set_allow_button_selection(True, callback=self._on_training_selected)

    def _on_training_selected(self):
        """Called when a training is selected."""
        self.notify_action("enter_dummy_training")

    def _enable_status_menu_selection(self):
        """Enable selecting the status menu from main game."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_menu_selection'):
            self.embedded_scene.set_allow_menu_selection(True, allowed_index=0, callback=self._on_status_menu_selected)

    def _on_status_menu_selected(self, index):
        """Called when status menu is selected."""
        self.notify_action("enter_status")

    def _enable_battle_menu_selection(self):
        """Enable selecting the battle menu from main game."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_menu_selection'):
            self.embedded_scene.set_allow_menu_selection(True, allowed_index=3, callback=self._on_battle_menu_selected)

    def _on_battle_menu_selected(self, index):
        """Called when battle menu is selected."""
        self.notify_action("enter_battle")

    def _enable_adventure_selection(self):
        """Let the Tutorial's card open its adventure (Battle scene's tabs)."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_adventure_selection'):
            self.embedded_scene.set_allow_adventure_selection(True, callback=self._on_adventure_selected)
        else:
            runtime_globals.game_console.log("[SceneTutorial] WARNING: Could not enable adventure selection - embedded_scene missing or no method")

    def _on_adventure_selected(self):
        """Called when the Tutorial's adventure screen opened."""
        self.notify_action("select_adventure")

    def _enable_fight_selection(self):
        """Let FIGHT start the battle on the Tutorial's adventure screen."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_fight_selection'):
            self.embedded_scene.set_allow_fight_selection(True, callback=self._on_fight_selected)

    def _on_fight_selected(self):
        """Called when the battle started."""
        # The battle's end is hooked before the step can wait on it
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_on_battle_complete'):
            self.embedded_scene.set_on_battle_complete(self._on_battle_complete)
        self.notify_action("select_fight")

    def _on_battle_complete(self):
        """Called when the battle is complete."""
        self.notify_action("battle_complete")

    def _enable_shop_menu_selection(self):
        """Enable selecting the Shop from main game."""
        # The Shop is menu index 8 (bottom row, 4th icon): SceneMainGame's
        # start_connect opens "shop".
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_menu_selection'):
            self.embedded_scene.set_allow_menu_selection(True, allowed_index=8, callback=self._on_shop_menu_selected)

    def _on_shop_menu_selected(self, index):
        """Called when the Shop icon is selected."""
        self.notify_action("enter_shop")

    def _enable_omninet_door(self):
        """Let Omninet's door open (TutorialShop)."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_enter'):
            self.embedded_scene.set_allow_enter(True, callback=self._on_omninet_entered)

    def _on_omninet_entered(self):
        self.notify_action("enter_omninet")

    def _enable_module_choice(self):
        """Let a module be got; the tutorial goes on once it is installed."""
        if self.embedded_scene and hasattr(self.embedded_scene, 'set_allow_goods'):
            self.embedded_scene.set_allow_goods(True, callback=self._on_module_installed)

    def _on_module_installed(self):
        self.notify_action("install_module")

    def _check_modules_for_shop(self):
        """Check if player has modules and build appropriate tutorial steps."""
        has_modules = len(runtime_globals.game_modules) > 1  # More than just Tutorial module

        if has_modules:
            # Player has modules, skip shop tutorial
            self._build_common_ending_steps()
        else:
            # No modules, add shop tutorial steps
            self._build_shop_tutorial_steps()

    def _complete_tutorial(self):
        """Mark tutorial as complete and transition to next scene."""
        self.tutorial_complete = True

    # =========================================================================
    # EMBEDDED SCENE MANAGEMENT
    # =========================================================================

    def _switch_to_scene(self, scene_name: str):
        """Switch to an embedded scene using tutorial subclasses."""
        # Use tutorial-controlled subclasses for scenes we need to control
        from scenes.tutorial_scenes.tutorial_maingame import TutorialMainGame
        from scenes.tutorial_scenes.tutorial_status import TutorialStatus
        from scenes.tutorial_scenes.tutorial_inventory import TutorialInventory
        from scenes.tutorial_scenes.tutorial_training import TutorialTraining
        from scenes.tutorial_scenes.tutorial_battle import TutorialBattle
        from scenes.tutorial_scenes.tutorial_shop import TutorialShop

        # The scenes the game opens (UI rework 3.0), each under the tutorial
        scene_classes = {
            "maingame": TutorialMainGame,
            "status": TutorialStatus,
            "inventory": TutorialInventory,
            "training": TutorialTraining,
            "battle": TutorialBattle,
            "shop": TutorialShop,
        }

        # Theme mapping for each scene: the dialog and SKIP take the scene's
        scene_themes = {
            "maingame": "GRAY",
            "status": "PURPLE",
            "inventory": "BLUE",
            "training": "GREEN",
            "battle": "RED",
            "shop": "ORANGE",
        }

        scene_class = scene_classes.get(scene_name)
        if scene_class:
            self.embedded_scene = scene_class()
            self.embedded_scene_name = scene_name

            # Update UI manager theme to match scene
            theme = getattr(self.embedded_scene, "THEME", None) or scene_themes.get(scene_name, "GRAY")
            self.ui_manager.set_theme(theme)

            # Update focus positioning mode based on scene
            if scene_name == "maingame":
                # MainGame uses full screen positioning
                self.focus.set_positioning_mode("global")
            else:
                # Other scenes use UIManager positioning
                self.focus.set_positioning_mode("ui_manager", self.embedded_scene.ui_manager if hasattr(self.embedded_scene, 'ui_manager') else None)

            runtime_globals.game_console.log(f"[SceneTutorial] Switched to embedded {scene_name} with theme {theme}")
        else:
            runtime_globals.game_console.log(f"[SceneTutorial] Unknown scene: {scene_name}")

    # =========================================================================
    # STEP EXECUTION
    # =========================================================================

    def _execute_current_step(self):
        """Execute the current tutorial step."""
        if self.current_step_index >= len(self.steps):
            return

        step_type, step_data = self.steps[self.current_step_index]
        runtime_globals.game_console.log(f"[SceneTutorial] Executing step {self.current_step_index}: {step_type}")

        if step_type == self.STEP_DIALOG:
            messages = step_data if isinstance(step_data, list) else [step_data]
            self.dialog.bottom = self._bottom()
            self.dialog.show_messages(messages, on_complete=self._advance_step)

        elif step_type == self.STEP_DIALOG_TOP:
            # Dialog at top of screen
            messages = step_data if isinstance(step_data, list) else [step_data]
            self.dialog_top.show_messages(messages, on_complete=self._advance_step)

        elif step_type == self.STEP_SPRITE_SHOW:
            sprite_name, path, x, y, scale = step_data
            sprite = self.professor_sprite if sprite_name == "professor" else self.extra_sprite
            sprite.show(path, x, y, scale)
            self._advance_step()

        elif step_type == self.STEP_SPRITE_HIDE:
            sprite_name = step_data
            sprite = self.professor_sprite if sprite_name == "professor" else self.extra_sprite
            sprite.hide()
            self._advance_step()

        elif step_type == self.STEP_SPRITE_REPLACE:
            sprite_name, path = step_data
            sprite = self.professor_sprite if sprite_name == "professor" else self.extra_sprite
            sprite.replace(path)
            self._advance_step()

        elif step_type == self.STEP_SPRITE_MOVE:
            sprite_name, x, y, speed = step_data
            sprite = self.professor_sprite if sprite_name == "professor" else self.extra_sprite
            sprite.move_to(x, y, speed, on_complete=self._advance_step)

        elif step_type == self.STEP_FOCUS_ON:
            x, y, w, h = step_data
            self.focus.focus_on(x, y, w, h)
            self._advance_step()

        elif step_type == self.STEP_FOCUS_OFF:
            self.focus.focus_off()
            # Wait a short moment for fade-out
            self.wait_frames = self.focus_delay_frames // 2

        elif step_type == self.STEP_FOCUS_WAIT:
            # Focus with waiting for animation to complete
            callback, = step_data if isinstance(step_data, tuple) else (step_data,)
            callback()  # Call focus function
            self.waiting_for_focus = True
            # Will advance when focus fade-in completes

        elif step_type == self.STEP_SCENE_SWITCH:
            self._switch_to_scene(step_data)
            self._advance_step()

        elif step_type == self.STEP_BLOCK_INPUT:
            self.block_scene_input = True
            self._advance_step()

        elif step_type == self.STEP_UNBLOCK_INPUT:
            self.block_scene_input = False
            self._advance_step()

        elif step_type == self.STEP_WAIT_ACTION:
            self.waiting_for_action = step_data
            # Don't advance until action is performed

        elif step_type == self.STEP_WAIT_FRAMES:
            self.wait_frames = step_data
            # Will advance when frames counted down

        elif step_type == self.STEP_CALLBACK:
            callback = step_data
            callback()
            self._advance_step()

        elif step_type == self.STEP_PET_CREATE:
            self._create_tutorial_pet()
            self._advance_step()

        elif step_type == self.STEP_PET_EVOLVE:
            # Wait for pet to evolve
            # Check in update loop
            pass

        elif step_type == self.STEP_PLAY_SOUND:
            sound_name = step_data
            if hasattr(runtime_globals, 'game_sound') and runtime_globals.game_sound:
                runtime_globals.game_sound.play(sound_name)
            self._advance_step()

        elif step_type == self.STEP_SET_CALL_SIGN:
            runtime_globals.pet_alert = step_data
            self._advance_step()

        elif step_type == self.STEP_ADD_COINS:
            # Add coins to player (Progress Mode only)
            if hasattr(game_globals, 'coins') and game_globals.is_progress_mode():
                game_globals.coins += step_data
                runtime_globals.game_console.log(f"[SceneTutorial] Added {step_data} coins")
            elif game_globals.is_free_mode():
                runtime_globals.game_console.log("[SceneTutorial] Skipping coin reward in Free Mode")
            self._advance_step()

    def _advance_step(self):
        """Advance to the next step."""
        runtime_globals.game_console.log(f"[SceneTutorial] Advancing from step {self.current_step_index} to {self.current_step_index + 1}")
        self.current_step_index += 1
        if self.current_step_index < len(self.steps):
            self._execute_current_step()
        else:
            runtime_globals.game_console.log("[SceneTutorial] Tutorial complete - no more steps")
            self.tutorial_complete = True

    # =========================================================================
    # SKIP
    # =========================================================================

    def _bottom(self):
        """Where the bottom of the tutorial's room is (base y): above the
        embedded scene's description bar, which stays in view, else the
        screen's edge (the main screen, a battle, a minigame)."""
        bar = getattr(self.embedded_scene, "description_bar", None)
        base = getattr(bar, "base_rect", None)
        if bar is not None and base is not None and getattr(bar, "visible", True):
            return base.y - 1
        return 240 - SKIP_EDGE

    def _place_skip(self):
        """SKIP in the corner of the dialog that shows (at rest: it keeps
        still while the plate comes and goes); with no dialog it stays where
        the last one had it, unless the highlight is there: then a corner of
        the 240 square the highlight leaves free, the top right (EXIT's
        place, which the tutorial does not answer), else the bottom right
        (above a description bar)."""
        chip = self._skip_overlay
        w, h = chip.size()
        for dialog in (self.dialog, self.dialog_top):
            spot = dialog.corner(w, h)
            if spot is not None:
                # Inside the 240 square: a bottom dialog's last row can end
                # a dot above the pill's own height (menu_crawl's bounds)
                chip.place(spot[0], min(spot[1], 240 - h))
                return
        manager = self.ui_manager
        holes = self.focus.screen_rects() if self.focus.is_active() else []
        margin = 2 * (manager.ui_scale or 1)

        def free(x, y):
            spot = manager.scale_rect(pygame.Rect(x, y, w, h)).inflate(2 * margin, 2 * margin)
            return not any(spot.colliderect(hole) for hole in holes)

        x, y, _w, _h = chip.base()
        if free(x, y):
            return
        right = 240 - SKIP_EDGE - w
        corners = ((right, SKIP_EDGE), (right, self._bottom() - h))
        for x, y in corners:
            if free(x, y):
                chip.place(x, y)
                return
        chip.place(*corners[0])

    # =========================================================================
    # UPDATE / DRAW / EVENTS
    # =========================================================================

    def update(self) -> None:
        """Update the tutorial scene."""
        # Update embedded scene
        if self.embedded_scene:
            self.embedded_scene.update()

        # Update tutorial components
        self.ui_manager.update()
        self.focus.update()
        self.professor_sprite.update()
        self.extra_sprite.update()

        # Handle waiting states
        if self.wait_frames > 0:
            self.wait_frames -= 1
            if self.wait_frames <= 0:
                self._advance_step()

        # Handle focus waiting (wait for focus to fade in and slide over)
        if self.waiting_for_focus and self.focus.is_fully_visible():
            self.waiting_for_focus = False
            self._advance_step()

        # Check for pet evolution completion
        if self.current_step_index < len(self.steps):
            step_type, step_data = self.steps[self.current_step_index]
            if step_type == self.STEP_PET_EVOLVE:
                # Wait for pet to actually evolve to the next stage
                # step_data contains the expected stage number
                if self.tutorial_pet and self.tutorial_pet.stage == step_data:
                    self._advance_step()

        # Start first step if not started
        if self.current_step_index == 0 and not self.dialog.is_active() and not self.tutorial_complete:
            self._execute_current_step()

        self._place_skip()

        # Complete tutorial
        if self.tutorial_complete:
            self.complete_tutorial()

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the tutorial scene."""
        # Draw background or embedded scene
        if self.embedded_scene:
            self.embedded_scene.draw(surface)
        else:
            self.background.draw(surface)

        # Draw tutorial sprites (on top of scene)
        self.professor_sprite.draw(surface)
        self.extra_sprite.draw(surface)

        # Draw focus overlay
        self.focus.draw(surface)

        # The dialogs and SKIP ("SKIP" in every input mode), then what is
        # being pressed
        self.ui_manager.draw(surface)

    def _dialog_shows(self):
        return self.dialog.is_active() or self.dialog_top.is_active()

    def plays_own_input_sounds(self):
        """While a dialog shows the tutorial answers every press itself
        (dispatch_input leaves them be): the dialog's ("menu" when it reads
        on, nothing for B: owner, 2026-12-01), "cancel" for the rest, which
        the dialog keeps from the scene behind it. A minigame or battle
        running in the tutorial reads presses as play, as it does outside it
        (UI-06)."""
        if self._dialog_shows():
            return True
        check = getattr(self.embedded_scene, "plays_own_input_sounds", None)
        return bool(check()) if callable(check) else False

    def handle_event(self, event) -> bool:
        """Handle input events."""
        # SKIP gets first crack at any click or tap so it can exit the
        # tutorial without competing with focus / step actions; once pressed,
        # nothing else is taken until the skip comes (0.2 s).
        if self._skip_overlay.handle_event(event) or self._skip_overlay.pending:
            return True

        # Ignore raw pygame events (TEXTINPUT / physical keys the main loop
        # may forward); the tutorial only acts on the game's tuple events.
        if not isinstance(event, tuple) or len(event) != 2:
            return False

        event_type, event_data = event

        # START presses SKIP
        if event_type == "START":
            self._skip_overlay.press()
            return True

        # A dialog that shows (top or bottom) reads the presses: A, a click or
        # a tap anywhere reads on; B does nothing, not even a sound (owner,
        # 2026-12-01: it read on until then). Nothing reaches the scene
        # behind it: anything else is answered "cancel" (plays_own_input_sounds).
        if self._dialog_shows():
            for dialog in (self.dialog, self.dialog_top):
                if dialog.is_active() and dialog.handle_event(event):
                    return True
            if event_type in SOUNDED_INPUTS and getattr(runtime_globals, "game_sound", None):
                runtime_globals.game_sound.play("cancel")
            return True

        # The shop branch goes forward only (in through Omninet's door, a
        # module got and installed): back/cancel would move it back or out of
        # the tutorial with the tutorial's Digimon as the party. START (skip)
        # still works.
        if self.embedded_scene_name == "shop" and event_type in ("B", "CANCEL"):
            if hasattr(runtime_globals, 'game_sound') and runtime_globals.game_sound:
                runtime_globals.game_sound.play("cancel")
            return True

        # Block clicks outside focused regions while a highlight is shown (one
        # fading out belongs to a step that is done: the battle's charge right
        # after FIGHT takes taps anywhere)
        if event_type == "LCLICK" and self.focus.state in (TutorialFocus.STATE_FADE_IN, TutorialFocus.STATE_ACTIVE):
            # Get mouse position
            mouse_pos = None
            if event_data and "pos" in event_data:
                mouse_pos = event_data["pos"]
            elif hasattr(runtime_globals, 'input_manager') and runtime_globals.input_manager:
                mouse_pos = runtime_globals.input_manager.get_mouse_position()

            if mouse_pos:
                # Check if click is inside focused region
                if not self.focus.is_click_inside_focus(mouse_pos[0], mouse_pos[1]):
                    # Click is outside focus - block it and play cancel sound
                    # (silent while a minigame or battle reads presses as play)
                    if (hasattr(runtime_globals, 'game_sound') and runtime_globals.game_sound
                            and not self.plays_own_input_sounds()):
                        runtime_globals.game_sound.play("cancel")
                    runtime_globals.game_console.log(f"[SceneTutorial] Click blocked outside focus region at {mouse_pos}")
                    return True

        # If waiting for an action, let the embedded scene handle the event
        # The embedded scene's callbacks will call notify_action when appropriate
        if self.waiting_for_action:
            if self.embedded_scene and hasattr(self.embedded_scene, 'handle_event'):
                self.embedded_scene.handle_event(event)
            return True

        # Pass to embedded scene if input not blocked
        if self.embedded_scene and not self.block_scene_input:
            if hasattr(self.embedded_scene, 'handle_event'):
                self.embedded_scene.handle_event(event)

        return True  # Always consume events in tutorial

    def notify_action(self, action_name: str):
        """Called by embedded scenes or callbacks to notify tutorial of completed actions."""
        runtime_globals.game_console.log(f"[SceneTutorial] notify_action: {action_name}, waiting_for: {self.waiting_for_action}")
        if self.waiting_for_action == action_name:
            runtime_globals.game_console.log(f"[SceneTutorial] Action matched, advancing from step {self.current_step_index}")
            self.waiting_for_action = None
            # The scene behind is the player's again only at the next UNBLOCK
            # step: a second press right after the action (a double click on
            # Adventure, a double tap on Shop) would otherwise move it on
            # before the tutorial has hooked the next view.
            self.block_scene_input = True
            self._advance_step()
        else:
            runtime_globals.game_console.log("[SceneTutorial] Action mismatch - ignoring")

    def skip_tutorial(self):
        """Skip the entire tutorial."""
        runtime_globals.game_console.log("[SceneTutorial] Tutorial skipped by player")
        self._restore_game_state()
        self._cleanup_tutorial_module()
        self._complete_after_skip()

    def _restore_game_state(self):
        """The player's game back as the tutorial found it (finished or
        skipped), before the one save the tutorial makes."""
        # The hold lets go: the save that follows is the player's
        self._released = True
        if game_globals.progress_hold == self._holds_progress:
            game_globals.progress_hold = None

        # Restore original pet list
        if self.original_pet_list is not None:
            game_globals.pet_list = self.original_pet_list
        # ...and their poop: the tutorial's mess, left when skipped before the
        # wash, would be saved with the party (and cost a care mistake).
        if self.original_poop_list is not None:
            game_globals.poop_list = list(self.original_poop_list)

        # Their progress: what the tutorial's Digimon changed (a quest's
        # count, the victories, unlocks, the journey, the day's item check)
        # goes back as it was
        self._put_back_progress()

        # A skip during the battle, or a battle the tutorial never saw end,
        # leaves battle_encounter.change_scene patched
        # (TutorialBattle._patch_battle_encounter): the next real battle's
        # return to the game would call the finished tutorial. The scene shown
        # by then is not the battle, so put the module's own name back.
        import battle.battle_encounter as battle_encounter_module
        from utils import scene_utils
        battle_encounter_module.change_scene = scene_utils.change_scene

        # Reset tutorial flags
        runtime_globals.pet_alert = False

    def _cleanup_tutorial_module(self):
        """Remove tutorial module from game_modules."""
        if self.tutorial_module and self.tutorial_module.name in runtime_globals.game_modules:
            del runtime_globals.game_modules[self.tutorial_module.name]
            runtime_globals.game_console.log("[SceneTutorial] Tutorial module removed from game_modules")

    def _complete_after_skip(self) -> None:
        """Complete tutorial after skip — route via navigation_utils."""
        game_globals.show_tutorial = False
        game_globals.save()
        runtime_globals.game_console.log("[SceneTutorial] Tutorial skipped")
        navigation_utils.route_to_next_scene(check_tutorial=False)

    def complete_tutorial(self) -> None:
        """Complete tutorial and transition to next scene via navigation_utils."""
        game_globals.show_tutorial = False
        self._restore_game_state()
        # The Tutorial module goes with its Digimon: left loaded, it showed
        # among the modules (egg selection's CUSTOM) until a restart.
        self._cleanup_tutorial_module()
        game_globals.save()
        runtime_globals.game_console.log("[SceneTutorial] Tutorial complete")
        navigation_utils.route_to_next_scene(check_tutorial=False)
