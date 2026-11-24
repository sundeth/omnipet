"""
Frame Button - the reworked scenes' bevelled button (UI rework 3.0): an icon
and a label on a frame drawn at 1x and scaled whole. BACK and EXIT
(header_button) are frame buttons, and the item list's USE chip is drawn by
``compose`` without being a component of its own.

The frame is one sprite in role greys (Header_Button.png) stretched to the
button's width and painted with the theme's colours (ui.scene_palette): border
in the theme colour, the highlight colour when focused. Pressed (ui.press,
the one press of every button), its icon and label flash white and the button
swells, and what it does comes when the press is over (``instant``: at once).
A toggle (``toggle``) carries a slide switch where its icon would be: all grey
with the knob on the left while off; the knob on the right of a track in the
title colour while on (``active``), its label in the title colour too. The label is in the palette role
``label_role`` ("line", the theme colour; "title" for a toggle that is on).
A button with an ``icon_highlight`` colour paints its icon's grey in it while
highlighted (focused, hovered or pressed).
"""
from ui.components.button import Button
from ui.ui_constants import TEXT_FONT
from ui.scene_palette import scene_palette, dim, ICON_COLOR
from core import constants
from ui import pixel_art, press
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
            enabled=True, icon_highlight=None, icon_x=5, label_gap=2, centered=False, active=False,
            toggle=False):
    """The button's picture at 1x (21 px high, *width* wide), or None when the
    frame sprite is missing. *centered* centres the icon and label instead of
    starting them at *icon_x*. *active*: a toggle that is on, its label and
    icon in the title colour. *toggle*: a slide switch in the icon's place, on
    while *active*. *pressed*: the press's phase (ui.press): the icon and
    the label white while it flashes; the swell is the caller's
    (``press.swollen``)."""
    import pygame
    frame = pixel_art.base_sprite("Header_Button")
    if frame is None:
        return None
    palette = dict(palette)
    label_color = palette["title" if active else label_role]
    if lit:
        palette["line"] = label_color = palette["highlight"]
    flash = press.flash(pressed)
    if flash:
        label_color = press.WHITE
    if not enabled:
        palette["line"] = dim(palette["line"], 0.6, palette["panel"])
        label_color = dim(label_color, 0.6, palette["panel"])

    colors = {grey: palette[role] for grey, role in ROLES.items()}
    canvas = pixel_art.end_caps(pixel_art.recolor(frame, colors), width, CAP)
    sink = 0

    icon_surface = pixel_art.base_sprite(icon) if icon else None
    if toggle:
        icon_surface = _switch(palette, active, lit, enabled)
        icon = None
    if icon_surface is not None and flash:
        icon_surface = press.whitened(icon_surface)
    elif icon_surface is not None and not toggle:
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


SWITCH = (11, 7)


def _switch(palette, on, lit, enabled):
    """A toggle's slide switch at 1x: a track with cut corners and a knob.
    Off, all of it is grey, the knob on the left; on, the knob is on the
    right, white on a track in the title colour."""
    import pygame
    w, h = SWITCH
    surface = pygame.Surface((w, h), pygame.SRCALPHA)
    dark = dim(palette["panel"], 0.65, (0, 0, 0))
    if on:
        edge, track, knob = palette["title"], dim(palette["title"], 0.4, dark), press.WHITE
    else:
        edge, track, knob = (118, 118, 122), (52, 52, 56), (150, 150, 154)
    if not enabled:
        edge, track, knob = (dim(c, 0.6, palette["panel"]) for c in (edge, track, knob))
    surface.fill(edge, (1, 0, w - 2, h))
    surface.fill(edge, (0, 1, w, h - 2))
    surface.fill(track, (1, 1, w - 2, h - 2))
    x = w - 5 if on else 1
    surface.fill(knob, (x, 1, 4, h - 2))
    surface.fill(dim(knob, 0.45, dark), (x + 1, 2, 2, h - 4))      # the knob grip
    return surface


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
        #: A toggle: a slide switch in the icon's place, on while active
        self.toggle = False
        #: Opt-in: the icon and label centred on the button
        self.centered = False
        # The press and when the callback comes: Button.activate (ui.press);
        # ``instant`` for a toggle or a zoom, what only changes its own screen
        self.press_sound = "menu"

    def update(self):
        import pygame
        self.handle_mouse_hover()
        if self.clicked and pygame.time.get_ticks() - self.click_time > 200:
            self.clicked = False
            self.needs_redraw = True

    def render(self):
        import pygame
        scale = self.manager.ui_scale if self.manager else 1
        canvas = None
        if self.manager:
            canvas = compose(
                scene_palette(self.manager.theme, self.manager.get_theme_colors()),
                self.base_rect.width if self.base_rect else self.rect.width,
                self.text, self.icon_sprite_name, self.label_role,
                lit=self.clicked or self.focus_visible(), enabled=self.enabled,
                icon_highlight=self.icon_highlight, icon_x=self.icon_x, label_gap=self.label_gap,
                active=self.active, toggle=self.toggle, centered=self.centered)
        if canvas is None:
            return pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
        return pixel_art.upscale(canvas, scale)
