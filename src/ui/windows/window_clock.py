"""
Window Clock - the time and the battery over the main screen's icons, with
Settings > Display > Show Clock (UI rework 3.0, 2026-11-29).

It was a black strip across the screen with the time in the old font
(HH:MM:SS) and a 24x18 battery icon. Now two plates stand in the band the
menu leaves free at the top of the screen (y 0-19 at 1x: WindowMenu puts its
top row at 20 when the clock shows), the background showing between them.
Each is a cut-corner plate in the frame's colours (pixel_art.bevel_shape, the
header buttons' bevel, theme GRAY: the main screen's), a step darker than a
button and with a dimmed rim, so it reads as a display:

    the time      top left: hours and minutes, 24 h as before, in the LCD
                  dot-matrix hand (ui.lcd_font, the devices' digits) at two
                  pixels a dot, each dot shaded on its glass; the colon blinks
                  with the seconds (lit the first half of each), as a
                  device's clock does, in place of the old seconds digits
    the battery   top right: a battery in the same dots, three segments lit
                  by the level the game reads (runtime_globals.i2c: Android,
                  the Pi's fuel gauge or UPS HAT, Linux's power supply,
                  psutil; where only a voltage is given, its level in the
                  range the battery has shown, input.battery_range) in the
                  old icons' colours and thresholds: full green, half yellow,
                  low one red, empty none with a red outline; charging, a
                  yellow bolt beside it (the plate grows to the left for it).
                  With no battery to read (a desktop PC, a Pi with no gauge)
                  there is no battery plate (owner, 2026-12-01)

Everything is drawn at 1x and scaled whole (nearest neighbour). Speed (the Pi
Zero 2W's pygame has no NEON blitters): a frame is two blits of small
colour-keyed, run-length encoded plates in the display's format, copied and
never blended (the old bar was a screen-wide strip, re-rendered every
second); the time's two pictures (colon lit and dark) are made once a minute,
the battery's when its state changes (read every 5 s, as before).
"""
import time

import pygame

from core import runtime_globals
from ui import lcd_font, pixel_art
from ui.scene_palette import dim, scene_palette, theme_colors
from utils.pygame_utils import rle_accelerate

#: The main screen's theme (its cursor is GRAY_LIGHT)
THEME = "GRAY"
#: The band's height at 1x: the plates' (WindowMenu's top row starts at 20)
HEIGHT = 20
#: The plates' distance from the screen's sides, their corner cut, and the
#: room between their rim and what they hold (1x)
MARGIN = 2
CUT = 3
PAD = 5
#: Pixels a dot of the LCD hand, and the top of the dots in a plate (1x)
DOT = 2
TEXT_Y = 3
#: Seconds the colon is lit each second; seconds between battery readings
COLON_LIT = 0.5
BATTERY_POLL = 5.0
#: The colour key of the finished pictures (no plate uses it)
KEY = (255, 0, 255)

#: The battery in dots: a body with its tip, segments a, b, c lit left to
#: right; the bolt that stands beside it while charging
BATTERY = (
    "############.",
    "#..........#.",
    "#.aa.bb.cc.##",
    "#.aa.bb.cc.##",
    "#.aa.bb.cc.##",
    "#..........#.",
    "############.",
)
BOLT = (
    "..#",
    ".##",
    "##.",
    "###",
    ".##",
    "##.",
    "#..",
)
#: (segments lit, their colour) a state; the colours are the old icons'
STATES = {
    "battery_full": (3, (115, 239, 173)),
    "battery_half": (2, (255, 235, 0)),
    "battery_low": (1, (255, 36, 0)),
    "battery_empty": (0, None),
    "battery_charging": (3, (115, 239, 173)),
}
BOLT_COLOR = (247, 243, 8)


def _palette():
    return scene_palette(THEME, theme_colors(THEME))


def _dots(rows, colors, shade=None):
    """*rows* of dots at 1x (DOT pixels a dot), each character's colour from
    *colors* (no entry: not drawn), with each dot's *shade* a pixel down and
    right, as lcd_font draws its letters on their glass."""
    out = pygame.Surface((len(rows[0]) * DOT + 1, len(rows) * DOT + 1), pygame.SRCALPHA)
    passes = ((shade, 1), (None, 0)) if shade else ((None, 0),)
    for flat, off in passes:
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                color = colors.get(ch)
                if color is not None:
                    out.fill(flat or color, (i * DOT + off, j * DOT + off, DOT, DOT))
    return out


def _digits(text, ink, shade):
    """*text* in the LCD hand at 1x, keyed (lcd_font), on an alpha surface."""
    pic = lcd_font.lcd_text(text, dot=DOT, ink=ink, shade=shade)
    out = pygame.Surface(pic.get_size(), pygame.SRCALPHA)
    out.blit(pic, (0, 0))
    return out


