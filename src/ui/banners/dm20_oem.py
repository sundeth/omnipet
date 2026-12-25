"""
DM20_OEM: the banners of the Ver.20th's own minigames (the Dummy, Tag Training
and Head to Head). The device shows no words in them ("no text, no sprites
besides the alert and hit animation"), so the banners are ours, in the Dummy
bar's colours (ui.minigames.dummy_charge): READY in the bar's blue, BAD in its
cold blue-grey, GOOD yellow, GREAT orange, EXCELLENT the MAX red.

Their letters are the devices' standard READY! (owner, 2026-11-10: "ready
phase using the correct font"; utilities/DM20/originals/minigames/ready.png,
the same dots as the Digimon X's READY!): R, E, A, D, Y and ! read off it dot
for dot, the letters the results need (B, G, O, T, X, C, L, N) drawn by us in
the same hand (two dots of stem on the left, seven rows).

READY carries the device's one picture for this moment, its alert mark, over
the band: it comes on at the very last beep, GO (owner, 2026-11-11: "show the
alert sprite only at the very last beep"; it is there in the still READY of
Flashy Effects off).
"""
import pygame

from ui.components.minigame_banners import BAND_H, Banner

#: The devices' standard READY! (30 x 7 dots), and the same hand for the rest
GLYPHS = {
    "R": ("####.", "##..#", "##..#", "####.", "##..#", "##..#", "##..#"),
    "E": ("####", "##..", "##..", "####", "##..", "##..", "####"),
    "A": (".###.", "##..#", "##..#", "#####", "##..#", "##..#", "##..#"),
    "D": ("###..", "##.#.", "##..#", "##..#", "##..#", "##.#.", "###.."),
    "Y": ("#...#", "#...#", "##..#", ".###.", "..#..", "..#..", "..#.."),
    "!": ("#", "#", "#", "#", "#", ".", "#"),
    "B": ("####.", "##..#", "##..#", "####.", "##..#", "##..#", "####."),
    "G": (".###.", "##..#", "##...", "##...", "##.##", "##..#", ".###."),
    "O": (".###.", "##..#", "##..#", "##..#", "##..#", "##..#", ".###."),
    "T": ("######", "..##..", "..##..", "..##..", "..##..", "..##..", "..##.."),
    "X": ("##.##", "##.##", ".###.", "..#..", ".###.", "##.##", "##.##"),
    "C": (".###.", "##..#", "##...", "##...", "##...", "##..#", ".###."),
    "L": ("##..", "##..", "##..", "##..", "##..", "##..", "####"),
    "N": ("##..#", "###.#", "###.#", "##.##", "##.##", "##..#", "##..#"),
    # For Classic Shuffle's WIN! and LOSE (ui.banners.dmc), ours in the same hand
    "W": ("##...##", "##...##", "##...##", "##.#.##", "##.#.##", "#######", ".##.##."),
    "I": ("##", "##", "##", "##", "##", "##", "##"),
    "S": (".####", "##...", "##...", ".###.", "....#", "....#", "####."),
}
ALERT_PATH = "assets/minigames/dm20/alert.png"
#: The alert's place: its middle this far above the band's top edge (1x)
ALERT_ABOVE = 20


class ReadyBanner(Banner):
    """READY! with the device's alert mark over the band from the last beep."""

    def _alert(self, player):
        s = player.scale()
        key = ("dm20_alert", s)
        picture = player.cache.get(key)
        if picture is None:
            from utils.asset_utils import image_load
            art = image_load(ALERT_PATH).convert_alpha()
            # Twice its size (a dot 6 px at 240): it is the screen's one picture
            art = pygame.transform.scale(art, (art.get_width() * 2 * s, art.get_height() * 2 * s))
            key_color = (255, 0, 255)
            picture = pygame.Surface(art.get_size())
            picture.fill(key_color)
            picture.blit(art, (0, 0))
            picture.set_colorkey(key_color, pygame.RLEACCEL)
            player.remember(key, picture)
        return picture

    def draw(self, player, surface, t):
        super().draw(player, surface, t)
        beats = player.beats
        # Only on the very last beep, GO (owner, 2026-11-11); it was on with
        # every beep. Still (Flashy Effects off, no beats): it is there.
        if beats and t < beats[-1]:
            return
        s = player.scale()
        w, h = player.size()
        picture = self._alert(player)
        y = (h // 2 - BAND_H // 2 - ALERT_ABOVE) * s - picture.get_height() // 2
        surface.blit(picture, (w * s // 2 - picture.get_width() // 2, y))


SET = {
    "ready": ReadyBanner("READY!", (36, 110, 240), ((255, 255, 255), (214, 238, 255), (150, 200, 255)),
                         (8, 16, 52), glyphs=GLYPHS),
    "bad": Banner("BAD", (70, 80, 112), ((214, 220, 236), (168, 176, 198), (124, 132, 156)), (18, 20, 34),
                  slump=True, shine=False, glyphs=GLYPHS),
    "good": Banner("GOOD", (236, 186, 40), ((255, 255, 255), (255, 248, 214), (255, 226, 140)), (92, 56, 0),
                   glyphs=GLYPHS),
    "great": Banner("GREAT!", (255, 132, 32), ((255, 255, 255), (255, 236, 212), (255, 196, 140)), (96, 30, 0),
                    sparkles=4, glyphs=GLYPHS),
    "excellent": Banner("EXCELLENT", (240, 56, 100), ((255, 255, 255), (255, 228, 238), (255, 176, 200)),
                        (78, 0, 32), sparkles=7, glyphs=GLYPHS),
}
