"""The autosave runs every frame: it looks at the disk only when a save is due."""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "support"))
from paths import ROOT  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "src"))
from core import game_globals as gg  # noqa: E402


class AutosaveDisk(unittest.TestCase):
    def run_at(self, seconds_since, accessible=True):
        with patch.object(gg, "_last_save_time", 1000.0), patch.object(gg, "save") as save, \
                patch.object(gg, "_can_access_save_dir", return_value=accessible) as check, \
                patch.object(gg.time, "time", return_value=1000.0 + seconds_since):
            gg.autosave()
            return save.call_count, check.call_count, gg._last_save_time

    def test_nothing_is_read_before_a_save_is_due(self):
        self.assertEqual(self.run_at(gg.AUTOSAVE_INTERVAL_SECONDS - 1), (0, 0, 1000.0))

    def test_a_due_save_is_written(self):
        due = gg.AUTOSAVE_INTERVAL_SECONDS
        self.assertEqual(self.run_at(due), (1, 1, 1000.0 + due))

    def test_a_due_save_waits_for_the_folder(self):
        self.assertEqual(self.run_at(gg.AUTOSAVE_INTERVAL_SECONDS + 5, False), (0, 1, 1000.0))


if __name__ == "__main__":
    unittest.main()
