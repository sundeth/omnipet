"""The Digimon Twin's Event Communication (src/utils/event_communication.py).

The rules: who may link and how (a group of the party's pets together, or
one pet with a real Twin through an adapter: the owner, 2026-11-06), the
roll (one outcome for the group; on a Random Feed each pet draws its own
item, as the two Twins did in 6 of the 7 Feeds of the owner's 2026-11-06
video), and what an Event does (cost, counter, outcome, sickness and
Burpmon crossing the link). Checked on stand-in pets and, where modules/ is
present, against TWIN's own table.
"""

import os
import random
import sys
import unittest
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
MODULES = os.path.join(REPO_ROOT, "modules")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from utils import event_communication as ec  # noqa: E402

TABLE = [
    {"outcome": "fill_hunger", "item": "", "chance": 25, "cross_version": True},
    {"outcome": "fill_strength", "item": "", "chance": 20, "cross_version": True},
    {"outcome": "item", "item": "Apple", "chance": 15, "cross_version": True},
    {"outcome": "item", "item": "Medicine", "chance": 15, "cross_version": True},
    {"outcome": "item", "item": "Cake", "chance": 10, "cross_version": True},
    {"outcome": "item", "item": "Bomb", "chance": 5, "cross_version": True},
    {"outcome": "item", "item": "Timer", "chance": 5, "cross_version": True},
    {"outcome": "egg", "item": "", "chance": 5, "cross_version": True},
    {"outcome": "item", "item": "Banana", "chance": 100, "cross_version": False},
]
DEVICES = [
    {"device_version": 1, "eggs": [{"version": 1}, {"version": 3}]},
    {"device_version": 2, "eggs": [{"version": 2}, {"version": 4}]},
]


def module(**overrides):
    data = dict(name="TWIN", event_communication=True, event_communication_outcomes=TABLE,
                devices=DEVICES, battle_cost_type="Nothing", battle_cost_amount=0,
                care_99g_effect="Burpmon", unlocks=[{"name": "special_egg", "type": "versus"}],
                get_monsters_by_stage=lambda stage: [
                    {"name": "Twin L Digitama", "stage": 0, "special_key": ""},
                    {"name": "Twin L Special Digitama", "stage": 0, "special_key": "special_egg"}])
    data.update(overrides)
    return SimpleNamespace(**data)


def pet(name="A", **fields):
    data = dict(name=name, module="TWIN", stage=3, state="idle", version=1, hunger=2, stomach=8,
                strength=1, weight=20, dp=0, sick=0, injury=0, sick_total=0, injury_total=0,
                heal_doses=1, event_communications=0, burpmon_active=False)
    data.update(fields)
    return SimpleNamespace(**data)


class Linking(unittest.TestCase):
    def test_baby_ii_and_up_awake_and_not_injured(self):
        self.assertIsNone(ec.block_reason(pet(stage=2)))
        for fields, reason in ((dict(stage=1), "stage=1"), (dict(stage=0), "stage=0"),
                               (dict(state="dead"), "dead"), (dict(injury=1), "injured"),
                               (dict(state="nap"), "asleep")):
            with self.subTest(**fields):
                self.assertEqual(ec.block_reason(pet(**fields)), reason)
        self.assertIsNone(ec.block_reason(pet(sick=1)), "a sick Twin can communicate (manual)")

    def test_a_pair_shares_the_module(self):
        mod = module()
        a = pet("A")
        self.assertIsNone(ec.group_reason([a, pet("B")], mod))
        self.assertEqual(ec.group_reason([a, a], mod), "two pets needed")
        self.assertEqual(ec.group_reason([a, pet("B", module="DMM")], mod), "different modules")
        self.assertEqual(ec.group_reason([a, pet("B")], module(event_communication=False)),
                         "no event communication")
        self.assertEqual(ec.group_reason([a, pet("B", injury=1)], mod), "B: injured")

    def test_a_group_links_together(self):
        mod = module()
        a, b, c = pet("A"), pet("B", version=2), pet("C")
        self.assertIsNone(ec.group_reason([a, b, c], mod))
        self.assertEqual(ec.group_reason([a], mod), "two pets needed")
        self.assertEqual(ec.group_reason([a, b, pet("D", state="nap")], mod), "D: asleep")

    def test_the_hubs_modes(self):
        """Owner, 2026-11-06: no pet, no Event; one pet, a real Twin through
        an adapter or nothing; two or more, the adapter's link (one picked)
        or all of them together."""
        mod = module()
        dmm = pet("X", module="DMM")
        cases = (([dmm], False, ec.NONE), ([dmm], True, ec.NONE),
                 ([pet("A"), dmm], False, ec.OFFLINE), ([pet("A"), dmm], True, ec.SERIAL),
                 ([pet("A"), pet("B")], False, ec.LOCAL), ([pet("A"), pet("B")], True, ec.SERIAL),
                 ([pet("A"), pet("B"), pet("C")], False, ec.LOCAL))
        for pets, serial, expected in cases:
            with self.subTest(pets=len(pets), serial=serial):
                self.assertEqual(ec.mode(pets, mod, serial), expected)
        self.assertEqual(ec.mode([pet("A"), pet("B")], module(event_communication=False), True),
                         ec.NONE)

    def test_one_pet_links_with_a_real_device(self):
        mod = module()
        self.assertIsNone(ec.link_reason(pet("A"), mod))
        self.assertEqual(ec.link_reason(pet("A", stage=1), mod), "A: stage=1")
        self.assertEqual(ec.link_reason(pet("A", module="DMM"), mod), "no event communication")


