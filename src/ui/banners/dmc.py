"""
DMC: the banners of Classic Shuffle, the Digital Monster Color's trainings
(owner, 2026-11-11: "it has no motifs but we do want to add something in the
ready phase that signals which of the minigames we will play").

The device shows no READY and no result words in its trainings (the Digimon
is simply happy or angry afterwards), so the banners are ours: the base READY
and the two results the minigame has, WIN! and LOSE (only the max wins; owner,
2026-11-11: they were EXCELLENT and BAD), in the devices' standard READY! letters (ui.banners.dm20_oem.GLYPHS: the DMC
has no READY of its own; its own letters, Power, Pow and its digits, are on
the signal's screen).

READY carries the signal, which is all that differs between the five
trainings (``player.dmc_version``, set by ClassicShuffleTraining):

    over the band    what the attack will be thrown at, the device's own
                     colour sprite: the punching bag (Ver.2), the brick wall
                     (Ver.3), the rock (Ver.4), the tree (Ver.5); for Ver.1,
                     the guard its mirror image puts up
    under the band   the device's screen for the play on an LCD plate
                     (three pixels a dot): Power over its bar, Pow 5 over its
                     bar, Power over its percent, or the guard and the attack
                     on the screen's two halves

Both are there from the first beep; the small screen takes a step a beep (the
bar a quarter fuller, the percent up, the guard changing halves) and shows
the max on the last, GO. With Flashy Effects off it is still, at the max.
"""
import pygame

from ui.banners.dm20_oem import GLYPHS
from ui.components.minigame_banners import BAND_H, Banner
from ui.minigames import dmc_kit as kit

#: What stands over the band, by version (assets/minigames/dmc)
TARGETS = {1: "orb", 2: "bag", 3: "wall", 4: "rock", 5: "tree"}
#: Its foot this far above the band's top edge (1x)
TARGET_ABOVE = 8
#: The small screen: 32 x 16 dots, three pixels a dot as in the play, on a
#: plate; its top this far under the band's bottom edge (1x)
PLATE_DOT = 3
PLATE_PAD = 4
PLATE_W, PLATE_H = 32 * PLATE_DOT + 2 * PLATE_PAD, 16 * PLATE_DOT + 2 * PLATE_PAD
PLATE_UNDER = 8
GLASS, INK, CASE = (200, 208, 186), (22, 28, 30), (10, 12, 22)
KEY = (255, 0, 255)
#: The bar's ticks and the percent on each of the four beeps (the last the max)
BAR_STEPS = (0, 4, 7, 11, 14)
PERCENT_STEPS = (0, 30, 60, 90, 100)
#: Ver.1's guard (Database DMC misc/568, its ring and arrow in one ink) and
#: an attack, for the small screen
ORB = ("..####..", ".#....#.", "#..##..#", "#.####.#", "#..##..#", ".#.##.#.", "..####..", "...##...")
SHOT = (".####.", "######", "######", "######", "######", ".####.")


def screen_rows(version, step):
    """The device's 32 x 16 screen for *version*'s play at *step* (0-4), as
    [(rows, x, y)] in dots."""
    if version == 1:
        # The guard changes halves on each beep; on the last it is high and
        # the attack goes under it
        high = step % 2 == 0
        return [(ORB, 4, 0 if high else 8), (SHOT, 22, 9 if high else 1)]
    if version == 4:
        number = kit.number_rows("%d%%" % PERCENT_STEPS[step])
        return [(kit.POWER, 1, 0), (number, 32 - kit.rows_width(number), 9)]
    word = [(kit.POW, 1, 0), (kit.DIGITS["5"], 28, 0)] if version == 3 else [(kit.POWER, 1, 0)]
    frame = ["." * 32 for _ in range(7)]
    frame[0] = "." * 16 + "#" + "." * 15                 # the mark over its middle
    frame[1] = "." + "#" * 30 + "."
    frame[6] = "." + "#" * 30 + "."
    for j in (2, 3, 4, 5):
        frame[j] = "#" + "." * 30 + "#"
    ticks = "".join("#." if k < BAR_STEPS[step] else ".." for k in range(kit.TICKS))
    for j in (3, 4):
        frame[j] = "#." + ticks + ".#"
    return word + [(tuple(frame), 0, 9)]


class ReadyBanner(Banner):
    """READY! with the signal of the training picked (see the module
    docstring)."""

    def _plate(self, player, version, step):
        s = player.scale()
        key = ("dmc_plate", version, step, s)
        picture = player.cache.get(key)
        if picture is None:
            out = pygame.Surface((PLATE_W, PLATE_H))
            out.fill(KEY)
            out.fill(CASE, (1, 0, PLATE_W - 2, PLATE_H))
            out.fill(CASE, (0, 1, PLATE_W, PLATE_H - 2))
            out.fill(GLASS, (2, 1, PLATE_W - 4, PLATE_H - 2))
            out.fill(GLASS, (1, 2, PLATE_W - 2, PLATE_H - 4))
            shade = tuple((g * 5 + i) // 6 for g, i in zip(GLASS, INK))
            out.fill(tuple(min(255, g + 22) for g in GLASS), (2, 1, PLATE_W - 4, 1))
            out.fill(shade, (2, PLATE_H - 2, PLATE_W - 4, 1))
            for rows, x, y in screen_rows(version, step):
                kit.ink(out, rows, PLATE_PAD + x * PLATE_DOT, PLATE_PAD + y * PLATE_DOT, INK, PLATE_DOT)
            if s > 1:
                out = pygame.transform.scale(out, (PLATE_W * s, PLATE_H * s))
            out.set_colorkey(KEY, pygame.RLEACCEL)
            picture = out
            player.remember(key, picture)
        return picture

    def draw(self, player, surface, t):
        super().draw(player, surface, t)
        version = getattr(player, "dmc_version", None)
        if version not in TARGETS:
            return
        beats = player.beats
        if beats and t < beats[0]:
            return
        # A step a beep from the first; still (no beats): the last
        step = min(4, sum(1 for b in beats if t >= b)) if beats else 4
        s = player.scale()
        w, h = player.size()
        target = kit.art(TARGETS[version])
        foot = (h // 2 - BAND_H // 2 - TARGET_ABOVE) * s
        surface.blit(target, (w * s // 2 - target.get_width() // 2, foot - target.get_height()))
        plate = self._plate(player, version, step)
        surface.blit(plate, (w * s // 2 - plate.get_width() // 2, (h // 2 + BAND_H // 2 + PLATE_UNDER) * s))


SET = {
    "ready": ReadyBanner("READY!", (24, 148, 132), ((255, 255, 255), (216, 255, 244), (150, 236, 214)),
                         (4, 44, 44), glyphs=GLYPHS),
    # Only the max wins (owner, 2026-11-11: "replace the excellent with a
    # win/lose variation with a font like the used in the ready"): the two
    # results are WIN! and LOSE, in READY's letters. The training asks for
    # them by its grades' names (3 "excellent", 0 "bad").
    "bad": Banner("LOSE", (70, 80, 112), ((214, 220, 236), (168, 176, 198), (124, 132, 156)), (18, 20, 34),
                  slump=True, shine=False, glyphs=GLYPHS),
    "excellent": Banner("WIN!", (240, 56, 100), ((255, 255, 255), (255, 228, 238), (255, 176, 200)),
                        (78, 0, 32), sparkles=7, glyphs=GLYPHS),
}
