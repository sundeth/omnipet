"""
Shop Board - the Shop scene's content (UI rework 3.0, the mockup the owner
approved on 2026-11-20: utilities/claude/ui_rework/shop_mockups.py, the front
and layout 1, TABS).

The FRONT: Omninet's door (its five shelves, both balances), then a row of
doors a device of the party, each open shop with its own icon (shop.json
``icon``; a shop without one shows its device's), the device's money on its
line and the minutes left on a visiting shop. A enters.

Inside a shop: a shelf a tab (Omninet's five; a device's shops), the readout
of what the player has at the tab row's end, the focused good's card with its
button, and under it the shelf's goods with their price: a list that scrolls
up and down, three rows showing (owner, 2026-11-20: vertical, as every other
scene's lists). BUY opens a small panel (the good, its price, what the player
has, BUY and CANCEL); what is downloaded is downloaded at once.

Keys: UP and DOWN move along the list, LEFT/RIGHT and L/R change the shelf, A
acts, UP from the top goes to the tabs and from there to the header. Pointer:
hovering moves the focus (mouse), a click or tap on a door enters, on a tab
opens it, on a row focuses it (again: its button), on a button presses it; the
wheel or a drag up or down scrolls the list.

Art is never resampled where it can be helped (fit): pixel art goes back to
its own pixel grid and is drawn at a whole multiple of it. A device's shops'
tabs are tall enough for their icons' own pixels (the iC's are 24 px).

What is on sale and what buying does is scenes.shop_views.stock; everything
here draws at 1x with ui.library_kit and is scaled whole.
"""
import math
import time

import pygame

from core import constants, game_globals, runtime_globals
from scenes.shop_views import stock as shop_stock
from ui import library_kit as kit
from ui import pixel_art, press, scene_backdrop
from ui.components.component import UIComponent
from ui.scene_palette import scene_palette

GOLD = kit.GOLD
GREEN = kit.GREEN
RED = (226, 84, 84)
POINTS_INK = (120, 220, 255)
PLAIN_INK = (240, 240, 240)

kit.ICONS.setdefault("shop_modules", (
    ".##########.", "#..........#", "#.########.#", "#.#......#.#", "#.#......#.#", "#.########.#", "#..........#",
    "#.##.##.##.#", ".##########."))
kit.ICONS.setdefault("shop_items", (
    "....####....", "...#....#...", ".##########.", "#..........#", "#..........#", "#....##....#", "#..........#",
    "#..........#", ".##########."))
kit.ICONS.setdefault("shop_gameplay", (
    "..########..", ".#........#.", "#..#.....#.#", "#.###...#..#", "#..#.....#.#", "#..........#", ".#..####..#.",
    "..##....##.."))
kit.ICONS.setdefault("shop_cosmetics", (
    "############", "#.......##.#", "#.......##.#", "#...#......#", "#..###..#..#", "#.#####.##.#", "#######.####",
    "############"))
kit.ICONS.setdefault("shop_specials", (
    "..########..", ".#..#..#..#.", "############", ".#..#..#..#.", "..#.#..#.#..", "...##..##...", "....#..#....",
    ".....##....."))
kit.ICONS.setdefault("shop_user", (
    "....####....", "...######...", "...######...", "....####....", "..########..", ".##########.", ".##########."))

_cache = {}


def palette(manager):
    """The Shop's palette: the frame's with the plates a little nearer to
    neutral (as the Library's round 2), the colour kept for what is lit."""
    key = ("palette", manager.theme)
    if key not in _cache:
        P = dict(scene_palette(manager.theme, manager.get_theme_colors()))
        grey = (58, 58, 62)
        P["panel_light"] = kit.mix(P["panel_light"], grey, 0.35)
        P["panel"] = kit.mix(kit.mix(P["panel"], grey, 0.4), P["background"], 0.15)
        P["panel_shadow"] = kit.mix(kit.mix(P["panel_shadow"], grey, 0.4), P["background"], 0.2)
        P["text"] = kit.mix(P["text"], (235, 235, 228), 0.45)
        P["dim"] = kit.mix(P["text"], P["background"], 0.4)
        _cache[key] = P
    return _cache[key]


def faded(color, P, amount):
    return kit.mix(color, P["background"], amount)


