"""
Colours of the reworked scenes' frame: the title bar and the header buttons
(BACK, EXIT) (scenes.base_scene).

The owner's mockup (utilities/UIRework3.0/BaseScene.png) is drawn in the BLUE
theme and gives that theme's colours exactly. Every other theme takes the same
roles from its own theme colour (_derive_panel), so one sprite per element
serves all themes: Title_Bar.png is tinted with ``title``, and the greys of
Header_Button.png become ``line`` / ``panel_light`` / ``panel`` /
``panel_shadow``.
"""
import colorsys

from ui.ui_constants import BLACK

#: The title bar's colour per theme: the colours of the per-theme title sprites
#: (assets/ui/Sleep_Title_<Colour>_1.png) the one tinted sprite replaces.
#: A theme without one (PURPLE, NAVY) uses its theme colour.
TITLE_COLORS = {
    "BLUE": (0, 165, 207),
    "CYAN": (0, 205, 205),
    "GRAY": (247, 250, 254),
    "GREEN": (0, 205, 69),
    "LILAC": (192, 126, 240),       # the Care scene (2026-12-18)
    "LIME": (107, 196, 60),
    "ORANGE": (244, 140, 50),
    "RED": (234, 81, 81),
    "RED_DARK_VARIANT": (226, 49, 49),
    "TEAL": (38, 166, 120),
    "VIOLET": (136, 146, 255),
    "YELLOW": (192, 146, 26),
    "YELLOW_BRIGHT": (255, 236, 18),
}

#: Button panel colours drawn in the mockup (BLUE).
PANEL_COLORS = {
    "BLUE": {"panel_light": (87, 120, 151), "panel": (59, 83, 105), "panel_shadow": (34, 48, 61)},
}

#: The header icons are drawn in this grey in every theme.
ICON_COLOR = (199, 199, 199)
#: The colour BACK's and EXIT's icons turn while the button is highlighted
#: (owner, 2026-11-07: yellow for BACK, red for EXIT).
ICON_HIGHLIGHT = {
    "back": (255, 236, 18),
    "exit": (234, 81, 81),
}

#: The mockup's panel colours as HSV against the BLUE theme colour (82,163,204):
#: saturation 0.72 of the theme's, values 0.59 / 0.41 / 0.24.
_PANEL_SATURATION = 0.72
_PANEL_VALUES = {"panel_light": 0.59, "panel": 0.41, "panel_shadow": 0.24}


def _derive_panel(color):
    """Panel colours in the hue of *color*, shaded like the mockup's."""
    h, s, _ = colorsys.rgb_to_hsv(*(c / 255 for c in color))
    s *= _PANEL_SATURATION
    return {role: tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, s, v))
            for role, v in _PANEL_VALUES.items()}


def dim(color, amount=0.5, toward=BLACK):
    """*color* moved *amount* of the way to *toward* (a disabled control)."""
    return tuple(round(c + (t - c) * amount) for c, t in zip(color, toward))


def theme_colors(theme):
    """The UIManager's colours (fg, bg, highlight, black) of any *theme* by
    name, from ui.ui_constants (``<THEME>``, ``<THEME>_DARK``,
    ``<THEME>_LIGHT``); None for an unknown theme."""
    from ui import ui_constants
    fg = getattr(ui_constants, theme, None)
    if not isinstance(fg, tuple):
        return None
    return {"fg": fg, "bg": getattr(ui_constants, f"{theme}_DARK", fg),
            "highlight": getattr(ui_constants, f"{theme}_LIGHT", fg), "black": BLACK}


def scene_palette(theme, theme_colors):
    """The frame's colours for *theme*, given the UIManager's colours for it
    (``get_theme_colors()``: fg, bg, highlight, black)."""
    fg = theme_colors["fg"]
    panel = PANEL_COLORS.get(theme) or _derive_panel(fg)
    return {
        "background": theme_colors.get("black", BLACK),
        "title": TITLE_COLORS.get(theme, fg),
        "title_text": theme_colors.get("black", BLACK),
        "line": fg,
        "text": fg,
        "highlight": theme_colors["highlight"],
        "icon": ICON_COLOR,
        **panel,
    }
