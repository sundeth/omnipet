"""The DinoKun's own attack sprites (2026-12-19; utilities/DINOKUN/tools/
build_attacks.py): six shots in its `atk/`, ids its own, each form's pair in
monster.json (the ordinary shot its line's own, the strong one the stomp's
rock: a local battle opens on the DMC DigiROM, which draws only `atk_main`).

    library    a pet whose module speaks no line (battle_protocol None, no
               line's own: the DinoKun, the Vital Bracelets) keeps its own
               library in a battle on a line's DigiROM (a local battle
               defaults to the DMC one): its ids are its module's pictures,
               in no line's numbering (BattleEncounter._speaks_no_line); a
               pet of a line's module still draws from the line's
    drawn      get_attack_sprite gives a DinoKun the module's picture, the
               Dot one when it is drawn in Dot
    module     every id a form names is in atk/, Color and Dot, 24 x 24, the
               Dot ones black (skipped without modules/DINOKUN: gitignored)
"""
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
for path in (os.path.join(ROOT, "src"), ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

import pygame  # noqa: E402

from core import game_globals, runtime_globals  # noqa: E402
from battle.battle_encounter import BattleEncounter  # noqa: E402
from utils.pygame_utils import _lazy_sprite_folder  # noqa: E402

MODULE = os.path.join(ROOT, "modules", "DINOKUN")
ATK = os.path.join(MODULE, "atk")


def stub_module(name, protocol, folder=""):
    return SimpleNamespace(name=name, battle_protocol=protocol, folder_path=folder,
                           primary_sprite_format="Dot", secondary_sprite_format="Color")


class Library(unittest.TestCase):
    def setUp(self):
        self.modules = dict(runtime_globals.game_modules)
        runtime_globals.game_modules.clear()
        runtime_globals.game_modules.update({
            "DINOKUN": stub_module("DINOKUN", "None", MODULE),
            "DMC": stub_module("DMC", "DMC"),
            "PENC": stub_module("PENC", "PENC"),
        })
        self.encounter = BattleEncounter.__new__(BattleEncounter)
        self.encounter.module = runtime_globals.game_modules["DINOKUN"]
        self.encounter.battle_format = "DMC"

    def tearDown(self):
        runtime_globals.game_modules.clear()
        runtime_globals.game_modules.update(self.modules)

    def test_a_dinokun_keeps_its_own_on_a_lines_digirom(self):
        pet = SimpleNamespace(module="DINOKUN", attack_sprite_module=None)
        self.assertEqual(self.encounter._attack_sprite_module(pet), "DINOKUN")

    def test_a_pet_of_a_line_still_draws_the_lines(self):
        pet = SimpleNamespace(module="PENC", attack_sprite_module=None)
        self.assertEqual(self.encounter._attack_sprite_module(pet), "DMC")

    def test_speaks_no_line(self):
        self.assertTrue(BattleEncounter._speaks_no_line("DINOKUN"))
        self.assertFalse(BattleEncounter._speaks_no_line("PENC"))
        self.assertFalse(BattleEncounter._speaks_no_line("MISSING"))


@unittest.skipUnless(os.path.isdir(ATK), "modules/DINOKUN/atk is not here (modules/ is gitignored)")
class Drawn(Library):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def setUp(self):
        super().setUp()
        self.config = game_globals.configuration
        self.own = _lazy_sprite_folder(ATK, 24)
        self.encounter.module_attack_sprites = {"DINOKUN": self.own, "DMC": {}}
        self.encounter.attack_sprites = {str(n): object() for n in range(1, 10)}
        self.encounter._log_attack_sprite = lambda *a: None

    def tearDown(self):
        game_globals.configuration = self.config
        super().tearDown()

    def test_the_fireball_is_the_modules(self):
        pet = SimpleNamespace(module="DINOKUN", attack_sprite_module=None)
        for old, key in ((False, "3"), (True, "3_dot")):
            game_globals.configuration = SimpleNamespace(enable_old_sprites=old)
            with mock.patch("core.runtime_globals.game_console"):
                drawn = self.encounter.get_attack_sprite(pet, 3)
            self.assertIs(drawn, self.own.get(key), key)


@unittest.skipUnless(os.path.isdir(ATK), "modules/DINOKUN/atk is not here (modules/ is gitignored)")
class Module(unittest.TestCase):
    def test_every_shot_a_form_names_is_there(self):
        with open(os.path.join(MODULE, "monster.json"), encoding="utf-8") as f:
            monsters = json.load(f)["monster"]
        named = {m[k] for m in monsters for k in ("atk_main", "atk_alt") if m.get(k)}
        self.assertEqual(named, {1, 2, 3, 4, 5, 6})
        pygame.init()
        for n in named:
            for suffix in ("", "_dot"):
                pic = pygame.image.load(os.path.join(ATK, "%d%s.png" % (n, suffix)))
                self.assertEqual(pic.get_size(), (24, 24), (n, suffix))
                if suffix:
                    inks = {pic.get_at((x, y))[:3] for x in range(24) for y in range(24)
                            if pic.get_at((x, y))[3]}
                    self.assertEqual(inks, {(0, 0, 0)}, n)

    def test_the_pairs(self):
        with open(os.path.join(MODULE, "monster.json"), encoding="utf-8") as f:
            pairs = {m["name"]: (m["atk_main"], m["atk_alt"]) for m in json.load(f)["monster"]}
        self.assertEqual(pairs["Mochikun"], (1, 0))
        self.assertEqual(pairs["Piyokun"], (3, 1))
        self.assertEqual(pairs["Brontokun"], (2, 1))
        self.assertEqual(pairs["Tsunokun"], (4, 1))
        self.assertEqual((pairs["Angekun"], pairs["Devikun"]), ((5, 0), (6, 0)))


if __name__ == "__main__":
    unittest.main()
