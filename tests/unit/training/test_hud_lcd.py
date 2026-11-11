"""The hit counter's LCD window (owner, 2026-11-10: "real devices use sprites
like [the Pendulum Color's "Super Hit"], we do want to preserve that feel").

The font (ui.lcd_font) must write "Super Hit" exactly as the device does
(Digimon Database, PENC misc/663, 32 x 8 dots) and its multiplier cross as
misc/664; the counter (Training.draw_hud) is an LCD window level with EXIT
that shows the module's words and the count, and stands still with Flashy
Effects off. READY's GO burst is one function for every minigame.
"""

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)
os.chdir(REPO_ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1, 1))

from core import game_globals, runtime_globals  # noqa: E402
from ui import lcd_font  # noqa: E402

runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
runtime_globals.UI_SCALE = 1

#: PENC misc/663, a dot a character
SUPER_HIT = (
    ".##...................#..#......",
    "#..#..................#..#......",
    "#....#.#.###.###.#.#..#..#.#..#.",
    ".##..#.#.#.#.#.#.##...####...###",
    "...#.#.#.#.#.###.#....#..#.#..#.",
    "#..#.#.#.###.#...#....#..#.#..#.",
    ".##..###.#...###.#....#..#.#..##",
    ".........#......................",
)


def dots(picture, dot=1):
    """*picture* as rows of '#' and '.', a character a dot."""
    key = picture.get_colorkey()
    w, h = picture.get_size()
    return tuple("".join("." if picture.get_at((x, y)) == key else "#" for x in range(0, w, dot))
                 for y in range(0, h, dot))


class LcdFont(unittest.TestCase):
    def test_super_hit_is_the_devices_sprite(self):
        self.assertEqual(dots(lcd_font.lcd_text("Super Hit", dot=1)), SUPER_HIT)

    def test_it_scales_by_whole_dots(self):
        small = dots(lcd_font.lcd_text("Super Hit", dot=1))
        self.assertEqual(dots(lcd_font.lcd_text("Super Hit", dot=3), 3), small)
        self.assertEqual(lcd_font.lcd_text("Super Hit", dot=3).get_size(), (96, 24))    # the sprite's size

    def test_every_glyph_has_eight_rows_of_one_width(self):
        for ch in list(lcd_font.GLYPHS) + list("ABCDEFGHIJKLMNOPQRSTUVWXYZbfhjkqvwyz"):
            rows = lcd_font.glyph(ch)
            self.assertIsNotNone(rows, ch)
            self.assertEqual(len(rows), lcd_font.ROWS, ch)
            self.assertEqual(len({len(row) for row in rows}), 1, ch)

    def test_the_counters_words_need_no_fallback(self):
        """Every label a minigame shows is written in the hand's own glyphs
        (a small capital would mean a letter is missing)."""
        own = set(lcd_font.GLYPHS)
        for words in ("Super Hit x0123456789", "Count 40", "Score 20", "Damage 50", "Mega Hit!"):
            for ch in words.replace(" ", ""):
                self.assertIn(ch, own, f"{words!r}: {ch!r}")

    def test_width_matches_the_picture(self):
        for text in ("Super Hit x3", "Count x27", "Mega Hit!"):
            self.assertEqual(lcd_font.lcd_text(text, dot=2).get_width(), lcd_font.lcd_width(text) * 2)


class FakeManager:
    ui_scale = 1
    theme = "GREEN"

    def load_sprite_integer_scaling(self, *args, **kwargs):
        return pygame.Surface((24, 24))

    def get_theme_colors(self):
        return {}


