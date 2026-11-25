"""
VersusIntro - the screen before a versus or PvP battle: the device-coloured
VS bands (assets/ui/battle/versus_frame*.png), a name on each band and the
two sides' Digimon (UI rework 3.0, 2026-11-24).

It replaces the old Image and Label components the two intros were built
from (battle_encounter_versus for LOCAL, scene_battle_pvp for WiFi, Discord,
WiFiCom and the arena) with the same picture and the same information,
drawn the way the reworked battle views draw (ui.battle_kit): at 1x on the
UI's 240 square and scaled whole. The pets are drawn at whole multiples of
16 (48 for a team, 64 for one a side). A new design of this screen is the
owner's to choose (utilities/claude/ui_rework/versus_mockups.py).

    top     (name, [pets], facing right): the band on the left, the pets
            over it
    bottom  (name, [pets], facing right): the band on the right, the pets
            under it
"""
import pygame

from models.animation import PetFrame
from ui import pixel_art
from ui.battle_kit import clip, text
from ui.components.component import UIComponent
from utils.sprite_utils import get_right_sprite

INK = (0, 0, 0)
#: The names' room on their bands (1x)
NAME_ROOM = 85
#: The bands' rows: the left one's name, the right one's (1x, the frame art)
TOP_NAME_Y, BOTTOM_NAME_Y = 99, 130


def pet_picture(pet, size, facing_right=False):
    """*pet*'s first idle frame at its own pixel grid, *size* high at the
    largest whole multiple that fits (None without a sprite)."""
    try:
        sprite = (get_right_sprite(pet, PetFrame.IDLE1.value) if facing_right
                  else pet.get_sprite(PetFrame.IDLE1.value))
    except Exception:  # pylint: disable=broad-except
        sprite = None
    if sprite is None:
        return None
    return pixel_art.fit_whole(pixel_art.native_pixels(sprite), size)


class VersusIntro(UIComponent):
    """The VS screen over the whole UI square (see the module doc)."""

    def __init__(self, frame, top, bottom):
        super().__init__(0, 0, 240, 240)
        self.frame = frame
        self.top_name, self.top_pets, self.top_right = top
        self.bottom_name, self.bottom_pets, self.bottom_right = bottom
        self.focusable = False

    def _canvas(self):
        canvas = pygame.Surface((240, 240), pygame.SRCALPHA)
        art = pixel_art.base_sprite(self.frame)
        if art is not None:
            canvas.blit(art, (0, 0))
        left = text(clip(self.top_name or "", NAME_ROOM, True), INK, True)
        canvas.blit(left, (13, TOP_NAME_Y + 8 - left.get_height() // 2))
        right = text(clip(self.bottom_name or "", NAME_ROOM, True), INK, True)
        canvas.blit(right, (140 + NAME_ROOM - right.get_width(), BOTTOM_NAME_Y + 8 - right.get_height() // 2))
        self._pets(canvas, self.top_pets, True, self.top_right)
        self._pets(canvas, self.bottom_pets, False, self.bottom_right)
        return canvas

    @staticmethod
    def _pets(canvas, pets, top, facing_right):
        """One a side: 64 in the free corner; a team: 48 each, 50 apart from
        the left (top) or the right (bottom) edge, as the old intro placed
        them."""
        pets = [p for p in pets if p is not None]
        if not pets:
            return
        if len(pets) == 1:
            art = pet_picture(pets[0], 64, facing_right)
            if art is not None:
                cx, cy = (60, 50) if top else (180, 190)
                canvas.blit(art, (cx - art.get_width() // 2, cy - art.get_height() // 2))
            return
        for i, pet in enumerate(pets):
            art = pet_picture(pet, 48, facing_right)
            if art is None:
                continue
            cx, cy = (30 + i * 50, 60) if top else (210 - i * 50, 184)
            canvas.blit(art, (cx - art.get_width() // 2, cy - art.get_height() // 2))

    def render(self):
        scale = max(1, int(self.manager.ui_scale)) if self.manager else 1
        self.needs_redraw = False
        return pixel_art.upscale(self._canvas(), scale)
