# -*- coding: utf-8 -*-
"""XWM's DigiXros (ui.evolution.xros_mini through the evolution cutscene's
kind "digixros"; owner, 2026-12-01: "a different xros evolution animation for
the XWM module ... inspired on the implemented animation", the DMXW's
DEVICE), on real XWM routes:

* the devices' beats and sounds: enter and start together 1.1 s
  (xros_start), a material 0.4 s with a blip, the leader 0.5 s, the X 1.2 s
  (xros_animation), the reveal 5.4 s (xros_evolution), the exit
* several materials: each on its own beat, standing on the right
* Flashy Effects off: one material at a time, the leader alone, the X alone,
  no blocks; on: the materials stay, the screen breaks up in blocks
* the X: the DMXW's frames by the Mini's version, their ground keyed out;
  without the DMXW one drawn in the same two strokes
* the version's emblem; the curtains under a quarter of the screen
* the skip: to the reveal (the X's sound unplayed), then the end, through
  the scene's A
* flash safety on every case (test_flash_safety.py's rule)
* nothing drawn a frame has per-pixel alpha; 480 is the 240 picture doubled

The release (kind "release", 2026-12-03) has its own: test_xwm_release.py.
"""
import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
MODULES = os.path.join(REPO_ROOT, "modules")

from test_xros_animation import MOST, changes, luminance, worst_second  # noqa: E402

#: (leader, form, material beaten, more materials): real XWM routes, one a
#: version; the last adds the demo's two (a look at several)
ONE = ("Shoutmon", "Shoutmon X2", "Ballistamon", ())
GREYMON = ("Greymon (2010 Anime Version)", "MetalGreymon (2010 Anime Version)", "MailBirdramon", ())
LUCEMON = ("Lucemon: Satan Mode", "Hagurumon", "Monimon", ())      # the tutorial video's own
SEVERAL = ("Shoutmon", "Shoutmon X4", "Dorulumon", ("Ballistamon", "Starmon"))
CASES = {"one": ONE, "Greymon": GREYMON, "Lucemon": LUCEMON, "several": SEVERAL}


def has(*names):
    return all(os.path.exists(os.path.join(MODULES, n, "module.json")) for n in names)


