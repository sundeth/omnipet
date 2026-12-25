"""
VersusIntro - the screen before a versus or PvP battle (UI rework 3.0,
2026-11-25: the owner's pick of utilities/claude/ui_rework/versus_mockups.py,
option 4).

    "I like the first's pet positioning at the corners and not aligned with
    the opponents, the second one I liked the icon, DMC DigiROM and VS
    positioning [...] the 3rd has a neat animation for the device/vs part,
    so maybe we can use the digimon boxes for the first one and use the
    middle animation of the third to show the versus information (without
    hiding it at the end)."

So: each team on its own plate in its own corner (the opponent's at the top
left, sliding in from the left; the player's at the bottom right, from the
right), the side's name on the plate's band; across the middle a band that
opens (the FIELD option's) and stays, holding the link's picture with its
words and VS under them (the PLATES option's), and the count of each side on
the right.

    top / bottom    (name, [pets], facing right, colour)
    band            (picture or None, words): band_for(mode, line)

Drawn the way the reworked battle views draw (ui.battle_kit): plates, band
and words at 1x on the UI's 240 square, scaled whole; the Digimon over that at
the screen's own size, at the field's size for their count
(runtime_globals.field_pet_size: 48 up to four, 32 for five and six, at 1x),
drawn as the field draws them (scale_sprite_pixel_perfect). RED theme. Nothing alternates
faster than 0.2 s a state: the Digimon idle at 2 frames a second; VS appears
at its own size (no stamp: owner, 2026-11-25).

The callers own the timing: they give the alert's elapsed seconds to
``show_at`` every frame (the PvP scene's alert_timer, the LOCAL encounter's
frame_counter); everything has arrived by SETTLED seconds.

The same screen ends a LOCAL versus battle (``show_result``, 2026-11-29; it was
the static Combat_VersusResult band): after the device's WIN or DRAW banner the
plates stand settled in their corners, the winner's in its colour with its
Digimon cheering (IDLE1 and HAPPY at 2 a second), the loser's grey with its
Digimon on its LOSE frame, and the band says who won where VS was (DRAW: both
plates lit, both idle).
"""
import pygame

from models.animation import PetFrame
from ui import pixel_art
from ui.battle_kit import GOLD, SHADOW, clip, mix, plate_colors, text
from ui.components.component import UIComponent
from ui.scene_palette import scene_palette, theme_colors
from utils.sprite_utils import get_right_sprite, scale_sprite_pixel_perfect, snap_pet_sprite_size

#: The sides' colours, the HP bar's in the battle that follows: PvP the
#: opponent RED and the player BLUE (hp_bar "pvp_host"), as the old VS bands
#: had them; LOCAL the first chosen GREEN, the second BLUE ("versus")
RED = (234, 81, 81)
BLUE = (0, 166, 210)
GREEN = (0, 204, 74)
INK = SHADOW

#: Layout at 1x: the plates' height and rows, the band's row and height
PLATE_H = 74
TOP_Y, BOTTOM_Y = 10, 156
BAND_Y, BAND_H = 100, 40
MARGIN = 4
#: A plate is never narrower than this (room for a name)
PLATE_MIN_W = 120
#: The band's picture box and where its words start
ICON_BOX = 36
WORDS_X = 56

#: Timing (seconds): the plates slide in (the bottom one a little later),
#: the band opens, its contents appear, then VS
SLIDE, SLIDE_DELAY = 0.45, 0.1
BAND_OPEN, BAND_TIME = 0.5, 0.3
VS_AT, VS_STAMP = 0.9, 0.2
SETTLED = VS_AT + VS_STAMP
#: How often the picture changes while it moves, and the idle's rate
STEPS_PER_SECOND = 30
IDLE_RATE = 2


def ease(k):
    k = max(0.0, min(1.0, k))
    return 1 - (1 - k) ** 3


def palette():
    return scene_palette("RED", theme_colors("RED"))


