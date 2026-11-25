"""The main screen's layout and controls after the owner's look of 2026-11-24
(utilities/claude/ui_rework/audit_20261124/main_done.md):

    HD art         grown so its standing frames fill the frame (HD_FIT_MAX at
                   most), never past the frame's top
    shared bed     its tiles at the pets' own size unless the bed cannot fit
    lights off     the dark room ends at the Digimon's feet
    the row        every pet and its outline inside the screen
    menu           the arrows over the two icon rows (WindowMenu.move_selection)
    offer          the DigiXros question's YES / NO (OfferPrompt)
"""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))

import pygame

from core import game_globals, runtime_globals
from utils import pet_utils, sprite_utils


def setUpModule():
    pygame.init()
    pygame.display.set_mode((1, 1))


def frame(top, bottom, size=(54, 48), left=10, right=44):
    """A frame drawn from row *top* to *bottom* (exclusive)."""
    s = pygame.Surface(size, pygame.SRCALPHA)
    s.fill((200, 40, 40, 255), (left, top, right - left, bottom - top))
    return s


class Screen:
    """runtime_globals at a screen size, a party size."""

    def __init__(self, side=240, pet=48):
        self.values = dict(SCREEN_WIDTH=side, SCREEN_HEIGHT=side, UI_SCALE=side / 240,
                           PET_WIDTH=pet, PET_HEIGHT=pet, MENU_ICON_SIZE=int(24 * side / 240))

    def __enter__(self):
        self.patches = [mock.patch.object(runtime_globals, k, v) for k, v in self.values.items()]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()


class HdFit(unittest.TestCase):
    def test_a_short_set_grows_to_fill_its_frame(self):
        frames = {0: frame(16, 48), 1: frame(17, 48)}
        growth, _half = sprite_utils._hd_growth(frames, (54, 48))
        self.assertAlmostEqual(growth, 1.5)
        frames = {0: frame(12, 48), 1: frame(12, 48)}
        growth, _half = sprite_utils._hd_growth(frames, (54, 48))
        self.assertAlmostEqual(growth, 48 / 36)

    def test_a_frame_that_rises_higher_limits_the_growth(self):
        frames = {0: frame(24, 48), 1: frame(24, 48), 2: frame(8, 48)}
        growth, _half = sprite_utils._hd_growth(frames, (54, 48))
        self.assertAlmostEqual(growth, 48 / 40)

    def test_a_full_set_is_left_as_it_is(self):
        frames = {0: frame(0, 48), 1: frame(1, 48)}
        self.assertEqual(sprite_utils._hd_growth(frames, (54, 48))[0], 1.0)

    def test_the_grown_set_keeps_the_slot_height_and_its_feet(self):
        raw = {0: frame(16, 48), 1: frame(16, 48)}
        with Screen():
            fitted, _ = sprite_utils._fit_hd_set(raw, {}, (48, 48), 1.0, True)
        art = fitted[0]
        self.assertEqual(art.get_height(), 48)
        ink = art.get_bounding_rect(9)
        self.assertEqual(ink.bottom, 48)
        self.assertGreaterEqual(ink.height, 47)


class SharedBed(unittest.TestCase):
    def test_the_tiles_keep_the_pets_size_while_the_bed_fits(self):
        from ui import sleep_room
        with Screen(240, 48):
            self.assertEqual(sleep_room._tile_size(4), 48)
            self.assertEqual(sleep_room._tile_size(3, awake=1), 48)
        with Screen(240, 32):
            self.assertEqual(sleep_room._tile_size(7), 32)
            self.assertEqual(sleep_room._tile_size(8), 16)      # 8 x 32 cannot fit 240
        with Screen(480, 96):
            self.assertEqual(sleep_room._tile_size(2), 96)

    def test_the_dark_room_ends_at_the_feet(self):
        from ui import sleep_room
        menu = SimpleNamespace(top_y=5, bottom_y=190)
        with Screen(240, 48):
            band = sleep_room.room_band(menu)
            self.assertEqual(band.bottom, pet_utils._ground_baseline_y())
            self.assertEqual(band.top, 5 + 48 + 2)


class Pet:
    state, x, subpixel_x = "idle", 0, 0.0


