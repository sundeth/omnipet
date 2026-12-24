"""A Vital Bracelet card's special attack (battle.card_cut_in): its portrait
instead of a sliding pose, whatever the module says of SPECIAL poses."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

import pygame

from core import game_globals, runtime_globals  # noqa: F401  (runtime_globals first: the import order)
from battle import battle_encounter, card_cut_in, combat_constants
from models.animation import PetFrame
from utils import sprite_utils

PORTRAIT = pygame.Surface(sprite_utils.CARD_SPLASH)
POSE = pygame.Surface((48, 48))


def fighter(special):
    return SimpleNamespace(get_sprite=lambda n: special if n == PetFrame.SPECIAL.value else None)


class Kind(unittest.TestCase):
    def kind(self, special, enabled):
        battle = object.__new__(battle_encounter.BattleEncounter)
        battle.module = SimpleNamespace(enable_special_attack_sprite=enabled)
        return battle._special_kind(fighter(special))

    def test_a_card_needs_no_module_setting(self):
        self.assertEqual(self.kind(PORTRAIT, False), "portrait")
        self.assertEqual(self.kind(PORTRAIT, True), "portrait")

    def test_a_pose_slides_only_where_the_module_enables_it(self):
        self.assertEqual(self.kind(POSE, True), "slide")
        self.assertIsNone(self.kind(POSE, False))
        self.assertIsNone(self.kind(None, True))


class WindUp(unittest.TestCase):
    def test_back_on_the_attack_drawing_then_home_for_the_shot(self):
        self.assertEqual(card_cut_in.wind_up(0), (PetFrame.IDLE1, 0.0, 0.0))
        frame, back, up = card_cut_in.wind_up(20)
        self.assertEqual((frame, back, up), (PetFrame.TRAIN2, card_cut_in.JUMP_BACK, 0.0))
        self.assertEqual(card_cut_in.wind_up(combat_constants.ATTACK_PREP_BASE_FRAMES), (PetFrame.TRAIN2, 0.0, 0.0))

    def test_the_portrait_opens_after_the_jump_and_is_gone_before_the_shot(self):
        for lively in (True, False):
            self.assertEqual(card_cut_in.opened(card_cut_in.JUMP[1], lively), 0)
            self.assertEqual(card_cut_in.opened(20, lively), 1)
            self.assertEqual(card_cut_in.opened(combat_constants.ATTACK_PREP_BASE_FRAMES - 1, lively), 0)


class Places(unittest.TestCase):
    def test_each_side_keeps_to_its_half(self):
        for count in range(1, 7):
            for side, low in (("team2", 0), ("team1", 120)):
                spots = card_cut_in.places(side, count, 240, 80)
                self.assertEqual(len(spots), count)
                self.assertEqual(spots, sorted(spots))
                self.assertGreaterEqual(spots[0], low)
                self.assertLessEqual(spots[-1] + 80, low + 120)


class Loader(unittest.TestCase):
    def test_the_portrait_keeps_its_size_whatever_the_slot(self):
        poses = {n: pygame.Surface(sprite_utils.CARD_FRAME, pygame.SRCALPHA) for n in range(2)}
        poses[0].fill((255, 0, 0), (20, 10, 20, 40))
        for slot in (32, 48, 80, 160):
            right = {0: poses[0].copy()}
            fitted, right = sprite_utils._fit_hd_set({**poses, 12: PORTRAIT}, right, (slot, slot), 1.0, True)
            self.assertEqual(sorted(fitted), [0, 1, 12])
            self.assertEqual(fitted[12].get_size(), sprite_utils.CARD_SPLASH)
            self.assertNotEqual(fitted[0].get_size(), sprite_utils.CARD_SPLASH)
            self.assertEqual(list(right), [0])


if __name__ == "__main__":
    unittest.main()
