"""Saved Ver.20th line pets moved to device_version 0-4 (2026-11-23).

Versions A-E go out as 0-4. A pet keeps the device_version it hatched with,
so utils.device_numbering moves a saved one, once, and only when the installed
module's devices.json is on the new numbers.
"""

import os
import sys
import unittest
from types import SimpleNamespace

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from battle.sim import protocol_constants  # noqa: E402
from utils.device_numbering import CURRENT, mark_hatched, migrate  # noqa: E402

NEW = [{"device_version": n} for n in range(5)]
OLD = [{"device_version": n} for n in range(1, 6)]


def devices(table):
    return lambda _module: table


def pet(module="DM20", version=1, device_version=1, **extra):
    return SimpleNamespace(module=module, version=version, device_version=device_version, **extra)


class Migration(unittest.TestCase):
    def test_every_old_number_moves_down_once(self):
        for old in range(1, 6):
            p = pet(version=old, device_version=old)
            self.assertTrue(migrate(p, devices(NEW)))
            self.assertEqual(p.device_version, old - 1)
            self.assertEqual(p.device_numbering, CURRENT)
            self.assertFalse(migrate(p, devices(NEW)))
            self.assertEqual(p.device_version, old - 1)

    def test_a_form_of_another_version_still_moves(self):
        p = pet(version=9, device_version=3)
        self.assertTrue(migrate(p, devices(NEW)))
        self.assertEqual(p.device_version, 2)

    def test_a_moved_pet_matching_its_version_is_not_moved_again(self):
        p = pet(version=2, device_version=2, device_numbering=CURRENT)
        self.assertFalse(migrate(p, devices(NEW)))
        self.assertEqual(p.device_version, 2)

    def test_a_number_that_never_named_a_device_stays(self):
        p = pet(version=9, device_version=9)
        self.assertFalse(migrate(p, devices(NEW)))
        self.assertEqual(p.device_version, 9)
        self.assertEqual(p.device_numbering, CURRENT)

    def test_waits_for_the_new_module(self):
        p = pet(version=3, device_version=3)
        self.assertFalse(migrate(p, devices(OLD)))
        self.assertEqual(p.device_version, 3)
        self.assertEqual(getattr(p, "device_numbering", 0), 0)
        self.assertTrue(migrate(p, devices(NEW)))
        self.assertEqual(p.device_version, 2)

    def test_a_missing_module_waits(self):
        p = pet(version=3, device_version=3)
        self.assertFalse(migrate(p, devices(None)))
        self.assertEqual(p.device_version, 3)

    def test_the_mirror_module_moves_too(self):
        p = pet(module="DMVR", version=2, device_version=2)
        self.assertTrue(migrate(p, devices(NEW)))
        self.assertEqual(p.device_version, 1)

    def test_other_modules_are_only_marked(self):
        p = pet(module="PEN20", version=3, device_version=3)
        self.assertFalse(migrate(p, devices(NEW)))
        self.assertEqual(p.device_version, 3)
        self.assertEqual(p.device_numbering, CURRENT)

    def test_a_pet_hatched_on_the_new_module_is_not_moved(self):
        p = pet(version=3, device_version=2)
        mark_hatched(p, devices(NEW))
        self.assertFalse(migrate(p, devices(NEW)))
        self.assertEqual(p.device_version, 2)

    def test_a_pet_hatched_on_the_old_module_moves_when_it_updates(self):
        p = pet(version=3, device_version=3)
        mark_hatched(p, devices(OLD))
        self.assertTrue(migrate(p, devices(NEW)))
        self.assertEqual(p.device_version, 2)


class Wire(unittest.TestCase):
    def test_versions_a_to_e_go_out_as_0_to_4(self):
        for device_version in range(5):
            self.assertEqual(protocol_constants.clamp_oem_version("DM20", device_version), device_version)

    def test_the_wire_version_never_filters_the_roster(self):
        for wire in range(6):
            self.assertIsNone(protocol_constants.module_versions_for_wire("DM20", wire))

    def test_pen20_keeps_its_own_numbers(self):
        self.assertEqual(protocol_constants.VERSION_RANGES["PEN20"], (1, 4))


if __name__ == "__main__":
    unittest.main()
