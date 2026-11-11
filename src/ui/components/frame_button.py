"""
Frame Button - the reworked scenes' bevelled button (UI rework 3.0): an icon
and a label on a frame drawn at 1x and scaled whole. BACK and EXIT
(header_button) are frame buttons, and the item list's USE chip is drawn by
``compose`` without being a component of its own.

The frame is one sprite in role greys (Header_Button.png) stretched to the
button's width and painted with the theme's colours (ui.scene_palette): border
in the theme colour, the highlight colour when focused; pressed, the bevel
turns over and the content sinks a pixel. The label is in the palette role
``label_role`` ("line", the theme colour; "title" for a toggle that is on).
A button with an ``icon_highlight`` colour paints its icon's grey in it while
highlighted (focused, hovered or pressed).
"""
from ui.components.button import Button
from ui.ui_constants import TEXT_FONT
from ui.scene_palette import scene_palette, dim, ICON_COLOR
from ui import pixel_art
from utils.asset_utils import base_font

HEIGHT = 21
#: The row the icon and the label centre on (1x).
CENTER_Y = 10
#: Grey levels of the frame sprite -> palette roles
ROLES = {255: "line", 192: "panel_light", 128: "panel", 64: "panel_shadow"}
#: Columns at each end of the frame sprite that keep their shape (the
#: rounded corners); the ones between are all alike and stretch or shrink.
CAP = 4


def compose(palette, width, text, icon=None, label_role="line", lit=False, pressed=False,
            enabled=True, icon_highlight=None, icon_x=5, label_gap=2, centered=False, active=False):
    """The button's picture at 1x (21 px high, *width* wide), or None when the
    frame sprite is missing. *centered* centres the icon and label instead of
    starting them at *icon_x*. *active*: a toggle that is on, its label and
    icon in the title colour."""
    import pygame
    frame = pixel_art.base_sprite("Header_Button")
    if frame is None:
        return None
    palette = dict(palette)
    label_color = palette["title" if active else label_role]
    if lit:
        palette["line"] = label_color = palette["highlight"]
    if pressed:
        palette["panel_light"], palette["panel_shadow"] = palette["panel_shadow"], palette["panel_light"]
    if not enabled:
        palette["line"] = dim(palette["line"], 0.6, palette["panel"])
        label_color = dim(label_color, 0.6, palette["panel"])

    colors = {grey: palette[role] for grey, role in ROLES.items()}
    canvas = pixel_art.end_caps(pixel_art.recolor(frame, colors), width, CAP)
    sink = 1 if pressed else 0

    icon_surface = pixel_art.base_sprite(icon) if icon else None
    if icon_surface is not None:
        if not enabled:
            icon_surface = pixel_art.tint(icon_surface, (110, 110, 110))
        elif lit and icon_highlight:
            icon_surface = pixel_art.recolor(icon_surface, {ICON_COLOR[0]: icon_highlight})
        elif active:
            icon_surface = pixel_art.recolor(icon_surface, {ICON_COLOR[0]: palette["title"]})
    text_surface = base_font(TEXT_FONT, 16).render(text, False, label_color) if text else None
    ink = pixel_art.ink_rect(text_surface) if text_surface else pygame.Rect(0, 0, 0, 0)

    x = icon_x
    if centered:
        content = (icon_surface.get_width() + (label_gap if text_surface else 0) if icon_surface else 0) + ink.width
        x = (canvas.get_width() - content) // 2
    if icon_surface is not None:
        canvas.blit(icon_surface, (x, CENTER_Y - (icon_surface.get_height() - 1) // 2 + sink))
        x += icon_surface.get_width() + label_gap
    if text_surface is not None:
        canvas.blit(text_surface, (x - ink.x, CENTER_Y - (ink.height - 1) // 2 + sink - ink.y))
    return canvas


class FrameButton(Button):
    HEIGHT = HEIGHT
    CENTER_Y = CENTER_Y
    ROLES = ROLES

    def __init__(self, x, y, width, text, icon=None, callback=None, icon_x=5, label_gap=2):
        super().__init__(x, y, width, self.HEIGHT, text, callback)
        #: Sprite name of the icon (assets/ui/<name>.png), or None
        self.icon_sprite_name = icon
        #: Icon's left edge and its gap to the label (1x)
        self.icon_x = icon_x
        self.label_gap = label_gap
        self.label_role = "line"
        #: The colour the icon's grey turns while highlighted, or None
        self.icon_highlight = None
        #: Shown in the scene's description bar while focused (BaseScene).
        self.description = ""
        #: A toggle that is on: label and icon in the title colour.
        self.active = False

    def render(self):
        import pygame
        scale = self.manager.ui_scale if self.manager else 1
        canvas = None
        if self.manager:
            pressed = self.clicked
            canvas = compose(
                scene_palette(self.manager.theme, self.manager.get_theme_colors()),
                self.base_rect.width if self.base_rect else self.rect.width,
                self.text, self.icon_sprite_name, self.label_role,
                lit=pressed or self.focus_visible(), pressed=pressed, enabled=self.enabled,
                icon_highlight=self.icon_highlight, icon_x=self.icon_x, label_gap=self.label_gap,
                active=self.active)
        if canvas is None:
            return pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
        return pixel_art.upscale(canvas, scale)
