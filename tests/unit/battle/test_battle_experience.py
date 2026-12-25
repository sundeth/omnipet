"""The experience a won battle pays (2026-11-05).

* A round pet's `experience` (battle.json journeys) is the device's own table
  and is paid as it is, times an EXP Coat's multiplier, with no all-alive
  bonus. Without one the game's formula pays, with the bonus.
* DMX Ver. XA / XB: every quest opponent carries the community table's high
  value (utilities/claude/dmx_experience_20261105.py; the owner: no XAI, the
  high roll). Every other DMX and PENZ opponent carries one inferred from it
  (experience_inferred_20261105.py).
* Only a pet whose module shows "Experience" earns it (owner: the modules
  that use it, DMX and PENZ); a party with none of them is paid none.
"""

import json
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

import pygame  # noqa: E402,F401

from core import game_globals, pet_stats, runtime_globals  # noqa: E402
from models.game_enemy import GameEnemy  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from models import journey as journey_model  # noqa: E402

DMX_BATTLE = os.path.join(REPO_ROOT, "modules", "DMX", "battle.json")
PENZ_BATTLE = os.path.join(REPO_ROOT, "modules", "PENZ", "battle.json")


def enemy(**fields):
    base = dict(name="Mon", power=20, attribute="", area=2, round=1, version=1,
                atk_main=1, atk_alt=0, atk_alt_2=0, handicap=0, id=1, stage=3,
                hp=0, unlock=None, prize=None)
    base.update(fields)
    return GameEnemy(**base)


def formula(stage, power, rnd, area, boss=False):
    return int(2.83 * stage + 0.81 * power + 0.17 * rnd + (0.67 * area) * (6.39 if boss else 0))


class RoundPetFieldTests(unittest.TestCase):
    def test_experience_is_read_and_written_only_when_set(self):
        rp = journey_model.RoundPet.from_dict({"name": "Gabumon", "version": 1, "experience": 26})
        self.assertEqual(rp.experience, 26)
        self.assertEqual(rp.to_dict(), {"name": "Gabumon", "version": 1, "experience": 26})
        plain = journey_model.RoundPet.from_dict({"name": "Gabumon", "version": 1})
        self.assertIsNone(plain.experience)
        self.assertNotIn("experience", plain.to_dict())

    def test_the_enemy_carries_it(self):
        journey = journey_model.Journey(id="x", name="X", module="M")
        rp = journey_model.RoundPet(name="Gabumon", version=1, experience=26)
        record = {"name": "Gabumon", "version": 1, "stage": 3, "power": 16}
        self.assertEqual(journey_model.enemy_fields(journey, 2, 1, rp, record, 10)["experience"], 26)
        rp.experience = None
        self.assertIsNone(journey_model.enemy_fields(journey, 2, 1, rp, record, 10)["experience"])


class PayoutTests(unittest.TestCase):
    def encounter(self, foe, multiplier=None):
        from battle.battle_encounter import BattleEncounter
        encounter = BattleEncounter.__new__(BattleEncounter)
        pet = SimpleNamespace(level=1, stage=3, add_experience=mock.Mock(), finish_battle=mock.Mock())
        encounter.pvp_mode = False
        encounter.victory_status = "Victory"
        encounter.get_battle_effect = (lambda name: {"amount": multiplier} if multiplier and name == "exp_multiplier" else None)
        encounter.battle_player = SimpleNamespace(team1=[pet], team2=[foe], xp=0, bonus=0, level_up=[False])
        encounter.global_battle_log = SimpleNamespace(device1_final=[SimpleNamespace(alive=True)])
        encounter.module = SimpleNamespace(name="DMX", battle_sequential_rounds=True, items=[])
        encounter.boss, encounter.round, encounter.area = False, 1, 2
        encounter.is_special_encounter = False
        encounter.frame_counter = 0
        encounter.journey = journey_model.Journey(
            id="xa_xb", name="Ver. XA / XB", module="DMX",
            areas=[journey_model.Area(area=2, rounds=[journey_model.Round(round=1)])])
        return encounter, pet

    def paid(self, foe, multiplier=None):
        encounter, pet = self.encounter(foe, multiplier)
        with mock.patch.object(game_globals, "currency", {}), \
                mock.patch.object(runtime_globals, "game_console", SimpleNamespace(log=mock.Mock())):
            encounter.process_battle_results()
        return pet.add_experience.call_args[0][0]

    def test_the_devices_experience_is_paid_as_it_is(self):
        self.assertEqual(self.paid(enemy(experience=26)), 26)

    def test_an_exp_coat_doubles_it(self):
        self.assertEqual(self.paid(enemy(experience=26), multiplier=2), 52)

    def test_without_it_the_formula_pays_with_the_all_alive_bonus(self):
        xp = formula(3, 20, 1, 2)
        self.assertEqual(self.paid(enemy()), xp + int(xp * 0.1))

    def test_a_party_that_earns_none_is_paid_none(self):
        encounter, pet = self.encounter(enemy(experience=26))
        pet.tracks_experience = lambda: False
        with mock.patch.object(game_globals, "currency", {}), \
                mock.patch.object(runtime_globals, "game_console", SimpleNamespace(log=mock.Mock())):
            encounter.process_battle_results()
        self.assertEqual((encounter.battle_player.xp, encounter.battle_player.bonus), (0, 0))


