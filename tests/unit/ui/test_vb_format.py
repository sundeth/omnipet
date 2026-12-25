"""The `_vb` / `_vbegg` sprite formats (utils.vb_format): a Vital Bracelet
card's own frames, beside the `_dmc` sets of the HD library.

    tables    every frame in one pose, every mapped frame in range
    baby      a set of five drawings is whole; no splash, no SPECIAL
    lookup    HD: `_vb` before `_dmc` at each place, the module's place before
              the shared one; Color and Dot never look for it
    pet       the main screen walks on the walk frames and hatches through the
              cracks; the scenes still treat the pet as a Digimon
"""
import io
import os
import sys
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "support"))

import pygame

from core import game_globals, runtime_globals  # noqa: F401  (runtime_globals first: the import order)
from models.animation import Animation, PetFrame
from models.game_configuration import GameConfiguration
from models.game_pet import HATCH_SECONDS, GamePet
from utils import pet_formats, sprite_utils, vb_format
from utils.sprite_utils import load_pet_sprites_resolved, try_load_sprite_type
import paths


class Tables(unittest.TestCase):
    def test_every_slot_belongs_to_one_pose(self):
        for fmt in pet_formats.hd_formats():
            self.assertEqual(sorted(s for v in fmt.slots.values() for s in v), list(range(fmt.frames)))
            self.assertTrue(all(0 <= n < fmt.frames for n in fmt.dmc.values()))
            self.assertEqual(sorted(fmt.stand_ins), list(range(2, fmt.frames)))
        self.assertEqual(sorted(vb_format.DMC_FROM_VB), list(range(15)))
        for state, frames in vb_format.STATES.items():
            self.assertTrue(hasattr(Animation, state.upper()), state)
            self.assertTrue(all(0 <= f < vb_format.FRAMES for f in frames))

    def test_eating_is_idle_and_win(self):
        view = vb_format.FORMAT.dmc_view({n: n for n in range(12)})
        self.assertEqual((view[PetFrame.EAT1.value], view[PetFrame.EAT2.value]), (0, 8))

    def test_a_baby(self):
        full = vb_format.FORMAT.complete({n: n for n in (0, 1, 2, 8, 9)})
        self.assertEqual([full[n] for n in range(12)], [0, 1, 2, 0, 0, 1, 0, 1, 8, 9, 1, 9])
        self.assertNotIn(vb_format.SPLASH, full)
        view = vb_format.FORMAT.dmc_view(full, {n: n for n in (0, 1, 2, 8, 9)})
        self.assertNotIn(pet_formats.SPECIAL, view)
        self.assertNotIn(PetFrame.DODGE.value, view)

    def test_the_training_props_are_only_the_punchs(self):
        """A card's training drawings hold a punch bag or weights: no `_dmc`
        frame shows them (a battle's wind-up asks for TRAIN1 and TRAIN2)."""
        self.assertFalse(set(vb_format.SLOTS["train"]) & set(vb_format.DMC_FROM_VB.values()))
        pet = GamePet.__new__(GamePet)
        runtime_globals.pet_own_frames[pet] = (vb_format.FORMAT, {n: n for n in range(12)})
        self.addCleanup(runtime_globals.pet_own_frames.pop, pet, None)
        self.assertEqual(vb_format.training_frames(pet), [6, 7])
        self.assertEqual(vb_format.training_frames(GamePet.__new__(GamePet)), [])

    def test_refusing_and_losing_are_the_dodge(self):
        view = vb_format.FORMAT.dmc_view({n: n for n in range(12)})
        self.assertEqual([view[f.value] for f in (PetFrame.NOPE, PetFrame.LOSE, PetFrame.NAP1, PetFrame.NAP2)],
                         [11, 11, 9, 9])

    def test_the_dodge_is_the_cards_own(self):
        own = {n: n for n in range(13)}
        self.assertEqual(vb_format.FORMAT.dmc_view(vb_format.FORMAT.complete(own), own)[PetFrame.DODGE.value], 11)

    def test_the_splash_is_special(self):
        full = vb_format.FORMAT.complete({n: n for n in range(13)})
        self.assertEqual(vb_format.FORMAT.dmc_view(full)[pet_formats.SPECIAL], 12)

    def test_the_egg_hatches_on_its_burst(self):
        full = vb_format.EGG_FORMAT.complete({n: n for n in (0, 1, 2, 7)})
        self.assertEqual([full[n] for n in range(8)], [0, 1, 2, 2, 2, 2, 2, 7])
        self.assertEqual(vb_format.EGG_FORMAT.dmc_view(full), {0: 0, 1: 1, PetFrame.HAPPY.value: 7})

    def test_no_idle_is_no_set(self):
        self.assertEqual(vb_format.FORMAT.complete({5: 5}), {})

    def test_no_module_names_it(self):
        self.assertIsNone(pet_formats.of("$_vb"))


