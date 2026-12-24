"""The module's own art: logo.png, BattleIcon.png and device_icon.png.

Flag.png is retired (2026-12-15): the game loaded it for every module and
used it only for the little device cut from its top right, which each
module now has as device_icon.png (18x18; utilities/claude/docs/module-art.md).
The link, D-Com and Arena screens draw that file (link_common.device_art)
or, without one, a plain device.
"""
import os
import re
import struct
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, os.path.join(REPO_ROOT, "tests", "support")):
    if path not in sys.path:
        sys.path.insert(0, path)

import pygame  # noqa: E402

from core import runtime_globals  # noqa: E402
from paths import temp_dir  # noqa: E402

MODULES = os.path.join(REPO_ROOT, "modules")
#: The size the game draws each at (module-art.md)
SIZES = {"logo.png": (384, 192), "BattleIcon.png": (48, 48), "device_icon.png": (18, 18)}


def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    return struct.unpack(">II", head[16:24])


class DeviceArt(unittest.TestCase):
    """link_common.device_art: the module's device_icon.png, never Flag.png."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def setUp(self):
        from scenes.battle_views import link_common
        self.link_common = link_common
        link_common._art_cache.clear()
        self.addCleanup(link_common._art_cache.clear)
        self.root = temp_dir("module_art_")

    def module(self, name, icon=None, flag=False):
        folder = os.path.join(self.root, name)
        os.makedirs(folder)
        if icon is not None:
            pygame.image.save(icon, os.path.join(folder, "device_icon.png"))
        if flag:
            # A flag with a device at its top right, as the old cut-out read it
            surface = pygame.Surface((48, 48), pygame.SRCALPHA)
            surface.fill((200, 40, 40, 255), (30, 0, 18, 12))
            pygame.image.save(surface, os.path.join(folder, "Flag.png"))
        return SimpleNamespace(folder_path=folder)

    def art(self, modules, line, scale=1):
        with mock.patch.object(runtime_globals, "game_modules", modules):
            return self.link_common.device_art(line, scale)

    def test_the_device_icon_is_drawn_whole_at_the_scale(self):
        icon = pygame.Surface((18, 18), pygame.SRCALPHA)
        icon.fill((10, 200, 30, 255), (2, 3, 14, 12))
        art = self.art({"AAA": self.module("AAA", icon)}, "AAA", 3)
        self.assertEqual(art.get_size(), (54, 54))
        self.assertEqual(tuple(art.get_at((2 * 3, 3 * 3)))[:3], (10, 200, 30))

    def test_a_module_with_only_a_flag_gets_the_plain_device(self):
        art = self.art({"BBB": self.module("BBB", flag=True)}, "BBB")
        self.assertEqual(art.get_size(), (16, 12))
        self.assertNotEqual(tuple(art.get_at((5, 5)))[:3], (200, 40, 40))

    def test_no_game_code_names_flag_png(self):
        literal = re.compile(r"""["']Flag\.png["']""")
        hits = []
        for folder, _dirs, files in os.walk(SRC):
            for name in files:
                if name.endswith(".py"):
                    path = os.path.join(folder, name)
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        if literal.search(fh.read()):
                            hits.append(os.path.relpath(path, REPO_ROOT))
        self.assertEqual(hits, [])


@unittest.skipUnless(os.path.isdir(MODULES), "modules/ is not in git")
class InstalledModules(unittest.TestCase):
    def modules(self):
        return [name for name in sorted(os.listdir(MODULES))
                if os.path.isfile(os.path.join(MODULES, name, "module.json"))]

    def test_every_module_has_its_art_at_the_size_the_game_draws(self):
        for name in self.modules():
            for file_name, size in SIZES.items():
                path = os.path.join(MODULES, name, file_name)
                with self.subTest(module=name, file=file_name):
                    self.assertTrue(os.path.isfile(path), "missing")
                    self.assertEqual(png_size(path), size)


class ModuleGuideIcon(unittest.TestCase):
    """The Module Guide's card picture: logo.png, else BattleIcon.png."""

    def setUp(self):
        self.root = temp_dir("module_art_guide_")

    def info(self, *files):
        from utils.document_utils import DocumentationBuilder
        folder = os.path.join(self.root, "X%d" % len(os.listdir(self.root)))
        os.makedirs(folder)
        for name in files:
            open(os.path.join(folder, name), "wb").close()
        builder = DocumentationBuilder(self.root)
        return builder._get_module_info(folder, os.path.basename(folder))

    def test_the_logo_then_the_battle_icon(self):
        self.assertTrue(self.info("logo.png", "BattleIcon.png")["icon_path"].endswith("/logo.png"))
        self.assertTrue(self.info("BattleIcon.png")["icon_path"].endswith("/BattleIcon.png"))
        self.assertIsNone(self.info("Flag.png"))


if __name__ == "__main__":
    unittest.main()
