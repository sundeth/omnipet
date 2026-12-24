# -*- coding: utf-8 -*-
"""XWM's DigiXros release (ui.evolution.xros_mini.MiniRelease through the
evolution cutscene's kind "release"; owner, 2026-12-03: "yes fix it", a new
animation like the DigiXros, in play in the death cutscene's place), on real
XWM routes:

* the beats and sounds: enter and start 1.1 s (xros_start), the X 1.2 s
  (xros_animation), split 0.5 s, each material given back 0.4 s with a blip,
  the starter stepping back 0.5 s, its band 2.6 s (fail); none known, straight
  from the X to the starter
* several materials: each leaves on its own beat, the furthest right first
* Flashy Effects off: the form alone, the X alone, the starter alone on the
  left, one material at a time on the right, the starter alone in the middle;
  no blocks
* the DigiXros's bezel, emblem and X
* the skip: to the band (the X's sound unplayed), then the end, through the
  scene's A
* flash safety on every case, Flashy Effects on and off (test_flash_safety.py's
  rule)
* nothing drawn a frame has per-pixel alpha; 480 is the 240 picture doubled
* in play: an XWM form's death route plays it with the material given back,
  where the pet stands, the pet left ill; after a game away too (Android);
  another module's death route still plays the death
* the old storyboard (blinking 16-20 times a second) is gone everywhere
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
MODULES = os.path.join(REPO_ROOT, "modules")

from test_xros_animation import MOST, changes, luminance, worst_second  # noqa: E402

#: (DigiXros form, starter): real XWM death routes, one a version
X5 = ("Shoutmon X5", "Shoutmon")                                     # Sparrowmon given back
GREYMON = ("MetalGreymon (2010 Anime Version)", "Greymon (2010 Anime Version)")   # MailBirdramon
LUCEMON = ("Lucemon: Satan Mode", "SkullKnightmon")                  # Myotismon (no starter sprite yet)
GUILMON = ("Guilmon", "Shoutmon")             # the first rung: Pickmon or Chibickmon, none known
OWN = ("Shoutmon", "Shoutmon")                # the starter's own reset
CASES = {"X5": X5, "Greymon": GREYMON, "Lucemon": LUCEMON, "first rung": GUILMON, "starter's own": OWN}
#: The demo's look at several given back
MORE = ("Ballistamon", "Starmon")


def has(*names):
    return all(os.path.exists(os.path.join(MODULES, n, "module.json")) for n in names)


@unittest.skipUnless(has("XWM", "DMXW"), "modules/ is gitignored")
class XwmRelease(unittest.TestCase):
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
    def show(self, fused, starter, more=()):
        """The show the game builds for the release's record (the material
        the module records for the form, given back)."""
        from ui.evolution.shows import build, pet_frames
        from utils import evolution_shows
        partner = evolution_shows.release_partner("XWM", starter, fused)
        show = build(evolution_shows.record("release", "XWM", fused, starter, 3, partner=partner))
        show.materials = [(name, pet_frames(self.rg.game_modules["XWM"], name)) for name in more]
        return show

    def cut(self, case=X5, snapshot=None, more=()):
        from ui.evolution.cutscene import EvolutionCutscene
        return EvolutionCutscene(self.show(*case, more=more), snapshot)

    @staticmethod
    def at(cut, seconds, size=(240, 240)):
        """What the show draws *seconds* in: {(what, detail)} (the wipes'
        details left out)."""
        import pygame
        cut.t = cut.clock = seconds
        cut.draw(pygame.Surface(size))
        return {(what, None if what in ("enter", "exit") else detail) for what, detail in cut.mini.shown}

    @staticmethod
    def kinds(shown):
        return sorted(what for what, _d in shown)

    # ------------------------------------------------------------ the beats
    def test_the_beats_and_sounds(self):
        cut = self.cut()
        self.assertEqual(type(cut.mini).__name__, "MiniRelease")
        self.assertEqual([b for b, _l in cut.board.beats],
                         ["enter", "start", "xslash", "split", "leave", "back", "name", "exit"])
        s, L = cut.starts, cut.lengths
        self.assertAlmostEqual(s["xslash"], 1.1, msg="enter and start: xros_start's 1.1 s")
        for beat, length in (("xslash", 1.2), ("split", 0.5), ("leave", 0.4), ("back", 0.5), ("name", 2.6)):
            self.assertAlmostEqual(L[beat], length, msg=beat)
        self.assertEqual(cut.cues, [(0.0, "xros_start"), (s["xslash"], "xros_animation"), (s["leave"], "menu"),
                                    (s["name"], "fail")])
        self.assertEqual((cut.board.label, cut.board.music, cut.song), ("DigiXros Release", "", ""))
        self.assertNotIn("white", s, "no white-out")
        self.assertEqual([h.name for h in cut.mini.materials], ["Sparrowmon"], "the material the module records")

    def test_none_known_goes_from_the_x_to_the_starter(self):
        from utils.evolution_shows import xros_materials
        module = self.rg.game_modules["XWM"]
        self.assertEqual(xros_materials(module, "Shoutmon", "Guilmon"), [], "Pickmon or Chibickmon: not kept")
        self.assertEqual(xros_materials(module, "Shoutmon", "Shoutmon"), [])
        self.assertEqual(xros_materials(module, "Greymon (2010 Anime Version)", "MetalGreymon (2010 Anime Version)"),
                         ["MailBirdramon"])
        for case in (GUILMON, OWN):
            cut = self.cut(case)
            with self.subTest(case):
                self.assertEqual([b for b, _l in cut.board.beats], ["enter", "start", "xslash", "name", "exit"])
                self.assertEqual([sound for _t, sound in cut.cues], ["xros_start", "xros_animation", "fail"])
                self.assertEqual(self.at(cut, cut.starts["start"] + 0.3), {("fused", case[0])})
                self.assertEqual(self.at(cut, cut.starts["name"] + 0.1), {("starter", case[1])})

    def test_several_given_back_leave_the_furthest_first(self):
        cut = self.cut(X5, more=MORE)
        names = ["Sparrowmon", "Ballistamon", "Starmon"]
        self.assertAlmostEqual(cut.lengths["leave"], 3 * 0.4)
        self.assertEqual([t for t, sound in cut.cues if sound == "menu"],
                         [cut.starts["leave"] + 0.4 * k for k in range(3)])
        mini = cut.mini
        self.assertEqual(mini.spots, sorted(mini.spots))
        self.assertTrue(all(mini.cell.panel.centerx < x < mini.cell.panel.right for x in mini.spots))
        shown = self.at(cut, cut.starts["split"] + 0.4)
        self.assertEqual(sorted(d for what, d in shown if what == "material"), sorted(names), "all three apart")
        # The furthest right (the last) goes first; each is gone after its slide
        for k, gone in enumerate((["Starmon"], ["Starmon", "Ballistamon"], names)):
            shown = self.at(cut, cut.starts["leave"] + 0.4 * k + 0.3)
            left = sorted(d for what, d in shown if what == "material")
            self.assertEqual(left, sorted(set(names) - set(gone)), k)

    # ------------------------------------------------------------ Flashy Effects
    def test_flashy_effects_on(self):
        import pygame
        snapshot = pygame.Surface((240, 240))
        snapshot.fill((40, 160, 40))
        cut = self.cut(X5, snapshot)
        s = cut.starts
        self.assertIn("enter", self.kinds(self.at(cut, 0.1)), "the screen breaks up in blocks")
        self.assertEqual(self.at(cut, s["start"] + 0.3), {("fused", "Shoutmon X5")}, "the DigiXros form")
        self.assertEqual(self.kinds(self.at(cut, s["xslash"] + 0.3)), ["fused", "x"], "the form under the X")
        self.assertEqual(self.kinds(self.at(cut, s["xslash"] + 0.9)), ["x"])
        self.assertEqual(self.at(cut, s["split"] + 0.3), {("material", "Sparrowmon"), ("starter", "Shoutmon")},
                         "it comes apart")
        self.assertEqual(self.at(cut, s["leave"] + 0.3), {("starter", "Shoutmon")}, "the material has gone")
        self.assertEqual(self.at(cut, s["name"] + 1.0), {("starter", "Shoutmon"), ("name", "Shoutmon")})
        self.assertIn("exit", self.kinds(self.at(cut, s["exit"] + 0.1)))
        mini, panel = cut.mini, cut.mini.cell.panel
        self.assertLess(mini.leader_x, panel.centerx, "the starter comes out on the left")
        self.assertTrue(mini.facing.mirror, "facing the material it gives back")

    def test_flashy_effects_off_is_the_plainest(self):
        import pygame
        self.gg.configuration.flashy_animations = False
        cut = self.cut(X5, pygame.Surface((240, 240)), more=MORE)
        s = cut.starts
        self.assertEqual(self.kinds(self.at(cut, 0.1)), ["fused"], "no blocks")
        for t in (0.1, 0.6, 1.1):
            self.assertEqual(self.kinds(self.at(cut, s["xslash"] + t)), ["x"], "the X alone")
        self.assertEqual(self.at(cut, s["split"] + 0.2), {("starter", "Shoutmon")}, "the starter alone")
        for k, name in enumerate(["Starmon", "Ballistamon", "Sparrowmon"]):
            self.assertEqual(self.at(cut, s["leave"] + 0.4 * k + 0.2), {("material", name)},
                             "one material at a time")
        self.assertEqual(self.at(cut, s["back"] + 0.2), {("starter", "Shoutmon")}, "the starter alone")
        self.assertNotIn("exit", self.kinds(self.at(cut, s["exit"] + 0.2)))

    # ------------------------------------------------------------ the art
    def test_the_digixros_bezel_emblem_and_x(self):
        from ui.evolution import xros_mini
        from ui.evolution.cutscene import EvolutionCutscene
        from ui.evolution.shows import build
        from utils import evolution_shows
        for case, version in ((X5, 1), (GREYMON, 2), (LUCEMON, 3)):
            cut = self.cut(case)
            xros = EvolutionCutscene(build(evolution_shows.record("digixros", "XWM", case[1], case[0], 4)))
            with self.subTest(version=version):
                self.assertEqual(cut.mini.version, version)
                self.assertTrue(cut.mini.x_borrowed)
                self.assertEqual(len(cut.mini.x), 5)
                self.assertIsNotNone(cut.mini.background, "the version's emblem")
                self.assertEqual(cut.mini.base.get_view("2").raw, xros.mini.base.get_view("2").raw,
                                 "the DigiXros's own bezel and emblem")
        with patch.object(xros_mini, "BORROW_X", "NO_SUCH_MODULE"):
            cut = self.cut(X5)
        self.assertFalse(cut.mini.x_borrowed)
        self.assertEqual(cut.mini.x_colour, xros_mini.DRAWN_X[1][0])

    def test_an_hd_sprite_is_drawn_whole(self):
        self.gg.configuration.sprite_resolution_preference = 2
        cut = self.cut(X5)
        mini = cut.mini
        for hero in [mini.fused, mini.starter, mini.facing] + [d[mini.fs] for d in mini.material_heroes]:
            self.assertEqual(hero.size, (hero.grid[0] * hero.scale, hero.grid[1] * hero.scale), hero.name)
        self.assertIn(("starter", "Shoutmon"), self.at(cut, cut.starts["name"] + 1.0))

    # ------------------------------------------------------------ the skip
    def test_a_press_skips_to_the_band_then_ends(self):
        from scenes.scene_evolution import SceneEvolution
        from ui.evolution import audio
        played = []
        self.rg.evolution_shows = [self.show(*X5)]
        with patch.object(audio, "play", played.append):
            game = self.env.game("evolution", SceneEvolution)
            self.env.frames(game, 10)
            cut = game.scene.cutscene
            self.assertEqual(cut.kind, "release")
            self.env.press(game, "A")
            self.assertEqual(cut.beat()[0], "name")
            self.env.frames(game, 1)
            self.assertEqual(played, ["xros_start", "fail"], "the X's and the blip unplayed")
            self.env.press(game, "A")
            self.assertGreaterEqual(cut.t, cut.starts["exit"])
            for _ in range(60):
                if type(game.scene).__name__ != "SceneEvolution":
                    break
                self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")

    # ------------------------------------------------------------ safety and cost
    def test_flash_safety(self):
        """Every case, Flashy Effects on and off, several given back, the
        drawn X and an HD sprite, sixty pictures a second."""
        import pygame
        from ui.evolution import xros_mini
        runs = [(label, case, (), lively, False, 0) for label, case in CASES.items() for lively in (True, False)]
        runs += [("several", X5, MORE, lively, False, 0) for lively in (True, False)]
        runs += [("drawn X", X5, (), True, True, 0), ("HD", X5, (), True, False, 2)]
        for label, case, more, lively, drawn, hd in runs:
            self.gg.configuration.flashy_animations = lively
            self.gg.configuration.sprite_resolution_preference = hd
            snapshot = pygame.Surface((240, 240))
            snapshot.fill((30, 200, 60))
            with patch.object(xros_mini, "BORROW_X", "NO_SUCH_MODULE" if drawn else xros_mini.BORROW_X):
                cut = self.cut(case, snapshot, more=more)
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
        mini = self.cut(X5, more=MORE).mini
        heroes = [mini.fused, mini.starter, mini.facing] + [h for d in mini.material_heroes for h in d.values()]
        for picture in [mini.base] + list(mini.x) + [f for h in heroes for f in h.frames]:
            self.assertFalse(picture.get_flags() & pygame.SRCALPHA)
            self.assertIsNone(picture.get_alpha())
        for picture in list(mini.x) + [f for h in heroes for f in h.frames]:
            self.assertIsNotNone(picture.get_colorkey())
            self.assertTrue(picture.get_flags() & (pygame.RLEACCEL | pygame.RLEACCELOK))

    def test_it_is_drawn_at_1x_and_scaled_whole(self):
        import pygame
        cut = self.cut(X5)
        a, b, c = pygame.Surface((240, 240)), pygame.Surface((480, 480)), pygame.Surface((320, 240))
        for surface in (a, b, c):
            cut.t = cut.clock = cut.starts["split"] + 0.1
            cut.draw(surface)
        same = pygame.mask.from_threshold(b, (0, 0, 0), (1, 1, 1, 255), pygame.transform.scale(a, (480, 480)), 1)
        self.assertEqual(same.count(), 480 * 480, "480: the 240 picture doubled")
        same = pygame.mask.from_threshold(c.subsurface((40, 0, 240, 240)), (0, 0, 0), (1, 1, 1, 255), a, 1)
        self.assertEqual(same.count(), 240 * 240, "320 x 240: in the middle")

    # ------------------------------------------------------------ the old storyboard
    def test_the_old_blinking_storyboard_is_gone(self):
        from ui.evolution import cutscene
        from ui.evolution.demo import PLAYLIST
        for beat in ("xflash", "pop", "focus"):
            self.assertNotIn(beat, dict(cutscene.KIND_BEATS["release"]))
        for name in ("_draw_xflash", "_draw_split", "_draw_pop", "_x"):
            self.assertFalse(hasattr(cutscene.EvolutionCutscene, name), name)
        entry, = [e for e in PLAYLIST if e[0] == "release"]
        self.assertEqual(entry[:5], ("release", "XWM", "Shoutmon X5", "Shoutmon", "Sparrowmon"))


@unittest.skipUnless(has("XWM", "DMXW", "PENGZ"), "modules/ is gitignored")
class InPlay(unittest.TestCase):
    """A real XWM release (its death route) plays it in the death's place;
    everything else the revert does stays."""

    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg

    def tearDown(self):
        self.rg.evolution_shows = []

    def pet(self, module_name, name):
        from models.game_pet import GamePet
        data = dict(self.rg.game_modules[module_name].find_monster(name))
        data["module"] = module_name
        return GamePet(data)

    def test_a_release_plays_on_the_main_screen_in_the_deaths_place(self):
        from ui.evolution.shows import build
        other, pet = self.pet("XWM", "Shoutmon"), self.pet("XWM", "Shoutmon X5")
        self.gg.pet_list[:] = [other, pet]
        game = self.env.game("game")
        self.env.frames(game, 2)
        pet.sick = 1
        pet._die()                                   # its death route takes it instead
        self.assertEqual((pet.name, pet.state != "dead"), ("Shoutmon", True))
        self.assertEqual(pet.sick, 1, "the release leaves it ill (death_route_keeps_ailments)")
        self.assertEqual(self.gg.pet_list.index(pet), 1, "it keeps its party slot")
        record, = self.rg.evolution_shows
        self.assertEqual((record["kind"], record["style"], record["from"], record["to"], record["pet"]),
                         ("release", "", "Shoutmon X5", "Shoutmon", 1))
        self.assertEqual(record["partner"]["name"], "Sparrowmon", "the material given back")
        self.assertEqual(build(record).pet_index, 1)
        self.env.frames(game, 1)
        cutscene = game.scene.cutscene
        self.assertEqual((cutscene.kind, cutscene.board.label, cutscene.board.style),
                         ("release", "DigiXros Release", ""))
        self.assertEqual(type(cutscene.mini).__name__, "MiniRelease")
        self.assertEqual(cutscene.prelude_end, 0.0, "no death prelude")
        del self.env.sounds[:]
        for _ in range(1500):
            if type(game.scene).__name__ != "SceneEvolution":
                break
            self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        self.assertEqual([s for s in self.env.sounds if s.startswith("xros") or s in ("menu", "fail", "death")],
                         ["xros_start", "xros_animation", "menu", "fail"], "no death sound")
        self.assertEqual(self.env.error_logs(), [])

    def test_after_a_game_away_too(self):
        from services.android_progress import away_evolutions
        pet = self.pet("XWM", "Shoutmon")
        pet.android_id = "p1"
        pet.evolution_history = ["Shoutmon", "Shoutmon X5"]
        self.gg.pet_list[:] = [pet]
        record, = away_evolutions(SimpleNamespace(effects=[]), {"p1": ("Shoutmon X5", 1)}, [pet])
        self.assertEqual((record["kind"], record["style"], record["partner"]["name"], record["pet"]),
                         ("release", "", "Sparrowmon", 0))

    def test_another_modules_death_route_still_plays_the_death(self):
        from utils import evolution_shows
        pet = self.pet("PENGZ", "Metal Greymon: G-Erosion Mode")
        self.gg.pet_list[:] = [pet]
        route = next(e for e in pet.evolve if e.get("at_death"))
        self.assertTrue(evolution_shows.evolve(pet, route["to"], pet.version, route=route))
        record, = self.rg.evolution_shows
        self.assertEqual((record["kind"], record["style"], record["pet"], record["partner"]),
                         ("evolution", "death", 0, None))


if __name__ == "__main__":
    unittest.main()
