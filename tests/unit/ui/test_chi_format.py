"""The `_chi` sprite format (utils.chi_format): a Tamagotchi's 22 frames, the
poses its device shows, beside the DinoKun's `_kun` in utils.pet_formats.

    tables     every frame in one pose, every play order and `_dmc` frame in range
    complete   a set without the attack (the device never fights) has every frame
    states     on the main screen a state shows the device's two drawings for
               it, not a pose followed by the idle face
    of         a module's name_format finds its format; `_dmc` has none
    loader     a module with "name_format": "$_chi" loads `<name>_chi.zip`
"""
import io
import os
import sys
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "support"))

import pygame

from core import game_globals, runtime_globals  # noqa: F401  (runtime_globals first: the import order)
from models.animation import Animation, PetFrame
from models.game_configuration import GameConfiguration
from models.game_pet import GamePet
from utils import chi_format, kun_format, pet_formats
from utils.sprite_utils import load_pet_sprites_resolved
import paths


class Tables(unittest.TestCase):
    def test_every_slot_belongs_to_one_pose(self):
        self.assertEqual(sorted(s for v in chi_format.SLOTS.values() for s in v), list(range(chi_format.FRAMES)))

    def test_orders_and_dmc_frames_exist(self):
        for table in (chi_format.POSES, chi_format.STATES):
            for name, order in table.items():
                self.assertTrue(order and all(0 <= f < chi_format.FRAMES for f in order), name)
        self.assertEqual(sorted(chi_format.DMC_FROM_CHI), list(range(15)))
        self.assertTrue(all(0 <= f < chi_format.FRAMES for f in chi_format.DMC_FROM_CHI.values()))

    def test_states_are_the_games(self):
        for state in chi_format.STATES:
            self.assertTrue(hasattr(Animation, state.upper()), state)

    def test_a_set_without_attack(self):
        own = {n: n for n in range(20)}
        full = chi_format.complete(own)
        self.assertEqual(len(full), chi_format.FRAMES)
        self.assertEqual((full[20], full[21]), (2, 7))          # the open mouth, the shout
        self.assertNotIn(pet_formats.SPECIAL, chi_format.dmc_view(full, own))

    def test_the_egg(self):
        full = chi_format.complete({0: "egg", 1: "squat", 5: "burst"})
        self.assertEqual(chi_format.dmc_view(full)[PetFrame.HAPPY.value], "burst")   # Animation.HATCH
        self.assertEqual(chi_format.play(full, "idle"), ["egg", "squat"])

    def test_of(self):
        self.assertIs(pet_formats.of("$_chi"), chi_format.FORMAT)
        self.assertIs(pet_formats.of("$_kun"), kun_format.FORMAT)
        self.assertIsNone(pet_formats.of("$_dmc"))
        self.assertIsNone(pet_formats.of(None))


class MainScreen(unittest.TestCase):
    def pet(self, state):
        p = GamePet.__new__(GamePet)
        p.module, p.name, p.stage, p.state, p.frame_index = "TAMA", "Mametchi", 4, state, 0
        runtime_globals.pet_own_frames[p] = (chi_format.FORMAT, {n: n for n in range(chi_format.FRAMES)})
        return p

    def shown(self, state):
        p = self.pet(state)
        out = []
        for i, key in enumerate(getattr(Animation, state.upper())):
            p.frame_index = i
            out.append(p._own_pose(key.value, "dmc%d" % key.value))
        return out

    def test_a_state_shows_the_devices_two_drawings(self):
        self.assertEqual(self.shown("happy"), [5, 4])
        self.assertEqual(self.shown("angry"), [7, 6])
        self.assertEqual(self.shown("sick"), [12, 13])
        self.assertEqual(self.shown("pooping"), [18, 19])

    def test_the_rest_keep_the_mapped_frames(self):
        for state in ("idle", "eat", "nap", "nope"):
            keys = [k.value for k in getattr(Animation, state.upper())]
            self.assertEqual(self.shown(state), ["dmc%d" % k for k in keys], state)


class Loader(unittest.TestCase):
    def test_a_chi_set_loads_as_the_games_frames(self):
        pygame.init()
        pygame.display.set_mode((1, 1))
        folder = paths.temp_dir("chi_")
        os.makedirs(os.path.join(folder, "monsters_dot"))
        with zipfile.ZipFile(os.path.join(folder, "monsters_dot", "Mametchi_chi.zip"), "w") as z:
            for n in range(20):
                pic = pygame.Surface((48, 48), pygame.SRCALPHA)
                pic.fill((n, 0, 0, 255))
                b = io.BytesIO()
                pygame.image.save(pic, b, "x.png")
                z.writestr("%d.png" % n, b.getvalue())
        before = game_globals.configuration
        game_globals.configuration = GameConfiguration()
        game_globals.configuration.sprite_resolution_preference = 0
        game_globals.configuration.enable_old_sprites = True
        own = {}
        try:
            with mock.patch("core.runtime_globals.game_console"):
                view, fmt = load_pet_sprites_resolved(
                    "Mametchi", folder, "$_chi", size=(48, 48),
                    primary_sprite_format="Dot", secondary_sprite_format="Color", own=own)
        finally:
            game_globals.configuration = before
        red = lambda s: s.get_at((0, 0))[0]  # noqa: E731
        self.assertEqual((fmt, len(own)), ("Dot", chi_format.FRAMES))
        self.assertEqual([red(view[f.value]) for f in (PetFrame.HAPPY, PetFrame.ANGRY, PetFrame.NOPE, PetFrame.SICK)], [5, 7, 8, 12])
        self.assertEqual(red(own[17]), 17)

    def test_a_party_of_tamagotchis_has_its_own_foods(self):
        formats = {"TAMA": "$_chi", "DINOKUN": "$_kun", "DMC": "$_dmc"}
        with mock.patch("utils.module_utils.get_module", side_effect=lambda n: SimpleNamespace(name_format=formats[n])):
            party = lambda *m: pet_formats.only_own([SimpleNamespace(module=n) for n in m])  # noqa: E731
            self.assertTrue(party("TAMA"))
            self.assertTrue(party("TAMA", "DINOKUN"))
            self.assertFalse(party("TAMA", "DMC"))


if __name__ == "__main__":
    unittest.main()