class Row(unittest.TestCase):
    def pets(self, n, width):
        out = [Pet() for _ in range(n)]
        return out, {pet: [pygame.Surface((width, 32))] for pet in out}

    def test_eight_at_32_stay_inside_with_their_outline(self):
        pets, sprites = self.pets(8, 32)
        with Screen(240, 32), mock.patch.object(runtime_globals, "pet_sprites", sprites):
            xs = pet_utils.row_positions(pets)
        self.assertGreaterEqual(xs[0], pet_utils.EDGE)
        self.assertLessEqual(xs[-1] + 32, 240 - pet_utils.EDGE)
        self.assertEqual(xs, sorted(xs))

    def test_a_wide_hd_frame_keeps_its_right_edge_on_the_screen(self):
        pets, sprites = self.pets(4, 48)
        sprites[pets[-1]] = [pygame.Surface((57, 48))]
        with Screen(240, 48), mock.patch.object(runtime_globals, "pet_sprites", sprites):
            xs = pet_utils.row_positions(pets)
        self.assertLessEqual(xs[-1] + 57, 240 - pet_utils.EDGE)

    def test_a_roomy_row_is_unchanged(self):
        pets, sprites = self.pets(3, 48)
        with Screen(240, 48), mock.patch.object(runtime_globals, "pet_sprites", sprites):
            xs = pet_utils.row_positions(pets)
        self.assertEqual(xs, [16, 96, 176])


class MenuArrows(unittest.TestCase):
    def setUp(self):
        self.sound = mock.patch.object(runtime_globals, "game_sound", mock.Mock())
        self.sound.start()
        from ui.windows.window_mainmenu import WindowMenu
        self.menu = WindowMenu.__new__(WindowMenu)

    def tearDown(self):
        self.sound.stop()

    def walk(self, start, *keys):
        runtime_globals.main_menu_index = start
        for key in keys:
            self.assertTrue(self.menu.move_selection(key))
        return runtime_globals.main_menu_index

    def test_the_first_arrow_focuses_the_first_icon(self):
        self.assertEqual(self.walk(-1, "DOWN"), 0)

    def test_rows_wrap_and_the_call_sign_is_never_chosen(self):
        self.assertEqual(self.walk(4, "RIGHT"), 0)
        self.assertEqual(self.walk(0, "LEFT"), 4)
        self.assertEqual(self.walk(8, "RIGHT"), 5)
        self.assertEqual(self.walk(5, "LEFT"), 8)
        self.assertEqual(self.walk(4, "DOWN"), 8)
        self.assertEqual(self.walk(7, "UP"), 2)
        self.assertEqual(self.walk(1, "DOWN", "DOWN"), 1)

    def test_other_keys_are_not_its(self):
        runtime_globals.main_menu_index = 3
        self.assertFalse(self.menu.move_selection("A"))
        self.assertEqual(runtime_globals.main_menu_index, 3)


class Offer(unittest.TestCase):
    def setUp(self):
        self.patches = [mock.patch.object(runtime_globals, "game_sound", mock.Mock()),
                        mock.patch("ui.press.WAIT", False)]
        for p in self.patches:
            p.start()
        from ui.components.offer_prompt import OfferPrompt
        self.prompt = OfferPrompt()
        self.answers = []

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def press(self, event, data=None):
        with Screen():
            return self.prompt.handle(event, data, self.answers.append)

    def test_a_is_yes_b_is_no(self):
        self.assertTrue(self.press("A"))
        self.prompt.update()
        self.prompt.reset()
        self.assertTrue(self.press("B"))
        self.assertEqual(self.answers, ["yes", "no"])

    def test_the_arrows_move_the_focus(self):
        self.press("RIGHT")
        self.press("A")
        self.assertEqual(self.answers, ["no"])

    def test_a_click_answers_the_button_under_it(self):
        with Screen():
            no = self.prompt.button_rect("no").center
        self.assertTrue(self.press("LCLICK", {"pos": no}))
        self.assertEqual(self.answers, ["no"])

    def test_a_click_elsewhere_is_taken_but_answers_nothing(self):
        self.assertTrue(self.press("LCLICK", {"pos": (1, 1)}))
        self.assertEqual(self.answers, [])

    def test_one_answer_per_press(self):
        with mock.patch("ui.press.WAIT", True):
            self.press("A")
            self.press("B")
            for _ in range(240):
                self.prompt.update()
        self.assertEqual(self.answers, ["yes"])


if __name__ == "__main__":
    unittest.main()
