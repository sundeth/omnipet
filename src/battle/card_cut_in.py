"""
A Vital Bracelet card's special attack (owner, 2026-12-22: "we need these
modules to have a slightly different effect from other like pendulums").

The other devices draw a SPECIAL pose, which slides in along the Digimon's
lane (combat_constants, battle_show.draw_special). A card has a portrait
instead, 80 x 160 (utils.vb_format.SPLASH), and its device plays a critical
in another order: the attacker jumps back on its attack drawing, the portrait
takes the screen, then the shot flies (VitalWear's AttackScreenFactory:
JUMP_BACK, CUT_IN, ATTACK).

Here the portrait takes the attacker's half of the screen, upright, in whole
dots, the same way round for both sides (some have writing on them). A
party's stand like a hand of cards, each always in its own place.

    Flashy Effects off   the portrait, cut in and out as the device does
    Flashy Effects on    a heartbeat runs across the lane from the attacker,
                         the portrait opens from the beat's line, lands with
                         sparks, light rises along its sides, and it closes
                         back into the line as the attacker lunges

It belongs to the card's own set, so it needs no module setting
(`enable_special_attack_sprite` is the sliding pose's). Fills and one opaque
picture: nothing with per-pixel alpha is added to the frame.
"""
import pygame

from core import runtime_globals
from utils.sprite_utils import CARD_SPLASH

#: The attacker's wind-up, in the 30 fps steps every wind-up has
#: (combat_constants.ATTACK_PREP_BASE_FRAMES, 40)
JUMP = (2, 9)
OPEN = (10, 14)
CLOSE = (31, 34)
LUNGE = (34, 38)
JUMP_BACK = 12      # 1x pixels, as the numbers below
JUMP_HEIGHT = 9

#: The heartbeat: when it has crossed the screen, a beat's shape (x, up) and
#: how far apart two beats are
TRACE = (2, 11)
BEAT = ((0, 0), (5, 4), (9, 0), (12, -5), (17, 20), (22, -14), (26, 0), (32, 5), (37, 0))
BEAT_EVERY = 76
#: The light rising along the portrait's sides: (px from it, length, start)
RISERS = ((3, 26, 0), (7, 14, 70), (11, 20, 130), (5, 10, 190), (9, 30, 40))
RISER_SPEED = 7

COLORS = {
    "team1": {"line": (120, 255, 206), "dark": (12, 74, 66), "rim": (232, 255, 246)},
    "team2": {"line": (255, 138, 104), "dark": (92, 20, 30), "rim": (255, 236, 220)},
}


def is_portrait(sprite):
    """Whether a SPECIAL frame is a card's portrait (kept at its own size by
    the loader), not a pose."""
    return sprite is not None and sprite.get_size() == CARD_SPLASH


def wind_up(f):
    """(frame, back, up) of the attacker *f* steps into its wind-up: PetFrame,
    1x pixels away from the other side, 1x pixels off the floor."""
    from models.animation import PetFrame
    if f < JUMP[0]:
        return PetFrame.IDLE1, 0.0, 0.0
    if f < JUMP[1]:
        k = (f - JUMP[0]) / (JUMP[1] - JUMP[0])
        return PetFrame.TRAIN2, JUMP_BACK * k, JUMP_HEIGHT * 4 * k * (1 - k)
    if f < LUNGE[0]:
        return PetFrame.TRAIN2, float(JUMP_BACK), 0.0
    if f < LUNGE[1]:
        k = (f - LUNGE[0]) / (LUNGE[1] - LUNGE[0])
        return PetFrame.TRAIN2, JUMP_BACK * (1 - k * k), 0.0
    return PetFrame.TRAIN2, 0.0, 0.0


def opened(f, lively):
    """How open the portrait is, 0 to 1, *f* steps in."""
    if f < OPEN[0] or f >= CLOSE[1]:
        return 0.0
    if not lively:
        return 1.0
    if f < OPEN[1]:
        return 1 - (1 - (f - OPEN[0] + 1) / (OPEN[1] - OPEN[0] + 1)) ** 2
    if f < CLOSE[0]:
        return 1.0
    return 1 - (f - CLOSE[0]) / (CLOSE[1] - CLOSE[0])