@unittest.skipUnless(has("XWM", "DMXW"), "modules/ is gitignored")
class XwmXros(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg
        self.gg.configuration.flashy_animations = True

    def tearDown(self):
        self.gg.configuration.flashy_animations = True
        self.gg.configuration.sprite_resolution_preference = 0
        self.rg.evolution_shows = []

    # ------------------------------------------------------------ helpers
    def show(self, leader, to, material, more=(), kind="digixros"):
        """The show the game builds for the record (the material its partner)."""
        from ui.evolution.shows import build, pet_frames
        from utils import evolution_shows
        module = self.rg.game_modules["XWM"]
        partner = {"name": material, "module": "XWM", "stage": 0} if material else None
        show = build(evolution_shows.record(kind, "XWM", leader, to, 4, partner=partner))
        show.materials = [(name, pet_frames(module, name)) for name in more]
        return show

    def cut(self, case=ONE, snapshot=None):
        from ui.evolution.cutscene import EvolutionCutscene
        return EvolutionCutscene(self.show(*case), snapshot)

    @staticmethod
    def at(cut, seconds, size=(240, 240)):
        """What the show draws *seconds* in: {(what, detail)} (the curtains'
        and the wipes' details left out)."""
        import pygame
        cut.t = cut.clock = seconds
        cut.draw(pygame.Surface(size))
        return {(what, None if what in ("curtains", "enter", "exit") else detail)
                for what, detail in cut.mini.shown}

    @staticmethod
    def kinds(shown):
        return sorted(what for what, _d in shown)

    # ------------------------------------------------------------ the beats
    def test_the_devices_beats_and_sounds(self):
        cut = self.cut()
        self.assertEqual([b for b, _l in cut.board.beats],
                         ["enter", "start", "arrive", "leader", "xslash", "name", "exit"])
        s, L = cut.starts, cut.lengths
        self.assertAlmostEqual(s["arrive"], 1.1, msg="enter and start: xros_start's 1.1 s")
        for beat, length in (("arrive", 0.4), ("leader", 0.5), ("xslash", 1.2), ("name", 5.4)):
            self.assertAlmostEqual(L[beat], length, msg=beat)
        self.assertEqual(cut.cues, [(0.0, "xros_start"), (s["arrive"], "menu"), (s["xslash"], "xros_animation"),
                                    (s["name"], "xros_evolution")])
        self.assertEqual((cut.board.label, cut.board.music, cut.song), ("DigiXros", "", ""))
        self.assertNotIn("white", s, "no white-out")

    def test_several_materials_each_come_on_their_beat(self):
        cut = self.cut(SEVERAL)
        names = ["Dorulumon", "Ballistamon", "Starmon"]
        self.assertAlmostEqual(cut.lengths["arrive"], 3 * 0.4)
        self.assertEqual([t for t, sound in cut.cues if sound == "menu"],
                         [cut.starts["arrive"] + 0.4 * k for k in range(3)])
        for k in range(3):
            shown = self.at(cut, cut.starts["arrive"] + 0.4 * k + 0.3)
            self.assertEqual(sorted(d for what, d in shown if what == "material"), sorted(names[:k + 1]))
        panel = cut.mini.cell.panel
        self.assertEqual(cut.mini.spots, sorted(cut.mini.spots))
        self.assertTrue(all(panel.centerx < x < panel.right for x in cut.mini.spots), "on the right half")
        shown = self.at(cut, cut.starts["leader"] + 0.4)
        self.assertIn(("leader", "Shoutmon"), shown)
        self.assertEqual(len([1 for what, _d in shown if what == "material"]), 3, "they stay")

    def test_flashy_effects_on(self):
        import pygame
        snapshot = pygame.Surface((240, 240))
        snapshot.fill((40, 160, 40))
        cut = self.cut(ONE, snapshot)
        self.assertIn("enter", self.kinds(self.at(cut, 0.1)), "the screen breaks up in blocks")
        self.assertEqual(self.kinds(self.at(cut, 0.6)), [], "the emblem alone")
        self.assertEqual(self.at(cut, cut.starts["arrive"] + 0.3), {("material", "Ballistamon")})
        shown = self.at(cut, cut.starts["xslash"] + 0.3)
        self.assertEqual(self.kinds(shown), ["leader", "material", "x"], "the forms stay under the X")
        self.assertEqual(self.kinds(self.at(cut, cut.starts["xslash"] + 0.9)), ["x"])
        self.assertEqual(self.kinds(self.at(cut, cut.starts["name"] + 1.0)), ["curtains", "form", "name"])
        self.assertEqual(self.kinds(self.at(cut, cut.starts["name"] + 3.2)), ["form", "name"], "open after 3 s")
        self.assertIn("exit", self.kinds(self.at(cut, cut.starts["exit"] + 0.1)))

    def test_flashy_effects_off_is_the_plainest(self):
        import pygame
        self.gg.configuration.flashy_animations = False
        snapshot = pygame.Surface((240, 240))
        cut = self.cut(SEVERAL, snapshot)
        self.assertEqual(self.kinds(self.at(cut, 0.1)), [], "no blocks")
        for k, name in enumerate(["Dorulumon", "Ballistamon", "Starmon"]):
            self.assertEqual(self.at(cut, cut.starts["arrive"] + 0.4 * k + 0.2), {("material", name)},
                             "one material at a time")
        self.assertEqual(self.at(cut, cut.starts["leader"] + 0.2), {("leader", "Shoutmon")}, "the leader alone")
        for t in (0.1, 0.6, 1.1):
            self.assertEqual(self.kinds(self.at(cut, cut.starts["xslash"] + t)), ["x"], "the X alone")
        self.assertNotIn("exit", self.kinds(self.at(cut, cut.starts["exit"] + 0.2)))

    # ------------------------------------------------------------ the art
    def test_the_x_is_the_dmxws_by_version_or_drawn(self):
        import pygame
        from ui.evolution import xros_mini
        for case, version, colour in ((ONE, 1, (214, 0, 0)), (GREYMON, 2, None), (LUCEMON, 3, None)):
            cut = self.cut(case)
            with self.subTest(version=version):
                self.assertEqual(cut.mini.version, version)
                self.assertTrue(cut.mini.x_borrowed)
                self.assertEqual(len(cut.mini.x), 5)
                self.assertEqual(cut.mini.x[0].get_size(), (192, 96), "96 x 48 at 2x")
                ground = pygame.mask.from_threshold(cut.mini.x[0], cut.mini.x[0].get_colorkey()[:3], (1, 1, 1, 255))
                self.assertEqual(ground.count(), 192 * 96, "the first frame is all ground: keyed out")
                if colour:
                    self.assertEqual(cut.mini.x_colour, colour)
                self.assertIsNotNone(cut.mini.background, "the version's emblem")
                self.assertEqual(cut.mini.background.get_size(), (192, 192))
        with patch.object(xros_mini, "BORROW_X", "NO_SUCH_MODULE"):
            cut = self.cut(ONE)
        self.assertFalse(cut.mini.x_borrowed)
        self.assertEqual(len(cut.mini.x), 5)
        self.assertEqual(cut.mini.x_colour, xros_mini.DRAWN_X[1][0])
        key = cut.mini.x[4].get_colorkey()
        drawn = pygame.mask.from_threshold(cut.mini.x[4], key[:3], (1, 1, 1, 255))
        self.assertLess(drawn.count(), 192 * 96, "the last frame has both strokes")

    def test_the_curtains_stay_under_a_quarter_of_the_screen(self):
        for label, case in CASES.items():
            cut = self.cut(case)
            with self.subTest(label):
                self.assertLess(cut.mini.curtain.w * cut.mini.curtain.h, 240 * 240 / 4)
                self.assertTrue(cut.mini.cell.panel.contains(cut.mini.curtain))

    def test_an_hd_sprite_is_drawn_whole(self):
        self.gg.configuration.sprite_resolution_preference = 2
        cut = self.cut(ONE)
        for hero in [cut.mini.leader, cut.mini.new] + [d[cut.mini.fs] for d in cut.mini.material_heroes]:
            self.assertEqual(hero.size, (hero.grid[0] * hero.scale, hero.grid[1] * hero.scale), hero.name)
        self.assertIn(("form", "Shoutmon X2"), self.at(cut, cut.starts["name"] + 1.0))

    # ------------------------------------------------------------ the skip
    def test_a_press_skips_to_the_reveal_then_ends(self):
        from scenes.scene_evolution import SceneEvolution
        from ui.evolution import audio
        played = []
        self.rg.evolution_shows = [self.show(*ONE)]
        with patch.object(audio, "play", played.append):
            game = self.env.game("evolution", SceneEvolution)
            self.env.frames(game, 10)
            cut = game.scene.cutscene
            self.assertEqual(cut.kind, "digixros")
            self.env.press(game, "A")
            self.assertEqual(cut.beat()[0], "name")
            self.env.frames(game, 1)
            self.assertEqual(played, ["xros_start", "xros_evolution"], "the X's sound unplayed")
            self.env.press(game, "A")
            self.assertGreaterEqual(cut.t, cut.starts["exit"])
            for _ in range(60):
                if type(game.scene).__name__ != "SceneEvolution":
                    break
                self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")

    # ------------------------------------------------------------ safety and cost
    def test_flash_safety(self):
        """Every case, Flashy Effects on and off, the drawn X and an HD sprite,
        sixty pictures a second."""
        import pygame
        from ui.evolution import xros_mini
        runs = [(label, case, lively, False, 0) for label, case in CASES.items() for lively in (True, False)]
        runs += [("drawn X", ONE, True, True, 0), ("HD", ONE, True, False, 2)]
        for label, case, lively, drawn, hd in runs:
            self.gg.configuration.flashy_animations = lively
            self.gg.configuration.sprite_resolution_preference = hd
            snapshot = pygame.Surface((240, 240))
            snapshot.fill((30, 200, 60))
            with patch.object(xros_mini, "BORROW_X", "NO_SUCH_MODULE" if drawn else xros_mini.BORROW_X):
                cut = self.cut(case, snapshot)
            surface = pygame.Surface((240, 240))
            series = [[] for _ in range(16)]
            for f in range(int(cut.total * 60) + 1):
                cut.t = cut.clock = f / 60
                cut.draw(surface)
                small = pygame.transform.smoothscale(surface, (4, 4))
                for y in range(4):
                    for x in range(4):
                        series[y * 4 + x].append(luminance(small.get_at((x, y))))
            worst = max(worst_second(changes(s), 60) for s in series)
            with self.subTest(label, flashy=lively):
                self.assertLessEqual(worst, MOST)

    def test_nothing_drawn_a_frame_has_per_pixel_alpha(self):
        import pygame
        cut = self.cut(SEVERAL)
        mini = cut.mini
        heroes = [mini.leader, mini.new] + [h for d in mini.material_heroes for h in d.values()]
        for picture in [mini.base, mini.snapshot or mini.base] + list(mini.x) + [f for h in heroes for f in h.frames]:
            self.assertFalse(picture.get_flags() & pygame.SRCALPHA)
            self.assertIsNone(picture.get_alpha())
        for picture in list(mini.x) + [f for h in heroes for f in h.frames]:
            self.assertIsNotNone(picture.get_colorkey())
            self.assertTrue(picture.get_flags() & (pygame.RLEACCEL | pygame.RLEACCELOK))

    def test_it_is_drawn_at_1x_and_scaled_whole(self):
        import pygame
        cut = self.cut(ONE)
        a, b, c = pygame.Surface((240, 240)), pygame.Surface((480, 480)), pygame.Surface((320, 240))
        for surface in (a, b, c):
            cut.t = cut.clock = cut.starts["xslash"] + 0.3
            cut.draw(surface)
        same = pygame.mask.from_threshold(b, (0, 0, 0), (1, 1, 1, 255), pygame.transform.scale(a, (480, 480)), 1)
        self.assertEqual(same.count(), 480 * 480, "480: the 240 picture doubled")
        same = pygame.mask.from_threshold(c.subsurface((40, 0, 240, 240)), (0, 0, 0), (1, 1, 1, 255), a, 1)
        self.assertEqual(same.count(), 240 * 240, "320 x 240: in the middle")


if __name__ == "__main__":
    unittest.main()
