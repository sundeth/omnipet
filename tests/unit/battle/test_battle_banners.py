"""The battle's banners (ui.battle_banners; owner, 2026-11-18, round 2: new
animations inspired by the minigames', built from each device's own battle
screens; no CONNECT; OK in place of BATTLE in a PvP battle that is not local).

    the art      every screen SCREENS names is installed (assets/ui/
                 battle_banners, written by utilities/claude/
                 build_battle_banner_art.py) at the size the game reads
    the device   a module shows its own screens, the ones of the device it
                 shares (DMVR/DW1 the DM20's, D-3 the PENC's), its battle
                 theme's (PENPROG... ), else the game's
    a step       is the device's picture where it has one, else one made in
                 its motif; it ends by itself after its time; with Flashy
                 Effects off it is the settled screen alone
    safety       no region of the screen swings in brightness more than three
                 times a second (WCAG 2.3.1, as the minigames' banners:
                 tests/unit/training/test_flash_safety.py); no checkered
                 patterns (test_no_checkers.py)
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
for path in (os.path.join(ROOT, "src"), os.path.join(ROOT, "tests", "unit", "training")):
    if path not in sys.path:
        sys.path.insert(0, path)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.chdir(ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((240, 240))

from core import runtime_globals  # noqa: E402

runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
runtime_globals.UI_SCALE = 1

from ui import battle_banners as bb  # noqa: E402

#: The longest a step plays in a battle (CHAMPION)
LONGEST = 2.5


class _Manager:
    ui_scale = 1

    def load_sprite_integer_scaling(self, *a, **k):
        return pygame.Surface((8, 8))


def devices():
    return (bb.OMNIPET,) + tuple(bb.SCREENS)


class _Clock:
    """pygame.time.get_ticks under the test's hand."""

    def __enter__(self):
        self.now = 0
        self._real = pygame.time.get_ticks
        pygame.time.get_ticks = lambda: self.now
        return self

    def __exit__(self, *exc):
        pygame.time.get_ticks = self._real


class TheArt(unittest.TestCase):
    def test_every_screen_is_installed(self):
        for steps in bb.SCREENS.values():
            for names, how, _note in steps.values():
                self.assertEqual(len(names), 2 if how == "pair" else 1, names)
                for name in names:
                    picture = bb.load_screen(name)
                    self.assertIsNotNone(picture, name)
                    w, h = picture.get_size()
                    self.assertTrue((w, h) in ((32, 16), (24, 16), (32, 32), (96, 48)), (name, w, h))

    def test_every_look_is_the_devices_own_where_it_has_one(self):
        for device in devices():
            for step in bb.STEPS:
                look = bb.get_look(device, step, 240, 240)
                own = step != "DRAW" and step in bb.SCREENS.get(device, {})
                self.assertEqual(look.own, own, (device, step))
                self.assertGreaterEqual(look.letters, 1, (device, step))
                self.assertGreaterEqual(look.k, 2, (device, step))

    def test_a_made_screen_carries_the_devices_border(self):
        """DMC WIN: the DMC's red teeth round our word; DMM's zigzag."""
        for device in ("DMC", "DMM", "PENC"):
            look = bb.get_look(device, "WIN", 240, 240)
            kinds = {p["kind"] for p in bb.analyse(look.pictures[0])[1]}
            self.assertTrue({"top", "bottom"} <= kinds, (device, kinds))


class TheDevice(unittest.TestCase):
    def test_modules_and_the_screens_they_show(self):
        cases = {"DMC": "DMC", "DMOG": "DMOG", "DMH": "DMH", "PENGZ": "PENGZ", "DMXW": "DMXW",
                 "DMVR": "DM20", "DW1": "DM20", "D-3": "PENC", "PEN20": "PEN20", "PENPROG": "PENPROG",
                 "TWIN": "TWIN", "IC": "IC", "VB": bb.OMNIPET, "VBE": bb.OMNIPET, None: "DMX",
                 "NOT_A_MODULE": "DMX"}
        for module, device in cases.items():
            self.assertEqual(bb.device_for(module), device, module)


class ThePlayer(unittest.TestCase):
    def player(self, device="DMC"):
        from ui.battle_banners import BattleBanners
        return BattleBanners(_Manager(), None, device)

    def test_a_step_ends_by_itself(self):
        with _Clock() as clock:
            player = self.player()
            player.play_win(2.0)
            self.assertEqual(player.step, "WIN")
            clock.now = 1990
            player.update()
            self.assertTrue(player.is_animation_playing())
            clock.now = 2000
            player.update()
            self.assertFalse(player.is_animation_playing())
            self.assertIsNone(player.step)

    def test_every_step_draws_at_every_scale(self):
        for scale, size in ((1, (240, 240)), (2, (480, 480)), (2, (640, 480))):
            runtime_globals.UI_SCALE = scale
            runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT = size
            try:
                with _Clock() as clock:
                    player = self.player("PENC")
                    surface = pygame.Surface(size)
                    for step in bb.STEPS:
                        getattr(player, "play_" + step.lower())(2.0)
                        for ms in (0, 120, 400, 1500):
                            clock.now = ms
                            player.draw(surface)
                        clock.now = 0
            finally:
                runtime_globals.UI_SCALE = 1
                runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240

    def test_ready_and_the_other_screens_are_left_to_the_sprite(self):
        player = self.player()
        player.play_win(2.0)
        player.play_ready(1.0)
        self.assertIsNone(player.step)

    def test_flashy_off_is_the_settled_screen(self):
        """Arriving or settled, the same picture: no arrival, no effects."""
        from core import game_globals
        with _Clock() as clock:
            saved = game_globals.configuration.flashy_animations
            game_globals.configuration.flashy_animations = False
            try:
                player = self.player("DMOG")
                player.play_battle(3.0)
                early, late = pygame.Surface((240, 240)), pygame.Surface((240, 240))
                clock.now = 100
                player.draw(early)
                clock.now = 2000            # the same state of the two (a negative every 0.5 s)
                player.draw(late)
                self.assertEqual(pygame.image.tobytes(early, "RGB"), pygame.image.tobytes(late, "RGB"))
            finally:
                game_globals.configuration.flashy_animations = saved


class Safety(unittest.TestCase):
    def series(self, look, rate=60):
        from test_flash_safety import GRID, luminance
        frame = pygame.Surface((240, 240))
        out = [[] for _ in range(GRID * GRID)]
        for i in range(int(LONGEST * rate)):
            bb.paint(frame, look, i / rate)
            small = pygame.transform.smoothscale(frame, (GRID, GRID))
            for y in range(GRID):
                for x in range(GRID):
                    out[y * GRID + x].append(luminance(small.get_at((x, y))))
        return out

    def test_no_step_flashes(self):
        from test_flash_safety import MOST, changes, worst_second
        for device in devices():
            for step in bb.STEPS:
                look = bb.get_look(device, step, 240, 240)
                for region, series in enumerate(self.series(look)):
                    worst = worst_second(changes(series))
                    self.assertLessEqual(worst, MOST, (device, step, region, worst))

    def test_no_step_is_checkered(self):
        from test_no_checkers import MOST, checker_cells
        frame = pygame.Surface((240, 240))
        for device in devices():
            for step in bb.STEPS:
                look = bb.get_look(device, step, 240, 240)
                for t in (0.3, 1.5):
                    bb.paint(frame, look, t)
                    self.assertLessEqual(checker_cells(frame), MOST, (device, step, t))


if __name__ == "__main__":
    unittest.main()
