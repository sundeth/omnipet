# -*- coding: utf-8 -*-
"""A Tamagotchi's death, its farewell (ui.evolution.chi_farewell through the
evolution cutscene's kind "farewell"; owner, 2026-12-21: "ok a custom
animation for death, I want to see the mockup", then "mockup is a go"), on
the Tamagotchi GEN1 (modules/TAMA):

* a `_chi` pet that dies queues its farewell instead of the death sound; a
  Digimon's death is untouched
* the show: the pet's own two sick drawings, its angel (overrides "dead"),
  its skull (overrides "sick"), the module's stars (props.json "ending"),
  its age and its weight
* the beats with Flashy Effects (omen, night, rise, name, exit) and without
  (the device's: omen, name, exit); the device's tone and no music; the main
  screen live behind it to its end
* what each beat draws, at 240 and 480 (ChiFarewell480)
* the scene: a press skips to the plate, another ends it, back to the game
  with the grave
* flash safety (test_flash_safety.py's rule) both ways; no per-pixel alpha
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
class ChiFarewell(unittest.TestCase):
    #: The game's screen (ChiFarewell480: the same at 480)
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
    def pets(self):
        """A Digimon and a Tamatchi (age 7, 23 oz) in the party."""
        from models.game_pet import GamePet
        agumon = GamePet(dict(self.rg.game_modules["DMC"].find_monster("Agumon"), module="DMC"))
        tama = GamePet(dict(self.rg.game_modules["TAMA"].find_monster("Tamatchi"), module="TAMA"))
        tama.age, tama.weight = 7, 23
        self.gg.pet_list = [agumon, tama]
        return agumon, tama

    def died(self):
        """The record the Tamatchi's death queued (no sound played)."""
        self.rg.evolution_shows = []
        _agumon, tama = self.pets()
        with patch.object(self.rg.game_sound, "play") as play:
            tama._die()
        play.assert_not_called()
        self.assertEqual(len(self.rg.evolution_shows), 1)
        return self.rg.evolution_shows[0]

    def cut(self, lively=True):
        from scenes.scene_evolution import _with_world
        from ui import fx_settings
        from ui.evolution.cutscene import EvolutionCutscene
        from ui.evolution.shows import build
        show = build(self.died())
        with patch.object(fx_settings, "flashy", lambda: lively):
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
    def test_a_tamagotchi_s_death_is_its_farewell(self):
        record = self.died()
        self.assertEqual((record["kind"], record["module"], record["from"]), ("farewell", "TAMA", "Tamatchi"))
        self.assertEqual((record["pet"], record["age"], record["weight"]), (1, 7, 23))
        tama = self.gg.pet_list[1]
        self.assertEqual(tama.state, "dead", "the grave on the main screen")

    def test_a_digimon_s_death_is_untouched(self):
        agumon, _tama = self.pets()
        with patch.object(self.rg.game_sound, "play") as play:
            agumon._die()
        self.assertEqual(self.rg.evolution_shows, [])
        play.assert_called_once()
        self.assertIn(play.call_args[0][0], ("fail", "death"))

    def test_the_show_is_the_module_s_art(self):
        from ui.evolution.shows import build
        show = build(self.died())
        self.assertEqual((show.kind, show.from_name), ("farewell", "Tamatchi"))
        self.assertEqual(len([f for f in show.from_frames if f is not None]), 2, "its two sick drawings")
        art = show.farewell
        self.assertIsNotNone(art["angel"])
        self.assertIsNotNone(art["skull"])
        self.assertEqual(len(art["stars"]), 2, "props.json ending: twinkle 1, 2")
        self.assertEqual((art["age"], art["weight"]), (7, "23oz"))

    # ------------------------------------------------------------ the storyboards
    def test_the_beats_the_tone_and_no_music(self):
        expect = {True: ["omen", "night", "rise", "name", "exit"], False: ["omen", "name", "exit"]}
        for lively, beats in expect.items():
            with self.subTest(lively=lively):
                cut = self.cut(lively)
                self.assertEqual([b for b, _l in cut.board.beats], beats)
                self.assertEqual(cut.board.label, "Farewell")
                self.assertEqual(cut.song, "")
                self.assertEqual(cut.cues, [(0.0, "chi_death")])
                self.assertEqual(cut.prelude_end, cut.total, "the main screen to its end")
                self.assertEqual(type(cut.world).__name__, "MainScreen")
                self.assertNotIn(self.gg.pet_list[1], cut.world.pets, "the pet that died is the show's")
        from models.game_sound import GameSound
        labels = {label: number for number, label in GameSound("assets/dmc_sounds").sound_labels.items()}
        self.assertEqual(labels.get("chi_death"), 80)
        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "assets", "dmc_sounds", "80.wav")))

    # ------------------------------------------------------------ the drawing
    def test_flashy_beat_by_beat(self):
        cut = self.cut(True)
        d = self.during
        omen = [self.at(cut, d(cut, "omen", p)) for p in (0.1, 0.5)]
        self.assertIn("sick", omen[0])
        self.assertNotIn("angel", omen[0])
        self.assertIn("skull", omen[1], "the skull comes and goes")
        self.assertNotIn("skull", omen[0])
        night = self.at(cut, d(cut, "night", 0.5))
        self.assertGreater(night["night"], 0.3)
        self.assertIn("sick", night)
        self.assertIn("angel", night)
        rise = [self.at(cut, d(cut, "rise", p)) for p in (0.1, 0.95)]
        self.assertEqual(rise[1]["night"], 1.0)
        self.assertLess(rise[1]["angel"][1], rise[0]["angel"][1] - self.size[1] // 8, "the angel rises")
        self.assertGreaterEqual(rise[1]["stars"], 4)
        star_h = cut.mini.stars[0].get_height()
        for _x, y, _phase in cut.mini.star_spots:
            self.assertLessEqual(y + star_h, cut.mini._spot.top, "the stars above the pets' heads")
        mini = cut.mini
        self.assertGreaterEqual(rise[1]["angel"][1], 0, "in the sky, not off it")
        name = self.at(cut, d(cut, "name", 0.5))
        self.assertEqual(name["plate"], 1.0)
        self.assertLess(mini.plate.get_width(), self.size[0])
        self.assertLessEqual(mini.plate_pos[1] + mini.plate.get_height(), self.size[1])
        self.assertLess(self.at(cut, d(cut, "exit", 0.5))["night"], 0.9, "the night lifts")
        end = self.at(cut, cut.total)
        self.assertEqual(end["night"], 0)
        spot = mini._spot.topleft
        self.assertLessEqual(abs(end["angel"][1] - spot[1]), 1, "back where the pet stood: its grave")
        self.assertLessEqual(abs(end["angel"][0] - spot[0]), max(1, mini._spot.w // 16), "a dot's sway at most")

    def test_the_device_s_way(self):
        cut = self.cut(False)
        omen = self.at(cut, self.during(cut, "omen", 0.5))
        self.assertIn("sick", omen)
        self.assertIn("skull", omen)
        for beat in ("name", "exit"):
            shown = self.at(cut, self.during(cut, beat, 0.5))
            self.assertEqual(shown["angel"], tuple(cut.mini._spot.topleft), "where the pet was")
            self.assertEqual(shown["stars"], 1)
            self.assertNotIn("night", shown)
            self.assertNotIn("plate", shown)
        self.assertLess(cut.mini.device_stars[0], cut.mini._spot.left, "the stars at its left")
        self.assertGreaterEqual(cut.mini.device_stars[0], 0)

    def test_the_pets_beside_it_keep_clear(self):
        """The main screen's other pets stay off the skull (its right) and,
        the device's way, off the stars (its left)."""
        for lively in (True, False):
            with self.subTest(lively=lively):
                cut = self.cut(lively)
                self.at(cut, self.during(cut, "omen", 0.5))
                world, mini = cut.world, cut.mini
                skull_right = mini._spot.right - mini.skull.get_width() // 3 + mini.skull.get_width()
                self.assertGreaterEqual(world._aside(world.spot.right), skull_right, "right of the skull")
                if not lively:
                    self.assertLessEqual(world.spot.left - world.room[0], mini.device_stars[0])
                # a pet just left of the middle: as close as it is drawn
                pw = self.env.rg.PET_WIDTH
                nearest = world._aside(self.size[0] // 2 - pw // 2 - 1) + pw
                self.assertLessEqual(nearest, world.spot.left - world.room[0], "left of the spot")
                if not lively:
                    self.assertLessEqual(nearest, mini.device_stars[0], "left of the stars")

    def test_without_the_main_screen(self):
        """The game's last frame stands in, else a plain room."""
        import pygame
        cut = self.cut(True)
        cut.world = None
        self.at(cut, self.during(cut, "rise", 0.5))
        cut = self.cut(True)
        cut.world, cut.snapshot = None, pygame.Surface((120, 120))
        self.at(cut, self.during(cut, "name", 0.5))

    # ------------------------------------------------------------ the scene
    def test_a_press_skips_to_the_plate_then_ends(self):
        from scenes.scene_evolution import SceneEvolution
        from ui import fx_settings
        from ui.evolution import audio
        played = []
        self.died()
        with patch.object(audio, "play", played.append), patch.object(fx_settings, "flashy", lambda: True):
            game = self.env.game("evolution", SceneEvolution)
            self.env.frames(game, 10)
            cut = game.scene.cutscene
            self.assertEqual(cut.kind, "farewell")
            self.assertEqual(played, ["chi_death"])
            self.env.press(game, "A")
            self.assertEqual(cut.beat()[0], "name")
            self.env.press(game, "A")
            self.assertGreaterEqual(cut.t, cut.starts["exit"])
            for _ in range(90):
                if type(game.scene).__name__ != "SceneEvolution":
                    break
                self.env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        self.assertEqual(self.gg.pet_list[1].state, "dead")

    def test_it_plays_to_the_end(self):
        from scenes.scene_evolution import SceneEvolution
        from ui import fx_settings
        for lively in (True, False):
            with self.subTest(lively=lively):
                self.env.reset()
                self.rg.evolution_shows = []
                self.died()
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
            cut = self.cut(lively)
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
            with self.subTest(lively=lively):
                self.assertLessEqual(worst, MOST)

    def test_no_per_pixel_alpha(self):
        import pygame
        cut = self.cut(True)
        self.at(cut, self.during(cut, "name", 0.5))
        mini = cut.mini
        for picture in mini.sick + [mini.angel, mini.skull] + mini.stars:
            self.assertFalse(picture.get_flags() & pygame.SRCALPHA)
            self.assertIsNotNone(picture.get_colorkey())
        self.assertFalse(mini.plate.get_flags() & pygame.SRCALPHA)


class ChiFarewell480(ChiFarewell):
    """The same on a 480 screen."""
    RES = "480x480"


if __name__ == "__main__":
    unittest.main()
