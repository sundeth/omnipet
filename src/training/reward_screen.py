"""
Reward screen - what a training earned, after its result (UI rework 3.0;
owner, 2026-11-07: "improve the currency obtaining view").

A card over the dimmed minigame: REWARD! along its top in the banners' pixel
font, the party cheering on it (HAPPY and IDLE in turn, on their shadows),
then a row for each currency the training paid. A row's amount counts up
from nothing and bursts in gold sparks when it gets there; under it the
module's new total. The iC's money (a device that shows "50P GET!",
Training.currency_panel) gets its own row in the card's style, the iC's
motif kept (owner, 2026-11-07: its black LCD picture looked off beside the
card): the amount counting up between the iC's brackets in its blue, and
GET! popping up in orange when the count lands.

Drawn at 1x and scaled whole; the pets drawn at the screen's scale over it.
The card is rebuilt only while something on it moves (the counts); a still
card is one blit, with no per-pixel alpha (the dimming is a multiply, made
once and copied after).
"""
import pygame

from core import runtime_globals
from models.animation import PetFrame
from ui.components.minigame_banners import render_word
from ui.fx_settings import flashy
from ui.ui_constants import TEXT_FONT
from utils.asset_utils import base_font
from utils.pygame_utils import blit_with_cache
from utils.sprite_utils import slot_pos

GOLD_TONES = ((255, 255, 255), (255, 232, 130), (236, 176, 44))
GOLD_OUTLINE = (70, 34, 0)
OUTLINE = (8, 10, 20)
RIM_LIGHT, RIM_DARK = (255, 226, 120), (176, 120, 30)
BODY, HEADER = (22, 24, 44), (34, 32, 62)
TEXT, DIM_TEXT = (236, 238, 250), (150, 156, 186)
#: The card (1x): its width, the title's strip, the pets' row, a row
WIDTH, TITLE_H, PETS_H, ROW_H, PANEL_ROW_H = 212, 30, 58, 32, 50
#: The iC's row: its brackets' blues, GET!'s orange
IC_BLUE, IC_LIGHT, IC_DARK = (44, 124, 236), (140, 196, 255), (14, 46, 120)
IC_ORANGE = ((255, 255, 255), (255, 200, 110), (255, 132, 32))
IC_ORANGE_OUTLINE = (90, 30, 0)
#: Seconds: the card opening, the first row, between rows, a count
OPEN, FIRST_ROW, ROW_GAP, COUNT = 0.18, 0.35, 0.25, 0.6


def _ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


