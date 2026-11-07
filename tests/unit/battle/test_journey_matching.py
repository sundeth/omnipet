"""Who meets whom in a journey round (models.journey.pick;
utilities/claude/docs/journeys.md > Rules).

An OEM pet (of the journey's module, from a device that lists the journey or
lists none) meets its device's round pet; in an adventure, the one of its
own version when its device has several (PENOG's 1.0 and 1.5 and TWIN's
pairs: two versions, one device_version), as the 1.0 rows per version did.
A special round meets one of the device's at random (the iC 20X's
Coliseum). Anyone else meets a random round pet.
"""
import json
import os
import sys
import unittest
from types import SimpleNamespace

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)
MODULES = os.path.join(REPO_ROOT, "modules")

from models import journey as journey_model  # noqa: E402

DEVICES = [
    {"device_version": 1, "eggs": [{"version": 1}]},
    {"device_version": 1, "eggs": [{"version": 2}]},
    {"device_version": 2, "eggs": [{"version": 3}]},
]
PETS = [
    {"name": "Gotsumon", "version": 1, "device_version": 1},
    {"name": "Tentomon", "version": 2, "device_version": 1},
    {"name": "Gabumon", "version": 3, "device_version": 2},
]


def journey(kind="adventure"):
    data = {"format": 2, "journeys": [{"id": "j", "name": "J", "type": kind, "areas": [
        {"area": 1, "rounds": [{"round": 1, "pets": PETS}]}]}]}
    return journey_model.parse(data, "M")[0]


def pet(version, device_version, module="M"):
    return SimpleNamespace(module=module, version=version, device_version=device_version)


class LastChoice:
    """An rng whose choice is the last item, and that records the pool."""
    def choice(self, seq):
        self.pool = [p.name for p in seq]
        return seq[-1]


def met(j, who, rng=None):
    rnd = j.round_at(1, 1)
    return journey_model.pick(j, rnd, who, DEVICES, rng=rng or LastChoice()).name


class Matching(unittest.TestCase):
    def test_an_adventure_pet_meets_its_own_versions_match_on_a_shared_device(self):
        j = journey()
        self.assertEqual(met(j, pet(1, 1)), "Gotsumon")
        self.assertEqual(met(j, pet(2, 1)), "Tentomon")
        self.assertEqual(met(j, pet(3, 2)), "Gabumon")

    def test_without_one_of_its_version_it_meets_the_devices_first(self):
        self.assertEqual(met(journey(), pet(9, 1)), "Gotsumon")

    def test_a_special_round_meets_one_of_its_devices_at_random(self):
        rng = LastChoice()
        self.assertEqual(met(journey("special"), pet(1, 1), rng), "Tentomon")
        self.assertEqual(rng.pool, ["Gotsumon", "Tentomon"])

    def test_another_modules_pet_meets_any_round_pet(self):
        rng = LastChoice()
        self.assertEqual(met(journey(), pet(1, 1, module="X"), rng), "Gabumon")
        self.assertEqual(rng.pool, ["Gotsumon", "Tentomon", "Gabumon"])

    def test_a_device_that_lists_other_journeys_is_not_oem(self):
        devices = [dict(d, journeys=["other"]) for d in DEVICES]
        rng = LastChoice()
        j = journey()
        journey_model.pick(j, j.round_at(1, 1), pet(1, 1), devices, rng=rng)
        self.assertEqual(rng.pool, ["Gotsumon", "Tentomon", "Gabumon"])

    @unittest.skipUnless(os.path.isfile(os.path.join(MODULES, "PENOG", "battle.json")), "PENOG not installed")
    def test_penog_1_5_meets_its_own_enemies(self):
        """PENOG's NSp 1.0 (version 1) and 1.5 (version 2) are one device:
        area 2 round 2 is Gotsumon for the first, Tentomon for the second."""
        def load(name):
            with open(os.path.join(MODULES, "PENOG", name), encoding="utf-8-sig") as fh:
                return json.load(fh)
        j = journey_model.parse(load("battle.json"), "PENOG")[0]
        devices = load("devices.json")
        devices = devices.get("devices", devices) if isinstance(devices, dict) else devices
        rnd = j.round_at(2, 2)
        names = {v: journey_model.pick(j, rnd, pet(v, 1, "PENOG"), devices).name for v in (1, 2)}
        self.assertEqual(names, {1: "Gotsumon", 2: "Tentomon"})


if __name__ == "__main__":
    unittest.main()