def team_size(count):
    """The 1x size *count* Digimon a side are drawn at: the field's
    (runtime_globals.field_pet_size) brought back to the UI's 1x."""
    try:
        from core import runtime_globals
        size = int(runtime_globals.field_pet_size(count) / max(1.0, runtime_globals.UI_SCALE))
    except Exception:  # pylint: disable=broad-except
        size = 48 if count <= 4 else 32
    return snap_pet_sprite_size(size or 48)


def plate_width(count, size):
    return max(PLATE_MIN_W, min(240 - 2 * MARGIN, count * size + 16))


def band_for(mode, line=None):
    """(picture, words) for the middle band: a device line's picture from
    its module (link_common.device_art: device_icon.png) and "<line>
    DigiROM"; the WiFi, Discord and arena battles (OMNIPET battles, no
    device's DigiROM) their link's own picture and name."""
    art, words = None, ""
    try:
        if mode == "wifi":
            from scenes.battle_views.link_device_views import link_art
            art, words = link_art("wifi"), "WIFI"
        elif mode == "discord":
            from scenes.battle_views.link_net_views import link_discord_icon
            art, words = link_discord_icon(), "DISCORD"
        elif mode == "arena":
            from ui.battle_kit import sprite_crop
            art, words = sprite_crop("Connect_Arena", (12, 11, 66, 36)), "ARENA REPLAY"
        elif line:
            from scenes.battle_views.link_common import device_art
            art, words = device_art(line, 1), f"{line} DigiROM"
    except Exception:  # pylint: disable=broad-except
        art = None
    if not words:
        words = f"{line} DigiROM" if line else "VERSUS"
    if art is not None:
        art = pixel_art.fit_whole(art, ICON_BOX)
    return art, words


#: The result's frames: the winner cheers, the loser is down, a draw idles
RESULT_FRAMES = {
    "win": (PetFrame.IDLE1.value, PetFrame.HAPPY.value),
    "lose": (PetFrame.LOSE.value, PetFrame.LOSE.value),
    "idle": (PetFrame.IDLE1.value, PetFrame.IDLE2.value),
}
#: The loser's plate and name strip
GREY = (120, 120, 120)


def pet_frames(pet, facing_right=False, indexes=None):
    """*pet*'s two frames *indexes* (its two idle frames by default) as
    loaded; a missing one its idle frame, the second the first when it has
    one only; [] without any."""
    out = []
    for index in indexes or RESULT_FRAMES["idle"]:
        try:
            sprite = (get_right_sprite(pet, index) if facing_right else pet.get_sprite(index))
            if sprite is None and index != PetFrame.IDLE1.value:
                sprite = (get_right_sprite(pet, PetFrame.IDLE1.value) if facing_right
                          else pet.get_sprite(PetFrame.IDLE1.value))
        except Exception:  # pylint: disable=broad-except
            sprite = None
        out.append(sprite)
    if out[0] is None:
        out[0] = out[1]
    if out[1] is None:
        out[1] = out[0]
    return out if out[0] is not None else []


# ---------------------------------------------------------------- drawing
def plates(top_count, bottom_count, t):
    """The two plates' rects at 1x at *t* seconds, and each side's size."""
    sizes = team_size(max(1, top_count)), team_size(max(1, bottom_count))
    w_top, w_bottom = plate_width(top_count, sizes[0]), plate_width(bottom_count, sizes[1])
    top = pygame.Rect(MARGIN, TOP_Y, w_top, PLATE_H)
    bottom = pygame.Rect(240 - MARGIN - w_bottom, BOTTOM_Y, w_bottom, PLATE_H)
    top.x -= int((w_top + 20) * (1 - ease(t / SLIDE)))
    bottom.x += int((w_bottom + 20) * (1 - ease((t - SLIDE_DELAY) / SLIDE)))
    return (top, sizes[0]), (bottom, sizes[1])


def name_band(rect):
    return pygame.Rect(rect.x + 6, rect.bottom - 20, rect.w - 12, 14)


