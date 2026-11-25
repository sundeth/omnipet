"""Confirmed defeat routes (the Mini Xros Wars, 2026-10-31): a `defeat_tag`
route with `confirm` is not taken when its defeats are met. The pet holds it
as an offer (`evolution_offer`) the main screen puts to the player: A takes
it, B declines and spends the defeats, so it comes back only after another
win over the tag. It is never taken on the timer, and the Android copy
(services.android_pet_rules) leaves it for the player too.
"""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from core import runtime_globals  # noqa: E402
from models.game_module import _death_save  # noqa: E402,F401  (loads the loader module)
from models.game_pet import GamePet  # noqa: E402
from services.android_pet_rules import AndroidPetRules  # noqa: E402
from utils import evolution_rules  # noqa: E402

sys.path.insert(0, str(ROOT / 'tests' / 'unit' / 'android'))
from test_android_offline import module, pet, species  # noqa: E402

ASKS = {"to": "Guilmon", "defeat_tag": "Pickmon", "confirm": True}
TAKES = {"to": "Guilmon", "defeat_tag": "Pickmon"}


class Rule(unittest.TestCase):
    def test_a_confirm_route_is_immediate_and_never_on_the_timer(self):
        self.assertTrue(evolution_rules.asks_first(ASKS))
        self.assertTrue(evolution_rules.route_wanted(ASKS, "immediate"))
        self.assertFalse(evolution_rules.route_wanted(ASKS, "normal"))
        self.assertTrue(evolution_rules.route_wanted(TAKES, "normal"))
        self.assertFalse(evolution_rules.asks_first(TAKES))


class Pets(unittest.TestCase):
    def setUp(self):
        for target, value in (('game_console', SimpleNamespace(log=lambda *_: None)),
                              ('game_sound', SimpleNamespace(play=lambda *_: None))):
            p = patch.object(runtime_globals, target, value)
            p.start()
            self.addCleanup(p.stop)
        self.mod = module(failed_evolution_double_needs=False,
                          get_monster=lambda name, version=None: species(name))
        p = patch('models.game_pet.get_module', return_value=self.mod)
        p.start()
        self.addCleanup(p.stop)

    def shoutmon(self, route, defeats=1, **fields):
        state = dict(evolve=[route], tag_defeats={"Pickmon": defeats} if defeats else {},
                     _evol_minutes=10, time=0)
        state.update(fields)
        return pet(self.mod, **state)

    def test_met_route_becomes_an_offer(self):
        p = self.shoutmon(ASKS)
        with patch.object(GamePet, '_apply_evolution') as evolve:
            p.update_evolution()
        evolve.assert_not_called()
        self.assertEqual(p.evolution_offer, ASKS)

    def test_no_offer_until_the_material_is_beaten(self):
        p = self.shoutmon(ASKS, defeats=0)
        with patch.object(GamePet, '_apply_evolution') as evolve:
            p.update_evolution()
        evolve.assert_not_called()
        self.assertIsNone(p.evolution_offer)

    def test_accepting_takes_the_route(self):
        p = self.shoutmon(ASKS)
        with patch.object(GamePet, '_apply_evolution') as evolve:
            p.update_evolution()
            self.assertTrue(p.accept_offer())
        evolve.assert_called_once_with(ASKS)
        self.assertIsNone(p.evolution_offer)

    def test_declining_spends_the_defeats(self):
        p = self.shoutmon(ASKS)
        with patch.object(GamePet, '_apply_evolution') as evolve:
            p.update_evolution()
            p.decline_offer()
            p.update_evolution()
        evolve.assert_not_called()
        self.assertIsNone(p.evolution_offer)
        self.assertNotIn("Pickmon", p.tag_defeats)
        self.assertFalse(p.accept_offer())

    def test_a_route_without_confirm_still_evolves_at_once(self):
        p = self.shoutmon(TAKES)
        with patch.object(GamePet, '_apply_evolution') as evolve:
            p.update_evolution()
        evolve.assert_called_once_with(TAKES)
        self.assertIsNone(p.evolution_offer)

    def test_the_android_copy_leaves_it_for_the_player(self):
        p = AndroidPetRules.__new__(AndroidPetRules)
        p.name, p.module, p.evolve = "Shoutmon", "XWM", [ASKS]
        p._evol_minutes, p.time, p.evolution_failed = 10, 0, False
        p.world = SimpleNamespace(log=Mock())
        p.need_care = lambda: False
        p.find_evolution = Mock(side_effect=lambda kind="normal", **_: ASKS if kind == "immediate" else None)
        p._apply_evolution = Mock()
        p.update_evolution()
        p._apply_evolution.assert_not_called()


class Screen(unittest.TestCase):
    def test_the_main_screen_answers_before_anything_else(self):
        """A and B answer the offer before the menu, the pets or an event
        see the press."""
        src = (ROOT / 'src' / 'scenes' / 'scene_maingame.py').read_text(encoding='utf-8')
        handle = src[src.index("    def handle_event(self, event)"):]
        self.assertLess(handle.index("self._answer_offer(event_type, event_data)"),
                        handle.index("Handle event system inputs"))
        self.assertIn("pet.accept_offer()", src)
        self.assertIn("pet.decline_offer()", src)


if __name__ == '__main__':
    unittest.main()
