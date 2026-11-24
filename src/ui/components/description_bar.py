"""
Description Bar - the reworked scenes' bottom band (UI rework 3.0,
scenes.base_scene): the TooltipBar of the Connect menu's Local Battle, which
shows the focused item's or option's description, in the frame's look from
the owner's mockup BaseScene2.png: a 1 px line in the theme colour over the
panel colour, the text in the title colour, left-aligned. Long text scrolls
as TooltipBar's does. TooltipBar itself is unchanged.
"""
import pygame

from ui.components.tooltip_bar import TooltipBar
from ui.scene_palette import scene_palette


class DescriptionBar(TooltipBar):
    HEIGHT = 13
    #: From the bar's top edge to the top of the text (1x).
    TEXT_TOP = 3
    #: Opt-in: the text's colour instead of the title colour (the login
    #: scene's errors and notes, UI rework 3.0); None: the title colour
    text_color = None

    def __init__(self, text=""):
        super().__init__(text, height=self.HEIGHT)

    def _palette(self):
        return scene_palette(self.manager.theme, self.manager.get_theme_colors())

    def _ensure_caches(self):
        palette = self._palette()
        scale = self.manager.ui_scale
        ink = tuple(self.text_color) if self.text_color else palette["title"]
        key = (self.text, palette["line"], palette["panel"], ink,
               scale, self.rect.width, self.rect.height)
        if key == self._cache_key and self._background is not None:
            return
        self._cache_key = key
        self._background = pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
        self._background.fill(palette["panel"])
        self._background.fill(palette["line"], (0, 0, self.rect.width, scale))
        font = self.get_font("text")
        self._text_surface = (font.render(self.text, False, ink)
                              if (self.text and font) else None)

    def render(self):
        if not self.manager:
            return pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
        self._ensure_caches()
        if (self._compose_surface is None
                or self._compose_surface.get_size() != (self.rect.width, self.rect.height)):
            self._compose_surface = pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
        surface = self._compose_surface
        surface.fill((0, 0, 0, 0))
        surface.blit(self._background, (0, 0))

        if self._text_surface is not None:
            area = self._text_area()
            y = self._scaled(self.TEXT_TOP)
            previous_clip = surface.get_clip()
            surface.set_clip(area)
            if self._text_surface.get_width() <= area.width:
                surface.blit(self._text_surface, (area.x, y))
            else:
                offset = self._scroll_offset(area.width)
                cycle = self._cycle_width(area.width)
                surface.blit(self._text_surface, (area.x - offset, y))
                surface.blit(self._text_surface, (area.x - offset + cycle, y))
            surface.set_clip(previous_clip)

        self.needs_redraw = False
        return surface
