"""
AdventureIntro - the screen before an adventure battle (UI rework 3.0,
2026-11-25: the owner's pick of utilities/claude/ui_rework/
adventure_intro_mockups.py, option 3 STAGE).

    "Design 3 is the best, but the area icon box is in a different height of
    the enemy box" -- and ROUND appears at its own size, as VS does (no
    big-to-small stamp).

It speaks the PvP intro's language (ui.components.versus_intro): the enemies
on a RED plate in the top left corner sliding in from the left, the party on
a BLUE one in the bottom right from the right, the side's name on the plate's
band; a band across the middle that opens and stays. The free top right
corner holds the area: its icon (battle.json area `icon`, else the default
building, Combat_LevelArea) on the LCD's paper, on a GOLD plate level with
the enemies' one, "AREA <label>" under it. The band holds the journey's name,
"ROUND 4/8" and a square a round (cleared GOLD, this one lit, the ones ahead
outlined, the boss's a red diamond). A boss round: one enemy at 64 on a
taller plate with a red line, and BOSS in the free bottom left corner.

    enemies, party   [pets]: drawn at the field's sizes (versus_intro.team_size)
    info             IntroInfo (the encounter's _level_intro_info)

The caller owns the timing: it gives the level phase's elapsed seconds to
``show_at`` every frame; everything has arrived by SETTLED seconds. Nothing
alternates faster than 0.2 s a state (the Digimon idle at 2 frames a second).
"""
from dataclasses import dataclass, field
from typing import List, Optional

import pygame

from ui import pixel_art
from ui.battle_kit import GOLD, WHITE, clip, mix, plate_colors, text
from ui.components.component import UIComponent
from ui.components.versus_intro import (BAND_H, BAND_OPEN, BAND_TIME, BAND_Y, BLUE, INK, MARGIN,
                                        PLATE_H, PLATE_MIN_W, RED, SLIDE, SLIDE_DELAY, STEPS_PER_SECOND,
                                        IDLE_RATE, BOTTOM_Y, TOP_Y, ease, name_band, paint_pets,
                                        palette, pet_frames, team_size)

BOSS_RED = (255, 92, 92)
#: The LCD's paper the area icons are drawn for (the ADVENTURE tab's trail)
PAPER = (255, 218, 218)
#: A boss: one enemy at 64 on a taller plate
BOSS_SIZE, BOSS_PLATE_H, BOSS_TOP_Y = 64, 90, 6
#: The area plate slides down from above after the enemies' one
AREA_AT, AREA_TIME = 0.3, 0.35
#: ROUND and the squares once the band is open; BOSS a step later
ROUND_AT, BOSS_AT = 0.9, 1.1
SETTLED = BOSS_AT
MID = BAND_Y + BAND_H // 2


@dataclass
class IntroInfo:
    """What the band and the area plate say."""
    #: The area's icon as loaded (None: the default building)
    icon: Optional[pygame.Surface] = None
    #: "AREA 2" under the icon ("" leaves it out)
    area_words: str = ""
    #: The small line: the journey's name
    title: str = ""
    #: The big words: "ROUND 4/8" (or a card battle's name...)
    big: str = ""
    #: A square a battle of the area: "done", "now", "ahead"; with the boss's
    #: index (0-based) or None
    squares: List[str] = field(default_factory=list)
    boss_index: Optional[int] = None
    boss: bool = False


def enemy_label(enemies, boss):
    names = [getattr(e, "name", "") for e in enemies]
    if boss or len(names) == 1:
        return names[0] if names else ""
    return f"{len(names)} ENEMIES"


def plates(enemy_count, party_count, boss, t):
    """The two plates' rects at 1x at *t* seconds, and each side's size."""
    e_size = BOSS_SIZE if boss and enemy_count <= 1 else team_size(max(1, enemy_count))
    p_size = team_size(max(1, party_count))
    ew = max(PLATE_MIN_W, min(240 - 2 * MARGIN, enemy_count * e_size + 16))
    pw = max(PLATE_MIN_W, min(240 - 2 * MARGIN, party_count * p_size + 16))
    top = pygame.Rect(MARGIN, BOSS_TOP_Y if boss else TOP_Y, ew, BOSS_PLATE_H if boss else PLATE_H)
    bottom = pygame.Rect(240 - MARGIN - pw, BOTTOM_Y, pw, PLATE_H)
    top.x -= int((ew + 20) * (1 - ease(t / SLIDE)))
    bottom.x += int((pw + 20) * (1 - ease((t - SLIDE_DELAY) / SLIDE)))
    return (top, e_size), (bottom, p_size)


def area_rect(enemy_count, party_count, boss):
    """The area plate's place once arrived: right of the enemies' plate,
    level with it (its top and height); None when there is no room."""
    (top, _), _ = plates(enemy_count, party_count, boss, 99)
    rect = pygame.Rect(top.right + 6, top.y, 240 - MARGIN - top.right - 6, top.h)
    return rect if rect.w >= 48 else None


