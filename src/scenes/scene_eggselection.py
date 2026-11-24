"""
Scene Egg Selection (UI rework 3.0) - choose a device and an egg. VIOLET theme.

The owner's pick of 2026-11-20 ("PAGES is a go"): the mockup
utilities/claude/ui_rework/egg_mockups.py, layout 1 PAGES. The frame (EGGS,
RANDOM and EXIT; on a module's page its name, BACK and EXIT) over
ui.components.egg_board.EggBoard: the categories as tabs, the modules as
doors, a module's page with its progress and a row a device (its art, the
egg on its screen, its eggs). The rules are utils.egg_rules (``EggRules``:
which modules and eggs, the locks, the progress figures, the hatch).

Entered as the old one was: at the first start after the setup, from an empty
party slot (the Library's freezer), when the party is gone, from the Shop
when the party is empty (``runtime_globals.preselected_module``, a module just
bought, opens on its page). With no module installed, or in Progress Mode
with none owned, it hands over to the Shop on its modules shelf
(``runtime_globals.shop_start``); with modules but none with an egg, the old
notice and its TRY AGAIN / SHOP. On a first start EXIT is refused (there is
no Digimon to go back to) and MODERN is marked Recommended.
"""
from core import game_globals, runtime_globals
from scenes.base_scene import BaseScene
from ui import press
from ui.components.egg_board import EggBoard
from ui.components.frame_button import FrameButton
from utils import navigation_utils
from utils.egg_rules import EggRules
from utils.scene_utils import change_scene


class SceneEggSelection(BaseScene):
    THEME = "VIOLET"
    TITLE = "EGGS"
    MOTIF = "eggs"
    HAS_BACK = True

    def __init__(self) -> None:
        self.rules = EggRules()
        self.board = None
        self.random_button = None
        self._title = self.TITLE
        self._redirect = None
        self._notice = False
        if not navigation_utils.has_modules_installed():
            self._redirect = "No modules installed"
        elif not self.rules._has_any_modules_with_eggs():
            self._notice = True
        elif game_globals.is_progress_mode() and not navigation_utils.has_owned_modules():
            self._redirect = "No modules owned"
        self._preselected = getattr(runtime_globals, "preselected_module", None)
        runtime_globals.preselected_module = None
        super().__init__()
        self.page_changed()
        if self.rules.is_first_pet:
            self.exit_button.enabled = False
            self.exit_button.description = "No Digimon yet: choose an egg first"
        if self._redirect:
            # Nothing to hatch from: the Shop, on its modules shelf
            runtime_globals.shop_start = "modules"
            change_scene("shop")
            runtime_globals.game_console.log(f"[SceneEggSelection] {self._redirect}: routing to the Shop")
            return
        runtime_globals.game_console.log("[SceneEggSelection] Egg selection (UI rework).")

    # ------------------------------------------------------------ building
    def setup_content(self):
        preselected = self._preselected if self._preselected in runtime_globals.game_modules else None
        self.board = EggBoard(self, self.rules, notice=self._notice, preselected=preselected)
        self.ui_manager.add_component(self.board)
        # RANDOM where BACK is on a module's page (one of the two shows)
        self.random_button = FrameButton(130, 0, 48, "RANDOM", None, self.on_random, icon_x=6)
        self.random_button.description = "RANDOM: any device, any egg"
        self.ui_manager.add_component(self.random_button)
        if runtime_globals.INPUT_MODE != runtime_globals.TOUCH_MODE:   # touch shows no focus on entry
            self.ui_manager.set_focused_component(self.board)

    def _show(self, button, shown):
        if button is not None and (button.visible, button.focusable) != (shown, shown):
            button.visible = button.focusable = shown
            self.ui_manager.master_ui_dirty = True

    def page_changed(self):
        """BACK on a module's page, RANDOM on the front; the title names the
        module."""
        if self.board is None or self.exit_button is None:
            return
        deep = self.board.deep
        self._show(self.back_button, deep)
        self._show(self.random_button, not deep and not self._notice)
        title = self.board.title
        if title != self._title:
            self._title = title
            self.set_title(title)

    # ------------------------------------------------------------ what the board asks
    def on_random(self):
        if self.board.random():
            self.ui_manager.set_focused_component(self.board)

    def hatch(self, device, egg):
        """The hatch (EggRules.select_egg): the pet from the egg with its
        device's device_version, the Digidex, traited and G-Cell eggs, the
        first pet's background, the egg's unlocks and plates, then the main
        screen."""
        self.rules.selected_device = device
        runtime_globals.game_console.log(f"[SceneEggSelection] Hatching {egg.get('name')}")
        self.rules.select_egg(egg)

    def open_shop(self):
        runtime_globals.shop_start = "modules"
        self.leave("shop")

    def notice_choice(self, index):
        """The notice's buttons: TRY AGAIN (the scene again) and SHOP."""
        if index == 0:
            change_scene("egg")
        else:
            self.open_shop()

    # ------------------------------------------------------------ leaving
    def on_back(self):
        if not self.board.back():
            self.on_exit()

    def on_exit(self):
        if self.rules.is_first_pet:
            # No Digimon to go back to (the old scene's EXIT was disabled)
            runtime_globals.game_sound.play("cancel")
            press.refuse(self.ui_manager, self.exit_button.rect)
            self.board.say("No Digimon yet: choose an egg first")
            return
        super().on_exit()

    # ------------------------------------------------------------ loop
    def update(self):
        super().update()
        self.page_changed()
        words = self.board.describe()
        self.set_description(words)
        if self.description_bar and self.board.focus_visible():
            self.board.description = words

    def handle_event(self, event) -> bool:
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        if super().handle_event(event):
            return True
        # L and R from anywhere in the scene (the focus may be on a header button)
        if event[0] in ("L", "R"):
            return self.board.turn(1 if event[0] == "R" else -1)
        return False
