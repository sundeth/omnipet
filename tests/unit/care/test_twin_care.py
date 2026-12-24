"""
The Digimon Twin's care rules (TWIN_TODO; owner's decisions of 2026-11-21):
Burpmon, Strength alone draining overnight, the special foods gone at midnight,
care mistakes that kill per kind, the Baby I's fixed hour, the Timer, the Bomb
counted when received, the one-time Special Digitama, and the module's data.
"""
import datetime
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

from battle.sim import twin_wire  # noqa: E402
from core import game_globals, runtime_globals  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from services.android_offline import OfflineWorld  # noqa: E402
from utils import care_rules, event_communication as ec, evolution_rules, inventory_utils, item_effects  # noqa: E402
from utils.egg_rules import EggRules  # noqa: E402

TWIN_DIR = os.path.join(REPO_ROOT, "modules", "TWIN")


def module(**overrides):
    data = dict(name="TWIN", unlocks=[], visible_stats=["Age", "Weight", "Hunger", "Strength"], traited_egg_starting_level=1,
                use_condition_hearts=False, care_99g_effect="Burpmon",
                meat_care_mistake_time=3, protein_care_mistake_time=3, meat_hunger_gain=1,
                meat_weight_gain=1, protein_weight_gain=1, protein_strengh_gain=1, protein_dp_gain=0,
                protein_overdose_max=12, overfeed_timer=20, can_eat_sleeping=True,
                care_block_actions_when_sleeping=False, strength_max=15,
                sleep_care_mistake_timer=3, death_max_injuries=0, death_sick_timer=0,
                death_hunger_timer=0, death_strength_timer=0, death_stage45_mistake=0,
                death_stage67_mistake=0, death_starvation_count=0, death_care_mistake=20,
                death_old_age=0, death_save_by="Nothing", death_save_amount=0,
                death_save_seconds=60, death_save_chance=100, injury_chance_step=1,
                injury_chance_rule="Care", care_poop_chance=[100, 0, 0, 0], care_poop_sickness_count=0,
                traited_egg_rule="None", get_monster=lambda *_: None, get_all_monsters=lambda: [],
                load_events_json=lambda: [], get_friend_encounters=lambda: [], use_gcells=False,
                battle_cost_type="Hunger", battle_cost_amount=1, items=[],
                care_needs_decay_while_sleeping=True)
    data.update(overrides)
    return SimpleNamespace(**data)


def species(**overrides):
    data = dict(module="TWIN", name="Agumon", stage=3, version=1, special=False, evolve=[],
                time=999999, min_weight=10, stomach=8, hunger_loss=10, strength_loss=15,
                power=10, attribute="Va", energy=0, poop_timer=30, atk_main=1,
                injury_probability=10, heal_doses=1)
    data.update(overrides)
    return data


