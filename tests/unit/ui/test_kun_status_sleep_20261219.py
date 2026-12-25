"""The owner's DinoKun findings in the UI test of 2026-12-19, Status and Sleep.

    status   the `_kun` forms (up to 19 x 16 dots) take the same whole scale
             as the 16-dot Digimon in the Status portrait, a little past its
             well ("allow them to go a little bigger than the boundaries so
             they scale like the other pets"); HD art keeps its own size
    effort   no Effort in a DinoKun's Status ("kun shouldnt have effort
             visible in the status"): DINOKUN's visible_stats
    shimmer  the Sleep heat shimmer runs over the sky and the skyline, not
             the buildings' flat dark under row 100 ("it should be higher")
"""

import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((240, 240))

from ui.components import status_board  # noqa: E402
from scenes import scene_sleep  # noqa: E402


def art(w, h):
    surface = pygame.Surface((w, h), pygame.SRCALPHA)
    surface.fill((200, 120, 40, 255))
    return surface


class StatusPortrait(unittest.TestCase):
    #: The frames stay alive, as the board holds the game's: its picture
    #: cache goes by the surface's id, which a freed one hands on
    held = []

    def picture(self, w, h, scale):
        pet = SimpleNamespace(state="idle", name=f"art {w}x{h}", module="X")
        frame = art(w, h)
        self.held.append(frame)
        with patch.object(status_board, "pet_frame", lambda _pet, _frame: frame):
            return status_board.pet_pic(pet, scale, 0.0)

    def test_a_wide_kun_form_takes_the_same_scale(self):
        self.assertEqual(self.picture(19, 16, 3).get_size(), (57, 48))
        self.assertEqual(self.picture(17, 16, 2).get_size(), (34, 32))

    def test_a_dot_digimon_is_unchanged(self):
        self.assertEqual(self.picture(16, 16, 3).get_size(), (48, 48))

    def test_hd_art_keeps_its_own_size(self):
        self.assertEqual(self.picture(54, 48, 3).get_size(), (54, 48))
        self.assertEqual(self.picture(54, 48, 2).get_size(), (27, 24))


class DinoKunEffort(unittest.TestCase):
    def test_no_effort_in_the_status(self):
        path = os.path.join(REPO_ROOT, "modules", "DINOKUN", "module.json")
        if not os.path.exists(path):
            self.skipTest("DINOKUN is not installed")
        with open(path, encoding="utf-8") as fh:
            stats = [s.strip() for s in json.load(fh)["visible_stats"].split(",")]
        self.assertNotIn("Effort", stats)
        self.assertIn("Temperature", stats)


class SleepShimmer(unittest.TestCase):
    def test_it_runs_over_the_sky_and_the_skyline(self):
        self.assertGreaterEqual(scene_sleep.SHIMMER_TOP, 0)
        self.assertLessEqual(scene_sleep.SHIMMER_BOTTOM, 110, "under row 100 the sky picture is flat dark")
        self.assertLess(scene_sleep.SHIMMER_TOP, scene_sleep.SHIMMER_BOTTOM)


if __name__ == "__main__":
    unittest.main()
