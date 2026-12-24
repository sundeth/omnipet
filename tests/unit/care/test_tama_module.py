"""The Tamagotchi module (modules/TAMA, 2026-12-20) lives as its device.

Every adult is raised in Omnipet's own engine from the egg on with the same
perfect care the device's program was given (utilities/TAMAGOTCHI/tools/emu/
rules.py, `lives`): full meters, no poop, each sickness cured at once, the
light off at bedtime. It must go through the same forms and die as many days
after hatching. Nothing here touches a save: the Android copy's isolated
world runs the minutes (test_tamagotchi_rules holds the two copies together).
"""
import json
import os
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT / 'src', ROOT, ROOT / 'tests' / 'unit' / 'android'):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
from core import runtime_globals  # noqa: E402
from models.game_pet import GamePet  # noqa: E402
from services.android_offline import OfflineWorld  # noqa: E402
from android_parity import load_module  # noqa: E402
from test_android_offline import snapshot  # noqa: E402

FOLDER = ROOT / 'modules' / 'TAMA'
EGG = "Tamagotchi GEN1 Egg"
GEN2_EGG = "Tamagotchi GEN2 Egg"
#: The GEN2's forms on the GEN1's slots (build_tama.py GEN2_NAMES)
GEN2_NAMES = {"Babytchi": "Shirobabytchi", "Marutchi": "Tonmarutchi", "Tamatchi": "Tongaritchi",
            "Tamatchi 2": "Tongaritchi 2", "Kuchitamatchi": "Hashitamatchi", "Kuchitamatchi 2": "Hashitamatchi 2",
            "Mametchi": "Mimitchi", "Ginjirotchi": "Pochitchi", "Maskutchi": "Zuccitchi", "Maskutchi 2": "Zuccitchi 2",
            "Kuchipatchi": "Hashizoutchi", "Nyorotchi": "Kusatchi", "Tarakotchi": "Takotchi", "Bill": "Sekitoritchi"}
#: Each device's second secret, on Bill's row beside the first: a coin flip
#: (owner 2026-12-22): the Japanese GEN1's Oyajitchi beside Bill
#: (build_tama.py GEN1_JP_SECRET), the English GEN2's Zatchi beside
#: Sekitoritchi (GEN2_US_SECRET)
JP_SECRET = "Oyajitchi"
US_SECRET = "Zatchi"

#: adult: ((life's care mistakes, discipline mistakes) at each evolution from
#: Marutchi on, the forms it goes through, days from hatching to death on the
#: device's program)
LIVES = {
    "Mametchi": (((0, 0), (0, 0)), ("Marutchi", "Tamatchi", "Mametchi"), 20.1),
    "Ginjirotchi": (((0, 0), (0, 1)), ("Marutchi", "Tamatchi", "Ginjirotchi"), 16.0),
    "Maskutchi": (((0, 0), (0, 2)), ("Marutchi", "Tamatchi", "Maskutchi"), None),
    "Kuchipatchi": (((0, 0), (3, 0)), ("Marutchi", "Tamatchi", "Kuchipatchi"), None),
    "Nyorotchi": (((0, 0), (3, 2)), ("Marutchi", "Tamatchi", "Nyorotchi"), None),
    "Tarakotchi": (((0, 0), (3, 4)), ("Marutchi", "Tamatchi", "Tarakotchi"), None),
    "Bill": (((0, 3), (0, 3)), ("Marutchi", "Tamatchi 2", "Maskutchi 2", "Bill"), None),
    JP_SECRET: (((0, 3), (0, 3)), ("Marutchi", "Tamatchi 2", "Maskutchi 2", JP_SECRET), None),
}
#: The lives that take the coin flip's second route (its roll lost)
SECOND = {JP_SECRET}
#: Age at death on the device, one more than the mornings it woke to
AGES = {"Mametchi": 21, "Ginjirotchi": 17, "Maskutchi": 17, "Kuchipatchi": 10, "Nyorotchi": 7, "Tarakotchi": 9,
        "Bill": 25, JP_SECRET: 25}