class Base(unittest.TestCase):
    MODULE = None

    def setUp(self):
        self.mod = self.MODULE or module()
        for target, kwargs in (
                ("models.game_pet.get_module", {"return_value": self.mod}),
                ("utils.item_effects.get_module", {"return_value": self.mod})):
            patcher = patch(target, **kwargs)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name, value in (("game_console", SimpleNamespace(log=lambda *_: None)),
                            ("game_sound", SimpleNamespace(play=lambda *_: None))):
            patcher = patch.object(runtime_globals, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name in ("load_sprite", "begin_position", "_load_burpmon_sprite"):
            patcher = patch.object(GamePet, name)
            patcher.start()
            self.addCleanup(patcher.stop)

    def pet(self, **fields):
        data = {k: fields.pop(k) for k in list(fields) if k in species()}
        pet = GamePet(species(**data))
        pet.hunger, pet.strength, pet.weight = 4, 4, 20
        pet.__dict__.update(fields)
        return pet


class Burpmon(Base):
    def test_over_80_and_out_at_65(self):
        pet = self.pet(weight=80)
        pet.update_99g_effect()
        self.assertFalse(pet.burpmon_active, "80 G is not over 80 G")
        pet.weight = 81
        pet.update_99g_effect()
        self.assertTrue(pet.burpmon_active)
        pet.weight = 66
        pet.update_99g_effect()
        self.assertTrue(pet.burpmon_active, "it holds until 65 G")
        pet.weight = 65
        pet.update_99g_effect()
        self.assertFalse(pet.burpmon_active)

    def test_each_change_keeps_the_form_it_leaves(self):
        """Into Burpmon and out of it, the form it leaves goes to the main
        screen's change scene (runtime_globals.burpmon_changes; owner,
        2026-12-06: the Digimon shakes, then three smoke pictures); a pet
        whose pictures are not loaded (a save being read) leaves none."""
        pet = self.pet(weight=81)
        old = ["vegiemon %d" % k for k in range(15)]
        pairs = {0: "vegiemon 0R"}                       # its own right-facing drawings
        with patch.dict(runtime_globals.pet_sprites, {pet: old}), \
                patch.dict(runtime_globals.pet_sprites_right, {pet: pairs}), \
                patch.object(runtime_globals, "burpmon_changes", {}, create=True):
            pet.update_99g_effect()
            self.assertTrue(pet.burpmon_active)
            self.assertEqual(runtime_globals.burpmon_changes[pet],
                             {"frames": old, "right": pairs, "module": pet.module})
            runtime_globals.burpmon_changes.clear()
            runtime_globals.pet_sprites[pet] = ["burpmon"]
            pet.weight = 65
            pet.update_99g_effect()
            self.assertEqual(runtime_globals.burpmon_changes[pet]["frames"], ["burpmon"], "and out of it")
            runtime_globals.burpmon_changes.clear()
            pet.weight = 70
            pet.update_99g_effect()
            self.assertEqual(runtime_globals.burpmon_changes, {}, "no change, no scene")
            other = self.pet(weight=40)
            other.become_burpmon()
            self.assertTrue(other.burpmon_active)
            self.assertNotIn(other, runtime_globals.burpmon_changes, "no pictures loaded: no scene")

    def test_an_event_makes_one_at_exactly_80(self):
        pet = self.pet(weight=30)
        ec._make_burpmon(pet)
        pet.update_99g_effect()
        self.assertEqual((pet.weight, pet.burpmon_active), (80, True))

    def test_it_cannot_become_full_or_gain_strength(self):
        pet = self.pet(weight=85, burpmon_active=True, hunger=7, stomach=8, strength=2)
        pet.check_disturbed_sleep = Mock()
        self.assertFalse(pet.set_eating("hunger", 1))
        self.assertEqual(pet.hunger, 7)
        self.assertEqual(pet.overfeed, 0, "a Burpmon short of full is not overfed")
        pet.hunger = 3
        self.assertTrue(pet.set_eating("hunger", 9, 0))
        self.assertEqual(pet.hunger, 7)
        self.assertTrue(pet.set_eating("strength", 5, 0))
        self.assertEqual(pet.strength, 2)
        self.assertFalse(item_effects.apply_status(pet, "strength", 5))
        self.assertFalse(item_effects.apply_status(pet, "hunger", 5))

    def test_it_cannot_battle_or_evolve(self):
        pet = self.pet(weight=85, burpmon_active=True, time=1, _evol_minutes=5,
                       evolve=[{"to": "Greymon"}])
        self.assertEqual(pet.battle_block_reason(), "burpmon")
        pet._apply_evolution = Mock()
        pet.update_evolution()
        pet._apply_evolution.assert_not_called()
        self.assertFalse(pet.can_evolve())

    def test_training_takes_it_down_without_strength(self):
        self.mod.training_effort_gain = [1, 1, 1, 1]
        self.mod.training_strength_gain = [0, 2, 3, 4]
        self.mod.training_weight_loss = [1, 2, 3, 4]
        pet = self.pet(weight=85, burpmon_active=True, strength=2)
        pet.set_state = Mock()
        pet._apply_reliability_event = Mock()
        pet._gcell_event = Mock()
        pet.finish_training(True, 3)
        self.assertEqual((pet.strength, pet.weight), (2, 81))


class Overnight(Base):
    def test_strength_drains_and_hunger_does_not(self):
        pet = self.pet(hunger=4, strength=4, _cd_hunger=1, _cd_strength=1, state="nap")
        with patch.object(GamePet, "should_sleep", return_value=True):
            pet.update_needs(1)
        self.assertEqual((pet.hunger, pet.strength), (4, 3))

    def test_the_android_copy_agrees_asleep(self):
        with patch("models.game_pet.get_module", return_value=self.mod):
            pet = self.pet(android_id="p", x=0, y=0, hunger=4, strength=4,
                           _cd_hunger=1, _cd_strength=1, state="nap", sleeps="21:00", wakes="08:00")
        at = datetime.datetime(2026, 11, 21, 23).timestamp()
        import random
        import time
        mono = time.monotonic()
        pet._rt_origin = mono
        pet._last_age_date = datetime.datetime.fromtimestamp(at).date()
        state = dict(at=at, generation="t", rng=random.Random(1).getstate(),
                     pets=[pet.android_offline_snapshot(at, mono)], poop_list=[], unlocks={}, traited=[],
                     gcell_fragments=[], quests=[], friends={}, digidex=[], friend_event_pending=None,
                     xai=3, xai_date=datetime.datetime.fromtimestamp(at).date(), event=None, event_time=60)
        world = OfflineWorld(state, {"TWIN": self.mod}).advance(at + 60)
        self.assertEqual((world.pet_list[0].hunger, world.pet_list[0].strength), (4, 3))


class Midnight(unittest.TestCase):
    def setUp(self):
        food = SimpleNamespace(id="Apple", expires_at_midnight=True)
        keep = SimpleNamespace(id="Potion", expires_at_midnight=False)
        for target, name, value in (
                (runtime_globals, "game_modules", {"TWIN": SimpleNamespace(items=[food, keep])}),
                (runtime_globals, "game_console", SimpleNamespace(log=lambda *_: None)),
                (game_globals, "inventory", {"Apple": 2, "Potion": 3})):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(game_globals, "items_day", "2026-11-21", create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_same_day_nothing_goes(self):
        self.assertEqual(inventory_utils.expire_midnight_items(datetime.date(2026, 11, 21)), [])
        self.assertEqual(game_globals.inventory["Apple"], 2)

    def test_a_new_day_takes_only_the_day_items(self):
        self.assertEqual(inventory_utils.expire_midnight_items(datetime.date(2026, 11, 22)), ["Apple"])
        self.assertEqual(game_globals.inventory, {"Potion": 3})

    def test_a_clock_set_back_or_a_first_check_takes_nothing(self):
        inventory_utils.expire_midnight_items(datetime.date(2026, 11, 20))
        self.assertIn("Apple", game_globals.inventory)
        game_globals.items_day = None
        inventory_utils.expire_midnight_items(datetime.date(2026, 11, 22))
        self.assertIn("Apple", game_globals.inventory)


class MistakesByKind(Base):
    MODULE = module(death_mistakes_per_kind=True)

    def test_twenty_mixed_do_not_kill_twenty_of_one_do(self):
        pet = self.pet()
        for kind in ["hunger"] * 10 + ["sleep"] * 9 + ["strength"] * 5:
            pet.add_care_mistake(kind)
        self.assertEqual(pet.mistakes, 24)
        self.assertFalse(care_rules.mistakes_kill(pet, self.mod))
        for _ in range(10):
            pet.add_care_mistake("hunger")
        self.assertTrue(care_rules.mistakes_kill(pet, self.mod))

    def test_strength_penalties_alone_never_kill(self):
        pet = self.pet()
        for _ in range(25):
            pet.add_care_mistake("strength")
        self.assertFalse(care_rules.mistakes_kill(pet, self.mod))

    def test_a_disturbance_is_a_bedtime_penalty_and_its_own_count(self):
        pet = self.pet(sleep_disturbances=20)
        self.assertTrue(care_rules.mistakes_kill(pet, self.mod))
        pet = self.pet()
        pet.add_care_mistake("disturbance")
        self.assertEqual(pet.mistake_kinds, {"sleep": 1})

    def test_a_save_takes_one_back(self):
        pet = self.pet(mistakes=20, mistake_kinds={"hunger": 20, "sleep": 3})
        care_rules.undo_mistake(pet, self.mod)
        self.assertEqual((pet.mistakes, pet.mistake_kinds), (19, {"hunger": 19, "sleep": 3}))

    def test_other_modules_keep_the_total(self):
        pet = self.pet(mistakes=20)
        self.assertTrue(care_rules.mistakes_kill(pet, module()))


class BabyHour(unittest.TestCase):
    MOD = module(care_baby_sick_minutes=30, care_baby_nap_minutes=40, care_baby_nap_length=5)

    def baby(self, minutes):
        return SimpleNamespace(stage=1, state="idle", form_minutes=minutes, add_ailment=Mock(),
                               set_state=Mock(), nap_until=None)

    def test_sick_at_30_once(self):
        pet = self.baby(30)
        care_rules.update_baby_hour(pet, self.MOD, 1, datetime.datetime(2026, 11, 21, 12))
        pet.add_ailment.assert_called_once_with("sick")
        pet = self.baby(31)
        care_rules.update_baby_hour(pet, self.MOD, 1, datetime.datetime(2026, 11, 21, 12))
        pet.add_ailment.assert_not_called()

    def test_asleep_at_40_for_5(self):
        pet = self.baby(40)
        now = datetime.datetime(2026, 11, 21, 12)
        care_rules.update_baby_hour(pet, self.MOD, 1, now)
        pet.set_state.assert_called_once_with("nap")
        self.assertEqual(pet.nap_until, now + datetime.timedelta(minutes=5))

    def test_a_batch_of_minutes_still_lands(self):
        pet = self.baby(45)
        care_rules.update_baby_hour(pet, self.MOD, 20, datetime.datetime(2026, 11, 21, 12))
        pet.add_ailment.assert_called_once_with("sick")
        pet.set_state.assert_called_once_with("nap")

    def test_only_a_baby_i_and_it_evolves_uncared(self):
        pet = self.baby(30)
        pet.stage = 2
        care_rules.update_baby_hour(pet, self.MOD, 1, datetime.datetime(2026, 11, 21, 12))
        pet.add_ailment.assert_not_called()
        self.assertFalse(care_rules.evolves_uncared(pet, self.MOD))
        self.assertTrue(care_rules.evolves_uncared(self.baby(1), self.MOD))
        self.assertFalse(care_rules.evolves_uncared(self.baby(1), module()))


class Timer(unittest.TestCase):
    def pet(self, preview=True, match=True):
        evo = {"to": "Greymon"}
        return SimpleNamespace(name="Agumon", evolution_failed=False, burpmon_active=False,
                               preview_evolution=lambda: {"name": "Greymon"} if preview else None,
                               find_evolution=lambda: (evo, {}) if match else None,
                               _apply_evolution=Mock(), set_state=Mock())

    def setUp(self):
        for name, value in (("game_console", SimpleNamespace(log=lambda *_: None)),
                            ("game_message", None)):
            patcher = patch.object(runtime_globals, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.item = SimpleNamespace(name="Timer", effect="timer_evolve")

    def test_a_route_met_evolves_now(self):
        pet = self.pet()
        self.assertTrue(item_effects.apply_pet_effect(self.item, pet))
        pet._apply_evolution.assert_called_once()
        self.assertFalse(pet.evolution_failed)

    def test_a_lost_roll_fails_it_for_good(self):
        pet = self.pet(match=False)
        self.assertTrue(item_effects.apply_pet_effect(self.item, pet))
        self.assertTrue(pet.evolution_failed)
        self.assertFalse(item_effects.timer_can_evolve(pet), "no second Timer")

    def test_nothing_met_keeps_the_timer(self):
        pet = self.pet(preview=False)
        self.assertFalse(item_effects.apply_pet_effect(self.item, pet))
        self.assertFalse(pet.evolution_failed)

    def test_a_burpmon_cannot_use_it(self):
        pet = self.pet()
        pet.burpmon_active = True
        self.assertFalse(item_effects.timer_can_evolve(pet))


class Bomb(Base):
    def setUp(self):
        super().setUp()
        self.mod.items = [SimpleNamespace(name="Bomb", counts_on_receive=True),
                          SimpleNamespace(name="Cake", counts_on_receive=False)]

    def test_it_counts_for_the_pet_that_drew_it(self):
        a, b = self.pet(), self.pet()
        with patch.object(ec, "_give_item", return_value=True):
            ec.apply(ec.EventResult("item", True, items=("Bomb", "Cake")), [a, b], self.mod)
        self.assertEqual((a.item_uses, b.item_uses), ({"Bomb": 1}, {}))

    def test_the_count_survives_an_evolution(self):
        pet = self.pet(item_uses={"Bomb": 5, "Cake": 2})
        pet.reset_variables()
        self.assertEqual(pet.item_uses, {"Bomb": 5})

    def test_the_route_is_taken_at_the_evolution_once_met(self):
        evo = {"to": "Digitamamon", "item": "Bomb", "item_amount": 5}
        self.assertFalse(evolution_rules.received_item_route(evo, self.pet(item_uses={"Bomb": 4}), self.mod))
        self.assertTrue(evolution_rules.received_item_route(evo, self.pet(item_uses={"Bomb": 5}), self.mod))
        other = {"to": "Flamedramon", "item": "Cake"}
        self.assertFalse(evolution_rules.received_item_route(other, self.pet(item_uses={"Cake": 9}), self.mod))

    def test_four_injury_points_are_one_percent(self):
        pet = self.pet(protein_feedings=1)
        self.assertEqual(pet.injury_chance(), 10)
        pet.add_injury_rate(2)
        self.assertEqual(pet.injury_chance(), 10)
        pet.add_injury_rate(1)
        self.assertEqual(pet.injury_chance(), 11)


class SpecialDigitama(unittest.TestCase):
    EGGS = [{"name": "L", "stage": 0, "version": 1, "module": "TWIN"},
            {"name": "L Special", "stage": 0, "version": 3, "module": "TWIN",
             "special": True, "special_key": care_rules.EVENT_EGG_KEY},
            {"name": "R Special", "stage": 0, "version": 4, "module": "TWIN",
             "special": True, "special_key": care_rules.EVENT_EGG_KEY}]

    def setUp(self):
        patcher = patch.object(game_globals, "gcell_fragments", [])
        patcher.start()
        self.addCleanup(patcher.stop)
        self.mod = SimpleNamespace(
            name="TWIN", unlocks=[], get_monsters_by_stage=lambda _stage: list(self.EGGS),
            devices=[{"device_version": 1, "eggs": [{"version": 1}, {"version": 3}]},
                     {"device_version": 2, "eggs": [{"version": 2}, {"version": 4}]}])

    def available(self):
        return [egg["name"] for egg in EggRules._get_available_eggs(EggRules.__new__(EggRules), self.mod)]

    def test_hidden_until_an_event_leaves_it(self):
        self.assertEqual(self.available(), ["L"])

    def test_each_device_gets_its_own_and_it_does_not_stock(self):
        pets = [SimpleNamespace(version=1, device_version=1), SimpleNamespace(version=2, device_version=2)]
        self.assertTrue(ec._open_egg(self.mod, care_rules.EVENT_EGG_KEY, pets))
        self.assertTrue(ec._open_egg(self.mod, care_rules.EVENT_EGG_KEY, pets))
        self.assertEqual(sorted(game_globals.gcell_fragments), ["TWIN@3", "TWIN@4"])
        self.assertEqual(self.available(), ["L", "L Special", "R Special"])

    def test_one_real_twin_link_leaves_only_its_device(self):
        ec._open_egg(self.mod, care_rules.EVENT_EGG_KEY, [SimpleNamespace(version=2, device_version=2)])
        self.assertEqual(game_globals.gcell_fragments, ["TWIN@4"])


@unittest.skipUnless(os.path.isfile(os.path.join(TWIN_DIR, "module.json")), "modules/TWIN not installed")
class TheModule(unittest.TestCase):
    @staticmethod
    def read(name):
        with open(os.path.join(TWIN_DIR, name), encoding="utf-8") as fh:
            return json.load(fh)

    def test_no_adventure_and_no_versus_unlock(self):
        self.assertEqual(self.read("battle.json"), {"format": 2, "journeys": []})
        self.assertFalse([u for u in self.read("module.json")["unlocks"] if u.get("type") == "versus"])

    def test_every_digimon_has_the_device_number(self):
        for monster in self.read("monster.json")["monster"]:
            if monster["stage"] > 0:
                self.assertEqual(monster["index"], twin_wire.species_number(monster["name"]), monster["name"])

    def test_the_special_eggs_are_one_time(self):
        keys = {m["name"]: m["special_key"] for m in self.read("monster.json")["monster"] if m["stage"] == 0}
        self.assertEqual(keys["Twin L Special Digitama"], care_rules.EVENT_EGG_KEY)
        self.assertEqual(keys["Twin R Special Digitama"], care_rules.EVENT_EGG_KEY)
        self.assertEqual(keys["Twin L Digitama"], "")

    def test_the_foods_carry_nhokos_table(self):
        items = {i["name"]: i for i in self.read("item.json")["item"]}
        self.assertTrue(all(i["expires_at_midnight"] for i in items.values()))
        self.assertEqual(items["Medicine"]["weight_gain"], -5)
        self.assertEqual(items["Bomb"]["weight_gain"], -99)
        self.assertTrue(items["Bomb"]["counts_on_receive"])
        self.assertEqual(items["Timer"]["effect"], "timer_evolve")

    def test_an_inherited_egg_adds_10_as_the_minis_does(self):
        """2026-11-24: the Mini's traited_chance_bonus (nhoko: +10% to Perfect)."""
        twin = self.read("module.json")
        self.assertEqual(twin["traited_chance_bonus"], 10)
        mod = SimpleNamespace(traited_chance_bonus=twin["traited_chance_bonus"])
        pet = SimpleNamespace(traited=True)
        self.assertEqual([evolution_rules.route_chance({"chance": c}, pet, mod) for c in (0, 10, 50, 95)],
                         [0, 20, 60, 100])
        self.assertEqual(evolution_rules.route_chance({"chance": 50}, SimpleNamespace(traited=False), mod), 50)

    def test_the_strength_bonus_is_the_protocols_arrows(self):
        """2026-11-24 (owner: "it's the protocol rule"): +4 a full arrow of
        4 points, three paying, the same as the wire's."""
        from core import pet_stats
        self.assertEqual(self.read("module.json")["power_bonus_rule"], "Strength Hearts +12")
        for strength in range(16):
            bonus = pet_stats.power_with_bonus_rule(
                "Strength Hearts +12", 42, stage=4, strength=strength, stomach=10, hunger=4,
                weight=20, level=1, version=1, effort=0, traited=False, shook=False, star=0,
                strength_max=15) - 42
            with self.subTest(strength=strength):
                self.assertEqual(bonus, 4 * min(3, strength // 4))
                self.assertEqual(bonus, twin_wire.strength_bonus(strength))


if __name__ == "__main__":
    unittest.main()
