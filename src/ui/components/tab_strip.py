"""
TabStrip - a row of tabs under the title bar (UI rework 3.0).

Built for the Battle scene's ADVENTURE | ARENA | LINK (2026-11-14) and reused
by the Login scene; it moved here from scenes/battle_views/battle_tabs_view.py
on 2026-11-24 (the UI audit: two scenes use it).

A plate each, the open one 3 px taller and lit, a 1 px line under them. Not
focusable: the scene turns the tabs (the arrows past its pane's edge, L/R);
a tap or a click opens one. Drawn at 1x and scaled whole.
"""
import pygame

from ui import pixel_art, press, scene_backdrop
from ui.battle_kit import KEY, plate_colors, text
from ui.components.component import UIComponent
from ui.scene_palette import scene_palette

#: The strip (1x): the plates 20 high, the open one 3 taller, a line under
TABS_RECT = (4, 26, 232, 24)
TAB_H = 20


class TabStrip(UIComponent):
    """The tabs under the title bar: a plate each, the open one 3 px taller
    and lit, a line under them. Not focusable: the arrows past the pane's
    edge and L/R turn the tabs; a tap or a click opens one."""

    def __init__(self, labels, on_pick, rect=TABS_RECT, tab_h=TAB_H):
        super().__init__(*rect)
        self.strip_rect = tuple(rect)
        self.tab_h = tab_h
        self.labels = list(labels)
        self.on_pick = on_pick
        self.index = 0
        self.focusable = False
        self.is_dynamic = True
        #: ui.press: the tab that opens is pressed here, by key or by tap
        self.own_press = True

    def set_index(self, index):
        if index != self.index:
            self.index = index
            self.needs_redraw = True
            if self.manager:
                press.play(self.manager, self.screen_rect(index))

    def _tab_rect(self, i):
        n = len(self.labels)
        w = (self.strip_rect[2] - 2 * (n - 1)) // n
        return pygame.Rect(i * (w + 2), 0, w, self.tab_h + (3 if i == self.index else 0))

    def handle_mouse_click(self, pos, button="LCLICK"):
        if button != "LCLICK" or not self.visible:
            return False
        scale = self.manager.ui_scale if self.manager else 1
        lx, ly = (pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale
        for i in range(len(self.labels)):
            if self._tab_rect(i).inflate(0, 4).collidepoint(lx, ly):
                if i != self.index and self.on_pick:
                    self.on_pick(i)
                return True
        return False

    def handle_event(self, event):
        return False

    def screen_rect(self, i):
        """Tab *i* on screen."""
        scale = self.manager.ui_scale if self.manager else 1
        local = self._tab_rect(i)
        return pygame.Rect(self.rect.x + local.x * scale, self.rect.y + local.y * scale,
                           local.w * scale, local.h * scale)

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        w, h = self.strip_rect[2], self.strip_rect[3]
        canvas = pygame.Surface((w, h))
        palette = scene_palette(self.manager.theme, self.manager.get_theme_colors()) if self.manager else None
        ground = scene_backdrop.area(self) if self.manager else None
        canvas.fill(KEY if ground is not None else (palette or {}).get("background", (0, 0, 0)))
        if palette:
            for i, label in enumerate(self.labels):
                rect = self._tab_rect(i)
                on = i == self.index
                canvas.blit(pixel_art.bevel_shape(rect.w, rect.h, plate_colors(palette, on),
                                                  left="point", right="point", cut=4), rect.topleft)
                word = text(label, palette["highlight"] if on else palette["line"])
                canvas.blit(word, (rect.centerx - word.get_width() // 2, rect.y + 11 - word.get_height() // 2))
            canvas.fill(palette["line"], (0, h - 1, w, 1))
        self.needs_redraw = False
        scaled = pixel_art.upscale(canvas, scale)
        if ground is not None and ground.get_size() == scaled.get_size():
            scaled.set_colorkey(KEY)
            ground.blit(scaled, (0, 0))
            return ground
        return scaled
