"""A module's codes under its own name, matched against it alone, and the
party's event special (owner, 2026-10-05), against the real PEN20 and IC
modules.

    codes title     PEN20 calls its codes "Copymon" (codes.json ``title``),
                    a module without a title "Password" (the Library's
                    Secrets and the code entry, scenes.scene_codes)
    own codes       a PEN20 code is found for PEN20 and not for the iC
    event only      the party's specials are the Twin's Event alone: the
                    Specials hub's shops, codes and iC minigames went to the
                    Shop, the Library and the Training scene (2026-11-21)

These rules were tested through the Specials hub (test_module_shop_ui.py)
until the hub was removed; the hub's own tests went with it (2026-11-24).
"""

import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

import pygame  # noqa: E402

from core import game_globals, runtime_globals  # noqa: E402

MODULES = os.path.join(REPO_ROOT, "modules")


@unittest.skipUnless(os.path.exists(os.path.join(MODULES, "IC", "shop.json"))
                     and os.path.exists(os.path.join(MODULES, "PEN20", "codes.json")),
                     "modules/ is gitignored")
class ModuleCodesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.chdir(REPO_ROOT)
        pygame.init()
        pygame.display.set_mode((240, 240))
        from models.game_module import GameModule
        cls.modules = {name: GameModule(os.path.join(MODULES, name)) for name in ("IC", "PEN20", "DMC")}

    def setUp(self):
        party = [SimpleNamespace(module=name) for name in ("DMC", "IC", "PEN20", "IC")]
        for patch in (mock.patch.object(runtime_globals, "game_modules", self.modules),
                      mock.patch.object(game_globals, "pet_list", party)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_codes_go_by_the_modules_own_name(self):
        from utils.specials_utils import password_title
        self.assertEqual(password_title(self.modules["PEN20"]), "Copymon")
        self.assertEqual(password_title(SimpleNamespace(passwords_title="")), "Password")
        self.assertEqual(password_title(SimpleNamespace()), "Password")

    def test_a_code_is_its_modules_alone(self):
        from utils import password_utils
        code = self.modules["PEN20"].passwords[0]["code"]
        self.assertEqual(password_utils.find_password(code, module_name="PEN20")[1]["code"], code)
        self.assertEqual(password_utils.find_password(code, module_name="IC"), (None, None))

    def test_the_party_specials_are_the_event_alone(self):
        from utils import specials_utils
        kinds = {kind for _module, specials in specials_utils.party_specials() for kind in
                 (s.kind for s in specials)}
        self.assertLessEqual(kinds, {"event"})
        for name, module in self.modules.items():
            with self.subTest(module=name):
                self.assertEqual([s.kind for s in specials_utils.module_specials(module)
                                  if s.kind != "event"], [])


if __name__ == "__main__":
    unittest.main()
