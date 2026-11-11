"""The party limit, the field limit and the size the Digimon are drawn at
(owner, 2026-11-11).

    PARTY_LIMIT  8   the most Digimon a party holds, on every screen
    FIELD_LIMIT  6   the most that train or battle at once, one lane each

    size at 1x (240x240), always a multiple of 16:
        main screen (party_pet_size)   1: 80   2: 64   3-5: 48   6 on: 32
        lanes (field_pet_size)         1-4: 48   5-6: 32
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))

import pygame

from core import constants, game_globals, runtime_globals
from models.game_configuration import GameConfiguration
from utils import pet_utils
from utils.sprite_utils import resize_pet_frame, scale_sprite_pixel_perfect, snap_pet_sprite_size


class Pet:
    def __init__(self, name, battles=True, trains=True, state="idle"):
        self.name = name
        self.stage = 3
        self.state = state
        self._battles = battles
        self._trains = trains

    def can_battle(self):
        return self._battles

    def can_continue_battle(self):
        return self._battles

    def can_train(self):
        return self._trains


class SizeCase(unittest.TestCase):
    def setUp(self):
        self._scale = runtime_globals.UI_SCALE

    def tearDown(self):
        runtime_globals.UI_SCALE = self._scale

    def test_the_ladder_is_the_multiples_of_16(self):
        for target, down, nearest in ((15, 16, 16), (16, 16, 16), (40, 32, 48), (47, 32, 48), (48, 48, 48),
                                      (63, 48, 64), (64, 64, 64), (72, 64, 80), (80, 80, 80), (95, 80, 96),
                                      (100, 96, 96), (144, 144, 144)):
            with self.subTest(target=target):
                self.assertEqual(snap_pet_sprite_size(target), down)
                self.assertEqual(snap_pet_sprite_size(target, allow_up=True), nearest)

    def test_party_sizes_at_1x(self):
        runtime_globals.UI_SCALE = 1.0
        expected = {1: 80, 2: 64, 3: 48, 4: 48, 5: 48, 6: 32, 7: 32, 8: 32, 10: 32}
        for count, size in expected.items():
            with self.subTest(count=count):
                self.assertEqual(runtime_globals.party_pet_size(count), size)

    def test_lane_sizes_at_1x(self):
        runtime_globals.UI_SCALE = 1.0
        expected = {1: 48, 2: 48, 4: 48, 5: 32, 6: 32}
        for count, size in expected.items():
            with self.subTest(count=count):
                self.assertEqual(runtime_globals.field_pet_size(count), size)

    def test_sizes_follow_the_scale_on_the_ladder(self):
        for scale, sizes in ((2.0, {1: 160, 2: 128, 4: 96, 6: 64}),
                             (3.0, {1: 240, 2: 192, 4: 144, 6: 96}),
                             (320 / 240, {1: 96, 2: 80, 4: 64, 6: 32})):
            runtime_globals.UI_SCALE = scale
            for count, size in sizes.items():
                with self.subTest(scale=scale, count=count):
                    self.assertEqual(runtime_globals.party_pet_size(count), size)

    def test_the_party_sets_the_size_and_a_battle_its_fighters(self):
        pets, field = game_globals.pet_list, runtime_globals.field_count
        try:
            runtime_globals.field_count = None
            for count, size in ((1, 80), (2, 64), (4, 48), (5, 48), (6, 32), (8, 32)):
                game_globals.pet_list = [Pet(str(i)) for i in range(count)]
                runtime_globals.update_resolution_constants(240, 240)
                with self.subTest(party=count):
                    self.assertEqual(runtime_globals.PET_WIDTH, size)
                    self.assertEqual(runtime_globals.PET_WIDTH_BOSS, 96)
            # Seven in the party, three of them fighting: 48 px in the battle
            game_globals.pet_list = [Pet(str(i)) for i in range(7)]
            runtime_globals.field_count = 3
            runtime_globals.update_resolution_constants(240, 240)
            self.assertEqual(runtime_globals.PET_WIDTH, 48)
            # Five fight in five lanes: 32 px, though the main screen shows them at 48
            runtime_globals.field_count = 5
            runtime_globals.update_resolution_constants(240, 240)
            self.assertEqual(runtime_globals.PET_WIDTH, 32)
            # One fighter stands at 48: its opponents share the screen
            runtime_globals.field_count = 1
            runtime_globals.update_resolution_constants(240, 240)
            self.assertEqual(runtime_globals.PET_WIDTH, 48)
        finally:
            game_globals.pet_list, runtime_globals.field_count = pets, field
            runtime_globals.update_resolution_constants(240, 240)


class ScaleCase(unittest.TestCase):
    """Dot and Color art fills a ladder slot in whole blocks; HD art takes
    the nearest proportional size."""

    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        pygame.display.set_mode((1, 1))

    def test_dot_art_is_whole_blocks_at_every_rung(self):
        small, file_art = ResizeCase.art(3)             # a 48x48 file of 16 px art
        for slot in (16, 32, 48, 64, 80, 96):
            frame = scale_sprite_pixel_perfect(file_art, (slot, slot))
            clean = pygame.transform.scale(small, (slot, slot))
            with self.subTest(slot=slot):
                self.assertEqual(frame.get_size(), (slot, slot))
                self.assertEqual(pygame.image.tostring(frame, "RGBA"), pygame.image.tostring(clean, "RGBA"))

    def test_hd_art_keeps_its_proportions(self):
        hd = pygame.Surface((54, 48), pygame.SRCALPHA)
        for x in range(54):
            for y in range(48):
                hd.set_at((x, y), ((x * 37) % 256, (y * 53) % 256, (x * y) % 256, 255))
        for slot, size in ((32, (36, 32)), (48, (54, 48)), (64, (72, 64)), (80, (90, 80)), (96, (108, 96))):
            with self.subTest(slot=slot):
                self.assertEqual(scale_sprite_pixel_perfect(hd, (slot, slot)).get_size(), size)


class LimitCase(unittest.TestCase):
    def test_the_limits(self):
        self.assertEqual(constants.PARTY_LIMIT, 8)
        self.assertEqual(constants.FIELD_LIMIT, 6)

    def test_a_saved_max_pets_over_the_limit_is_brought_back(self):
        config = GameConfiguration()
        for saved, kept in ((10, 8), (9, 8), (8, 8), (4, 4), (0, 1)):
            config.from_dict({"max_pets": saved})
            with self.subTest(saved=saved):
                self.assertEqual(config.max_pets, kept)

    def test_no_more_than_the_field_limit_ever_fights_or_trains(self):
        party = [Pet(str(i)) for i in range(8)]
        selected = runtime_globals.selected_pets
        try:
            runtime_globals.selected_pets = []
            with mock.patch.object(game_globals, "pet_list", party):
                self.assertTrue(pet_utils.over_field_limit(party))
                self.assertEqual(pet_utils.get_battle_targets(), party[:6])
                self.assertEqual(pet_utils.get_battle_continue_targets(), party[:6])
                self.assertEqual(pet_utils.get_training_targets(), party[:6])
                # Chosen by hand, the six the player picked take part
                runtime_globals.selected_pets = party[2:8]
                self.assertEqual(pet_utils.get_battle_targets(), party[2:8])
                self.assertFalse(pet_utils.over_field_limit(pet_utils.get_selected_pets()))
        finally:
            runtime_globals.selected_pets = selected

    def test_the_note_names_the_limit(self):
        self.assertEqual(pet_utils.field_limit_note("battle"), "Choose up to 6 Digimon to battle")


class ResizeCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        pygame.display.set_mode((1, 1))

    @staticmethod
    def art(block):
        """16x16 dot art (a diagonal and a border) drawn in *block* px blocks."""
        small = pygame.Surface((16, 16), pygame.SRCALPHA)
        for i in range(16):
            small.set_at((i, i), (255, 0, 0, 255))
            small.set_at((i, 0), (0, 0, 255, 255))
            small.set_at((0, i), (0, 255, 0, 255))
        return small, pygame.transform.scale(small, (16 * block, 16 * block))

    def test_a_frame_loaded_small_is_enlarged_from_its_own_pixels(self):
        small, loaded = self.art(2)                     # the party's 32 px frame
        frame = resize_pet_frame(loaded, 48)
        self.assertEqual(frame.get_size(), (48, 48))
        clean = pygame.transform.scale(small, (48, 48))
        self.assertEqual(pygame.image.tostring(frame, "RGBA"), pygame.image.tostring(clean, "RGBA"))

    def test_a_frame_at_its_size_is_left_alone(self):
        _small, loaded = self.art(3)
        self.assertIs(resize_pet_frame(loaded, 48), loaded)

    def test_a_frame_loaded_big_is_reduced(self):
        _small, loaded = self.art(6)                    # the lone Digimon's 96 px frame
        self.assertEqual(resize_pet_frame(loaded, 48).get_size(), (48, 48))


if __name__ == "__main__":
    unittest.main()
