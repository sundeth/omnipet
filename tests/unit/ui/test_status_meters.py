"""Status scene pieces (owner, 2026-10-20): Next Evolution.

    silhouette cache  a form's silhouette is made once: one sprite load per
                      form, a form without art remembered as None
                      (ui.status_fields, the Status board's Next Evolution)

The old StatusCarousel's big "?" test went with the carousel (the Status
rework, 2026-11-21). The Connect Points slot and the ReliabilityMeter tests
went with them (the unused-code cleanup, 2026-12-01): the Status board draws
its own gauges.
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

import pygame  # noqa: E402

from ui import status_fields  # noqa: E402


class SilhouetteCache(unittest.TestCase):
    def setUp(self):
        status_fields._SILHOUETTES.clear()
        self.addCleanup(status_fields._SILHOUETTES.clear)

    def test_each_form_is_loaded_once(self):
        frame = pygame.Surface((4, 4), pygame.SRCALPHA)
        frame.fill((0, 0, 0, 0))
        frame.set_at((2, 2), (10, 200, 30, 255))
        targets = {"name": "Childmon"}
        pet = SimpleNamespace(module="Test", preview_evolution=lambda: targets)
        module = SimpleNamespace(folder_path="x")
        loads = mock.Mock(side_effect=lambda name, *a, **k: {0: frame} if name == "Childmon" else {})
        with mock.patch("utils.module_utils.get_module", return_value=module), \
                mock.patch("utils.sprite_utils.load_pet_sprites", loads):
            first = status_fields.evolution_silhouette(pet)
            self.assertIs(status_fields.evolution_silhouette(pet), first, "the cached one")
            self.assertEqual(loads.call_count, 1)
            self.assertEqual(tuple(first.get_at((2, 2))), (0, 0, 0, 255))
            self.assertEqual(first.get_at((0, 0))[3], 0)
            targets = {"name": "Noartmon"}
            pet.preview_evolution = lambda: targets
            self.assertIsNone(status_fields.evolution_silhouette(pet))
            self.assertIsNone(status_fields.evolution_silhouette(pet))
            self.assertEqual(loads.call_count, 2, "a form without art is remembered too")
            pet.preview_evolution = lambda: None
            self.assertIsNone(status_fields.evolution_silhouette(pet))
            self.assertEqual(loads.call_count, 2, "no form, nothing loaded")


if __name__ == "__main__":
    unittest.main()