class RewardScreen:
    """The currency screen of one training (Training.draw_currency)."""

    def __init__(self, training):
        self.training = training
        self.start = None
        self._card = None
        self._card_key = None
        self._done = set()
        self._words = {}
        self._rows = None
        self._pops = {}
        self._dimmed = None

    # ------------------------------------------------------------ what it shows
    def rows(self):
        """[(module, currency, amount, total, has_panel)] for each payment."""
        if self._rows is None:
            from utils.currency_utils import get_balance
            rows = []
            for module_name, currency_name, amount in getattr(self.training, "earnings", None) or []:
                try:
                    total = get_balance(module_name, currency_name)
                except Exception:
                    total = None
                panel = self.training.currency_panel(module_name, currency_name, amount, 1) is not None
                rows.append((module_name, currency_name, amount, total, panel))
            self._rows = rows
        return self._rows

    def _height(self):
        return TITLE_H + (PETS_H if self.training.pets else 0) + sum(
            PANEL_ROW_H if row[4] else ROW_H for row in self.rows()) + 8

    def _word(self, text, block, tones=GOLD_TONES, outline=GOLD_OUTLINE):
        key = (text, block, tones, outline)
        word = self._words.get(key)
        if word is None:
            word = self._words[key] = render_word(text, block, tones, outline, gap=1)
        return word

    # ------------------------------------------------------------ the card
    def _ic_row(self, card, y, shown, amount, total, unit, pop):
        """The iC's payment: +50P between its brackets, GET! popping up
        (*pop*: steps since the count landed, None before)."""
        bw, bh = 150, 30
        x0, y0 = (WIDTH - bw) // 2, y + 4
        for side in (0, 1):
            bx = x0 if side == 0 else x0 + bw - 4
            tick = bx + 4 if side == 0 else bx - 6
            card.fill(OUTLINE, (min(bx, tick) - 1, y0 - 1, 11, bh + 2))
            card.fill(BODY, (tick if side == 0 else tick, y0 + 3, 6, bh - 6))
            card.fill(IC_BLUE, (bx, y0, 4, bh))
            card.fill(IC_BLUE, (tick, y0, 6, 3))
            card.fill(IC_BLUE, (tick, y0 + bh - 3, 6, 3))
            card.fill(IC_LIGHT, (bx, y0, 4, 1))
            card.fill(IC_LIGHT, (tick, y0, 6, 1))
            card.fill(IC_DARK, (bx, y0 + bh - 1, 4, 1))
            card.fill(IC_DARK, (tick, y0 + bh - 1, 6, 1))
        amount_word = self._word(f"+{shown}{unit or 'P'}", 2)
        get = self._word("GET!", 2, IC_ORANGE, IC_ORANGE_OUTLINE)
        total_w = amount_word.get_width() + 6 + get.get_width()
        x = (WIDTH - total_w) // 2
        ay = y0 + (bh - amount_word.get_height()) // 2
        card.blit(amount_word, (x, ay))
        if pop is not None:
            dy = (6, 3, -2, -1, 0)[min(pop, 4)]
            card.blit(get, (x + amount_word.get_width() + 6, ay + dy))
        if total is not None:
            line = base_font(TEXT_FONT, 16).render(f"Total {total}{unit or 'P'}", False, DIM_TEXT)
            card.blit(line, ((WIDTH - line.get_width()) // 2, y0 + bh + 2))

    def _compose(self, t, counts):
        """The card at 1x for the counts shown now."""
        height = self._height()
        card = pygame.Surface((WIDTH, height))
        card.fill(OUTLINE)
        card.fill(RIM_DARK, (1, 1, WIDTH - 2, height - 2))
        card.fill(RIM_LIGHT, (1, 1, WIDTH - 3, height - 3))
        card.fill(BODY, (3, 3, WIDTH - 6, height - 6))
        card.fill(HEADER, (3, 3, WIDTH - 6, TITLE_H - 3))
        card.fill(RIM_DARK, (3, TITLE_H, WIDTH - 6, 1))
        title = self._word("REWARD!", 3)
        card.blit(title, ((WIDTH - title.get_width()) // 2, 4))
        y = TITLE_H + (PETS_H if self.training.pets else 0)
        font = base_font(TEXT_FONT, 16)
        from utils.currency_utils import currency_unit
        for index, (module_name, currency_name, amount, total, panel) in enumerate(self.rows()):
            shown = counts[index]
            if index:
                for x in range(8, WIDTH - 8, 3):         # a dotted line between rows
                    card.fill(RIM_DARK, (x, y, 1, 1))
            if panel:
                self._ic_row(card, y, shown, amount, total, currency_unit(module_name, currency_name),
                             self._pops.get(index))
                y += PANEL_ROW_H
                continue
            unit = currency_unit(module_name, currency_name) or ""
            name = font.render(currency_name, False, TEXT)
            card.blit(name, (10, y + 5))
            if total is not None:
                line = font.render(f"Total {total}{unit}" if unit else f"Total {total}", False, DIM_TEXT)
                card.blit(line, (10, y + 5 + name.get_height()))
            amount_text = f"+{shown}" + (unit if unit and all(ch.isupper() for ch in unit) else "")
            word = self._word(amount_text, 2)
            card.blit(word, (WIDTH - 10 - word.get_width(), y + (ROW_H - word.get_height()) // 2))
            y += ROW_H
        return card

    def draw(self, surface):
        training = self.training
        now = pygame.time.get_ticks()
        if self.start is None:
            self.start = now
        t = (now - self.start) / 1000.0
        if not flashy():
            t = 99.0            # Flashy Effects off: the card as it ends, still
        s = max(1, int(runtime_globals.UI_SCALE))
        sw, sh = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
        # The minigame's background dimmed behind the card: multiplied once,
        # then copied (a full-screen multiply every frame was 3 ms at 720)
        if self._dimmed is None or self._dimmed.get_size() != surface.get_size():
            surface.fill((110, 110, 124), special_flags=pygame.BLEND_RGB_MULT)
            self._dimmed = surface.copy()
        else:
            surface.blit(self._dimmed, (0, 0))

        rows = self.rows()
        counts = []
        for index, row in enumerate(rows):
            start = FIRST_ROW + ROW_GAP * index
            counts.append(0 if t < start else int(round(row[2] * _ease_out((t - start) / COUNT))))
        # GET! pops up once a count has landed (a step every 50 ms, five)
        for index, row in enumerate(rows):
            start = FIRST_ROW + ROW_GAP * index
            if row[4] and t >= start + COUNT:
                self._pops[index] = min(4, int((t - start - COUNT) / 0.05))
        key = (tuple(counts), tuple(sorted(self._pops.items())), s)
        if key != self._card_key:
            card = self._compose(t, counts)
            self._card = pygame.transform.scale(card, (card.get_width() * s, card.get_height() * s)) if s > 1 else card
            self._card_key = key
        card = self._card
        # It opens from its middle
        top = max(24 * s, (sh - card.get_height()) // 2 + 10 * s)
        left = (sw - card.get_width()) // 2
        opening = _ease_out(t / OPEN)
        if opening < 1:
            visible = max(2 * s, int(card.get_height() * opening))
            area = pygame.Rect(0, (card.get_height() - visible) // 2, card.get_width(), visible)
            surface.blit(card, (left, top + area.y), area)
            return
        surface.blit(card, (left, top))

        # The party cheering on the card
        pets = training.pets
        if pets:
            size = training._pet_sprite_size
            gap = max(0, min(4 * s, (card.get_width() - 12 * s - len(pets) * size) // max(1, len(pets))))
            x = (sw - (len(pets) * size + (len(pets) - 1) * gap)) // 2
            y = top + TITLE_H * s + (PETS_H * s - size) // 2 - 2 * s
            tick = training.fx.tick
            for i, pet in enumerate(pets):
                frames = training._pet_sprite_cache.get(pet, {})
                cheer = ((tick + 4 * i) // 9) % 2 == 0
                sprite = (frames.get(PetFrame.HAPPY) if cheer else None) or frames.get(PetFrame.IDLE1)
                if sprite is not None:
                    training.fx.shadow(surface, x + size // 2, y + size + s, int(size * 0.6))
                    blit_with_cache(surface, sprite, slot_pos(sprite, (x, y), (size, size)))
                x += size + gap

        # A count that just got there bursts in gold
        y = top + (TITLE_H + (PETS_H if pets else 0)) * s
        for index, row in enumerate(rows):
            height = (PANEL_ROW_H if row[4] else ROW_H) * s
            if index not in self._done and row[2] and counts[index] >= row[2]:
                self._done.add(index)
                x = left + (card.get_width() // 2 if row[4] else card.get_width() - 30 * s)
                training.fx.sparkle(x, y + height // 2, 12)
            y += height