class WindowClock:
    """
    The main screen's clock and battery (and the evolution scene's, behind a
    death's prelude): ``draw(surface)`` each frame while the clock is shown.
    """

    def __init__(self):
        self.battery = runtime_globals.i2c      # the battery's reader
        self.palette = _palette()
        #: None: no battery to read (none drawn)
        self.current_icon_key = None
        self.last_battery_update = 0.0
        self._second = None
        self._minute = None
        self._screen = None
        self._time_pictures = (None, None)      # colon lit, colon dark
        self._battery_picture = None
        self._layout()

    # ------------------------------------------------------------ layout
    def _layout(self):
        """Sizes and places for the screen as it is now."""
        self._screen = (runtime_globals.SCREEN_WIDTH, runtime_globals.UI_SCALE)
        self.scale = max(1, int(runtime_globals.UI_SCALE))
        self.height = HEIGHT * self.scale
        two = lcd_font.lcd_width("00") * DOT
        colon = lcd_font.lcd_width(":") * DOT
        #: The time's parts at 1x: hours, colon, minutes (every digit is four
        #: dots wide, so the plate never changes width)
        self._colon_x = PAD + two + DOT
        self._minutes_x = self._colon_x + colon + DOT
        self._time_width = self._minutes_x + two + 1 + PAD
        self.time_pos = (MARGIN * self.scale, 0)
        self.battery_pos = (0, 0)               # by its width (_build_battery)
        self._plates = {}
        self._second = self._minute = None
        self._battery_picture = None

    def _plate(self, width):
        """A cut-corner plate *width* wide at 1x (made once a width): the
        frame's bevel a step darker than a button's, its rim dimmed, so it
        reads as a display and not as something to press."""
        plate = self._plates.get(width)
        if plate is None:
            P = self.palette
            rim = dim(P["line"], 0.35, P["background"])
            plate = self._plates[width] = pixel_art.bevel_shape(
                width, HEIGHT, (rim, P["panel"], P["panel_shadow"], P["background"]),
                left="point", right="point", cut=CUT)
        return plate

    def _finish(self, canvas):
        """*canvas* scaled whole, for its blits: in the display's own format
        with a colour key, run-length encoded (its pixels are all opaque or
        all clear, so this is the same picture, copied a run at a time and
        never blended); with no display (a script), the alpha picture run-
        length encoded."""
        picture = pixel_art.upscale(canvas, self.scale)
        try:
            keyed = pygame.Surface(picture.get_size()).convert()
        except pygame.error:
            return rle_accelerate(picture)
        keyed.fill(KEY)
        keyed.blit(picture, (0, 0))
        keyed.set_colorkey(KEY, pygame.RLEACCEL)
        return keyed

    # ------------------------------------------------------------ the time
    def _build_time(self, hour, minute):
        P = self.palette
        ink, shade = P["title"], P["background"]
        canvas = self._plate(self._time_width).copy()
        canvas.blit(_digits(f"{hour:02d}", ink, shade), (PAD, TEXT_Y))
        canvas.blit(_digits(f"{minute:02d}", ink, shade), (self._minutes_x, TEXT_Y))
        dark = self._finish(canvas.copy())
        canvas.blit(_digits(":", ink, shade), (self._colon_x, TEXT_Y))
        self._time_pictures = (self._finish(canvas), dark)

    # ------------------------------------------------------------ the battery
    @staticmethod
    def select_icon_key(percent, charging):
        """The state of a battery at *percent*, *charging* or not (the old
        icons' names and thresholds)."""
        if charging:
            return "battery_charging"
        if percent <= 5.0:
            return "battery_empty"
        if percent <= 33.3:
            return "battery_low"
        if percent <= 66.7:
            return "battery_half"
        return "battery_full"

    def update_battery_icon(self, now=None):
        """Read the battery, at most every BATTERY_POLL seconds (and at once
        when the system clock was set back)."""
        now = time.time() if now is None else now
        if 0 <= now - self.last_battery_update < BATTERY_POLL:
            return
        self.last_battery_update = now
        try:
            info = self.battery.get_battery_info()
        except Exception:
            return
        key = None if info is None else self.select_icon_key(*info)
        if key != self.current_icon_key:
            self.current_icon_key = key
            self._battery_picture = None

    def _build_battery(self):
        P = self.palette
        ink, shade = P["title"], P["background"]
        lit, color = STATES.get(self.current_icon_key, STATES["battery_full"])
        unlit = dim(P["panel_shadow"], 0.35, P["panel"])
        colors = {"#": ink}
        for i, segment in enumerate("abc"):
            colors[segment] = color if i < lit else unlit
        charging = self.current_icon_key == "battery_charging"
        if self.current_icon_key == "battery_empty":
            colors["#"] = STATES["battery_low"][1]
        # The plate fits what it holds; it stands against the screen's right
        # side, so the bolt widens it to the left.
        x = PAD + ((len(BOLT[0]) + 1) * DOT if charging else 0)
        width = x + len(BATTERY[0]) * DOT + 1 + PAD
        canvas = self._plate(width).copy()
        if charging:
            canvas.blit(_dots(BOLT, {"#": BOLT_COLOR}, shade), (PAD, TEXT_Y))
        # the unlit segments are the LCD's dark dots: no shade under them
        canvas.blit(_dots(BATTERY, {k: v for k, v in colors.items() if v != unlit}, shade), (x, TEXT_Y))
        canvas.blit(_dots(BATTERY, {k: v for k, v in colors.items() if v == unlit}), (x, TEXT_Y))
        self._battery_picture = self._finish(canvas)
        self.battery_pos = (runtime_globals.SCREEN_WIDTH - (MARGIN + width) * self.scale, 0)

    # ------------------------------------------------------------ drawing
    def draw(self, surface):
        """The two plates; their pictures are remade only when the minute or
        the battery's state changes."""
        if self._screen != (runtime_globals.SCREEN_WIDTH, runtime_globals.UI_SCALE):
            self._layout()
        now = time.time()
        second = int(now)
        if second != self._second:
            self._second = second
            clock = time.localtime(now)
            if (clock.tm_hour, clock.tm_min) != self._minute:
                self._minute = (clock.tm_hour, clock.tm_min)
                self._build_time(*self._minute)
            self.update_battery_icon(now)
        surface.blit(self._time_pictures[0 if now - second < COLON_LIT else 1], self.time_pos)
        if self.current_icon_key is None:
            return
        if self._battery_picture is None:
            self._build_battery()
        surface.blit(self._battery_picture, self.battery_pos)
