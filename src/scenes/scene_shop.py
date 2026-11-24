"""
Scene Shop (UI rework 3.0) - the Connect scene's successor. ORANGE theme.

The owner's mockup of 2026-11-20 (utilities/claude/ui_rework/
shop_mockups.py: the front and layout 1, TABS): the Connect scene's battles
moved to the Battle scene, so what is left is the shop. The frame (SHOP, EXIT;
BACK inside a shop, where the title is OMNINET or the device) over
ui.components.shop_board.ShopBoard, which draws the front of doors (Omninet's
shop, then the party's devices' open shops) and the shelves behind each;
scenes.shop_views.stock is what they sell and what buying does.

The front's USER button opens the account panel: the Omninet sign-in and
sign-out and the game mode, which the Connect scene's CONFIG held. (The mode
is also Settings > Change Mode; the Discord link is in Battle > LINK >
DISCORD.)

The game's "shop" opens here. ``runtime_globals.shop_start`` (a shelf's key,
"modules") opens it inside Omninet's shop on that shelf: the egg selection
with no module to hatch from. ``runtime_globals.shop_visit`` (module, shop)
opens one visiting shop by itself, titled with its name (the iC's DigiShops
after a connection): there is no front behind it, and EXIT ends the visit. The old Connect scene (scene_connect.py) was
removed 2026-11-21 (backed up under utilities/backups/src/scenes/); what is
left of its connect_views/ serves the Battle scene and this one's stock.
"""
import pygame

from core import game_globals, runtime_globals
from scenes.base_scene import BaseScene
from scenes.shop_views.stock import Stock
from ui.components.frame_button import FrameButton
from ui.components.shop_board import ShopBoard


class SceneShop(BaseScene):
    THEME = "ORANGE"
    TITLE = "SHOP"
    MOTIF = "shelves"
    HAS_BACK = True
    #: The board class (the tutorial's gates the way through it)
    BOARD = ShopBoard

    def __init__(self) -> None:
        self.board = None
        self.stock = None
        self.user_button = None
        self._title = self.TITLE
        super().__init__()
        self._sync_frame()
        runtime_globals.game_console.log("[SceneShop] Shop (UI rework).")

    # ------------------------------------------------------------ building
    def setup_content(self):
        start = getattr(runtime_globals, "shop_start", None)
        runtime_globals.shop_start = None
        self.stock = Stock()
        self.board = self.BOARD(self, self.stock, start)
        visit = getattr(runtime_globals, "shop_visit", None)
        runtime_globals.shop_visit = None
        if visit:
            self.board.open_visit(*visit)
        self.ui_manager.add_component(self.board)
        # The front's own header button, where BACK is inside a shop (one of
        # the two shows): the account
        self.user_button = FrameButton(130, 0, 48, "USER", "Icon_Account", self.open_account)
        self.user_button.description = "Your Omninet account and the game mode"
        self.user_button.instant = True
        self.ui_manager.add_component(self.user_button)
        self.ui_manager.set_focused_component(self.board)

    def open_account(self):
        self.board.open_account()
        self.ui_manager.set_focused_component(self.board)

    def _show(self, button, shown):
        if button is not None and (button.visible, button.focusable) != (shown, shown):
            button.visible = button.focusable = shown
            self.ui_manager.master_ui_dirty = True

    def _sync_frame(self):
        """BACK inside a shop or under a panel, USER on the front; the title
        names where the player is."""
        deep = self.board.deep
        self._show(self.back_button, deep)
        self._show(self.user_button, not deep and not self.board.visiting)
        title = self.board.title
        if title != self._title:
            self._title = title
            self.set_title(title)

    # ------------------------------------------------------------ the account
    def sign_in(self):
        runtime_globals.game_sound.play("menu")
        self.leave("login")

    def sign_out(self):
        """Drop this Omnipet's device key; the login scene follows, to sign in
        again or change the mode (as the Connect scene's DISCONNECT did)."""
        from services.omninet_service import omninet_service
        runtime_globals.game_sound.play("menu")
        omninet_service.logout()
        runtime_globals.game_console.log("[SceneShop] Signed out of Omninet")
        self.leave("login")

    def change_mode(self):
        """The game mode choice (Settings > Change Mode opens the same)."""
        runtime_globals.game_sound.play("menu")
        game_globals.setup_input = False
        game_globals.setup_graphics = False
        game_globals.setup_game_mode = True
        game_globals.skip_tutorial_on_mode_switch = bool(game_globals.pet_list)
        self.leave("setup")

    # ------------------------------------------------------------ leaving
    def on_back(self):
        if not self.board.back():
            self.on_exit()

    def on_exit(self):
        if self.stock.busy is not None:
            # A module is being installed: leaving now would leave it half done
            self.board.nope("Wait for it to finish")
            return
        runtime_globals.game_sound.play("cancel")
        # No Digimon yet but a module to hatch one from: the egg selection
        from utils import navigation_utils
        if not game_globals.pet_list and navigation_utils.has_installed_owned_modules():
            self.leave("egg")
        else:
            self.leave("game")

    # ------------------------------------------------------------ loop
    def update(self):
        super().update()
        sound = self.stock.take_sound()
        if sound:
            runtime_globals.game_sound.play(sound)
        self._sync_frame()
        words = self.board.describe()
        self.set_description(words)
        if self.description_bar and self.board.focus_visible():
            self.board.description = words

    def handle_event(self, event) -> bool:
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        if super().handle_event(event):
            return True
        # L and R change the shelf from anywhere in the scene (the focus may be on EXIT)
        if event[0] in ("L", "R"):
            return self.board.turn(1 if event[0] == "R" else -1)
        return False