class Devices(unittest.TestCase):
    def test_the_device_not_the_version(self):
        mod = module()
        normal_l, special_l, normal_r = pet(version=1), pet(version=3), pet(version=2)
        self.assertFalse(ec.group_cross([normal_l, special_l], mod),
                         "an L Digitama's pet and an L Special's are one device: the Banana")
        self.assertTrue(ec.group_cross([normal_l, normal_r], mod))
        self.assertTrue(ec.group_cross([special_l, pet(version=4)], mod))

    def test_the_pets_own_device_version_first(self):
        mod = module()
        self.assertTrue(ec.group_cross([pet(version=1, device_version=1), pet(version=1, device_version=2)], mod))

    def test_sides(self):
        """The first pet's device on the left; one device split, the extra
        on the left (the owner's three in a Feed: two left, one right)."""
        mod = module()
        l1, l2, l3, r1 = pet("L1"), pet("L2", version=3), pet("L3"), pet("R1", version=2)
        self.assertEqual(ec.sides([l1, r1, l2], mod), ([l1, l2], [r1]))
        self.assertEqual(ec.sides([r1, l1, l2], mod), ([r1], [l1, l2]))
        self.assertEqual(ec.sides([l1, l2, l3], mod), ([l1, l2], [l3]))
        self.assertTrue(ec.group_cross([l1, l2, r1], mod))
        self.assertFalse(ec.group_cross([l1, l2, l3], mod))


class Roll(unittest.TestCase):
    def test_rows_by_side(self):
        mod = module()
        self.assertEqual(sum(r["chance"] for r in ec.rows_for(mod, True)), 100)
        self.assertEqual([r["item"] for r in ec.rows_for(mod, False)], ["Banana"])

    def test_same_device_gives_both_the_banana(self):
        result = ec.roll(module(), False, random.Random(1))
        self.assertEqual((result.outcome, result.items), ("item", ("Banana", "Banana")))

    def test_the_item_rows_are_one_outcome_drawn_per_pet(self):
        rng = random.Random(20261106)
        outcomes, items, differ, feeds = Counter(), Counter(), 0, 0
        for _ in range(20000):
            result = ec.roll(module(), True, rng)
            outcomes[result.outcome] += 1
            if result.outcome == "item":
                feeds += 1
                items.update(result.items)
                differ += result.items[0] != result.items[1]
        share = {k: v / 20000 for k, v in outcomes.items()}
        for outcome, expected in (("fill_hunger", .25), ("fill_strength", .20), ("item", .50), ("egg", .05)):
            with self.subTest(outcome=outcome):
                self.assertAlmostEqual(share[outcome], expected, delta=0.015)
        draws = sum(items.values())
        for item, expected in (("Apple", .3), ("Medicine", .3), ("Cake", .2), ("Bomb", .1), ("Timer", .1)):
            with self.subTest(item=item):
                self.assertAlmostEqual(items[item] / draws, expected, delta=0.015)
        self.assertGreater(differ / feeds, 0.7, "each pet draws its own item")

    def test_the_egg_opens_the_special_digitamas_key(self):
        mod = module(event_communication_outcomes=[
            {"outcome": "egg", "item": "", "chance": 1, "cross_version": True}])
        self.assertEqual(ec.roll(mod, True, random.Random(0)).unlock, "special_egg")
        mod.event_communication_outcomes[0]["item"] = "other_key"
        self.assertEqual(ec.roll(mod, True, random.Random(0)).unlock, "other_key")

    def test_an_empty_side_gives_nothing(self):
        self.assertEqual(ec.roll(module(event_communication_outcomes=[]), True).outcome, "nothing")