def places(side, count, screen, width):
    """The left edge of each of *count* portraits *width* px wide on *side*'s
    half of a *screen* px wide screen: a lone one in the middle of it, more
    spread evenly over it, one on the other."""
    half = screen // 2
    left = half if side == "team1" else 0
    if count <= 1:
        return [left + (half - width) // 2]
    room = max(0, half - width)
    return [left + room * n // (count - 1) for n in range(count)]


class CardCutIn:
    def __init__(self, encounter, show):
        self.encounter, self.show = encounter, show
        self._pictures = {}

    def _playing(self, side):
        """[(index, steps in, portrait)] of the side's specials under way."""
        out = []
        for index, entity in enumerate(self.show._team(side)):
            state = self.show.special_prep(side, index)
            if state is not None and state[1] == "portrait":
                out.append((index, state[0], self.encounter._special_sprite(entity)))
        return out

    def _picture(self, portrait):
        """*portrait* at the screen's whole multiple, opaque."""
        k = max(1, int(runtime_globals.UI_SCALE))
        entry = self._pictures.get(id(portrait))
        if entry is None or entry[0] is not portrait or entry[1] != k:
            size = (CARD_SPLASH[0] * k, CARD_SPLASH[1] * k)
            picture = pygame.Surface(size).convert()
            picture.blit(pygame.transform.scale(portrait, size), (0, 0))
            if len(self._pictures) > 16:
                self._pictures.clear()
            entry = self._pictures[id(portrait)] = (portrait, k, picture)
        return entry[2]

    def draw_under(self, surface):
        """Behind the Digimon: the heartbeat (Flashy Effects on)."""
        if not self.show.on():
            return
        for side in ("team2", "team1"):
            for index, f, _ in self._playing(side):
                if TRACE[0] <= f < CLOSE[1]:
                    self._trace(surface, side, index, f)

    def _trace(self, surface, side, index, f):
        s = runtime_globals.UI_SCALE
        screen = runtime_globals.SCREEN_WIDTH
        middle = self.show._centre(side, index)[1]
        reach = screen * min(1.0, (f - TRACE[0]) / (TRACE[1] - TRACE[0]))
        # Gone the way it came while the portrait closes
        start = screen * max(0.0, (f - CLOSE[0]) / (CLOSE[1] - CLOSE[0]))
        points = [(0.0, middle)]
        x = 14 * s
        while x < screen:
            points += [(x + bx * s, middle - up * s) for bx, up in BEAT]
            x += BEAT_EVERY * s
        points.append((max(float(screen), points[-1][0] + 1), middle))
        shown = []
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            lo, hi = max(ax, start), min(bx, reach)
            if lo >= hi:
                continue
            slope = (by - ay) / (bx - ax)
            if not shown:
                shown.append((lo, ay + (lo - ax) * slope))
            shown.append((hi, ay + (hi - ax) * slope))
        if len(shown) < 2:
            return
        if side == "team1":
            shown = [(screen - x, y) for x, y in shown]
        d = max(1, int(s))
        colors = COLORS[side]
        pygame.draw.lines(surface, colors["dark"], False, shown, 5 * d)
        pygame.draw.lines(surface, colors["line"], False, shown, 2 * d)

    def draw(self, surface):
        """Over the Digimon, under the shots and the bars: the portraits."""
        lively = self.show.on()
        for side in ("team2", "team1"):
            for index, f, portrait in self._playing(side):
                k = opened(f, lively)
                if k <= 0:
                    continue
                picture = self._picture(portrait)
                # Its place in the hand is its place in the party: another's
                # special starting or ending never moves it
                spot = places(side, len(self.show._team(side)), runtime_globals.SCREEN_WIDTH,
                              picture.get_width())[index]
                self._portrait(surface, side, index, f, picture, spot, k, lively)

    def _portrait(self, surface, side, index, f, picture, x, k, lively):
        w, h = picture.get_size()
        middle = runtime_globals.SCREEN_HEIGHT // 2
        half = max(1, int(h // 2 * k))
        d = max(1, int(runtime_globals.UI_SCALE))
        colors = COLORS[side]
        if lively:
            moment = ("card", side, index, self.encounter.battle_player.turns[index])
            if f >= OPEN[1] and moment not in self.show._landed:
                self.show._landed.add(moment)
                self.show.fx.shake(2, 6)
                self.show.fx.sparkle(x + w // 2, middle + h // 2, 8, colors["line"])
            span = 2 * half
            for n, (off, length, late) in enumerate(RISERS):
                run = ((self.show.fx.tick * RISER_SPEED + late) * d) % (span + length * d)
                top = middle + half - run
                bottom = min(middle + half, top + length * d)
                top = max(middle - half, top)
                if bottom > top:
                    tone = colors["rim"] if n % 2 else colors["line"]
                    surface.fill(tone, (x - (off + 1) * d, top, d, bottom - top))
                    surface.fill(tone, (x + w + off * d, top, d, bottom - top))
        surface.fill(colors["dark"], (x - 2 * d, middle - half - 2 * d, w + 4 * d, 2 * half + 4 * d))
        surface.fill(colors["line"] if lively else colors["rim"],
                     (x - d, middle - half - d, w + 2 * d, 2 * half + 2 * d))
        surface.blit(picture, (x, middle - half), (0, h // 2 - half, w, 2 * half))
