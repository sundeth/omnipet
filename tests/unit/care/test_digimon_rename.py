"""A Digimon its module renamed (DMXW's humulos spellings and PENZ's Japanese
Scorpiomon -> the Digimon Database's English names, 2026-12-16) keeps
everything a player has of it.

module_names.RENAMED_DIGIMON is read by the save (pets, their history, the
Friend lists, the promised Friend Event, the Digidex), by an opponent from
an older game and by the arena; module_utils.installed_digimon_name picks the
name the installed module holds, so a player still on the module from before
the rename keeps working.
"""
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))

from core import runtime_globals  # noqa: E402  (first: it settles a circular import)
from core import game_globals  # noqa: E402
from battle.arena import engine  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from utils import module_utils  # noqa: E402
from utils.module_names import (RENAMED_DIGIMON, all_digimon_names,  # noqa: E402
                                current_digimon_name, renamed_digidex)


def installed(*names, module="DMXW"):
    """runtime_globals.game_modules with *module* holding *names*."""
    fake = SimpleNamespace(has_monster=lambda name: name in names)
    return patch.object(runtime_globals, "game_modules", {module: fake})


class NamesTests(unittest.TestCase):
    def test_the_current_name(self):
        self.assertEqual(current_digimon_name("DMXW", "Huanglongmon"), "Fanglongmon")
        self.assertEqual(current_digimon_name("DMXW", "Fanglongmon"), "Fanglongmon")
        self.assertEqual(current_digimon_name("DMC", "Huanglongmon"), "Huanglongmon")

    def test_every_name_current_first(self):
        self.assertEqual(all_digimon_names("DMXW", "Mugendramon"), ["Machinedramon", "Mugendramon"])
        self.assertEqual(all_digimon_names("DMXW", "Machinedramon"), ["Machinedramon", "Mugendramon"])
        self.assertEqual(all_digimon_names("DMXW", "Shoutmon"), ["Shoutmon"])

    def test_the_installed_module_decides(self):
        with installed("Fanglongmon"):
            self.assertEqual(module_utils.installed_digimon_name("DMXW", "Huanglongmon"), "Fanglongmon")
        with installed("Huanglongmon"):       # the module from before the rename
            self.assertEqual(module_utils.installed_digimon_name("DMXW", "Fanglongmon"), "Huanglongmon")
            self.assertEqual(module_utils.installed_digimon_name("DMXW", "Huanglongmon"), "Huanglongmon")
        with patch.object(runtime_globals, "game_modules", {}):
            self.assertEqual(module_utils.installed_digimon_name("DMXW", "Huanglongmon"), "Fanglongmon")
        self.assertEqual(module_utils.installed_digimon_name("DMXW", "Shoutmon"), "Shoutmon")

    def test_a_rename_is_its_modules_alone(self):
        # PENZ's Japanese Scorpiomon is SkullScorpiomon; the other modules'
        # Scorpiomon is the Database's English Scorpiomon, another Digimon
        self.assertEqual(current_digimon_name("PENZ", "Scorpiomon"), "SkullScorpiomon")
        self.assertEqual(current_digimon_name("PEN20", "Scorpiomon"), "Scorpiomon")
        with installed("SkullScorpiomon", module="PENZ"):
            self.assertEqual(module_utils.installed_digimon_name("PENZ", "Scorpiomon"), "SkullScorpiomon")
            self.assertEqual(module_utils.installed_digimon_name("PEN20", "Scorpiomon"), "Scorpiomon")

    def test_renames_never_chain_or_collide(self):
        for module, renames in RENAMED_DIGIMON.items():
            self.assertFalse(set(renames) & set(renames.values()), module)
            self.assertEqual(len(set(renames.values())), len(renames), module)


class SpriteTests(unittest.TestCase):
    def test_a_module_from_before_the_rename_finds_the_current_sprites(self):
        """DMC has no Whamon set of its own: a 1.0 copy says the old name, and
        the shared set is filed under the current one."""
        import pygame
        from utils import sprite_utils
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        module = str(ROOT / "modules" / "DMC")
        old = sprite_utils.load_pet_sprites("Whamon (Champion)", module, size=(48, 48))
        new = sprite_utils.load_pet_sprites("Whamon (Adult)", module, size=(48, 48))
        self.assertTrue(new)
        self.assertEqual(sorted(old), sorted(new))
        self.assertEqual(pygame.image.tostring(old[0], "RGBA"), pygame.image.tostring(new[0], "RGBA"))
        # no other module's Digimon goes by it
        self.assertFalse(sprite_utils.load_pet_sprites("Whamon (Champion)", str(ROOT / "modules" / "PENC"), size=(48, 48)))


