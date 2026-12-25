import time
import pygame

from core import game_globals, runtime_globals
import core.constants as constants
from ui import press as press_effect
from ui.ui_constants import GRAY_LIGHT
from utils.asset_utils import image_load
from utils.pet_utils import pets_need_care
from utils.pygame_utils import rle_accelerate

#=====================================================================
# WindowMenu - Main Menu Icon Bar (UI rework 3.0, 2026-11-21)
#=====================================================================

#: Menu.png: two columns (normal, lit) of 48 px frames, drawn on a 24 px grid.
SHEET_FRAME = 48
ART = 24
ICON_COUNT = 10
#: The last icon is the call sign: it lights by itself and is never chosen.
CALL_INDEX = 9

#: The standard cursor: four corners (1x) that slide and breathe.
CURSOR_ARM = 4
CURSOR_INSET = 3
CURSOR_GAP = 2
#: The share of the way the corners go a frame, at 30 frames a second.
CURSOR_SLIDE = 0.53
#: Seconds of one breath, and of the focused icon's bob up and down.
BREATH_SECONDS = 1.0
BOB_SECONDS = 1.25


class WindowMenu:
    """
    The main screen's icons, at the top and bottom of the screen.

    Owner, 2026-11-21: the main screen is "already very solid"; it needs a
    proper component and the click effects, and "we want to squeeze all
    performance we can from it". So every icon stays where it was and:

    * a frame is two run-length encoded strips, one a row (the old strips
      blended every pixel; the Pi Zero 2W's pygame has no NEON blitters, and
      one encoded strip measured cheaper than its five icons apart), a row
      rebuilt only when its focus, call sign or press changes;
    * the focused icon bobs and the cursor's corners slide to it and breathe,
      as in every reworked scene;
    * a press is ui.press's look and length (white, swelling, 0.2 s), a refused
      one its shake; what the icon opens comes when the press is over.
    """

    def __init__(self):
        self.icons = []
        self._art = []              # the same pictures, not encoded: what a press is drawn from
        self.spacing_x = 0
        self.top_y = 0
        self.bottom_y = runtime_globals.SCREEN_HEIGHT - (runtime_globals.MENU_ICON_SIZE * 2) - 10

        self.top_positions = []
        self.bottom_positions = []

        # Absolute on-screen rectangles for all 10 icons (top 0-4, bottom 5-9)
        # This is the single source of truth for hit-testing (mouse/touch).
        self.icon_rects = []
        self._icon_positions = []   # where each icon's picture is blitted

        self.last_alert_check = time.time()

        self._scale = max(1, int(runtime_globals.UI_SCALE))
        self._fps = max(1, game_globals.configuration.frame_rate)
        self._slide = 1 - (1 - CURSOR_SLIDE) ** (30 / self._fps)
        self._breath_frames = max(2, int(BREATH_SECONDS * self._fps))
        self._bob_frames = max(2, int(BOB_SECONDS * self._fps))
        self._tick = 0

        self._blits = []            # (strip, position), a row each
        self._blits_key = None
        self._row_keys = [None, None]
        self._strips = [None, None]
        self._cursor = None         # [x, y, w, h], floats while it slides
        self._press = None          # [icon, frame, "press" or "refuse", callback]
        self._press_pictures = {}

        self.load_icons()
        self.calculate_spacing()

    def load_icons(self):
        """The icons at the largest whole multiple of their 24 px art that
        fits their box (a screen between two multiples keeps them sharp)."""
        try:
            sheet = image_load(constants.MAIN_MENU_PATH).convert_alpha()
            box = runtime_globals.MENU_ICON_SIZE * 2
            size = ART * max(1, box // ART)
            self._icon_size = size
            self._icon_inset = (box - size) // 2
            for i in range(ICON_COUNT):
                pair, art = [], []
                for column in (0, 1):
                    frame = sheet.subsurface((column * SHEET_FRAME, i * SHEET_FRAME, SHEET_FRAME, SHEET_FRAME))
                    picture = pygame.transform.scale(pygame.transform.scale(frame, (ART, ART)), (size, size))
                    art.append(picture)
                    pair.append(rle_accelerate(picture.copy()))
                self.icons.append(tuple(pair))
                self._art.append(tuple(art))
        except pygame.error:
            runtime_globals.game_console.log("⚠️ Failed to load Menu.png")

    def calculate_spacing(self):
        """Precomputes icon positions to avoid unnecessary calculations."""
        # Divide by 6 to evenly space the icons on the screen. Dividing by 5 shifts the icons to the right on wide screens.
        self.spacing_x = (runtime_globals.SCREEN_WIDTH - (5 * runtime_globals.MENU_ICON_SIZE * 2)) // 6
        self.top_y = 20 * runtime_globals.UI_SCALE if game_globals.showClock else 5 * runtime_globals.UI_SCALE

        icon_w = runtime_globals.MENU_ICON_SIZE * 2
        icon_h = runtime_globals.MENU_ICON_SIZE * 2

        self.top_positions = [
            (self.spacing_x + i * (icon_w + self.spacing_x), 0) for i in range(5)
        ]
        self.bottom_positions = [
            (self.spacing_x + (i - 5) * (icon_w + self.spacing_x), 0) for i in range(5, 10)
        ]

        # Build absolute on-screen rects for hit-testing
        self.icon_rects = []
        for i, (x, y) in enumerate(self.top_positions):
            self.icon_rects.append(pygame.Rect(x, self.top_y + y, icon_w, icon_h))
        for i, (x, y) in enumerate(self.bottom_positions, start=5):
            self.icon_rects.append(pygame.Rect(x, self.bottom_y + y, icon_w, icon_h))

        inset = getattr(self, "_icon_inset", 0)
        self._icon_positions = [(r.x + inset, r.y + inset) for r in self.icon_rects]
        self._blits_key = None
        self._row_keys = [None, None]

    # ------------------------------------------------------------ the press
    @property
    def pressing(self):
        """Whether a press is showing (a refusal's shake holds nothing up)."""
        return self._press is not None and self._press[2] == "press"

    def press(self, index, callback=None, sound="menu"):
        """Press icon *index*: *sound* now, then *callback* when the press is
        over (with its own "menu" or "cancel" left out). At once where tests
        or a setting ask for it (ui.press.WAIT). False while another shows."""
        if self.pressing or not self.icons:
            return False
        if sound:
            runtime_globals.game_sound.play(sound)
            callback = press_effect._quiet(callback)
        if callback is not None and not press_effect.WAIT:
            callback()
            callback = None
        self._press = [index, 0.0, "press", callback]
        self._press_pictures.clear()
        return True

    def refuse(self, index):
        """Icon *index* shakes: what it stands for cannot be done now."""
        if self.pressing or not self.icons:
            return False
        self._press = [index, 0.0, "refuse", None]
        self._press_pictures.clear()
        return True

    def update(self):
        """Each frame of the scene that owns the menu."""
        self._tick += 1
        current = self._press
        if current is None:
            return
        current[1] += 30 / self._fps
        length = press_effect.FRAMES if current[2] == "press" else press_effect.REFUSE_FRAMES
        if current[1] >= length:
            self._press = None
            self._press_pictures.clear()
            if current[3] is not None:
                current[3]()

    def _press_picture(self, index, step):
        picture = self._press_pictures.get(step)
        if picture is None:
            value = (step + 0.5) / press_effect.FRAMES
            art = self._art[index][1]
            if press_effect.flash(value):
                art = press_effect.whitened(art)
            base = self._icon_size // self._scale
            amount = max(press_effect.SWELL, min(press_effect.TILE_SWELL, int(round(base * press_effect.GROWTH))))
            picture = self._press_pictures[step] = press_effect.swollen(art, value, amount, self._scale)
        return picture

    def _draw_press(self, surface):
        index, frame, kind, _ = self._press
        x, y = self._icon_positions[index]
        if kind == "refuse":
            picture = self._press_pictures.get("refused")
            if picture is None:
                picture = self._art[index][0].copy()
                picture.fill((150, 150, 150, 255), special_flags=pygame.BLEND_RGBA_MULT)
                self._press_pictures["refused"] = picture
            step = int(frame / press_effect.SHAKE_STEP) % 4
            surface.blit(picture, (x + (1, 0, -1, 0)[step] * press_effect.SHAKE * self._scale, y))
            return
        picture = self._press_picture(index, min(press_effect.FRAMES - 1, int(frame)))
        grow = (picture.get_width() - self._icon_size) // 2
        surface.blit(picture, (x - grow, y - grow))

    # ------------------------------------------------------------ drawing
    def _build_rows(self, focused, alert, pressed):
        """The two strips, without the icons drawn on their own this frame."""
        size = self._icon_size
        for row, first in enumerate((0, 5)):
            icons = range(first, first + 5)
            hidden = tuple(i for i in icons if i == focused or i == pressed)
            lit = alert and CALL_INDEX in icons
            if self._row_keys[row] == (hidden, lit):
                continue
            self._row_keys[row] = (hidden, lit)
            strip = pygame.Surface((runtime_globals.SCREEN_WIDTH, size), pygame.SRCALPHA)
            for i in icons:
                if i not in hidden:
                    strip.blit(self._art[i][1 if i == CALL_INDEX and lit else 0], (self._icon_positions[i][0], 0))
            self._strips[row] = rle_accelerate(strip)
        self._blits = [(self._strips[0], (0, self._icon_positions[0][1])),
                       (self._strips[1], (0, self._icon_positions[5][1]))]

    def _draw_cursor(self, surface, index):
        target = self.icon_rects[index]
        inset = CURSOR_INSET * self._scale
        goal = (target.x + inset, target.y + inset, target.w - 2 * inset, target.h - 2 * inset)
        if self._cursor is None:
            self._cursor = [float(v) for v in goal]
        elif tuple(self._cursor) != goal:
            moved = [a + (b - a) * self._slide for a, b in zip(self._cursor, goal)]
            if all(abs(a - b) < 0.5 for a, b in zip(moved, goal)):
                moved = [float(v) for v in goal]
            self._cursor = moved

        scale = self._scale
        breath = 1 if self._tick % self._breath_frames < self._breath_frames // 2 else 0
        grow = (CURSOR_GAP + breath) * scale
        x = int(self._cursor[0]) - grow
        y = int(self._cursor[1]) - grow
        right = x + int(self._cursor[2]) + 2 * grow - scale
        bottom = y + int(self._cursor[3]) + 2 * grow - scale
        arm = CURSOR_ARM * scale
        fill = surface.fill
        for corner_x, arm_x in ((x, x), (right, right + scale - arm)):
            for corner_y, arm_y in ((y, y), (bottom, bottom + scale - arm)):
                fill(GRAY_LIGHT, (arm_x, corner_y, arm, scale))
                fill(GRAY_LIGHT, (corner_x, arm_y, scale, arm))

    def draw(self, surface):
        """The icons, then what moves: the focused one, a press, the cursor."""
        if not self.icons:
            return

        alert = self.check_alert()
        index = runtime_globals.main_menu_index
        focused = index if 0 <= index < CALL_INDEX and runtime_globals.INPUT_MODE != runtime_globals.TOUCH_MODE else -1
        pressed = self._press[0] if self._press is not None else -1

        key = (focused, alert, pressed)
        if key != self._blits_key:
            self._blits_key = key
            self._build_rows(focused, alert, pressed)
        surface.blits(self._blits, False)

        if focused >= 0 and focused != pressed:
            x, y = self._icon_positions[focused]
            lift = self._scale if self._tick % self._bob_frames < self._bob_frames // 2 else 0
            surface.blit(self.icons[focused][1], (x, y - lift))
        if pressed >= 0:
            self._draw_press(surface)
        if focused >= 0:
            self._draw_cursor(surface, focused)
        else:
            self._cursor = None

    def get_menu_index_at(self, pos):
        """Return the menu index at the given screen position, or -1 if none.

        This uses precomputed icon_rects so input code does not need to
        duplicate spacing math. Works for both mouse and touch coordinates.
        """
        x, y = pos
        for i, rect in enumerate(self.icon_rects):
            if rect.collidepoint(x, y):
                return i
        return -1

    def move_selection(self, event_type):
        """The arrows move the focus over the two rows (the top row's five
        icons, the bottom row's four; the call sign is never chosen), wrapping
        round each row and between the rows; the first arrow with nothing
        focused focuses the first icon. True when *event_type* was an arrow."""
        if event_type not in ("LEFT", "RIGHT", "UP", "DOWN"):
            return False
        runtime_globals.game_sound.play("menu")
        index = runtime_globals.main_menu_index
        if not 0 <= index < CALL_INDEX:
            runtime_globals.main_menu_index = 0
            return True
        rows = (list(range(0, 5)), list(range(5, CALL_INDEX)))
        row = 0 if index < 5 else 1
        column = rows[row].index(index)
        if event_type in ("LEFT", "RIGHT"):
            step = -1 if event_type == "LEFT" else 1
            index = rows[row][(column + step) % len(rows[row])]
        else:
            other = rows[1 - row]
            index = other[min(column, len(other) - 1)]
        runtime_globals.main_menu_index = index
        return True

    def check_alert(self):
        now = time.time()
        if now - self.last_alert_check < 2:  # Check alert at most once per second
            return runtime_globals.pet_alert

        alert = pets_need_care()
        self.last_alert_check = now

        if alert != runtime_globals.pet_alert:
            runtime_globals.pet_alert = alert
            if alert:
                runtime_globals.game_sound.play("alarm")

        return runtime_globals.pet_alert