class Lookup(unittest.TestCase):
    def setUp(self):
        pygame.init()
        pygame.display.set_mode((1, 1))
        self.root = paths.temp_dir("vb_")
        self.module = os.path.join(self.root, "modules", "VB")
        self.cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, self.cwd)
        self.before = game_globals.configuration
        game_globals.configuration = GameConfiguration()
        game_globals.configuration.enable_old_sprites = False
        self.addCleanup(setattr, game_globals, "configuration", self.before)
        console = mock.patch("core.runtime_globals.game_console")
        console.start()
        self.addCleanup(console.stop)
        resolve = mock.patch("utils.sprite_utils.resolve_path", side_effect=lambda p: p)
        resolve.start()
        self.addCleanup(resolve.stop)

    def put(self, base, folder, stem, green, frames=13):
        where = os.path.join(base, folder)
        os.makedirs(where, exist_ok=True)
        with zipfile.ZipFile(os.path.join(where, stem + ".zip"), "w") as z:
            for n in range(frames):
                pic = pygame.Surface((64, 56), pygame.SRCALPHA)
                pic.fill((n * 15 + 5, green, 0, 255))       # (scaling moves a colour a little)
                b = io.BytesIO()
                pygame.image.save(pic, b, "x.png")
                z.writestr("%d.png" % n, b.getvalue())

    def load(self, own=None, preference=0):
        game_globals.configuration.sprite_resolution_preference = preference
        view, kind = load_pet_sprites_resolved("Agumon", self.module, "$_dmc", size=(48, 48), pixel_perfect=True,
                                               primary_sprite_format="HD", secondary_sprite_format="Color", own=own)
        middle = {k: s.get_at((s.get_width() // 2, s.get_height() // 2)) for k, s in view.items()}
        return {k: (c[0] // 15, round(c[1] / 50) * 50) for k, c in middle.items()}, kind

    def test_vb_goes_before_dmc_in_one_place(self):
        self.put(self.module, "monsters_hidef", "Agumon_dmc", 100, 16)
        self.put(self.module, "monsters_hidef", "Agumon_vb", 200)
        own = pet_formats.OwnSet()
        view, kind = self.load(own)
        self.assertEqual((kind, own.format, len(own)), ("HD", vb_format.FORMAT, 13))
        self.assertEqual([view[n] for n in (0, 2, 8, 9, 15)], [(0, 200), (8, 200), (0, 200), (8, 200), (12, 200)])

    def test_the_modules_dmc_beats_a_shared_vb(self):
        self.put(self.module, "monsters_hidef", "Agumon_dmc", 100, 16)
        self.put("assets", "monsters_hidef", "Agumon_vb", 200)
        own = pet_formats.OwnSet()
        view, _ = self.load(own)
        self.assertEqual(view[2], (2, 100))
        self.assertEqual((own.format, dict(own)), (None, {}))

    def test_a_shared_vb_beats_a_shared_dmc(self):
        self.put("assets", "monsters_hidef", "Agumon_dmc", 100, 16)
        self.put("assets", "monsters_hidef", "Agumon_vb", 200)
        view = self.load()[0]
        self.assertEqual(view[2], (8, 200))
        self.assertNotIn(15, view, "the portrait special is the bracelets' own, not another device's")

    def test_an_egg_set(self):
        self.put(self.module, "monsters_hidef", "Agumon_vbegg", 200, 8)
        own = pet_formats.OwnSet()
        view, _ = self.load(own)
        self.assertIs(own.format, vb_format.EGG_FORMAT)
        self.assertEqual(view, {0: (0, 200), 1: (1, 200), 2: (7, 200)})

    def test_with_hd_off_the_color_set_is_a_dmc_one(self):
        self.put(self.module, "monsters_hidef", "Agumon_vb", 200)
        self.put(self.module, "monsters", "Agumon_vb", 50)
        self.put("assets", "monsters", "Agumon_dmc", 100, 16)
        own = pet_formats.OwnSet()
        view, kind = self.load(own, preference=1)
        self.assertEqual((kind, view[2], dict(own)), ("Color", (2, 100), {}))

    def test_a_direct_load_gives_dmc_frames(self):
        self.put(self.module, "monsters_hidef", "Agumon_vb", 200)
        view = try_load_sprite_type("HD", self.module, "Agumon_dmc", (48, 48), 1.0, True)
        self.assertEqual(sorted(view), list(range(17)))      # 0-15, and the dodge


class Crisp(unittest.TestCase):
    """A card's art is drawn at a whole multiple of its own dots only."""

    def frame(self):
        art = pygame.Surface(sprite_utils.CARD_FRAME, pygame.SRCALPHA)
        for x in range(0, 64, 2):
            pygame.draw.line(art, (255, 0, 0, 255), (x, 20), (x, 55))
        return art

    def test_the_multiple(self):
        self.assertEqual([sprite_utils.card_multiple(n) for n in (32, 48, 64, 80, 96, 128, 144, 160, 240)],
                         [0, 1, 1, 2, 2, 2, 3, 3, 4])

    def test_every_dot_stays_whole(self):
        for slot in (48, 64, 80, 96, 160):
            k = sprite_utils.card_multiple(slot)
            drawn = sprite_utils._fit_hd_set({0: self.frame()}, {}, (slot, slot), 1.0, True)[0][0]
            self.assertEqual(drawn.get_size(), (64 * k, 56 * k))
            self.assertEqual({tuple(drawn.get_at((x, 40 * k)))[3] for x in range(64 * k)}, {0, 255})
            again = sprite_utils.resize_pet_frame(drawn, 48)
            self.assertEqual(pygame.image.tobytes(again, "RGBA"), pygame.image.tobytes(self.frame(), "RGBA"))

    def test_it_stands_on_the_slots_floor(self):
        self.assertEqual(sprite_utils.slot_pos(self.frame(), (100, 50), (48, 48)), (92, 42))
        other = pygame.Surface((54, 48), pygame.SRCALPHA)
        self.assertEqual(sprite_utils.slot_pos(other, (100, 50), (48, 48)), (100, 50))

    def test_a_square_keeps_its_shape(self):
        pygame.display.set_mode((1, 1))
        art = sprite_utils.pet_in_square(self.frame(), 48)
        self.assertEqual(art.get_size(), (48, 48))
        self.assertLess(art.get_bounding_rect().h, 48)          # 63 x 36: not stretched to the square


class Pet(unittest.TestCase):
    def pet(self, state, fmt=vb_format.FORMAT):
        p = GamePet.__new__(GamePet)
        p.module, p.name, p.stage, p.state, p.frame_index = "VB", "Agumon", 3, state, 0
        runtime_globals.pet_own_frames[p] = (fmt, {n: n for n in range(fmt.frames)})
        return p

    def test_it_walks_on_the_walk_frames(self):
        p, out = self.pet("moving"), []
        for i, key in enumerate(Animation.MOVING):
            self.assertEqual(p._own_pose(key.value, "dmc"), "dmc")      # not moved yet: it stands
            break
        p.walking = True
        for i, key in enumerate(Animation.MOVING):
            p.frame_index = i
            out.append(p._own_pose(key.value, "dmc"))
        self.assertEqual(out, [2, 3])
        p.state = "idle"
        self.assertEqual(p._own_pose(0, "dmc"), "dmc")

    def test_the_egg_plays_its_cracks(self):
        p = self.pet("hatch", vb_format.EGG_FORMAT)
        p.time = 1
        shown = []
        for left in (HATCH_SECONDS - 0.05, HATCH_SECONDS / 2, 0.05, -1):
            p._rt_origin = time.monotonic() - 60 + left
            shown.append(p._own_pose(2, "dmc"))
        self.assertEqual(shown, [2, 5, 7, 7])

    def test_the_scenes_treat_it_as_a_digimon(self):
        p = self.pet("idle")
        self.assertEqual(pet_formats.pose(p, "happy"), [])
        self.assertIsNone(pet_formats.own_set(p))


if __name__ == "__main__":
    unittest.main()