@unittest.skipUnless((FOLDER / 'module.json').is_file(), "modules/ is not in git")
class Tama(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_module('TAMA')

    def setUp(self):
        for target, value in (('game_console', SimpleNamespace(log=lambda *_: None)),
                              ('game_sound', SimpleNamespace(play=lambda *_: None))):
            p = patch.object(runtime_globals, target, value)
            p.start()
            self.addCleanup(p.stop)

    def world(self, name=EGG, version=1, **overrides):
        record = dict(self.module.get_monster(name, version), module='TAMA')
        with patch('models.game_pet.get_module', return_value=self.module), \
                patch.object(GamePet, 'load_sprite'), patch.object(GamePet, 'begin_position'):
            pet = GamePet(record)
        pet.android_id = 'pet1'
        pet.x = pet.y = 0
        pet.__dict__.update(overrides)
        return OfflineWorld(snapshot([pet], at=datetime(2026, 9, 12, 12).timestamp()), {'TAMA': self.module})

    def live(self, marks, egg=EGG, version=1, second=False):
        """A whole life under perfect care: (forms, days from hatching to
        death, mornings it woke to). A coin flip takes its first route, or
        its second when *second*."""
        roll = patch('utils.evolution_rules.route_chance', return_value=0 if second else 100)
        roll.start()
        self.addCleanup(roll.stop)
        world = self.world(egg, version)
        pet = world.pet_list[0]
        forms, hatched, mornings, asleep = [], None, 0, False
        for _ in range(60 * 24 * 60):
            world.advance(world.cursor + 60)
            world.poop_list.clear()
            if pet.state == 'dead' or not world.pet_list:
                return forms, (world.cursor - hatched) / 86400, mornings
            if not pet.stage:
                continue
            hatched = hatched or world.cursor
            if pet.name not in forms:
                forms.append(pet.name)
            pet.hunger = pet.happiness = 4
            pet.misbehaving = 0
            step = min(max(0, len(forms) - 2), len(marks) - 1)
            pet.life_mistakes, pet.discipline_mistakes = marks[step]
            # The light off as soon as it calls for it, at its bedtime
            sleeping = pet.state == 'nap' or pet.should_sleep()
            if sleeping:
                pet.lights_off = True
            else:
                pet.sick = 0
                if asleep and pet.stage > 1:
                    mornings += 1
            asleep = sleeping
        self.fail("it never died")

    def test_every_adult_lives_as_long_as_on_the_device(self):
        for name, (marks, forms, days) in LIVES.items():
            with self.subTest(name):
                lived, age, mornings = self.live(marks, second=name in SECOND)
                self.assertEqual(tuple(lived), ("Babytchi",) + forms)
                if days:
                    self.assertAlmostEqual(age, days, delta=0.1)
                self.assertEqual(mornings + 1, AGES[name])

    def test_every_route_can_be_met_and_none_is_left_out(self):
        names = {m["name"] for m in self.module.get_all_monsters()}
        for monster in self.module.get_all_monsters():
            routes = monster["evolve"]
            for route in routes:
                self.assertIn(route["to"], names)
            if monster["stage"] in (0, 4, 5) or not routes:
                continue
            for care in range(6):
                for missed in range(3 if monster["name"].endswith(" 2") else 0, 10):
                    met = [r["to"] for r in routes
                           if r.get("life_mistakes", [0, 999999])[0] <= care <= r.get("life_mistakes", [0, 999999])[1]
                           and r.get("discipline_mistakes", [0, 999999])[0] <= missed
                           <= r.get("discipline_mistakes", [0, 999999])[1]]
                    self.assertTrue(met, (monster["name"], care, missed))

    def test_never_scolded_never_fed_again(self):
        """Left alone from its first morning as a Marutchi, it dies of hunger
        after 720 awake minutes, with fifteen mistakes' worth of calls."""
        world = self.world("Marutchi", hunger=0, happiness=4)
        pet = world.pet_list[0]
        pet.hunger_mistakes = 0
        start, minutes = pet.form_minutes, 0
        while pet.state != 'dead' and minutes < 3000:
            world.advance(world.cursor + 60)
            world.poop_list.clear()
            pet.happiness = 4
            minutes += 1
        self.assertEqual(pet.state, 'dead')
        self.assertGreaterEqual(pet.hunger_empty_minutes, 720)
        self.assertGreaterEqual(pet.life_mistakes, 14)

    def test_the_gen2_is_the_gen1_under_its_own_names(self):
        """Ver.2, the GEN2 (2026-12-21 night): every form stands on a GEN1
        slot with the GEN1's numbers and chart (measured identical on its
        ROM, mechanics_classic.md 2.8), under its own name; its second
        secret, Zatchi, where the GEN1's, Oyajitchi, stands."""
        gen1 = {m["name"]: m for m in self.module.get_all_monsters() if m["version"] == 1}
        gen2 = {m["name"]: m for m in self.module.get_all_monsters() if m["version"] == 2}
        names = dict(GEN2_NAMES, **{EGG: GEN2_EGG, JP_SECRET: US_SECRET})
        self.assertEqual(set(gen1), set(names))
        self.assertEqual(set(gen2), set(names.values()))
        for one, two in names.items():
            with self.subTest(two):
                a, b = gen1[one], gen2[two]
                skip = {"name", "version", "evolve"}
                self.assertEqual({k: v for k, v in a.items() if k not in skip},
                                 {k: v for k, v in b.items() if k not in skip})
                self.assertEqual([dict(r, to=names[r["to"]]) for r in a["evolve"]], b["evolve"])

    def test_each_secret_is_a_coin_flip(self):
        """Maskutchi 2 becomes Bill on a roll under 50, else Oyajitchi;
        Zuccitchi 2 Sekitoritchi, else Zatchi: in the game and in the
        Android copy alike."""
        import random as stdlib_random

        class Fixed(stdlib_random.Random):
            def __init__(self, value):
                super().__init__(1)
                self.value = value

            def random(self):
                return self.value

        for form, version, value, expected in (("Maskutchi 2", 1, 0.2, "Bill"), ("Maskutchi 2", 1, 0.7, JP_SECRET),
                                               ("Zuccitchi 2", 2, 0.2, "Sekitoritchi"),
                                               ("Zuccitchi 2", 2, 0.7, US_SECRET)):
            with self.subTest(form=form, value=value):
                record = dict(self.module.get_monster(form, version), module='TAMA')
                with patch('models.game_pet.get_module', return_value=self.module), \
                        patch.object(GamePet, 'load_sprite'), patch.object(GamePet, 'begin_position'):
                    pet = GamePet(record)
                    pet.life_mistakes = pet.discipline_mistakes = 3
                    with patch('models.game_pet.random.random', return_value=value):
                        route, target = pet.find_evolution()
                self.assertEqual((route["to"], target["name"]), (expected, expected))

                world = self.world(form, version, life_mistakes=3, discipline_mistakes=3, hunger=4, happiness=4)
                world.rng = Fixed(value)
                android = world.pet_list[0]
                android._evol_minutes = android.time
                for _ in range(5):
                    world.advance(world.cursor + 60)
                self.assertEqual(android.name, expected)

    def test_a_gen2_life(self):
        """Mimitchi, perfectly cared for, lives as long as Mametchi."""
        lived, age, mornings = self.live(LIVES["Mametchi"][0], GEN2_EGG, 2)
        self.assertEqual(tuple(lived), ("Shirobabytchi", "Tonmarutchi", "Tongaritchi", "Mimitchi"))
        self.assertAlmostEqual(age, 20.1, delta=0.1)
        self.assertEqual(mornings + 1, AGES["Mametchi"])

    def test_the_sets_are_whole(self):
        import zipfile
        for folder in ("monsters", "monsters_dot"):
            for monster in self.module.get_all_monsters():
                with zipfile.ZipFile(FOLDER / folder / f"{monster['name']}_chi.zip") as z:
                    slots = {int(n.split(".")[0]) for n in z.namelist()}
                self.assertEqual(slots, {0, 1, 5} if monster["stage"] == 0 else set(range(20)), monster["name"])

    def test_the_two_foods(self):
        """The standard Food leaves the list of a party of Tamagotchis alone
        (pet_formats.only_own): the module has the device's meal and snack."""
        self.assertEqual([(i.name, i.status, i.weight_gain, i.permanent, i.never_refused) for i in self.module.items],
                         [("Meal", "hunger", 1, True, False), ("Snack", "happiness", 2, True, True)])
        self.assertTrue(json.loads((FOLDER / 'module.json').read_text(encoding='utf-8'))["non_combat"])


if __name__ == "__main__":
    unittest.main()