def icon_tile(icon, box_w, box_h, cache):
    """The area's icon at the largest whole multiple that fits the box (or
    the smallest whole fraction), on the LCD's paper with a 2 px margin and
    a dark line, as the ADVENTURE tab's trail shows it."""
    if icon is None:
        return None
    key = ("icon", id(icon), box_w, box_h)
    if key not in cache:
        art = icon.subsurface(icon.get_bounding_rect()).copy()
        art = pixel_art.native_pixels(art)
        pad = 3
        bw, bh = max(1, box_w - 2 * pad), max(1, box_h - 2 * pad)
        w, h = art.get_size()
        if w > bw or h > bh:
            r = max(-(-w // bw), -(-h // bh))
            art = pygame.transform.scale(art, (max(1, w // r), max(1, h // r)))
        else:
            k = max(1, min(bw // w, bh // h))
            art = pygame.transform.scale(art, (w * k, h * k))
        tile = pygame.Surface((art.get_width() + 2 * pad, art.get_height() + 2 * pad))
        tile.fill(INK)
        tile.fill(PAPER, tile.get_rect().inflate(-2, -2))
        tile.blit(art, (pad, pad))
        cache[key] = tile
    return cache[key]


def default_icon():
    """The default building (Combat_LevelArea), as the level screen had it."""
    return pixel_art.base_sprite("Combat_LevelArea")


def paint_squares(canvas, pal, info, right, y, room):
    """A square a battle, the last one *right* aligned."""
    n = len(info.squares)
    if not n:
        return
    step = max(10, min(12, room // n))
    x = right - n * step
    for i, state in enumerate(info.squares):
        cx = x + i * step + step // 2
        if i == info.boss_index:
            pts = [(cx, y - 5), (cx + 5, y), (cx, y + 5), (cx - 5, y)]
            lit = state in ("done", "now")
            pygame.draw.polygon(canvas, BOSS_RED if lit else mix(pal["panel_shadow"], BOSS_RED, 0.35), pts)
            pygame.draw.polygon(canvas, BOSS_RED, pts, 1)
            if state == "now":
                canvas.fill(WHITE, (cx - 1, y - 1, 2, 2))
        elif state == "done":
            canvas.fill(GOLD, (cx - 3, y - 3, 7, 7))
        elif state == "now":
            canvas.fill(WHITE, (cx - 4, y - 4, 9, 9))
            canvas.fill(GOLD, (cx - 3, y - 3, 7, 7))
        else:
            pygame.draw.rect(canvas, mix(pal["text"], pal["panel_shadow"], 0.4), (cx - 3, y - 3, 7, 7), 1)


def paint(canvas, pal, sides, info, t, cache):
    """Everything but the Digimon on the 240 canvas at *t* seconds. *sides*
    are (enemy name, enemy count, party count)."""
    name, n_enemy, n_party = sides
    canvas.fill(pal["background"])
    (top, _), (bottom, _) = plates(n_enemy, n_party, info.boss, t)
    rows = ((top, name, RED, True), (bottom, "YOU", BLUE, False))
    for rect, label, color, from_left in rows:
        line = BOSS_RED if (from_left and info.boss) else color
        key = ("plate", rect.w, rect.h, line, color)
        if key not in cache:
            colors = plate_colors(pal, line=line, fill=mix(pal["panel_shadow"], color, 0.18))
            cache[key] = pixel_art.bevel_shape(rect.w, rect.h, colors, left="point", right="point", cut=8)
        canvas.blit(cache[key], rect)
        strip = name_band(rect)
        # Clipped by hand: pygame 2.6's fill keeps the whole width of a rect
        # that starts left of the surface (a plate sliding in)
        canvas.fill(color, strip.clip(canvas.get_rect()))
        words = text(clip(label or "", strip.w - 8, True), INK, True)
        x = strip.x + 4 if from_left else strip.right - 4 - words.get_width()
        canvas.blit(words, (x, strip.centery - words.get_height() // 2))
    paint_area(canvas, pal, info, area_rect(n_enemy, n_party, info.boss), t, cache)
    paint_band(canvas, pal, info, t)
    if info.boss and t >= BOSS_AT:
        paint_boss(canvas, pygame.Rect(MARGIN, BOTTOM_Y, bottom.x - MARGIN - 6, PLATE_H))


def paint_area(canvas, pal, info, rect, t, cache):
    """The area's plate: down from above, level with the enemies' plate."""
    k = ease((t - AREA_AT) / AREA_TIME)
    if rect is None or k <= 0:
        return
    r = rect.move(0, -int((rect.bottom + 4) * (1 - k)))
    key = ("area", r.w, r.h)
    if key not in cache:
        colors = plate_colors(pal, line=GOLD, fill=mix(pal["panel_shadow"], GOLD, 0.08))
        cache[key] = pixel_art.bevel_shape(r.w, r.h, colors, left="point", right="point", cut=6)
    canvas.blit(cache[key], r)
    words_h = 16 if info.area_words else 0
    tile = icon_tile(info.icon if info.icon is not None else default_icon(), r.w - 12, r.h - 10 - words_h, cache)
    if tile is not None:
        if words_h:
            canvas.blit(tile, tile.get_rect(midbottom=(r.centerx, r.bottom - 18)))
        else:
            canvas.blit(tile, tile.get_rect(center=r.center))
    if info.area_words:
        words = text(clip(info.area_words, r.w - 8), GOLD)
        canvas.blit(words, words.get_rect(center=(r.centerx, r.bottom - 10)))


def paint_band(canvas, pal, info, t):
    """The band: opens from its centre line and stays; the journey's name,
    then ROUND and the squares at their own size (no stamp)."""
    k = ease((t - BAND_OPEN) / BAND_TIME)
    if k <= 0:
        return
    lines = BOSS_RED if info.boss else GOLD
    h = max(2, int(BAND_H * k) // 2 * 2)
    rect = pygame.Rect(0, MID - h // 2, 240, h)
    canvas.fill(mix(pal["panel_shadow"], (0, 0, 0), 0.3), rect)
    canvas.fill(lines, (0, rect.y, 240, 1))
    canvas.fill(lines, (0, rect.bottom - 1, 240, 1))
    if k < 1:
        return
    room = min(100, len(info.squares) * 12)
    if t >= ROUND_AT and info.big:
        big_room = 240 - 20 - (room + 8 if room else 0)
        word = clip(info.big, big_room, True)
        big, shadow = text(word, GOLD, True), text(word, INK, True)
        at = big.get_rect(topleft=(10, MID - 2))
        canvas.blit(shadow, at.move(1, 1))
        canvas.blit(big, at)
        paint_squares(canvas, pal, info, 230, MID + 1, room)
    if info.title:
        line = text(clip(info.title, 220 - (room + 8 if room else 0)), pal["text"])
        canvas.blit(line, (10, MID - 14))


def paint_boss(canvas, corner):
    """BOSS in the free bottom left corner, twice its size when it fits."""
    if corner.w < 40:
        return
    word, shadow = text("BOSS", BOSS_RED, True), text("BOSS", INK, True)
    k = max(1, min(2, (corner.w - 6) // max(1, word.get_width())))
    if k > 1:
        size = (word.get_width() * k, word.get_height() * k)
        word, shadow = pygame.transform.scale(word, size), pygame.transform.scale(shadow, size)
    rect = word.get_rect(center=corner.center)
    canvas.blit(shadow, rect.move(k, k))
    canvas.blit(word, rect)


class AdventureIntro(UIComponent):
    """The adventure battle's level screen over the whole UI square (see the
    module doc)."""

    def __init__(self, enemies, party, info):
        super().__init__(0, 0, 240, 240)
        self.enemies = [e for e in enemies if e is not None]
        self.party = [p for p in party if p is not None]
        self.info = info or IntroInfo()
        self.palette = palette()
        #: What the scene fills around the UI square while this shows
        self.background = self.palette["background"]
        self.focusable = False
        self.is_dynamic = True
        self.seconds = 0.0
        self._step = None
        self._frames = None
        self._cache = {}

    def show_at(self, seconds):
        """The level phase's elapsed *seconds*: redraws when the picture
        changes."""
        self.seconds = max(0.0, float(seconds))
        step = self._state(self.seconds)
        if step != self._step:
            self._step = step
            self.needs_redraw = True

    @staticmethod
    def _state(seconds):
        if seconds < SETTLED + 0.05:
            return ("moving", int(seconds * STEPS_PER_SECOND))
        return ("idle", int(seconds * IDLE_RATE) % 2)

    def _sides(self):
        if self._frames is None:
            self._frames = ([pet_frames(e, True) for e in self.enemies],
                            [pet_frames(p, False) for p in self.party])
        return self._frames

    def render(self):
        scale = max(1, int(self.manager.ui_scale)) if self.manager else 1
        self.needs_redraw = False
        t = self.seconds
        canvas = pygame.Surface((240, 240))
        sides = (enemy_label(self.enemies, self.info.boss), len(self.enemies), len(self.party))
        paint(canvas, self.palette, sides, self.info, t, self._cache)
        out = pixel_art.upscale(canvas, scale)
        teams = self._sides()
        rects = plates(len(self.enemies), len(self.party), self.info.boss, t)
        paint_pets(out, (0, 0), scale, rects, ((teams[0], True), (teams[1], False)), t, self._cache)
        return out
