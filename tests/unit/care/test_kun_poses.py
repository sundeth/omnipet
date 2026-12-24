"""A `_kun` pet's own poses on the main screen (2026-12-18): drinking, its
drink pose (13, 14) in place of the eating frames; idle in a room too cold
for it, its shiver (17, 18); too hot, its hot face with the neutral one
(19, 3); an egg's idle, the device's wobble with its wide frame 31
(2026-12-19), in any room. GamePet._own_pose; a Digimon (no `_kun` set)
keeps its frames.
"""
import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
for path in (os.path.join(ROOT, "src"), ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)
from core import game_globals, runtime_globals  # noqa: E402
from models.animation import PetFrame  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from utils import kun_format  # noqa: E402

KUN_MODULE = SimpleNamespace(visible_stats="Age,Weight,Hunger,Thirst,Temperature", care_temperature_hot=28,
                             care_temperature_cold=18)
EAT1, EAT2, IDLE1, IDLE2 = (PetFrame.EAT1.value, PetFrame.EAT2.value, PetFrame.IDLE1.value,
                            PetFrame.IDLE2.value)


def pet(state, kun=True):
    p = GamePet.__new__(GamePet)
    p.module, p.name, p.stage, p.state = "KUN", "Gaokun", 3, state
    if kun:
        runtime_globals.pet_own_frames[p] = (kun_format.FORMAT, {k: f"kun{k}" for k in range(31)})
    return p


class KunPosesTest(unittest.TestCase):
    def setUp(self):
        self.patch = patch("models.game_pet.get_module", lambda name: KUN_MODULE)
        self.patch.start()
        self.room = game_globals.room
        game_globals.room = {"temp": 25, "ac": False}

    def tearDown(self):
        self.patch.stop()
        game_globals.room = self.room

    def test_a_drink_plays_the_drink_pose(self):
        p = pet("eat")
        p.meal_kind = "thirst"
        self.assertEqual((p._own_pose(EAT1, "eat1"), p._own_pose(EAT2, "eat2")), ("kun13", "kun14"))

    def test_a_meal_keeps_the_eating_frames(self):
        p = pet("eat")
        p.meal_kind = "hunger"
        self.assertEqual(p._own_pose(EAT1, "eat1"), "eat1")

    def test_the_room_poses(self):
        for temp, expected in ((15, ("kun17", "kun18")), (31, ("kun19", "kun3")), (25, ("idle1", "idle2"))):
            game_globals.room = {"temp": temp, "ac": False}
            p = pet("idle")
            self.assertEqual((p._own_pose(IDLE1, "idle1"), p._own_pose(IDLE2, "idle2")), expected, temp)

    def test_the_frame_shown_is_the_pose_facing_its_way(self):
        """shown_frame is what draw() blits and what the main screen's
        selection outline traces (owner, 2026-12-19: the DinoKun's outline
        was the `_dmc` frame's, not the pose's)."""
        import pygame
        pygame.init()
        p = pet("eat")
        p.meal_kind = "thirst"
        p.direction = 0
        p.frame_index = 0
        p.animation_frames = [PetFrame.EAT1]
        sprites = [pygame.Surface((48, 48), pygame.SRCALPHA) for _ in range(16)]
        drink = pygame.Surface((57, 48), pygame.SRCALPHA)
        runtime_globals.pet_own_frames[p] = (kun_format.FORMAT, {k: drink if k == 13 else sprites[0] for k in range(31)})
        runtime_globals.pet_sprites[p] = sprites
        try:
            self.assertEqual(p.shown_frame(), (EAT1, drink))
            p.direction = 1
            key, frame = p.shown_frame()
            self.assertEqual((key, frame.get_size()), (EAT1, (57, 48)))
            self.assertIsNot(frame, drink, "facing right: the pose mirrored, not the `_dmc` frame")
        finally:
            runtime_globals.pet_sprites.pop(p, None)
            runtime_globals.pet_own_frames.pop(p, None)

    def test_an_egg_wobbles_as_the_device(self):
        """The device's wobble, normal and narrow twice, then normal and
        wide (frame 31) twice: a step each frame of the main screen's idle,
        IDLE1 and IDLE2 in turn (update_animation counts the turns)."""
        from core import constants
        from models.animation import Animation
        p = pet("idle")
        p.stage, p.time, p._rt_origin = 0, 10 ** 6, time.monotonic()
        p.timer = p.frame_counter = p.frame_index = p.animation_counter = 0
        p.animation_frames = Animation.IDLE
        runtime_globals.pet_own_frames[p] = (kun_format.FORMAT, {0: "egg", 1: "narrow", 4: "cracked", 31: "wide"})
        shown = []
        for _ in range(9 * (constants.FRAME_RATE // 2 + 1)):
            key = p.animation_frames[p.frame_index].value
            picture = p._own_pose(key, ("egg", "narrow")[key])
            if not shown or shown[-1] != picture:
                shown.append(picture)
            p.update_animation()
        self.assertEqual(shown[:9], ["egg", "narrow", "egg", "narrow", "egg", "wide", "egg", "wide", "egg"])

    def test_an_egg_feels_no_room(self):
        game_globals.room = {"temp": 15, "ac": False}
        p = pet("idle")
        p.stage, p.frame_turns, p.frame_index = 0, 2, 1
        runtime_globals.pet_own_frames[p] = (kun_format.FORMAT, {0: "egg", 1: "narrow", 31: "wide"})
        self.assertEqual(p._own_pose(IDLE2, "narrow"), "wide")

    def test_a_digimon_keeps_its_frames(self):
        game_globals.room = {"temp": 15, "ac": False}
        p = pet("idle", kun=False)
        self.assertEqual(p._own_pose(IDLE1, "idle1"), "idle1")


if __name__ == "__main__":
    unittest.main()
