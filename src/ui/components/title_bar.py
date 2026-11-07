"""
Title Bar - the reworked scenes' title (UI rework 3.0, scenes.base_scene).

A bar flush with the top-left corner, in the theme's title colour, with the
title cut out of it in the background colour. It is the sprite's length
(120) or longer, as the title needs, up to ``max_width`` (the room the header
buttons leave); a title longer than that is cut with "..". One white sprite (Title_Bar.png) serves every theme: its
solid part is stretched and its rounded end with the chevrons kept.
"""
from ui.components.component import UIComponent
from ui.ui_constants import TITLE_FONT
from ui.scene_palette import scene_palette
from ui import pixel_art
from utils.asset_utils import base_font


class TitleBar(UIComponent):
    HEIGHT = 21
    #: DigimonBasic at 16, the size of the owner's mockup BaseScene2.png
    #: ("DigimonBasic in a size that fits", 2026-11-07).
    FONT_SIZE = 16
    #: The text's left margin, and its gap to the bar's rounded end.
    TEXT_X = 5
    TEXT_GAP = 6

    def __init__(self, text, max_width=240):
        super().__init__(0, 0, max_width, self.HEIGHT)
        self.text = text or ""
        self.focusable = False
        #: The bar's drawn length at 1x (set by render).
        self.bar_width = 0

    def set_text(self, text):
        text = text or ""
        if text != self.text:
            self.text = text
            self.needs_redraw = True

    @staticmethod
    def _body_end(sprite):
        """The first column of the sprite that is not solid top to bottom:
        where the rounded end starts."""
        w, h = sprite.get_size()
        for x in range(w):
            if any(sprite.get_at((x, y))[3] == 0 for y in range(h)):
                return x
        return w

    def _fit_text(self, room, color):
        """The title rendered, cut short with '..' when it is wider than
        *room* pixels."""
        font = base_font(TITLE_FONT, self.FONT_SIZE)
        surface = font.render(self.text, False, color)
        if pixel_art.ink_rect(surface).width <= room:
            return surface
        text = self.text
        while text:
            text = text[:-1]
            surface = font.render(text.rstrip() + "..", False, color)
            if pixel_art.ink_rect(surface).width <= room:
                return surface
        return font.render("", False, color)

    def render(self):
        import pygame
        scale = self.manager.ui_scale if self.manager else 1
        max_width = self.base_rect.width if self.base_rect else self.rect.width
        canvas = pygame.Surface((max_width, self.HEIGHT), pygame.SRCALPHA)
        sprite = pixel_art.base_sprite("Title_Bar")
        if sprite is None or not self.manager:
            self.bar_width = 0
            return pixel_art.upscale(canvas, scale)

        palette = scene_palette(self.manager.theme, self.manager.get_theme_colors())
        body_end = self._body_end(sprite)
        cap_width = sprite.get_width() - body_end
        room = max_width - self.TEXT_X - self.TEXT_GAP - cap_width
        text = self._fit_text(room, palette["title_text"])
        ink = pixel_art.ink_rect(text)

        needed = self.TEXT_X + ink.width + self.TEXT_GAP + cap_width
        self.bar_width = min(max_width, max(sprite.get_width(), needed))
        bar = pixel_art.three_slice(pixel_art.tint(sprite, palette["title"]),
                                    self.bar_width, stretch_x=body_end - 1)
        canvas.blit(bar, (0, 0))
        top = (self.HEIGHT - ink.height + 1) // 2
        canvas.blit(text, (self.TEXT_X - ink.x, top - ink.y))
        return pixel_art.upscale(canvas, scale)