def pet_slots(rect, count, size, from_left):
    """Where each Digimon stands on its plate (1x boxes, *size* square,
    standing on the name band), the first one nearest the plate's outer
    edge."""
    band = name_band(rect)
    total = count * size
    x0 = rect.x + (rect.w - total) // 2
    slots = []
    for i in range(count):
        k = i if from_left else count - 1 - i
        slots.append(pygame.Rect(x0 + k * size, band.y - size, size, size))
    return slots


def paint(canvas, pal, top, bottom, band, t, cache, mark="VS"):
    """Everything but the Digimon on the 240 canvas at *t* seconds. *top*
    and *bottom* are (name, count, colour), *band* (picture, words); *mark*
    the gold word under the band's words (VS, or the result)."""
    canvas.fill(pal["background"])
    rects = plates(top[1], bottom[1], t)
    for (rect, _size), (name, _count, color), from_left in ((rects[0], top, True), (rects[1], bottom, False)):
        key = ("plate", rect.w, rect.h, color)
        if key not in cache:
            colors = plate_colors(pal, line=color, fill=mix(pal["panel_shadow"], color, 0.18))
            cache[key] = pixel_art.bevel_shape(rect.w, rect.h, colors, left="point", right="point", cut=8)
        canvas.blit(cache[key], rect)
        strip = name_band(rect)
        # Clipped by hand: pygame 2.6's fill keeps the whole width of a rect
        # that starts left of the surface (a plate sliding in)
        canvas.fill(color, strip.clip(canvas.get_rect()))
        words = text(clip(name or "", strip.w - 8, True), INK, True)
        x = strip.x + 4 if from_left else strip.right - 4 - words.get_width()
        canvas.blit(words, (x, strip.centery - words.get_height() // 2))
    paint_band(canvas, pal, band, t, f"{top[1]} v {bottom[1]}", mark)


def paint_band(canvas, pal, band, t, count, mark="VS"):
    """The middle band: opens from its centre line (BAND_TIME) and stays;
    the picture, the words and the count once open, *mark* (VS) under the
    words."""
    k = ease((t - BAND_OPEN) / BAND_TIME)
    if k <= 0:
        return
    h = max(2, int(BAND_H * k) // 2 * 2)
    mid = BAND_Y + BAND_H // 2
    rect = pygame.Rect(0, mid - h // 2, 240, h)
    canvas.fill(mix(pal["panel_shadow"], (0, 0, 0), 0.3), rect)
    canvas.fill(GOLD, (0, rect.y, 240, 1))
    canvas.fill(GOLD, (0, rect.bottom - 1, 240, 1))
    if k < 1:
        return
    art, words = band
    if art is not None:
        canvas.blit(art, art.get_rect(center=(30, mid)))
    tally = text(count, pal["text"])
    canvas.blit(tally, (240 - 10 - tally.get_width(), mid - tally.get_height() // 2))
    if t >= VS_AT:
        # VS appears at its own size, under the words so they stay readable
        # (owner, 2026-11-25: starting big and shrinking "is looking weird")
        mark = clip(mark, 236 - WORDS_X - 40, True)
        vs, shadow = text(mark, GOLD, True), text(mark, INK, True)
        rect = vs.get_rect(topleft=(WORDS_X, mid - 2))
        canvas.blit(shadow, rect.move(1, 1))
        canvas.blit(vs, rect)
    line = text(clip(words, 236 - WORDS_X - 40), pal["text"])
    canvas.blit(line, (WORDS_X, mid - 14))


def paint_pets(surface, offset, scale, rects, sides, t, cache):
    """The Digimon over the scaled canvas: *sides* are ([frames per pet],
    from_left) for the top and bottom plates, *rects* the plates' (rect,
    size) at 1x. Each Digimon is drawn as the field draws it
    (scale_sprite_pixel_perfect: Dot and Color art in whole blocks of its
    16 px grid, HD art proportionally) at its slot's height at the screen's
    size, standing on the band."""
    frame = int(t * IDLE_RATE)
    for (rect, size), (team, from_left) in zip(rects, sides):
        for i, (frames, slot) in enumerate(zip(team, pet_slots(rect, len(team), size, from_left))):
            if not frames:
                continue
            pick = frames[(frame + i) % 2]
            key = ("pet", id(pick), size * scale)
            if key not in cache:
                cache[key] = scale_sprite_pixel_perfect(pick, (size * scale, size * scale))
            art = cache[key]
            x = offset[0] + slot.centerx * scale - art.get_width() // 2
            y = offset[1] + slot.bottom * scale - art.get_height()
            surface.blit(art, (x, y))


class VersusIntro(UIComponent):
    """The VS screen over the whole UI square (see the module doc)."""

    def __init__(self, top, bottom, band=None):
        super().__init__(0, 0, 240, 240)
        self.top_name, top_pets, self.top_right, self.top_color = (tuple(top) + (RED,))[:4]
        self.bottom_name, bottom_pets, self.bottom_right, self.bottom_color = (tuple(bottom) + (BLUE,))[:4]
        self.top_pets = [p for p in top_pets if p is not None]
        self.bottom_pets = [p for p in bottom_pets if p is not None]
        self.band = band or (None, "VERSUS")
        self.palette = palette()
        #: What the scene fills around the UI square while this shows
        self.background = self.palette["background"]
        self.focusable = False
        self.is_dynamic = True
        self.seconds = 0.0
        self._step = None
        self._frames = None
        self._cache = {}
        #: None while it is the intro; "top", "bottom" (the winner's plate)
        #: or "draw" once show_result has turned it into the result
        self.result = None

    def show_result(self, winner):
        """Turn the screen into the battle's result: *winner* "top",
        "bottom", or None for a draw (see the module doc). The plates stand
        settled; show_at keeps giving the time for the cheering."""
        self.result = winner if winner in ("top", "bottom") else "draw"
        self._frames = None
        self._step = None
        self.needs_redraw = True

    def _outcome(self, side):
        """"win", "lose" or "idle" for the plate *side* in the result."""
        if self.result in (None, "draw"):
            return "idle"
        return "win" if self.result == side else "lose"

    def _mark(self):
        if self.result is None:
            return "VS"
        if self.result == "draw":
            return "DRAW"
        name = self.top_name if self.result == "top" else self.bottom_name
        return f"{name} WINS!" if name else "WIN!"

    def show_at(self, seconds):
        """The alert's elapsed *seconds*: redraws when the picture changes."""
        self.seconds = max(0.0, float(seconds))
        step = self._state(self.seconds)
        if step != self._step:
            self._step = step
            self.needs_redraw = True

    def _state(self, seconds):
        if self.result is None and seconds < SETTLED + 0.05:
            return ("moving", int(seconds * STEPS_PER_SECOND))
        return ("idle", int(seconds * IDLE_RATE) % 2)

    def _sides(self):
        if self._frames is None:
            self._frames = tuple(
                [pet_frames(p, right, RESULT_FRAMES[self._outcome(side)]) for p in pets]
                for side, pets, right in (("top", self.top_pets, self.top_right),
                                          ("bottom", self.bottom_pets, self.bottom_right)))
        return self._frames

    def render(self):
        scale = max(1, int(self.manager.ui_scale)) if self.manager else 1
        self.needs_redraw = False
        # The result stands settled; its Digimon keep the time's idle step
        t = self.seconds if self.result is None else SETTLED + self.seconds
        canvas = pygame.Surface((240, 240))
        top_color = GREY if self._outcome("top") == "lose" else self.top_color
        bottom_color = GREY if self._outcome("bottom") == "lose" else self.bottom_color
        top = (self.top_name, len(self.top_pets), top_color)
        bottom = (self.bottom_name, len(self.bottom_pets), bottom_color)
        paint(canvas, self.palette, top, bottom, self.band, t, self._cache, self._mark())
        out = pixel_art.upscale(canvas, scale)
        teams = self._sides()
        rects = plates(len(self.top_pets), len(self.bottom_pets), t)
        paint_pets(out, (0, 0), scale, rects, ((teams[0], True), (teams[1], False)), t, self._cache)
        return out
