# -*- coding: utf-8 -*-
"""A Tamagotchi's evolution and hatching (ui.evolution.chi_evolution through
the evolution cutscene's kind "chi"; owner, 2026-12-21: "evolution we want a
custom scene with its own music"), on the Tamagotchi GEN1 (modules/TAMA):

* a `_chi` pet's form change and hatching are kind "chi", with where it
  stands in the party; a Digimon's evolution is untouched
* the show: the forms' own `_chi` drawings (idle, joy; the egg's wobble and
  burst), the module's stars, the new form's colour (none of its own: the
  default)
* the beats, the device's way (Flashy Effects off) and ours, the module's
  song with ours (modules/TAMA/music/chi_evolution.ogg), the device's tune
  without it, the egg's cracking at a hatching; the main screen live behind
  it to its end
* what each beat draws, the device's rows in the device's order, at 240 and
  480 (ChiEvolution480)
* the scene: a press skips to the new form, another ends it
* flash safety (test_flash_safety.py's rule) every way; no per-pixel alpha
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


def has(*names):
    return all(os.path.exists(os.path.join(MODULES, n, "module.json")) for n in names)


@unittest.skipUnless(has("TAMA", "DMC"), "modules/ is gitignored")
class ChiEvolution(unittest.TestCase):
    #: The game's screen (ChiEvolution480: the same at 480)
    RES = "240x240"

    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env(cls.RES)
        cls.size = (cls.env.w, cls.env.h)

    def setUp(self):
        self.env.reset()
        self.gg, self.rg = self.env.gg, self.env.rg
        self.rg.evolution_shows = []

    def tearDown(self):
        self.rg.evolution_shows = []

    # ------------------------------------------------------------ helpers
    def pet(self, name, module="TAMA"):
        from models.game_pet import GamePet
        return GamePet(dict(self.rg.game_modules[module].find_monster(name), module=module))

    def evolved(self, frm="Tamatchi", to="Mametchi"):
        """The record a Tamagotchi's change queued (*frm* "Tamagotchi GEN1 Egg": a
        hatching), with a Digimon before it in the party."""
        from utils import evolution_shows
        self.rg.evolution_shows = []
        agumon, tama = self.pet("Agumon", "DMC"), self.pet(frm)
        self.gg.pet_list = [agumon, tama]
        self.assertTrue(evolution_shows.evolve(tama, to, 1))
        self.assertEqual(len(self.rg.evolution_shows), 1)
        return self.rg.evolution_shows[0]

    def cut(self, lively=True, hatch=False, music=True):
        from scenes.scene_evolution import _with_world
        from ui import fx_settings
        from ui.evolution import audio
        from ui.evolution.cutscene import EvolutionCutscene
        from ui.evolution.shows import build
        record = self.evolved("Tamagotchi GEN1 Egg", "Babytchi") if hatch else self.evolved()
        show = build(record)
        with patch.object(fx_settings, "flashy", lambda: lively), \
                patch.object(audio, "evolution_music_on", lambda: music):
            return _with_world(EvolutionCutscene(show, seed=3))

    def at(self, cut, seconds, size=None):
        """What the show drew *seconds* in: {what: detail} (the last of each),
        on the game's screen unless *size*."""
        import pygame
        cut.t = cut.clock = seconds
        cut.draw(pygame.Surface(size or self.size))
        return dict(cut.mini.shown)

    @staticmethod
    def during(cut, beat, p):
        return cut.starts[beat] + cut.lengths[beat] * p

    # ------------------------------------------------------------ the hook
    def test_a_tamagotchi_s_change_is_its_own(self):
        record = self.evolved()
        self.assertEqual((record["kind"], record["module"], record["from"], record["to"]),
                         ("evolution", "TAMA", "Tamatchi", "Mametchi"))
        self.assertEqual(record["pet"], 1, "where it stands in the party")
        from ui.evolution.shows import build
        show = build(record)
        self.assertEqual((show.kind, show.style, show.pet_index), ("chi", "", 1))
        egg = build(self.evolved("Tamagotchi GEN1 Egg", "Babytchi"))
        self.assertEqual((egg.kind, egg.style), ("chi", "hatch"))

    def test_a_digimon_s_evolution_is_untouched(self):
        from ui.evolution.shows import build
        from utils import evolution_shows
        agumon = self.pet("Agumon", "DMC")
        self.gg.pet_list = [agumon]
        self.assertTrue(evolution_shows.evolve(agumon, "Greymon", 1))
        record = self.rg.evolution_shows[0]
        self.assertNotIn("pet", record)
        self.assertEqual(build(record).kind, "evolution")

    def test_the_show_is_the_module_s_art(self):
        from ui.evolution.shows import build
        show = build(self.evolved())
        art = show.chi
        self.assertEqual((len(art["old"]), len(art["new"]), len(art["joy"])), (2, 2, 2))
        self.assertEqual(len(art["stars"]), 2, "props.json ending: twinkle 1, 2")
        self.assertIsNone(art["burst"])
        self.assertEqual(art["dot"], self.gg.pet_list[1].sprite_format == "Dot", "the format it is drawn in")
        self.assertIsNotNone(art["colour"], "Mametchi's Color set has a colour")
        egg = build(self.evolved("Tamagotchi GEN1 Egg", "Babytchi")).chi
        self.assertEqual(len(egg["old"]), 2, "the egg's wobble")
        self.assertIsNotNone(egg["burst"], "its burst, frame 5")
        self.assertIsNone(egg["colour"], "Babytchi is black: the default colour")

    def test_the_module_names_its_song(self):
        from ui.evolution import audio
        module = self.rg.game_modules["TAMA"]
        self.assertEqual(module.evolution_music, "chi_evolution")
        self.assertTrue(audio.song("chi_evolution", module), "modules/TAMA/music/chi_evolution.ogg")

    # ------------------------------------------------------------ the storyboards
    def test_the_beats_the_song_and_the_tunes(self):
        evolution = ["call", "close", "dark", "again", "close2", "dark2", "name", "exit"]
        hatching = ["wobble", "burst", "name", "exit"]
        cases = (
            # lively, hatch, music on: song, cues
            (True, False, True, "chi_evolution", []),
            (False, False, True, "", [(0.0, "chi_evolution")]),
            (True, False, False, "", [(0.0, "chi_evolution")]),
            (True, True, True, "", [(0.16, "chi_hatch")]),
            (False, True, True, "", [(0.16, "chi_hatch")]),
        )
        for lively, hatch, music, song, cues in cases:
            with self.subTest(lively=lively, hatch=hatch, music=music):
                cut = self.cut(lively, hatch, music)
                self.assertEqual([b for b, _l in cut.board.beats], hatching if hatch else evolution)
                self.assertEqual(cut.board.label, "Hatched" if hatch else "Evolution")
                self.assertEqual(cut.song, song)
                self.assertEqual(cut.cues, cues)
                self.assertEqual(cut.prelude_end, cut.total, "the main screen to its end")
                self.assertEqual(type(cut.world).__name__, "MainScreen")
                self.assertNotIn(self.gg.pet_list[1], cut.world.pets, "the pet that changes is the show's")
        from models.game_sound import GameSound
        labels = {label: number for number, label in GameSound("assets/dmc_sounds").sound_labels.items()}
        for name, number in (("chi_evolution", 81), ("chi_hatch", 82)):
            self.assertEqual(labels.get(name), number)
            self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "assets", "dmc_sounds", "%d.wav" % number)))

    def test_the_device_s_timing(self):
        """Read off the running GEN1: the new form 9.45 s after its tune
        starts; the egg's burst 3 s into the wobble."""
        cut = self.cut(False)
        self.assertAlmostEqual(cut.starts["close"], 0.35, places=2)
        self.assertAlmostEqual(cut.starts["again"], 3.55, places=2)
        self.assertAlmostEqual(cut.starts["name"], 9.45, places=2)
        egg = self.cut(False, hatch=True)
        self.assertAlmostEqual(egg.starts["burst"], 3.01, places=2)
        self.assertAlmostEqual(egg.starts["name"], 5.08, places=2)

    def test_the_rows_close_in_the_device_s_order(self):
        """The GEN1's frames: rows 1, 5, 9, 13 half first; at its fifth step
        those solid and the rest half; at its seventh only 2, 6, 10, 14 half."""
        from ui.evolution.chi_evolution import levels
        self.assertEqual(levels(0), {1: 1, 3: 0, 0: 0, 2: 0})
        self.assertEqual(levels(3), {1: 1, 3: 1, 0: 1, 2: 1})
        self.assertEqual(levels(4), {1: 2, 3: 1, 0: 1, 2: 1})
        self.assertEqual(levels(6), {1: 2, 3: 2, 0: 2, 2: 1})
        self.assertEqual(set(levels(7).values()), {2}, "dark")

    # ------------------------------------------------------------ the drawing
    def test_the_device_s_way_beat_by_beat(self):
        cut = self.cut(False)
        d = self.during
        self.assertIn("old", self.at(cut, d(cut, "call", 0.5)))
        steps = [self.at(cut, d(cut, "close", p))["rows"] for p in (0.05, 0.5, 0.97)]
        self.assertEqual(steps, [0, 3, 6])
        for beat in ("dark", "dark2"):
            shown = self.at(cut, d(cut, beat, 0.5))
            self.assertEqual(shown, {"ink": True})
        again = self.at(cut, d(cut, "again", 0.5))
        self.assertIn("old", again)
        self.assertNotIn("rows", again)
        self.assertEqual(self.at(cut, d(cut, "close2", 0.97))["rows"], 6)
        for beat in ("name", "exit"):
            shown = self.at(cut, d(cut, beat, 0.5))
            self.assertIn("new", shown)
            self.assertNotIn("old", shown)
            self.assertNotIn("plate", shown)
            self.assertNotIn("stars", shown)

    def test_flashy_beat_by_beat(self):
        cut = self.cut(True)
        d = self.during
        call = [self.at(cut, d(cut, "call", p)) for p in (0.1, 0.99)]
        self.assertLess(call[0]["glow"], call[1]["glow"], "the glow comes up")
        shut = [self.at(cut, d(cut, "close", p))["blinds"] for p in (0.3, 0.97)]
        self.assertLess(shut[0], shut[1])
        dark = self.at(cut, d(cut, "dark", 0.5))
        self.assertEqual((dark["blinds"], dark["stars"]), (16, 1))
        self.assertNotIn("old", dark)
        again = [self.at(cut, d(cut, "again", p)) for p in (0.02, 0.9)]
        self.assertGreater(again[0]["blinds"], 0)
        self.assertEqual(again[1]["blinds"], 0, "open")
        self.assertEqual(again[1]["stars"], 4)
        self.assertIn("old", again[1])
        self.assertEqual(self.at(cut, d(cut, "dark2", 0.5))["stars"], 3)
        name = [self.at(cut, d(cut, "name", p)) for p in (0.02, 0.6)]
        self.assertGreater(name[0]["blinds"], 0)
        self.assertEqual(name[1]["blinds"], 0)
        self.assertIn("joy", name[1])
        self.assertEqual(name[1]["plate"], 1.0)
        mini = cut.mini
        self.assertLessEqual(mini.plate_pos[1] + mini.plate.get_height(), mini._spot.top, "above the pet")
        self.assertGreaterEqual(mini.plate_pos[1], 0)
        leaving = self.at(cut, d(cut, "exit", 0.6))
        self.assertLess(leaving["plate"], 1.0)
        self.assertIn("new", leaving)
        self.assertEqual(self.at(cut, cut.total)["plate"], 0.0)

    def test_the_hatching_both_ways(self):
        for lively in (True, False):
            with self.subTest(lively=lively):
                cut = self.cut(lively, hatch=True)
                eggs = [self.at(cut, t)["egg"] for t in (0.1, 1.0, 1.6, 1.9, 2.2, 2.7)]
                self.assertEqual(eggs, [0, 1, 0, 1, 0, 1], "the device's wobble")
                self.assertIn("burst", self.at(cut, self.during(cut, "burst", 0.5)))
                name = self.at(cut, self.during(cut, "name", 0.8))
                self.assertIn("joy" if lively else "new", name)
                self.assertEqual("plate" in name, lively)

    def test_the_pets_beside_it_keep_clear_of_the_stars(self):
        for lively in (True, False):
            with self.subTest(lively=lively):
                cut = self.cut(lively)
                self.at(cut, self.during(cut, "again", 0.9))
                world, mini = cut.world, cut.mini
                if not lively:
                    self.assertEqual(world.room, (0, 0))
                    continue
                sw = mini.stars[0].get_width()
                self.assertEqual(world.room, (sw, sw))
                pw = self.env.rg.PET_WIDTH
                nearest = world._aside(self.size[0] // 2 - pw // 2 - 1) + pw
                self.assertLessEqual(nearest, min(x for x, _y in mini.round_pet) + 1, "left of the stars")

    def test_without_the_main_screen(self):
        """The game's last frame stands in, else a plain room."""
        import pygame
        cut = self.cut(True)
        cut.world = None
        self.at(cut, self.during(cut, "again", 0.5))
        cut = self.cut(False)
        cut.world, cut.snapshot = None, pygame.Surface((120, 120))
        self.at(cut, self.during(cut, "close", 0.5))

    # ------------------------------------------------------------ the scene
    def test_a_press_skips_to_the_new_form_then_ends(self):
        from scenes.scene_evolution import SceneEvolution
        from ui import fx_settings
        from ui.evolution import audio
        played = []
        self.evolved()
        with patch.object(audio, "play", played.append), patch.object(fx_settings, "flashy", lambda: False):
            game = self.env.game("evolution", SceneEvolution)
            self.env.frames(game, 10)
            cut = game.scene.cutscene
            self.assertEqual(cut.kind, "chi")
            self.assertEqual(played, ["chi_evolution"])
            self.env.press(game, "A")
            self.assertEqual(cut.beat()[0], "name")
            self.env.press(game, "A")
            self.assertGreaterEqual(cut.t, cut.starts["exit"])
            for _ in range(90):
                if type(game.scene).__name__ != "SceneEvolution":
                    break
                self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        self.assertEqual(self.gg.pet_list[1].name, "Mametchi")

    def test_it_plays_to_the_end(self):
        from scenes.scene_evolution import SceneEvolution
        from ui import fx_settings
        for lively in (True, False):
            for hatch in (False, True):
                with self.subTest(lively=lively, hatch=hatch):
                    self.env.reset()
                    self.rg.evolution_shows = []
                    if hatch:
                        self.evolved("Tamagotchi GEN1 Egg", "Babytchi")
                    else:
                        self.evolved()
                    with patch.object(fx_settings, "flashy", lambda: lively):
                        game = self.env.game("evolution", SceneEvolution)
                        cut = game.scene.cutscene
                        for _ in range(int(cut.total * 30) + 40):
                            if type(game.scene).__name__ != "SceneEvolution":
                                break
                            self.env.frames(game, 1)
                    self.assertTrue(cut.finished)
                    self.assertEqual(type(game.scene).__name__, "SceneMainGame")

    # ------------------------------------------------------------ safety and cost
    def test_flash_safety(self):
        import pygame
        for lively in (True, False):
            for hatch in (False, True):
                cut = self.cut(lively, hatch)
                surface = pygame.Surface(self.size)
                series = [[] for _ in range(16)]
                for f in range(int(cut.total * 60) + 1):
                    cut.t = cut.clock = f / 60
                    cut.draw(surface)
                    small = pygame.transform.smoothscale(surface, (4, 4))
                    for y in range(4):
                        for x in range(4):
                            series[y * 4 + x].append(luminance(small.get_at((x, y))))
                worst = max(worst_second(changes(s), 60) for s in series)
                with self.subTest(lively=lively, hatch=hatch):
                    self.assertLessEqual(worst, MOST)

    def test_no_per_pixel_alpha(self):
        for hatch in (False, True):
            cut = self.cut(True, hatch)
            for beat in cut.starts:
                self.at(cut, self.during(cut, beat, 0.5))
            mini = cut.mini
            pictures = mini.old + mini.new + mini.joy + mini.stars + list(mini._glows.values())
            if mini.burst is not None:
                pictures.append(mini.burst)
            # (a fade sets a picture's own alpha, never an alpha channel)
            for picture in pictures + [mini.plate]:
                self.assertEqual(picture.get_masks()[3], 0, "no alpha channel")
            for picture in pictures:
                self.assertIsNotNone(picture.get_colorkey())


class ChiEvolution480(ChiEvolution):
    """The same on a 480 screen."""
    RES = "480x480"


if __name__ == "__main__":
    unittest.main()