class WhoEarnsTests(unittest.TestCase):
    def pet(self, module):
        pet = GamePet.__new__(GamePet)
        pet.module, pet.stage, pet.level, pet.experience = module, 3, 1, 0
        return pet

    def test_only_a_module_showing_experience_earns_it(self):
        self.assertTrue(pet_stats.tracks_experience(["Level", "Experience"]))
        self.assertFalse(pet_stats.tracks_experience(["Level", "Effort"]))
        loaded = {"DMX": SimpleNamespace(visible_stats=["Level", "Experience"]),
                  "DMC": SimpleNamespace(visible_stats=["Age", "Effort"])}
        with mock.patch.object(runtime_globals, "game_modules", loaded):
            dmx, dmc = self.pet("DMX"), self.pet("DMC")
            dmx.add_experience(40)
            dmc.add_experience(40)
        self.assertEqual((dmx.experience, dmc.experience), (40, 0))


@unittest.skipUnless(os.path.exists(DMX_BATTLE), "the DMX module is not installed")
class DmxTableTests(unittest.TestCase):
    def setUp(self):
        with open(DMX_BATTLE, encoding="utf-8") as f:
            data = json.load(f)
        self.journeys = {j.id: j for j in journey_model.parse(data, "DMX")}

    def test_every_xa_xb_opponent_pays_the_tables_high_value(self):
        xa_xb = self.journeys["xa_xb"]
        pets = [p for a in xa_xb.areas for r in a.rounds for p in r.pets]
        self.assertTrue(pets)
        self.assertTrue(all(p.experience for p in pets))
        first = xa_xb.round_at(1, 1).pets[0]
        self.assertEqual((first.name, first.experience), ("Tokomon (X Antibody)", 4))
        last = xa_xb.areas[-1].rounds[-1]
        self.assertTrue(last.boss)
        self.assertEqual((last.pets[0].name, last.pets[0].experience), ("Gallantmon (X Antibody)", 770))

    def test_the_other_lines_take_its_value_for_the_same_species(self):
        xc_xd = self.journeys["xc_xd"]
        pets = [p for a in xc_xd.areas for r in a.rounds for p in r.pets]
        self.assertTrue(pets and all(p.experience for p in pets))
        normal = [p for a in xc_xd.areas for r in a.rounds if not r.boss for p in r.pets
                  if p.name == "Gabumon (X Antibody)"]
        self.assertTrue(normal and all(p.experience == 26 for p in normal))


@unittest.skipUnless(os.path.exists(PENZ_BATTLE), "the PENZ module is not installed")
class PenzTests(unittest.TestCase):
    def test_every_colosseum_opponent_pays_some(self):
        with open(PENZ_BATTLE, encoding="utf-8") as f:
            journeys = journey_model.parse(json.load(f), "PENZ")
        pets = [p for j in journeys for a in j.areas for r in a.rounds for p in r.pets]
        self.assertTrue(pets and all(p.experience for p in pets))


if __name__ == "__main__":
    unittest.main()
