"""What undoes the Mini Xros Wars' DigiXros, and what never grants one
(2026-11-24; nhoko's page, utilities/XWM/sources/nhoko_minix.txt):

  death_losses_in_row         battles lost in a row in one form that kill, or
                              that a death route takes instead ("losing battle
                              after battle releases the DigiXros"); 0 none
  death_route_keeps_ailments  a death route leaves the pet ill ("it stays
                              sick or injured" after the release)
  battle_pvp_defeat_tags      PvP battles count defeat tags; off on the Mini
                              Xros Wars ("the C Battle gives no DigiXros")

and the XWM module the builder writes (utilities/XWM/build_xwm.py).
"""
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[3]
MODULES = ROOT / 'modules'
sys.path.insert(0, str(ROOT / 'src'))
from core import runtime_globals  # noqa: E402
from models.game_module import GameModule  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from services.android_pet_rules import AndroidPetRules  # noqa: E402
from utils import ailments, care_rules  # noqa: E402

sys.path.insert(0, str(ROOT / 'tests' / 'unit' / 'android'))
from test_android_offline import module, pet  # noqa: E402

RELEASE = {"to": "Shoutmon", "at_death": 100}


class LossesInRow(unittest.TestCase):
    def test_a_win_ends_the_run_and_a_loss_adds_one(self):
        p = SimpleNamespace()
        for won in (False, False, True, False):
            care_rules.note_battle(p, won)
        self.assertEqual(p.losses_in_row, 1)

    def test_the_limit_kills_and_zero_never(self):
        p = SimpleNamespace(losses_in_row=3)
        self.assertTrue(care_rules.losses_kill(p, SimpleNamespace(death_losses_in_row=3)))
        self.assertFalse(care_rules.losses_kill(p, SimpleNamespace(death_losses_in_row=4)))
        self.assertFalse(care_rules.losses_kill(p, SimpleNamespace(death_losses_in_row=0)))
        self.assertFalse(care_rules.losses_kill(p, SimpleNamespace()))

    def test_a_save_takes_one_loss_back(self):
        p = SimpleNamespace(losses_in_row=3)
        care_rules.undo_loss(p)
        self.assertEqual(p.losses_in_row, 2)


class KeptAilment(unittest.TestCase):
    def evolved(self, keeps, heal_doses=1, sick=2):
        p = SimpleNamespace(sick=sick, injury=0, sick_total=4, injury_total=0,
                            care_sick_mistake_timer=400, care_injury_mistake_timer=0)
        before = ailments.held(p)
        ailments.reset(p)  # what evolve_to does
        p.heal_doses = heal_doses
        kept = ailments.keep(p, before, SimpleNamespace(death_route_keeps_ailments=keeps))
        return p, kept

    def test_the_release_leaves_it_ill_with_its_clock_and_counts_new(self):
        p, kept = self.evolved(True)
        self.assertTrue(kept)
        self.assertEqual((p.sick, p.sick_total, p.care_sick_mistake_timer), (2, 0, 0))

    def test_off_it_is_healed_as_by_any_evolution(self):
        p, kept = self.evolved(False)
        self.assertFalse(kept)
        self.assertEqual(p.sick, 0)

    def test_a_form_that_cannot_be_ill_is_not(self):
        p, kept = self.evolved(True, heal_doses=0)
        self.assertFalse(kept)
        self.assertEqual(p.sick, 0)


class Pets(unittest.TestCase):
    def setUp(self):
        for target, value in (('game_console', SimpleNamespace(log=lambda *_: None)),
                              ('game_sound', SimpleNamespace(play=lambda *_: None))):
            p = patch.object(runtime_globals, target, value)
            p.start()
            self.addCleanup(p.stop)
        self.mod = module(failed_evolution_double_needs=False, death_losses_in_row=3,
                          death_route_keeps_ailments=True, battle_pvp_defeat_tags=False,
                          get_monster=lambda name, version=None: {"name": name, "tags": [name]})
        p = patch('models.game_pet.get_module', return_value=self.mod)
        p.start()
        self.addCleanup(p.stop)
        for name in ('_deduct_battle_cost', '_gcell_event', '_battle_health',
                     '_apply_reliability_event', 'set_state'):
            p = patch.object(GamePet, name)
            p.start()
            self.addCleanup(p.stop)

    def starter(self, **fields):
        state = dict(evolve=[RELEASE], tag_defeats={}, losses_in_row=0, heal_doses=1)
        state.update(fields)
        return pet(self.mod, **state)

    def test_a_connection_win_counts_no_defeat_tag(self):
        p = self.starter()
        rival = SimpleNamespace(module="Test", name="Pickmon", version=1)
        p.finish_versus(True, opponent=rival, connection=True)
        p.finish_versus(True, opponent=rival)
        self.assertEqual(p.tag_defeats, {})

    def test_a_module_that_counts_them_still_does(self):
        self.mod.battle_pvp_defeat_tags = True
        p = self.starter()
        p.finish_versus(True, opponent=SimpleNamespace(module="Test", name="Pickmon", version=1),
                        connection=True)
        self.assertEqual(p.tag_defeats, {"Pickmon": 1})

    def test_an_adventure_win_still_counts_it(self):
        p = self.starter()
        p.finish_battle(True, SimpleNamespace(stage=2, name="Pickmon", version=1), 1)
        self.assertEqual(p.tag_defeats, {"Pickmon": 1})

    def test_adventure_and_pvp_losses_run_together_and_a_win_ends_them(self):
        p = self.starter()
        enemy = SimpleNamespace(stage=4, name="Starmon", version=1)
        p.finish_battle(False, enemy, 1)
        p.finish_versus(False, opponent=None, connection=True)
        self.assertEqual(p.losses_in_row, 2)
        p.finish_battle(True, enemy, 1)
        self.assertEqual(p.losses_in_row, 0)

    def test_the_third_loss_in_a_row_is_a_death_the_route_takes(self):
        p = self.starter(losses_in_row=3, death_save_immunity=0, dying=False, state="idle")
        with patch('utils.lifespan_rules.death_cause', return_value=""):
            self.assertTrue(p.check_death_conditions())
        p.losses_in_row = 2
        with patch('utils.lifespan_rules.death_cause', return_value=""):
            self.assertFalse(p.check_death_conditions())

    def test_the_release_keeps_the_sickness(self):
        p = self.starter(sick=1, care_sick_mistake_timer=361, sick_total=1)
        p.find_evolution = Mock(return_value=(RELEASE, {"name": "Shoutmon"}))
        with patch.object(GamePet, '_apply_evolution', side_effect=lambda evo: ailments.reset(p)):
            self.assertTrue(p._death_evolution())
        self.assertEqual((p.sick, p.care_sick_mistake_timer), (1, 0))

    def test_reset_variables_starts_a_form_with_no_losses(self):
        p = self.starter(losses_in_row=2)
        p.reset_variables()
        self.assertEqual(p.losses_in_row, 0)