class Apply(unittest.TestCase):
    def run_outcome(self, outcome, a, b, mod=None, **result):
        mod = mod or module()
        with patch.object(ec, "_give_item", return_value=True) as give, \
                patch.object(ec, "_open_egg", return_value=True) as egg:
            done = ec.apply(ec.EventResult(outcome, True, **result), [a, b], mod)
        return done, give, egg

    def test_every_event_counts_and_pays_a_battles_cost_first(self):
        mod = module(battle_cost_type="Hunger", battle_cost_amount=1)
        a, b = pet("A", hunger=3), pet("B", hunger=0, event_communications=4)
        self.run_outcome("nothing", a, b, mod)
        self.assertEqual((a.hunger, b.hunger), (2, 0))
        self.assertEqual((a.event_communications, b.event_communications), (1, 5))
        a, b = pet("A", hunger=3), pet("B", hunger=8)
        self.run_outcome("fill_hunger", a, b, mod)
        self.assertEqual((a.hunger, b.hunger), (8, 8), "the Giant Meat fills after the cost")

    def test_the_sandbag_fills_strength_to_the_cap(self):
        a = pet("A", strength=2)
        a.strength_cap = lambda: 15
        b = pet("B", strength=0, stomach=6)
        self.run_outcome("fill_strength", a, b)
        self.assertEqual((a.strength, b.strength), (15, 6))

    def test_items_and_the_egg(self):
        _, give, _ = self.run_outcome("item", pet("A"), pet("B"), items=("Bomb", "Timer"))
        self.assertEqual([c.args[1] for c in give.call_args_list], ["Bomb", "Timer"])
        _, _, egg = self.run_outcome("egg", pet("A"), pet("B"), unlock="special_egg")
        egg.assert_called_once()
        self.assertEqual(egg.call_args.args[1], "special_egg")

    def test_sickness_crosses_the_link(self):
        a, b = pet("A", sick=1), pet("B")
        done, _, _ = self.run_outcome("fill_hunger", a, b)
        self.assertEqual((b.sick, b.sick_total), (1, 1))
        self.assertEqual(done.sickened, [b])
        a, b = pet("A", sick=1), pet("B", sick=1)
        self.assertEqual(self.run_outcome("nothing", a, b)[0].sickened, [])

    def test_burpmon_crosses_the_link_at_80(self):
        """Owner, two real Twins, 2026-12-06: the Vegiemon became Burpmon,
        and "they both went to 80g even the one that was at much lower"."""
        a, b = pet("A", weight=85, burpmon_active=True), pet("B", weight=30)
        done, _, _ = self.run_outcome("nothing", a, b)
        self.assertEqual((a.weight, b.weight), (80, 80), "both end at 80 g")
        self.assertEqual(done.burpmon, [b])
        a, b = pet("A", weight=85), pet("B", weight=30)
        self.run_outcome("nothing", a, b, module(care_99g_effect="Skull"))
        self.assertEqual(b.weight, 30, "only where the module has Burpmon")

    def test_a_burpmon_makes_every_event_the_banana(self):
        """Owner, 2026-12-06, many Events on two real Twins: "if one side is
        burpmon, both get the banana", an L with an R too."""
        for seed in range(12):
            group = [pet("A", version=1, weight=85, burpmon_active=True), pet("B", version=2)]
            result = ec.run(group, module(), random.Random(seed))
            self.assertEqual((result.outcome, result.items), ("item", ("Banana", "Banana")), seed)
        self.assertTrue(ec.table_cross([pet("A", version=1), pet("B", version=2)], module()))
        self.assertFalse(ec.table_cross([pet("A", version=1), pet("B", version=2, weight=90)], module()),
                         "over 80 g is a Burpmon")

    def test_a_feed_item_changes_hunger_and_strength_at_once(self):
        """Owner, 2026-12-06, on the devices: an Event "does apply the food
        effect for the main stat", but never the weight (the Meat's Event
        does not change it). The Medicine: Hunger +1 and Strength -5 now;
        its -5 g and its injury points wait for it to be fed."""
        medicine = SimpleNamespace(name="Medicine", effect="status_change", status="hunger", amount=1,
                                   weight_gain=-5,
                                   extra_effects=[{"effect": "status_change", "status": "strength", "amount": -5},
                                                  {"effect": "status_change", "status": "injury_rate",
                                                   "amount": 2}])
        a = pet("A", weight=30)
        calls = []
        with patch("utils.inventory_utils.get_item_by_name", return_value=medicine),                 patch("utils.item_effects.apply_status",
                      side_effect=lambda p, status, amount: calls.append((status, amount)) or True):
            self.assertTrue(ec.apply_at_once(a, module(), "Medicine"))
        self.assertEqual(calls, [("hunger", 1), ("strength", -5)])
        self.assertEqual(a.weight, 30)
        timer = SimpleNamespace(name="Timer", effect="timer_evolve", status="", amount=0, extra_effects=[])
        with patch("utils.inventory_utils.get_item_by_name", return_value=timer):
            self.assertFalse(ec.apply_at_once(a, module(), "Timer"), "the Timer is kept, not used")

    def test_run_refuses_a_pair_that_cannot_link(self):
        logs = []
        self.assertIsNone(ec.run([pet("A"), pet("B", stage=1)], module(), log=logs.append))
        self.assertIn("B: stage=1", logs[0])
        result = ec.run([pet("A", version=1), pet("B", version=3)], module(), random.Random(3))
        self.assertEqual(result.items, ("Banana", "Banana"))

    def test_a_group_of_three(self):
        """Every pet counts and pays; a Feed draws three items; a sick one
        and a Burpmon reach all the others."""
        mod = module(battle_cost_type="Hunger", battle_cost_amount=1)
        group = [pet("A", sick=1), pet("B", version=2), pet("C", weight=85, burpmon_active=True)]
        with patch.object(ec, "_give_item", return_value=True) as give:
            done = ec.apply(ec.EventResult("item", True, items=("Apple", "Cake", "Bomb")), group, mod)
        self.assertEqual([c.args[1] for c in give.call_args_list], ["Apple", "Cake", "Bomb"])
        self.assertEqual([p.event_communications for p in group], [1, 1, 1])
        self.assertEqual([p.hunger for p in group], [1, 1, 1])
        self.assertEqual(done.sickened, group[1:])
        self.assertEqual(done.burpmon, group[:2])
        result = ec.run([pet("A"), pet("B", version=2), pet("C")], module(), random.Random(5))
        if result.outcome == "item":
            self.assertEqual(len(result.items), 3)
        self.assertEqual(ec.describe(ec.EventResult("fill_hunger"), [pet("A")] * 3)[1], "All are full.")

    def test_one_pet_alone_catches_nothing(self):
        a = pet("A")
        done = ec.apply(ec.EventResult("nothing", True), [a], module())
        self.assertEqual((done.sickened, done.burpmon, a.event_communications), ([], [], 1))