class SaveTests(unittest.TestCase):
    def test_a_saved_pet_and_its_history(self):
        pet = GamePet.__new__(GamePet)
        with installed("Fanglongmon", "Machinedramon"), patch.object(GamePet, "load_sprite", lambda p: None):
            pet.__setstate__({"name": "Huanglongmon", "module": "DMXW", "state": "idle",
                              "evolution_history": ["Mugendramon", "Agumon"]})
        self.assertEqual(pet.name, "Fanglongmon")
        self.assertEqual(pet.evolution_history, ["Machinedramon", "Agumon"])

    def test_friends_and_the_promised_friend_event(self):
        with patch.object(game_globals, "friends", {"DMXW": ["Ice Devimon", "IceDevimon", "Shoutmon"]}), \
                patch.object(game_globals, "friend_event_pending",
                             {"module": "DMXW", "pet": "Dark Knightmon", "minutes": 3}), \
                installed("IceDevimon", "DarkKnightmon", "Shoutmon"):
            game_globals._rename_saved_digimon()
            self.assertEqual(game_globals.friends, {"DMXW": ["IceDevimon", "Shoutmon"]})
            self.assertEqual(game_globals.friend_event_pending["pet"], "DarkKnightmon")

    def test_the_digidex(self):
        entries = [{"name": "Octmon", "module": "DMXW", "version": 1},
                   {"name": "Octomon", "module": "DMXW", "version": 1},
                   {"name": "Octmon", "module": "DMC", "version": 1}]
        with installed("Octomon"):
            moved, changed = renamed_digidex(entries, module_utils.installed_digimon_name)
        self.assertTrue(changed)
        self.assertEqual(moved, [{"name": "Octomon", "module": "DMXW", "version": 1},
                                 {"name": "Octmon", "module": "DMC", "version": 1}])


class OutsideTests(unittest.TestCase):
    def arena(self, held, sent):
        """The error the arena gives an edited pet: it names the Digimon it found."""
        catalog = SimpleNamespace(module=lambda name: {"monsters": {(held, 2): {}}} if name == "DMXW" else None)
        with self.assertRaises(engine.ArenaError) as caught:
            engine.build_entry(catalog, {"module_name": "DMXW", "name": sent, "pet_version": 2,
                                         "status": {"edited": True}})
        return str(caught.exception)

    def test_the_arena_finds_the_digimon_under_either_name(self):
        self.assertIn("Fanglongmon has been edited", self.arena("Fanglongmon", "Huanglongmon"))
        self.assertIn("Huanglongmon has been edited", self.arena("Huanglongmon", "Fanglongmon"))
        self.assertIn("is not in DMXW", self.arena("Fanglongmon", "Agumon"))


class ModuleTests(unittest.TestCase):
    def test_the_modules_carry_the_current_names(self):
        for module, renames in RENAMED_DIGIMON.items():
            path = ROOT / "modules" / module / "monster.json"
            if not path.is_file():
                continue                        # not installed
            with self.subTest(module=module):
                records = json.loads(path.read_text(encoding="utf-8"))["monster"]
                names = {r["name"] for r in records}
                self.assertFalse(names & set(renames), "an old name is left")
                self.assertLessEqual(set(renames.values()), names)


class FontTests(unittest.TestCase):
    def test_the_full_width_colon_is_drawn_as_a_colon(self):
        import pygame
        from utils.asset_utils import _PixelFont
        pygame.font.init()
        for font in ("vpet_font.ttf", "digimon_basic.ttf", "proggy_small.ttf"):
            face = _PixelFont(str(ROOT / "assets" / "fonts" / font), 16)
            wide = face.render("Apollomon：Whispered", False, (255, 255, 255), (0, 0, 0))
            ascii_ = face.render("Apollomon:Whispered", False, (255, 255, 255), (0, 0, 0))
            self.assertEqual(pygame.image.tostring(wide, "RGB"), pygame.image.tostring(ascii_, "RGB"), font)


if __name__ == "__main__":
    unittest.main()