class HitCounter(unittest.TestCase):
    def setUp(self):
        config = game_globals.configuration
        saved = config.flashy_animations
        self.addCleanup(lambda: setattr(config, "flashy_animations", saved))
        self.clock = [0]
        patch = mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: self.clock[0])
        patch.start()
        self.addCleanup(patch.stop)
        for name, value in (("get_training_targets", lambda: []),):
            patch = mock.patch("training.training." + name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def counter(self, label="Super Hit", values=(1, 0, 1, 1, 1), top="Mega Hit!"):
        from training.training import Training

        class Counted(Training):
            HUD_LABEL = label

        training = Counted(FakeManager())
        training.phase = "attack_move"
        training.hud_values = list(values)
        training.hud_top = top
        training.attack_waves = [[] for _ in values]
        return training

    def draw(self, training):
        screen = pygame.Surface((240, 240))
        screen.fill((90, 140, 200))
        training.draw_hud(screen)
        return screen

    def inked(self, screen):
        """The rows and columns the counter covered."""
        rows = [y for y in range(240) if any(screen.get_at((x, y))[:3] != (90, 140, 200) for x in range(240))]
        cols = [x for x in range(240) if any(screen.get_at((x, y))[:3] != (90, 140, 200) for y in range(40))]
        return rows, cols

    def step(self, training, steps=1):
        for _ in range(steps):
            self.clock[0] += 33
            training.fx.update()

    def test_no_label_no_counter(self):
        training = self.counter(label=None)
        rows, _cols = self.inked(self.draw(training))
        self.assertEqual(rows, [])

    def test_it_is_a_window_level_with_exit(self):
        game_globals.configuration.flashy_animations = False
        training = self.counter()
        rows, cols = self.inked(self.draw(training))
        self.assertEqual((rows[0], rows[-1]), (0, training.HUD_HEIGHT - 1))
        self.assertGreaterEqual(cols[0], 4)
        self.assertLess(cols[-1], 184)                  # clear of EXIT (x 188)

    def test_the_count_goes_up_as_the_waves_fire(self):
        game_globals.configuration.flashy_animations = False
        training = self.counter()
        before = pygame.image.tostring(self.draw(training), "RGB")
        training.current_wave_index = 0
        training._hud_fire()
        self.assertEqual(training._hud_text(), ("Super Hit", 1, False))
        self.assertNotEqual(pygame.image.tostring(self.draw(training), "RGB"), before)
        training.current_wave_index = 1
        training._hud_fire()                            # a wave worth nothing
        self.assertEqual(training._hud_text(), ("Super Hit", 1, False))

    def test_the_top_name_once_every_wave_has_flown(self):
        training = self.counter(values=(1, 1, 1, 1, 1))
        for wave in range(5):
            training.current_wave_index = wave
            training._hud_fire()
        self.assertEqual(training._hud_text(), ("Mega Hit!", None, True))
        self.draw(training)

    def test_it_slides_in_and_the_digits_pop_only_with_flashy_effects(self):
        game_globals.configuration.flashy_animations = True
        training = self.counter()
        _rows, first = self.inked(self.draw(training))
        self.step(training, 8)
        _rows, settled = self.inked(self.draw(training))
        self.assertLess(len(first), len(settled))        # it was still coming in
        training.current_wave_index = 0
        training._hud_fire()
        popped = pygame.image.tostring(self.draw(training), "RGB")
        self.step(training, 8)
        self.assertNotEqual(pygame.image.tostring(self.draw(training), "RGB"), popped)

        game_globals.configuration.flashy_animations = False
        still = self.counter()
        _rows, at_once = self.inked(self.draw(still))
        still.current_wave_index = 0
        still._hud_fire()
        one = pygame.image.tostring(self.draw(still), "RGB")
        self.step(still, 8)
        self.assertEqual(pygame.image.tostring(self.draw(still), "RGB"), one)
        self.assertEqual(len(at_once), len(settled))

    def test_only_a_number_of_hits_takes_the_cross(self):
        from training.count_bar_training import CountBarTraining
        from training.count_training import CountMatchTraining
        self.assertTrue(CountMatchTraining.HUD_TIMES)
        self.assertFalse(CountBarTraining.HUD_TIMES)
        game_globals.configuration.flashy_animations = False
        plain = self.counter(label="Score")
        crossed = self.counter(label="Score")
        type(crossed).HUD_TIMES = True
        _rows, without = self.inked(self.draw(plain))
        _rows, with_cross = self.inked(self.draw(crossed))
        self.assertLess(len(without), len(with_cross))

    def test_every_minigames_label_is_in_the_devices_case(self):
        from training.count_bar_training import CountBarTraining
        from training.count_classic_training import CountMatchClassicTraining
        from training.count_training import CountMatchTraining
        from training.excite_training import ExciteTraining
        labels = {cls.__name__: cls.HUD_LABEL for cls in (CountBarTraining, CountMatchClassicTraining,
                                                          CountMatchTraining, ExciteTraining)}
        # Count Match Classic counts Super Hits since 2026-11-11, as the
        # device's own result screen does (it showed the shake count)
        self.assertEqual(labels, {"CountBarTraining": "Score", "CountMatchClassicTraining": "Super Hit",
                                  "CountMatchTraining": "Super Hit", "ExciteTraining": "Damage"})


class GoBurst(unittest.TestCase):
    def test_one_burst_for_every_ready(self):
        """The Count Matches draw their own READY: they end it on the shared
        burst too, and throw no sparks of their own at GO."""
        import inspect
        from ui.components import minigame_banners
        from ui.minigames import count_match, count_match_z
        for module in (count_match, count_match_z):
            source = inspect.getsource(module)
            self.assertIn("go_burst(", source, module.__name__)
        ready = inspect.getsource(count_match.CountMatch.draw_ready)
        self.assertNotIn("view.burst(", ready)
        self.assertTrue(callable(minigame_banners.go_burst))

    def test_it_draws_for_its_time_only(self):
        from ui.components.minigame_banners import GO_BURST_S, go_burst
        game_globals.configuration.flashy_animations = True

        def touched(since):
            screen = pygame.Surface((240, 240))
            go_burst(screen, since, (255, 200, 0), 1, 120, 120)
            return any(screen.get_at((x, y))[:3] != (0, 0, 0) for x in range(240) for y in range(60, 180))
        self.assertTrue(touched(0.1))
        self.assertFalse(touched(-0.1))
        self.assertFalse(touched(GO_BURST_S + 0.1))


if __name__ == "__main__":
    unittest.main()