class Android(unittest.TestCase):
    def test_the_offline_release_keeps_the_sickness_too(self):
        mod = SimpleNamespace(death_route_keeps_ailments=True)
        p = AndroidPetRules.__new__(AndroidPetRules)
        p.name, p.module, p.evolve, p.heal_doses = "Shoutmon X5", "XWM", [RELEASE], 1
        p.sick, p.injury, p.sick_total, p.injury_total = 0, 1, 0, 1
        p.care_sick_mistake_timer, p.care_injury_mistake_timer = 0, 400
        p.world = SimpleNamespace(log=Mock(), get_module=lambda name: mod)
        p.find_evolution = Mock(return_value=RELEASE)
        p._apply_evolution = Mock(side_effect=lambda evo: ailments.reset(p))
        self.assertTrue(p.death_evolution())
        self.assertEqual((p.injury, p.care_injury_mistake_timer), (1, 0))

    def test_the_offline_copy_reads_the_losses(self):
        src = (ROOT / 'src' / 'services' / 'android_pet_rules.py').read_text(encoding='utf-8')
        self.assertIn("care_rules.losses_kill(self, module)", src)
        self.assertIn("self.losses_in_row = 0", src)


@unittest.skipUnless((MODULES / 'XWM' / 'module.json').exists(), "modules/ is gitignored")
class XwmModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((MODULES / 'XWM' / 'module.json').read_text(encoding='utf-8-sig'))
        cls.monsters = json.loads((MODULES / 'XWM' / 'monster.json').read_text(encoding='utf-8-sig'))['monster']

    def test_nhokos_rules_and_dmcomms_measurement(self):
        m = self.data
        self.assertFalse(m["battle_pvp_defeat_tags"])
        self.assertTrue(m["death_route_keeps_ailments"])
        self.assertFalse(m["care_can_battle_while_sick"])
        self.assertFalse(m["care_can_battle_while_injured"])
        # No count from any source: off until the device is captured.
        self.assertEqual(m["death_losses_in_row"], 0)
        self.assertEqual((m["death_save_by"], m["lifespan_rule"]), ("Nothing", "None"))
        self.assertNotIn("Weight", m["visible_stats"].split(","))

    def test_the_loader_reads_them(self):
        loaded = GameModule(str(MODULES / 'XWM'))
        self.assertFalse(loaded.battle_pvp_defeat_tags)
        self.assertTrue(loaded.death_route_keeps_ailments)
        self.assertEqual(loaded.death_losses_in_row, 0)

    def test_every_raisable_form_releases_to_its_starter_and_asks_first(self):
        # The index is the device's slot (2026-12-10): the starter is slot 1.
        starters = {r["version"]: r["name"] for r in self.monsters if r["index"] == 1}
        for r in self.monsters:
            if r["stage"] == 0 or r.get("availability") == "Unobtainable":
                continue
            routes = r["evolve"]
            self.assertEqual(routes[-1], {"to": starters[r["version"]], "at_death": 100}, r["name"])
            for route in routes[:-1]:
                self.assertTrue(route.get("confirm") and route.get("defeat_tag"), (r["name"], route))

    def test_materials_are_tagged_and_unobtainable(self):
        materials = {route["defeat_tag"] for r in self.monsters for route in r["evolve"]
                     if route.get("defeat_tag")}
        for r in self.monsters:
            if r["name"] in materials:
                self.assertEqual(r.get("availability"), "Unobtainable", r["name"])
                self.assertEqual(r.get("tags"), [r["name"]])


class Defaults(unittest.TestCase):
    def test_other_modules_are_unchanged(self):
        """A module that names none of the three keeps the old behaviour."""
        src = (ROOT / 'src' / 'models' / 'game_module.py').read_text(encoding='utf-8')
        self.assertIn('data.get("death_losses_in_row", 0)', src)
        self.assertIn('data.get("death_route_keeps_ailments", False)', src)
        self.assertIn('data.get("battle_pvp_defeat_tags", True)', src)


if __name__ == '__main__':
    unittest.main()