@unittest.skipUnless(os.path.isdir(os.path.join(MODULES, "TWIN")), "modules/TWIN not installed")
class TwinModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pygame
        pygame.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((240, 240))     # the loader converts the module's flag
        from models.game_module import GameModule
        cls.module = GameModule(os.path.join(MODULES, "TWIN"))

    def test_the_table_and_its_targets(self):
        mod = self.module
        self.assertTrue(ec.enabled(mod))
        cross = ec.rows_for(mod, True)
        self.assertEqual(sum(r["chance"] for r in cross), 100)
        item_names = {item.name for item in mod.items}
        for row in ec.rows_for(mod, True) + ec.rows_for(mod, False):
            if row["outcome"] == "item":
                with self.subTest(item=row["item"]):
                    self.assertIn(row["item"], item_names)
        # Left once by the Event, like a G-Cell Fragment's: no unlock to hold,
        # and no Versus battle opens it (owner, 2026-11-21).
        self.assertEqual(ec.egg_unlock(mod), "event_egg")
        self.assertNotIn("event_egg", [u.get("name") for u in mod.unlocks])
        self.assertFalse([u for u in mod.unlocks if u.get("type") == "versus"])

    def test_l_and_r_are_its_devices(self):
        mod = self.module
        self.assertTrue(ec.group_cross([pet(version=1, device_version=None), pet(version=2)], mod))
        self.assertFalse(ec.group_cross([pet(version=1), pet(version=3)], mod))


if __name__ == "__main__":
    unittest.main()