def fit(surface, w, h=None):
    """*surface* in a w x h box without breaking its pixels: a whole multiple
    when it is smaller; when it is larger, its own pixel grid (a 48 px
    picture of 2x2 or 3x3 blocks is 24 or 16 px art) at the largest whole
    multiple that fits. Only art with no grid, or whose grid is still too
    large, is scaled smoothly. Cached by the surface."""
    h = h or w
    key = ("fit", id(surface), w, h)
    hit = _cache.get(key)
    if hit is None or hit[0] is not surface:
        sw, sh = surface.get_size()
        if sw <= w and sh <= h:
            k = max(1, min(w // sw, h // sh))
            out = surface if k == 1 else pygame.transform.scale(surface, (sw * k, sh * k))
        else:
            own = pixel_art.native_pixels(surface, tolerance=0.01)
            ow, oh = own.get_size()
            if (ow, oh) != (sw, sh) and ow <= w and oh <= h:
                k = max(1, min(w // ow, h // oh))
                out = own if k == 1 else pygame.transform.scale(own, (ow * k, oh * k))
            else:
                ratio = min(w / sw, h / sh)
                out = pygame.transform.smoothscale(surface, (max(1, int(sw * ratio)), max(1, int(sh * ratio))))
        if len(_cache) > 600:
            for old in [k2 for k2 in _cache if k2[0] == "fit"]:
                del _cache[old]
        hit = _cache[key] = (surface, out)
    return hit[1]


def currency_icon(currency):
    key = ("cur", currency)
    if key not in _cache:
        sprite = pixel_art.base_sprite("Shop_Diamond" if currency == shop_stock.POINTS else "Shop_Coin")
        _cache[key] = pygame.transform.smoothscale(sprite, (10, 10)) if sprite is not None else None
    return _cache[key]


def amount_pic(amount, shelf, currency=None, short=False):
    """An amount of a shelf's currency: Omninet's with its icon, in the
    devices' dots; a device's with its unit."""
    currency = currency or shelf.currency
    device = shelf.module is not None
    unit = shelf.unit() if device else ""
    key = ("amount", int(amount), currency, unit, short, device)
    if key not in _cache:
        ink = RED if short else PLAIN_INK if device else POINTS_INK if currency == shop_stock.POINTS else GOLD
        try:
            number = kit.lcd(f"{int(amount)}{unit}", ink)
        except Exception:
            number = kit.lcd(str(int(amount)), ink)
        icon = None if device else currency_icon(currency)
        iw = icon.get_width() + 2 if icon else 0
        h = max(number.get_height(), icon.get_height() if icon else 0)
        pic = pygame.Surface((iw + number.get_width(), h), pygame.SRCALPHA)
        if icon:
            pic.blit(icon, (0, (h - icon.get_height()) // 2))
        pic.blit(number, (iw, (h - number.get_height()) // 2))
        if len(_cache) > 600:
            for old in [k2 for k2 in _cache if k2[0] == "amount"]:
                del _cache[old]
        _cache[key] = pic
    return _cache[key]


def put(canvas, pic, x, cy, align="l"):
    if align == "r":
        x -= pic.get_width()
    elif align == "c":
        x -= pic.get_width() // 2
    canvas.blit(pic, (x, cy - pic.get_height() // 2))


def shade(canvas):
    """The content dimmed under a panel."""
    veil = pygame.Surface(canvas.get_size(), pygame.SRCALPHA)
    veil.fill((0, 0, 0, 150))
    canvas.blit(veil, (0, 0))


# --------------------------------------------------------------------- panels
class Panel:
    """A small panel over the board: it takes every key and every click."""
    RECT = (28, 38, 184, 112)

    def __init__(self, board):
        self.board = board
        self.i = 0
        self.t0 = board.t

    def buttons(self):
        return []

    def describe(self):
        return ""

    def choose(self, key):
        """A button was pressed. False closes the panel."""
        return False

    def act(self, event_type):
        """A key. False closes the panel."""
        buttons = self.buttons()
        if not buttons:
            return False
        self.i = min(self.i, len(buttons) - 1)
        if event_type in ("LEFT", "RIGHT"):
            self.i = (self.i + (1 if event_type == "RIGHT" else -1)) % len(buttons)
            runtime_globals.game_sound.play("menu")
        elif event_type in ("A", "ENTER"):
            return self.choose(buttons[self.i][0])
        return True

    def click(self, index):
        self.i = index
        if not self.choose(self.buttons()[index][0]):
            self.board.close_panel()

    def hover(self, index):
        self.i = index

    def draw_buttons(self, canvas, P, r, width, lit):
        buttons = self.buttons()
        self.i = min(self.i, max(0, len(buttons) - 1))
        x0 = r.centerx - (len(buttons) * (width + 8) - 8) // 2
        focus = None
        pressed = None                  # the press is ui.press's (Board.pointer, its A)
        for n, (_key, text) in enumerate(buttons):
            bx, by = x0 + n * (width + 8), r.bottom - 29
            rect = kit.chip(canvas, P, bx, by, text, lit=lit and n == self.i,
                            pressed=pressed if n == self.i else None, width=width)
            self.board.hit(rect, lambda n=n: self.click(n), lambda n=n: self.hover(n))
            if n == self.i:
                focus = rect
        return focus


class Confirm(Panel):
    """BUY's panel: the good, its price, what the player has, BUY, CANCEL."""

    def __init__(self, board, good):
        super().__init__(board)
        self.good = good

    def buttons(self):
        return [("buy", "BUY"), ("cancel", "CANCEL")]

    def describe(self):
        return f"Buy {self.good.name}?" if self.i == 0 else "Leave it on the shelf"

    def choose(self, key):
        if key == "buy":
            if not self.good.shelf.press(self.good):
                self.board.nope_t = self.board.t
        else:
            runtime_globals.game_sound.play("cancel")
        return False

    def draw(self, canvas, P, lit, dt):
        board, good = self.board, self.good
        shelf = good.shelf
        k = kit.ease((board.t - self.t0) / 0.16)
        r = kit.plate(canvas, pygame.Rect(self.RECT).move(0, int((1 - k) * 10)), P, focused=True)
        box = kit.well(canvas, (r.x + 8, r.y + 8, 44, 44), P)
        board.draw_art(canvas, good, box.inflate(-2, -2), lit=True)
        tx = box.right + 8
        tw = r.right - 8 - tx
        y = r.y + 9
        for line in kit.wrap(good.name, tw)[:2]:
            kit.T(canvas, line, tx, y, P["title"], maxw=tw)
            y += 11
        put(canvas, amount_pic(shelf.price(good), shelf, good.currency), tx, r.y + 43)
        row = kit.well(canvas, (r.x + 8, r.y + 58, r.w - 16, 17), P)
        kit.T(canvas, "You have", row.x + 6, row.y + 5, P["dim"])
        have = shop_stock.balance(good.currency, shelf.module)
        put(canvas, amount_pic(have, shelf, good.currency), row.right - 6, row.centery, "r")
        focus = self.draw_buttons(canvas, P, r, 78, lit)
        if focus and k >= 1 and lit:
            board.cursor.draw(canvas, focus, P, board.t, dt)


class Account(Panel):
    """The account's panel (the front's USER button): who is signed in to
    Omninet, the balances, SIGN OUT / SIGN IN and GAME MODE, which the Connect
    scene's CONFIG held."""
    RECT = (16, 24, 208, 150)

    def buttons(self):
        if game_globals.is_free_mode():
            return [("mode", "GAME MODE")]
        return [("sign", "SIGN OUT" if shop_stock.signed_in() else "SIGN IN"), ("mode", "GAME MODE")]

    def describe(self):
        buttons = self.buttons()
        key = buttons[min(self.i, len(buttons) - 1)][0]
        if key == "mode":
            return "Progress or Free: opens the mode choice"
        return "Sign out of Omninet on this Omnipet" if shop_stock.signed_in() else "Opens the Omninet sign-in"

    def choose(self, key):
        scene = self.board.scene
        if key == "mode":
            scene.change_mode()
        elif shop_stock.signed_in():
            scene.sign_out()
        else:
            scene.sign_in()
        return False

    def draw(self, canvas, P, lit, dt):
        board = self.board
        k = kit.ease((board.t - self.t0) / 0.16)
        r = kit.plate(canvas, pygame.Rect(self.RECT).move(0, int((1 - k) * 10)), P, focused=True)
        x, y = r.x + 12, r.y + 10
        kit.T(canvas, "OMNINET ACCOUNT", x, y, P["title"])
        canvas.fill(P["line"], (x, y + 11, r.w - 24, 1))
        if game_globals.is_free_mode():
            kit.T(canvas, "FREE MODE", x, y + 20, GREEN)
            words = "No account: every module is free. Coins, the arena and the other shelves are Progress Mode's."
            for n, line in enumerate(kit.wrap(words, r.w - 24)[:4]):
                kit.T(canvas, line, x, y + 36 + n * 12, P["text"])
        elif not shop_stock.signed_in():
            kit.T(canvas, "PROGRESS MODE", x, y + 20, P["highlight"])
            words = "Not signed in. The shop, the arena and your purchases need your Omninet account."
            for n, line in enumerate(kit.wrap(words, r.w - 24)[:4]):
                kit.T(canvas, line, x, y + 36 + n * 12, P["text"])
        else:
            from services.omninet_service import omninet_service
            kit.put_icon(canvas, "shop_user", x + 6, y + 23, P["highlight"])
            kit.T(canvas, omninet_service.get_username() or "Tamer", x + 18, y + 20, P["highlight"], maxw=90)
            kit.T(canvas, "PROGRESS MODE", r.right - 12, y + 20, P["dim"], "r")
            online = board.stock.online[0]
            for n, (currency, text) in enumerate(((shop_stock.COINS, "coins"),
                                                  (shop_stock.POINTS, "contribution points"))):
                row = kit.well(canvas, (x, y + 36 + n * 24, r.w - 24, 20), P)
                put(canvas, amount_pic(shop_stock.balance(currency), online, currency), row.x + 6, row.centery)
                kit.T(canvas, text, row.right - 6, row.y + 7, P["text"], "r")
        focus = self.draw_buttons(canvas, P, r, 84, lit)
        if focus and k >= 1 and lit:
            board.cursor.draw(canvas, focus, P, board.t, dt)


# ---------------------------------------------------------------------- board
class ShopBoard(UIComponent):
    #: The component in the scene (1x)
    RECT = (0, 24, 240, 200)
    #: Inside a shop: the tab row (Omninet's height and narrow tab, then a
    #: device's, whose shops' icons are up to 24 px of their own pixels), the
    #: readout's room at its end
    TABS_Y, PURSE = 2, 48
    TABS = {False: (19, 22), True: (27, 28)}
    #: Rows of the list showing, the card's height, the content's bottom
    PER, CARD_H, BOTTOM = 3, 62, 198
    #: The front: Omninet's door, then the bands (a device's line, its doors)
    DOOR = (4, 2, 232, 42)
    BANDS_Y, HEAD_H, TILE, TILE_STEP = 46, 13, (56, 62), (58, 64)

    def __init__(self, scene, stock, start=None):
        super().__init__(*self.RECT)
        self.scene = scene
        self.stock = stock
        self.focusable = True
        self.is_dynamic = True
        self.description = ""
        #: ui.press: the board presses its own plates and buttons
        self.own_press = True
        self.t = 0.0
        self.place = "front"
        self.fb = self.fc = 0           # the front's focus: band (0: Omninet's door), door
        self.front_t = 0.0
        self.scroll = 0.0               # the front, when its bands run past the screen
        self.secs = stock.online
        self.sec = 0
        self.online_sec = 0
        self.zone = "list"              # inside a shop: "tabs" or "list"
        self.idx = {}
        self.widths = []
        self.sec_t = -9.0
        self.tops = {}                  # a shelf's first row showing
        self.list_y = None              # the list's scroll, 1x pixels (None: not placed yet)
        self.nope_t = -9.0
        self.panel = None
        self.cursor = kit.Cursor()
        self.hits = []
        self._key = None
        self._busy_until = 0.8
        self._drag = None
        #: One visiting shop by itself (open_visit): no front to go back to
        self.visiting = False
        self.bands = []
        for module, shelves in stock.devices:
            for first in range(0, len(shelves), 4):
                self.bands.append({"module": module, "head": first == 0, "doors": shelves[first:first + 4]})
        if start:
            keys = [shelf.key for shelf in stock.online]
            self.online_sec = keys.index(start) if start in keys else 0
            self.enter(sound=False)

    # ------------------------------------------------------------ state
    @property
    def shelf(self):
        return self.secs[self.sec]

    @property
    def door(self):
        """The front's focused device shop (None: Omninet's door)."""
        return self.bands[self.fb - 1]["doors"][self.fc] if self.fb else None

    @property
    def i(self):
        goods = self.shelf.goods
        return max(0, min(len(goods) - 1, self.idx.get(self.shelf.key, 0)))

    @property
    def good(self):
        shelf = self.shelf
        if shelf.closed() or shelf.status != "ready" or not shelf.goods:
            return None
        return shelf.goods[self.i]

    @property
    def top(self):
        """The first row showing: the focus is always one of the PER rows."""
        shelf, i = self.shelf, self.i
        top = max(i - (self.PER - 1), min(self.tops.get(shelf.key, 0), i))
        top = max(0, min(top, len(shelf.goods) - self.PER))
        self.tops[shelf.key] = top
        return top

    @property
    def tabs_h(self):
        return self.TABS[self.secs[0].module is not None][0]

    @property
    def narrow(self):
        return self.TABS[self.secs[0].module is not None][1]

    @property
    def card_y(self):
        return self.TABS_Y + self.tabs_h + 4

    @property
    def list_top(self):
        return self.card_y + self.CARD_H + 3

    @property
    def row_step(self):
        return (self.BOTTOM - self.list_top) // self.PER

    @property
    def deep(self):
        """BACK has somewhere to go."""
        return (self.place == "shop" and not self.visiting) or self.panel is not None

    @property
    def title(self):
        if self.place == "front":
            return "SHOP"
        if self.visiting:
            return self.shelf.title.upper()
        return self.shelf.module.name if self.shelf.module is not None else "OMNINET"

    def wide(self):
        return 232 - self.PURSE - (len(self.secs) - 1) * (self.narrow + 2)

    def busy(self, seconds=0.5):
        self._busy_until = max(self._busy_until, self.t + seconds)
        self.needs_redraw = True

    def sound(self, name="menu"):
        runtime_globals.game_sound.play(name)

    def nope(self, line=None):
        self.nope_t = self.t
        if line:
            self.stock.say(line, sound="cancel")
        else:
            self.sound("cancel")
        self.busy()

    def shake(self):
        d = self.t - self.nope_t
        return (1, 0, -1, 0)[int(d / 0.05) % 4] if 0 <= d < 0.3 else 0

    def pressed(self):
        """Nothing draws a pressed state of its own: a press is ui.press's,
        on what was pressed (pointer, _press_focus)."""
        return None

    def _press_focus(self, action):
        """A: the press on what the cursor is on, then *action*."""
        focus = self.cursor.rect if self._lit() and self.cursor.rect is not None else None
        press.then(self, focus, action)

    def pop(self, k, since, step=0.045, length=0.16):
        return kit.ease((self.t - since - k * step) / length)

    def _lit(self):
        return self.focus_visible() or runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE

    # ------------------------------------------------------------ moving about
    def enter(self, sound=True):
        """Through the front's focused door."""
        door = self.door
        if door is None:
            if not game_globals.is_free_mode() and not shop_stock.signed_in():
                self.open_account()
                return
            self.secs, self.sec = self.stock.online, self.online_sec
        else:
            self.secs = next(shelves for _module, shelves in self.stock.devices if door in shelves)
            self.sec = self.secs.index(door)
        self.place, self.zone = "shop", "list"
        self.sec_t = self.t
        self.widths = [float(self.narrow)] * len(self.secs)
        self.widths[self.sec] = float(self.wide())
        self.list_y = None
        self.cursor.rect = None
        self.shelf.show()
        if sound:
            self.sound()
        self.busy()

    def open_visit(self, module_name, shop_name):
        """Open one shop by itself, with the same shelves' design: a device's
        visiting shop, which holds no access of its own. False if it is gone."""
        from scenes.shop_views.stock import DeviceShelf
        from utils.module_utils import get_module
        module = get_module(module_name)
        shop = next((s for s in getattr(module, "shops", None) or [] if s.get("name") == shop_name), None)
        if shop is None:
            return False
        shelf = DeviceShelf(self.stock, module, shop)
        self.stock.devices = [(module, [shelf])]
        self.bands = [{"module": module, "head": True, "doors": [shelf]}]
        self.fb, self.fc = 1, 0
        self.visiting = True
        self.enter(sound=False)
        return True

    def leave_shop(self):
        if self.secs is self.stock.online:
            self.online_sec = self.sec
        self.place, self.zone = "front", "list"
        self.front_t = self.t - 0.2
        self.cursor.rect = None
        self.busy()

    def open_account(self):
        self.panel = Account(self)
        self.sound()
        self.busy()

    def close_panel(self):
        self.panel = None
        self.cursor.rect = None
        self.busy()

    def back(self):
        """B / BACK: a step back. False at the front."""
        if self.panel is not None:
            self.close_panel()
            return True
        if self.place == "shop" and not self.visiting:
            if self.stock.busy is not None:
                self.nope("Wait for it to finish")
                return True
            self.leave_shop()
            return True
        return False

    def turn(self, d):
        """L / R: the shelf before or after (inside a shop)."""
        if self.place != "shop" or self.panel is not None or len(self.secs) < 2:
            return False
        self.open_shelf((self.sec + d) % len(self.secs))
        return True

    def open_shelf(self, index):
        if index == self.sec:
            return
        self.sec = index
        self.sec_t = self.t
        self.list_y = None
        self.shelf.show()
        self.sound()
        self.busy()

    def set_i(self, i):
        goods = self.shelf.goods
        i = max(0, min(len(goods) - 1, i))
        if i == self.i:
            return False
        self.idx[self.shelf.key] = i
        self.busy()
        return True

    def scroll_by(self, rows):
        """The wheel, a drag, the scroll bar: the list moves by *rows* and the
        focus stays among the rows showing."""
        if self.place != "shop" or self.good is None:
            return False
        shelf = self.shelf
        top = max(0, min(len(shelf.goods) - self.PER, self.top + rows))
        if top == self.top:
            return False
        self.idx[shelf.key] = max(top, min(top + self.PER - 1, self.i))
        self.tops[shelf.key] = top
        self.busy()
        return True

    def press_good(self):
        shelf = self.shelf
        why = shelf.closed()
        if why:
            return self.nope(why)
        if shelf.status == "failed":
            shelf.show()
            self.sound()
            return None
        good = self.good
        if good is None:
            return self.nope()
        self.busy()
        if shelf.asks(good):
            self.panel = Confirm(self, good)
            self.sound()
        elif not shelf.press(good):
            self.nope_t = self.t
        return None

    # ------------------------------------------------------------ what the bar says
    def describe(self):
        if self.panel is not None:
            return self.panel.describe()
        line = self.stock.current_line()
        if line:
            return line
        if self.place == "front":
            door = self.door
            if door is None:
                if game_globals.is_free_mode():
                    return "Omninet: every module, free in Free Mode"
                if not shop_stock.signed_in():
                    return "Omninet: sign in to open the shop"
                return "Omninet: modules, items, minigames, backgrounds"
            left = door.minutes_left()
            if left is not None:
                return f"{door.module.name} {door.title}: here {left} more minute{'s' if left != 1 else ''}"
            return f"{door.module.name} {door.title}: sells for {door.currency}"
        shelf = self.shelf
        if self.zone == "tabs":
            return f"{shelf.name}: {shelf.blurb}"
        why = shelf.closed()
        if why:
            return why
        if shelf.status == "loading":
            return f"{shelf.name}: asking Omninet"
        if shelf.status == "failed":
            return "Omninet did not answer. A tries again"
        good = self.good
        if good is None:
            return f"{shelf.name}: nothing on sale"
        if good.busy:
            return f"{good.name}: {good.busy}"
        if good.state in ("closed", "owned") and good.why:
            return f"{good.name}: {good.why}"
        return f"{good.name}: {good.description}" if good.description else good.name

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        if not self.visible or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if event_type == "LCLICK":
            if data and "pos" in data:
                return self.handle_mouse_click(data["pos"], event_type)
            return False
        if event_type == "SCROLL":
            return self.handle_scroll(event)
        if event_type in ("DRAG_START", "DRAG_MOTION", "DRAG_END"):
            return self.handle_drag(event)
        if not self.focused:
            return False
        self.busy()
        if self.panel is not None:
            if event_type in ("LEFT", "RIGHT", "UP", "DOWN", "A", "ENTER", "L", "R", "START", "SELECT"):
                def act():
                    if self.panel is not None and not self.panel.act(event_type) and self.panel is not None:
                        self.close_panel()
                if event_type in ("A", "ENTER"):
                    self._press_focus(act)
                else:
                    act()
                return True
            return False
        if event_type in ("L", "R"):
            return self.turn(1 if event_type == "R" else -1)
        dx = {"LEFT": -1, "RIGHT": 1}.get(event_type, 0)
        dy = {"UP": -1, "DOWN": 1}.get(event_type, 0)
        if self.place == "front":
            return self._front_key(event_type, dx, dy)
        return self._shop_key(event_type, dx, dy)

    def _front_key(self, event_type, dx, dy):
        if dy < 0:
            if self.fb == 0:
                return False                    # the header's buttons
            self.fb -= 1
        elif dy > 0:
            if self.fb >= len(self.bands):
                return True
            self.fb += 1
        elif dx:
            doors = len(self.bands[self.fb - 1]["doors"]) if self.fb else 1
            new = max(0, min(doors - 1, self.fc + dx))
            if new == self.fc:
                return True
            self.fc = new
        elif event_type in ("A", "ENTER"):
            self._press_focus(self.enter)
            return True
        else:
            return False
        if self.fb:
            self.fc = min(self.fc, len(self.bands[self.fb - 1]["doors"]) - 1)
        self.sound()
        return True

    def _shop_key(self, event_type, dx, dy):
        if self.zone == "tabs":
            if dx:
                self.turn(dx)
                return True
            if dy > 0 or event_type in ("A", "ENTER"):
                self.zone = "list"
                self.sound()
                return True
            return False                        # UP: the header's buttons
        if dy:
            if self.good is None or (dy < 0 and self.i == 0):
                if dy < 0:
                    self.zone = "tabs"
                    self.sound()
                return True
            if self.set_i(self.i + dy):
                self.sound()
            return True
        if dx:
            self.turn(dx)                       # the list runs up and down: sideways is the shelves
            return True
        if event_type in ("A", "ENTER"):
            self._press_focus(self.press_good)
            return True
        return False

    def _local(self, pos):
        scale = self.manager.ui_scale if self.manager else 1
        return (pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale

    def hit(self, rect, click=None, hover=None, wait=True):
        self.hits.append((pygame.Rect(rect), click, hover, wait))

    def pointer(self, x, y, click):
        for rect, on_click, on_hover, wait in reversed(self.hits):
            if rect.collidepoint(x, y):
                if on_hover:
                    on_hover()
                if click and on_click:
                    # the press on what was clicked (ui.press), then what it does
                    press.then(self, rect, on_click, wait=wait)
                return rect
        return None

    def handle_mouse_click(self, mouse_pos, action="LCLICK"):
        if action != "LCLICK" or not self.visible or not self.rect.collidepoint(mouse_pos):
            return False
        x, y = self._local(mouse_pos)
        self.pointer(x, y, True)
        self.busy()
        return True

    def handle_scroll(self, event):
        _type, data = event
        if not self.visible or not data or self.panel is not None:
            return False
        if not self.rect.collidepoint(runtime_globals.game_input.get_mouse_position()):
            return False
        self.scroll_by(-1 if data.get("direction") == "UP" else 1)
        return True

    def handle_drag(self, event):
        """A drag or swipe up or down the goods scrolls them, a row a row's
        height."""
        event_type, data = event
        pos = (data or {}).get("pos")
        if event_type == "DRAG_START":
            self._drag = None
            if (not self.visible or not pos or not self.rect.collidepoint(pos) or self.panel is not None
                    or self.place != "shop"):
                return False
            x, y = self._local(pos)
            if y < self.list_top:
                return False
            self._drag = [x, y]
            return True
        if self._drag is None:
            return False
        if event_type == "DRAG_MOTION" and pos:
            x, y = self._local(pos)
            rows = int((y - self._drag[1]) / self.row_step)
            if rows:
                self._drag = [x, self._drag[1] + rows * self.row_step]
                self.scroll_by(-rows)
        elif event_type == "DRAG_END":
            self._drag = None
        return True

    def get_mouse_sub_rect(self, mouse_pos):
        """Hovering moves the focus (UI coordinates, 1x)."""
        base = self.base_rect or self.rect
        if not base.collidepoint(mouse_pos):
            return None
        if runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE and self._drag is None:
            before = (self.fb, self.fc, self.zone, self.idx.get(self.shelf.key), getattr(self.panel, "i", None))
            self.pointer(mouse_pos[0] - base.x, mouse_pos[1] - base.y, False)
            after = (self.fb, self.fc, self.zone, self.idx.get(self.shelf.key), getattr(self.panel, "i", None))
            if after != before:
                self.busy(0.3)
        return pygame.Rect(base)

    # ------------------------------------------------------------ each frame
    def update(self):
        UIComponent.update(self)
        dt = 1.0 / max(1, constants.FRAME_RATE)
        self.t += dt
        moving = False
        if self.place == "shop":
            for n in range(len(self.widths)):
                target = self.wide() if n == self.sec else self.narrow
                if abs(self.widths[n] - target) > 0.5:
                    self.widths[n] = kit.lerp(self.widths[n], target, min(1.0, dt * 18))
                    moving = True
                else:
                    self.widths[n] = float(target)
            good = self.good
            if good is not None:
                self.shelf.focus(good)
                moving = moving or bool(good.frames)
                target = self.top * self.row_step
                if self.list_y is None or abs(self.list_y - target) <= 0.5:
                    self.list_y = float(target)
                else:
                    self.list_y = kit.lerp(self.list_y, target, min(1.0, dt * 16))
                    moving = True
        else:
            target = self._scroll_target()
            if abs(self.scroll - target) > 0.5:
                self.scroll = kit.lerp(self.scroll, target, min(1.0, dt * 14))
                moving = True
            else:
                self.scroll = float(target)
        key = (self.place, self.fb, self.fc, self.sec, self.zone, self.stock.stamp, self._lit(), int(self.t * 2),
               bool(self.stock.current_line()), self.panel is not None, game_globals.is_free_mode(),
               shop_stock.signed_in())
        if (moving or self.cursor.moving or self.t < self._busy_until or self.stock.busy is not None
                or key != self._key):
            self._key = key
            self.needs_redraw = True

    # ------------------------------------------------------------ drawing
    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager:
            return pixel_art.upscale(canvas, scale)
        P = palette(self.manager)
        dt = 1.0 / max(1, constants.FRAME_RATE)
        lit = self._lit()
        self.hits = []
        live = lit and self.panel is None
        focus = self._draw_front(canvas, P, live) if self.place == "front" else self._draw_shop(canvas, P, live)
        if self.panel is not None:
            shade(canvas)
            self.hits = []
            self.hit(pygame.Rect(0, 0, base.w, base.h), self.close_panel)      # a click beside it closes it
            self.hit(pygame.Rect(self.panel.RECT))
            self.panel.draw(canvas, P, lit, dt)
        elif focus is not None and live:
            self.cursor.draw(canvas, focus, P, self.t, dt)
        else:
            self.cursor.rect, self.cursor.moving = None, False
        picture = pixel_art.upscale(canvas, scale)
        ground = scene_backdrop.area(self)
        if ground is not None and ground.get_size() == picture.get_size():
            ground.blit(picture, (0, 0))
            picture = ground
        return picture

    def draw_art(self, canvas, good, rect, lit=False, big=False):
        """The good's art centred in *rect*: a minigame's icon playing while
        lit, a bob, a hop when it was just got."""
        r = pygame.Rect(rect)
        source = good.big if big and good.big is not None else good.art
        if good.frames and lit and not (big and good.big is not None):
            pictures, ms = good.frames
            source = pictures[int(self.t * 1000 / max(1, ms)) % len(pictures)]
        if source is None:
            return
        pic = fit(source, r.w, r.h)
        dy = -1 if lit and not good.frames and int(self.t * 2) % 2 else 0
        since = time.time() - good.got_t
        if 0 <= since < 0.3:
            dy -= int(5 * math.sin(math.pi * since / 0.3))
            self.busy(0.2)
        canvas.blit(pic, (r.centerx - pic.get_width() // 2, r.centery - pic.get_height() // 2 + dy))

    # ---- the front
    def _band_tops(self):
        """Each band's top (before scrolling) and the content's height."""
        tops, y = [], self.BANDS_Y
        for band in self.bands:
            tops.append(y)
            y += (self.HEAD_H if band["head"] else 0) + self.TILE_STEP[1]
        return tops, y - 2

    def _scroll_target(self):
        tops, height = self._band_tops()
        room = self.RECT[3]
        if height <= room or not self.fb:
            return 0
        top = tops[self.fb - 1]
        band = self.bands[self.fb - 1]
        bottom = top + (self.HEAD_H if band["head"] else 0) + self.TILE[1] + 2
        return max(0, min(height - room, max(bottom - room, min(self.scroll, top))))

    def _focus_door(self, band, door):
        if (self.fb, self.fc) != (band, door):
            self.fb, self.fc = band, door

    def _click_door(self, band, door):
        self._focus_door(band, door)
        self.enter()

    def _draw_front(self, canvas, P, live):
        off = -int(round(self.scroll))
        focus = None
        on = self.fb == 0
        pressed = self.pressed() if on and self.place == "front" else None
        r = kit.plate(canvas, pygame.Rect(self.DOOR).move(0, off), P, dim=not on, pressed=pressed)
        art = pixel_art.base_sprite("Shop_Omninet")      # drawn for this door, at its own pixels
        if art is not None:
            canvas.blit(art, (r.x + 30 - art.get_width() // 2, r.centery - art.get_height() // 2))
        kit.T(canvas, "OMNINET", r.x + 60, r.y + 5, P["title"] if on else P["text"])
        free, signed = game_globals.is_free_mode(), shop_stock.signed_in()
        for n, shelf in enumerate(self.stock.online):
            closed = bool(shelf.closed())
            ink = P["highlight"] if on and not closed else faded(P["text"], P, 0.65 if closed else 0.3)
            kit.put_icon(canvas, f"shop_{shelf.key}", r.x + 67 + n * 17, r.y + 27, ink)
        online = self.stock.online[0]
        if free:
            kit.T(canvas, "FREE", r.right - 8, r.centery - 3, GREEN, "r")
        elif not signed:
            kit.T(canvas, "SIGN IN", r.right - 8, r.centery - 3, GOLD, "r")
        else:
            put(canvas, amount_pic(shop_stock.balance(shop_stock.COINS), online, shop_stock.COINS), r.right - 8,
                r.y + 13, "r")
            put(canvas, amount_pic(shop_stock.balance(shop_stock.POINTS), online, shop_stock.POINTS), r.right - 8,
                r.y + 28, "r")
        self.hit(r, lambda: self._click_door(0, 0), lambda: self._focus_door(0, 0))
        if on:
            focus = r
        tops, _height = self._band_tops()
        k = 0
        for b, (band, top) in enumerate(zip(self.bands, tops), 1):
            y = top + off
            module = band["module"]
            if band["head"]:
                first = band["doors"][0]
                amount = first.amount(first.balance())
                kit.T(canvas, module.name, 6, y + 2, P["title"])
                kit.T(canvas, amount, 234, y + 2, P["text"], "r")
                tw = kit.twidth(module.name)
                canvas.fill(P["panel"], (10 + tw, y + 5, max(0, 220 - tw - kit.twidth(amount)), 1))
                if self.fb == b and live:
                    name = self.door.title
                    nw = kit.twidth(name) + 8
                    canvas.fill(P["background"], (120 - nw // 2, y + 5, nw, 1))
                    kit.T(canvas, name, 120, y + 2, P["highlight"], "c")
                y += self.HEAD_H
            for c, door in enumerate(band["doors"]):
                on = self.fb == b and self.fc == c
                pop = self.pop(k, self.front_t, 0.04)
                k += 1
                if pop <= 0:
                    continue
                home = pygame.Rect(4 + c * self.TILE_STEP[0], y, *self.TILE)
                r = home.move(0, int((1 - pop) * 8) - (2 if on and live else 0))
                kit.plate(canvas, r, P, dim=not on, pressed=self.pressed() if on else None)
                icon = door.icon or door.device_icon
                if icon is not None:
                    pic = fit(icon, 48, 48)
                    bob = -1 if on and live and int(self.t * 2) % 2 else 0
                    canvas.blit(pic, (r.centerx - pic.get_width() // 2, r.y + 1 + bob))
                label = door.title.replace(" Shop", "").replace("Shop", "") or door.title
                kit.T(canvas, label, r.centerx, r.y + 51, P["highlight"] if on else P["text"], "c", maxw=54)
                left = door.minutes_left()
                if left is not None:
                    kit.L(canvas, f"{left}m", r.right - 4, r.y + 4, GOLD, "r")
                self.hit(home, lambda b=b, c=c: self._click_door(b, c), lambda b=b, c=c: self._focus_door(b, c))
                if on:
                    focus = r
        return focus

    # ---- inside a shop
    def tab_rects(self):
        out, x = [], 4.0
        for w in self.widths:
            out.append(pygame.Rect(int(round(x)), self.TABS_Y, int(round(w)), self.tabs_h))
            x += w + 2
        return out

    def _tab_icon(self, canvas, shelf, cx, cy, ink, on):
        if shelf.module is None:
            return kit.put_icon(canvas, f"shop_{shelf.key}", cx, cy, ink)
        icon = shelf.icon or shelf.device_icon
        if icon is None:
            return kit.put_icon(canvas, "shop_items", cx, cy, ink)
        # at its own pixels (the iC's shops' are 24 px art drawn at 2x)
        pic = fit(icon, 24, 24)
        if not on:
            pic = kit.darkened(pic, 120)
        canvas.blit(pic, (cx - pic.get_width() // 2, cy - pic.get_height() // 2))
        return None

    def _click_tab(self, index):
        self.zone = "list"
        if index == self.sec:
            # The shelf already open: answered with "cancel", as the
            # Library's open tab is (the press took the game's own sound,
            # and open_shelf has nothing to do)
            self.sound("cancel")
            return
        self.open_shelf(index)

    def _click_row(self, index):
        if self.zone == "list" and index == self.i:
            self.press_good()
        else:
            self.zone = "list"
            self.set_i(index)

    def _hover_row(self, index):
        self.zone = "list"
        self.set_i(index)

    def _draw_shop(self, canvas, P, live):
        shelf = self.shelf
        focus = None
        for n, (tab, r) in enumerate(zip(self.secs, self.tab_rects())):
            on = n == self.sec
            kit.plate(canvas, r, P, dim=not on, cut=3)
            closed = bool(tab.closed())
            ink = P["title"] if on else faded(P["text"], P, 0.65 if closed else 0.3)
            self._tab_icon(canvas, tab, r.x + self.narrow // 2, r.y + r.h // 2, ink, on)
            if on:
                canvas.fill(P["title"], (r.x + 4, r.bottom, r.w - 8, 2))
                clip = canvas.get_clip()
                canvas.set_clip(r.inflate(-4, 0))
                name, room = tab.name, self.wide() - self.narrow - 4
                if kit.twidth(name) > room and name.upper().endswith(" SHOP"):
                    name = name[:-5]            # WEAPON SHOP: the tab's icon says shop
                kit.T(canvas, name, r.x + self.narrow, r.centery - 3, ink)
                canvas.set_clip(clip)
                if self.zone == "tabs":
                    focus = r
            self.hit(r.inflate(2, 4), lambda n=n: self._click_tab(n))
        self._purse(canvas, P, shelf)
        why = shelf.closed()
        good = self.good
        if why:
            self._notice(canvas, P, why, lock=True,
                         hint="" if game_globals.is_free_mode() else "Sign in at the front: USER")
        elif good is None:
            words = {"loading": "Asking Omninet" + "." * (1 + int(self.t * 3) % 3),
                     "failed": "Omninet did not answer."}.get(shelf.status, "Nothing on sale.")
            self._notice(canvas, P, words, hint="A tries again" if shelf.status == "failed" else "")
            if shelf.status == "failed":
                self.hit(pygame.Rect(4, self.card_y + 1, 232, self.BOTTOM - self.card_y - 3), self.press_good)
            if shelf.status == "loading":
                self.busy(0.4)
        else:
            self._card(canvas, P, pygame.Rect(4, self.card_y, 232, self.CARD_H), good, live and self.zone == "list")
            focus = self._list(canvas, P, shelf, live) or focus
        return focus

    def _list(self, canvas, P, shelf, live):
        """The shelf's goods, a row each, scrolling up and down under the
        card; the bar at the right when there is more than shows."""
        goods = shelf.goods
        step, top_y = self.row_step, self.list_top
        area = pygame.Rect(4, top_y, 232, self.PER * step - 2)
        more = len(goods) > self.PER
        width = area.w - (6 if more else 0)
        scroll = int(round(self.list_y if self.list_y is not None else self.top * step))
        focus = None
        clip = canvas.get_clip()
        canvas.set_clip(area)
        for index, item in enumerate(goods):
            y = top_y + index * step - scroll
            if y + step <= area.top or y >= area.bottom:
                continue
            on = index == self.i
            pop = self.pop(max(0, index - self.top), self.sec_t)
            if pop <= 0:
                continue
            home = pygame.Rect(4, y, width, step - 2)
            r = home.move(int((1 - pop) * 18) + (self.shake() if on else 0), 0)
            kit.plate(canvas, r, P, dim=not on)
            box = kit.well(canvas, (r.x + 3, r.y + 2, r.h - 4, r.h - 4), P)
            self.draw_art(canvas, item, box.inflate(-2, -2), lit=on)
            tx = box.right + 5
            kit.T(canvas, item.name, tx, r.y + r.h // 2 - 10, P["highlight"] if on else P["text"], maxw=118)
            kit.T(canvas, item.by, tx, r.y + r.h // 2 + 3, P["dim"], maxw=118)
            if item.count:
                kit.L(canvas, f"x{item.count}", r.right - 62, r.y + r.h // 2 + 2, P["text"], "r")
            self._tag(canvas, P, shelf, item, r.right - 8, r.centery)
            shown = home.clip(area)
            if shown.h > 0:
                self.hit(shown, lambda index=index: self._click_row(index),
                         lambda index=index: self._hover_row(index))
            if on and self.zone == "list":
                focus = r.clip(area)
        canvas.set_clip(clip)
        if more:
            track = kit.well(canvas, (area.right - 4, area.y, 4, area.h), P)
            reach = (len(goods) - self.PER) * step
            th = max(10, track.h * self.PER // len(goods))
            ty = track.y + int((track.h - th) * max(0.0, min(1.0, scroll / max(1, reach))))
            canvas.fill(P["title"], (track.x + 1, ty, 2, th))
            # a click on the track, above or under the thumb: a screen of rows
            self.hit(pygame.Rect(track.x - 3, track.y, 8, ty - track.y), lambda: self.scroll_by(-self.PER), wait=False)
            self.hit(pygame.Rect(track.x - 3, ty + th, 8, track.bottom - ty - th), lambda: self.scroll_by(self.PER),
                     wait=False)
        return focus

    def _purse(self, canvas, P, shelf):
        """What the player has in the shelf's currency: a readout sunk into
        the tab row's end (not a button, and out of the title's way)."""
        if shelf.module is None:
            if game_globals.is_free_mode():
                r = kit.well(canvas, (236 - 40, self.TABS_Y, 40, self.tabs_h), P)
                kit.T(canvas, "FREE", r.centerx, r.centery - 3, GREEN, "c")
                return
            if not shop_stock.signed_in():
                return
        pic = amount_pic(shelf.balance(), shelf)
        w = min(self.PURSE - 2, pic.get_width() + 8)
        r = kit.well(canvas, (236 - w, self.TABS_Y, w, self.tabs_h), P)
        put(canvas, pic, r.centerx, r.centery, "c")

    def _notice(self, canvas, P, words, lock=False, hint=""):
        r = kit.plate(canvas, pygame.Rect(4, self.card_y + 1, 232, self.BOTTOM - self.card_y - 3), P, dim=True)
        if lock:
            kit.put_icon(canvas, "lock", r.centerx, r.centery - 24, faded(P["text"], P, 0.2))
        for n, line in enumerate(kit.wrap(words, r.w - 24)[:3]):
            kit.T(canvas, line, r.centerx, r.centery - 8 + n * 12, P["text"], "c")
        if hint:
            kit.T(canvas, hint, r.centerx, r.centery + 34, P["dim"], "c")

    def _tag(self, canvas, P, shelf, good, right, cy):
        """What a good costs, or what it is, on its row."""
        if good.busy:
            kit.bar(canvas, right - 40, cy - 3, 40, 6,
                    good.progress if good.progress is not None else (self.t * 1.2) % 1.0, P)
            return
        words = {"owned": ("OWNED", GREEN), "get": ("GET", P["title"]), "update": ("UPDATE", GOLD),
                 "closed": ("CLOSED", P["dim"])}.get(good.state)
        if words is None and shelf.price(good) <= 0:
            words = ("FREE", GREEN)
        if words is not None:
            kit.T(canvas, words[0], right, cy - 3, words[1], "r")
            return
        put(canvas, amount_pic(shelf.price(good), shelf, good.currency, short=bool(shelf.short(good))), right, cy,
            "r")

    def _card(self, canvas, P, r, good, focused):
        """The focused good: its art (a module's logo), what it is, its button."""
        shelf = good.shelf
        kit.plate(canvas, r, P)
        wide = good.big is not None
        box = kit.well(canvas, (r.x + 4, r.y + 4, 108 if wide else 54, 54), P)
        self.draw_art(canvas, good, box.inflate(-2, -2), lit=True, big=True)
        tx = box.right + 6
        tw = r.right - 6 - tx
        kit.T(canvas, good.name, tx, r.y + 6, P["title"], maxw=tw)
        kit.T(canvas, good.by, tx, r.y + 18, P["dim"], maxw=tw)
        if good.busy:
            kit.T(canvas, good.busy, tx, r.y + 29, GOLD, maxw=tw)
            kit.well(canvas, (r.right - 50, r.bottom - 19, 46, 9), P)
            part = good.progress if good.progress is not None else (self.t * 1.2) % 1.0
            canvas.fill(P["title"], (r.right - 49, r.bottom - 18, int(44 * min(1.0, part)), 7))
            return
        third = f"v{good.version}" if good.version else good.description
        kit.T(canvas, third, tx, r.y + 29, P["dim"] if good.version else P["text"], maxw=tw)
        text, enabled = shelf.label(good)
        rect = kit.chip(canvas, P, r.right - 50, r.bottom - 25, text, lit=focused and enabled,
                        pressed=self.pressed() if focused else None, width=46, enabled=enabled)
        self.hit(rect, self._click_chip)

    def _click_chip(self):
        self.zone = "list"
        self.press_good()
