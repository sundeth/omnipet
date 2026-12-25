"""
Tutorial Shop Scene
The Shop the game opens (scenes.scene_shop, UI rework 3.0: ShopBoard's front
of doors, Omninet's shelves as tabs) for the tutorial's last part, a fresh
build with no module: in through Omninet's door, onto its MODULES shelf, a
module chosen and got. A module that is bought downloads at once (stock), so
the tutorial waits for it installed.

The way is one way: BACK, EXIT, B, USER (the account) and the other shelves
are refused until the tutorial is over, so the player cannot leave the shop
before the module is installed (TutorialBoard). Before the tutorial allows
it, the door and the goods' buttons are refused too.
"""

import pygame

from scenes.scene_shop import SceneShop
from ui.components.shop_board import ShopBoard
from core import runtime_globals
from utils import navigation_utils


class TutorialBoard(ShopBoard):
    """ShopBoard with only Omninet's door and the MODULES shelf."""

    def enter(self, sound=True):
        if self.door is not None or not self.scene.allow_enter:
            return self.nope()
        super().enter(sound)
        if self.place == "shop":
            self.scene.entered_shop()
        return None

    def turn(self, d):
        if self.place == "shop":
            self.nope()
            return True
        return super().turn(d)

    def open_shelf(self, index):
        if index != self.sec:
            return self.nope()
        return super().open_shelf(index)

    def open_account(self):
        return self.nope()

    def back(self):
        self.nope()
        return True

    def leave_shop(self):
        return self.nope()

    def press_good(self):
        if not self.scene.allow_goods:
            return self.nope()
        return super().press_good()


class TutorialShop(SceneShop):
    """The Shop under the tutorial's control."""

    BOARD = TutorialBoard

    def __init__(self) -> None:
        self.allow_enter = False
        self.allow_goods = False
        self.on_enter_callback = None
        self.on_installed_callback = None
        # The front, whatever a scene asked the Shop to open on
        runtime_globals.shop_start = None
        super().__init__()
        # Only the board takes the focus (USER is the account: sign-out, mode)
        for button in (self.user_button, self.exit_button, self.back_button):
            if button is not None:
                button.focusable = False
        self.ui_manager.set_focused_component(self.board)
        runtime_globals.game_console.log("[TutorialShop] Tutorial shop scene initialized")

    # ------------------------------------------------------------ the tutorial's settings
    def set_allow_enter(self, allow: bool, callback=None):
        """Let Omninet's door open; *callback* when the player is inside."""
        self.allow_enter = allow
        self.on_enter_callback = callback
        if allow:
            self.board.fb = self.board.fc = 0
            self.ui_manager.set_focused_component(self.board)

    def set_allow_goods(self, allow: bool, callback=None):
        """Let a module be got; *callback* once one is installed (and nothing
        is downloading any more)."""
        self.allow_goods = allow
        self.on_installed_callback = callback
        if allow:
            self.board.zone = "list"
            self.ui_manager.set_focused_component(self.board)

    def entered_shop(self):
        callback, self.on_enter_callback = self.on_enter_callback, None
        if callback:
            callback()

    def installed(self):
        return self.stock.busy is None and navigation_utils.has_installed_owned_modules()

    # ------------------------------------------------------------ leaving: never
    def _refuse(self):
        self.board.nope()
        return True

    def on_back(self):
        self._refuse()

    def on_exit(self):
        self._refuse()

    def open_account(self):
        self._refuse()

    # ------------------------------------------------------------ loop
    def update(self):
        super().update()
        if self.on_installed_callback and self.installed():
            callback, self.on_installed_callback = self.on_installed_callback, None
            callback()

    def handle_event(self, event) -> bool:
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        if event[0] in ("B", "SELECT"):
            return self._refuse()
        return super().handle_event(event)

    # ------------------------------------------------------------ where things are (base 240)
    def _board_rect(self, x, y, w, h):
        base = self.board.base_rect or pygame.Rect(ShopBoard.RECT)
        return (base.x + x, base.y + y, w, h)

    def get_omninet_door_rect(self, room=None):
        """Omninet's door on the front; *room*: a base x it stops short of
        (1.0's SKIP pill sat over the door's end; since 2026-11-29 SKIP keeps
        to the dialog or a free corner and the door is pointed at whole)."""
        x, y, w, h = self.board.DOOR
        if room is not None:
            base = self.board.base_rect or pygame.Rect(ShopBoard.RECT)
            w = max(40, min(w, int(room) - base.x - x))
        return self._board_rect(x, y, w, h)

    def get_goods_rect(self, below=None):
        """The shelf inside: the chosen good's card (its GET button) and the
        list of goods under it; *below*: a base y it starts at the earliest
        (never below the card's GET)."""
        board = self.board
        top = board.card_y
        if below is not None:
            base = board.base_rect or pygame.Rect(ShopBoard.RECT)
            top = max(top, min(int(below) - base.y, board.card_y + board.CARD_H - 30))
        return self._board_rect(4, top, 232, board.BOTTOM - top)
