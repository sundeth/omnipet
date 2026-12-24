"""DigiSoul DNA as a queue, and evolution by the group fed most (owner,
2026-10-05 and 2026-10-25).

One DNA fed is enough to take a route. A route names the types it takes
(``digisoul_dna``), its group, and the devices add the DigiSoul up by group:
the group fed most leads, the latest fed on a tie, so a Digimon holding
Beast that is fed Bird goes the Bird way, and one fed Bird, Holy and Water
still goes the Dragon/Bird/Holy way (the owner's 10X). A Digimon remembers
its last ``DNA_QUEUE_SIZE`` (16) feeds. Routes are tried in order, and a
route without DNA after the DNA ones is where a Digimon with no fitting DNA
goes. An egg's DNA hatches with it (its device's DigiSoul Plate is charged
into it when it is started); every other evolution clears the DNA.
"""

import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

# These tests live under utilities/claude/tests/, three folders below
# the repo root, so they are not carried in the git repository.
REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

from core import constants, runtime_globals  # noqa: E402
from models.game_pet import GamePet  # noqa: E402

IC = os.path.join(REPO_ROOT, "modules", "IC")


def make_pet(dna=(), routes=None, stage=1):
    pet = GamePet.__new__(GamePet)
    pet.name = "Botamon"
    pet.module = "Test"
    pet.version = 1
    pet.stage = stage
    pet.dna = list(dna)
    pet.evolve = routes or []
    return pet


class QueueTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(runtime_globals, "game_console", SimpleNamespace(log=Mock()))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_feeding_joins_the_queue_case_insensitively(self):
        pet = make_pet()
        self.assertEqual(pet.add_dna("dragon", 2), 2)
        self.assertEqual(pet.add_dna("BIRD", 1), 1)
        self.assertEqual(pet.dna, ["Dragon", "Dragon", "Bird"])
        self.assertEqual(pet.add_dna("Unknown", 5), 0)
        self.assertEqual(pet.add_dna("Dragon", 0), 0)
        self.assertEqual(pet.add_dna("Dragon", -3), 0, "DNA is fed, never taken back")

    def test_only_the_last_sixteen_are_remembered(self):
        pet = make_pet()
        pet.add_dna("Beast", 10)
        pet.add_dna("Bird", 10)
        self.assertEqual(len(pet.dna), constants.DNA_QUEUE_SIZE)
        self.assertEqual(pet.dna.count("Beast"), constants.DNA_QUEUE_SIZE - 10)
        self.assertEqual(pet.leading_dna(), "Bird")

    def test_the_type_fed_most_leads_and_the_latest_breaks_a_tie(self):
        self.assertIsNone(make_pet().leading_dna())
        self.assertEqual(make_pet(["Beast", "Bird"]).leading_dna(), "Bird")
        self.assertEqual(make_pet(["Bird", "Beast"]).leading_dna(), "Beast")
        self.assertEqual(make_pet(["Beast", "Beast", "Bird"]).leading_dna(), "Beast")
        self.assertEqual(make_pet(["Beast", "Bird", "Bird", "Beast"]).leading_dna(), "Beast")


class RouteTests(unittest.TestCase):
    ROUTES = [
        {"to": "Koromon", "digisoul_dna": ["Dragon", "Bird", "Holy"]},
        {"to": "Wanyamon", "digisoul_dna": ["Beast", "Water", "Dark"]},
        {"to": "Budmon", "digisoul_dna": ["Insect", "Machine"]},
        {"to": "Chuumon"},
    ]

    def target(self, pet):
        module = SimpleNamespace(get_monster=lambda name, version: {"name": name, "stage": 2}, unlocks=[])
        with patch("models.game_pet.get_module", return_value=module):
            match = pet.find_evolution()
        return match[0]["to"] if match else None

    def test_one_dna_is_enough_and_the_leading_type_picks_the_route(self):
        self.assertEqual(self.target(make_pet(["Dragon"], self.ROUTES)), "Koromon")
        self.assertEqual(self.target(make_pet(["Machine"], self.ROUTES)), "Budmon")
        # Beast held, then Bird fed: Bird leads.
        self.assertEqual(self.target(make_pet(["Beast", "Bird"], self.ROUTES)), "Koromon")

    def test_a_route_without_dna_after_them_takes_the_rest(self):
        self.assertEqual(self.target(make_pet([], self.ROUTES)), "Chuumon")

    def test_routes_keep_their_order(self):
        routes = [{"to": "Koromon", "digisoul_dna": ["Dragon"]},
                  {"to": "Wanyamon", "digisoul_dna": list(constants.DIGISOUL_DNA_TYPES)}]
        self.assertEqual(self.target(make_pet(["Dragon"], routes)), "Koromon")
        self.assertEqual(self.target(make_pet(["Holy"], routes)), "Wanyamon")

    def test_the_group_fed_most_leads_as_on_the_10x(self):
        # The owner's 10X Adult, fed one at a time (2026-10-25).
        all_types = list(constants.DIGISOUL_DNA_TYPES)
        routes = [
            {"to": "RizeGreymon", "reliability": [21, 31], "digisoul_dna": ["Dragon", "Bird", "Holy"]},
            {"to": "MachGaogamon", "reliability": [21, 31], "digisoul_dna": ["Beast", "Water", "Dark"]},
            {"to": "Lilamon", "reliability": [21, 31], "digisoul_dna": ["Insect", "Machine"]},
            {"to": "RizeGreymon", "chance": 33, "reliability": [21, 31], "digisoul_dna": all_types},
            {"to": "Whamon", "reliability": [11, 20], "digisoul_dna": all_types},
            {"to": "Garbagemon", "reliability": [11, 31]},
        ]
        fed = ["Bird", "Holy", "Water", "Water", "Dark", "Insect", "Insect", "Insect"]
        device = ["RizeGreymon"] * 3 + ["MachGaogamon"] * 4 + ["Lilamon"]
        for count, form in enumerate(device, 1):
            pet = make_pet(fed[:count], routes)
            pet.reliability = 21
            self.assertEqual(self.target(pet), form, fed[:count])
        pet = make_pet(["Bird"], routes)
        pet.reliability = 15
        self.assertEqual(self.target(pet), "Whamon")
        pet = make_pet([], routes)
        pet.reliability = 21
        self.assertEqual(self.target(pet), "Garbagemon")

    def test_only_sibling_routes_compete(self):
        # A 20X Perfect: Holy/Dragon at Reliability 21-31 shares no type with
        # Barbamon's 11-20 group, which must not take its lead away.
        routes = [
            {"to": "Ravemon", "reliability": [21, 31], "digisoul_dna": ["Bird", "Insect", "Machine"]},
            {"to": "Kentaurosmon", "reliability": [21, 31], "digisoul_dna": ["Holy", "Dragon"]},
            {"to": "JumboGamemon", "reliability": [21, 31], "digisoul_dna": ["Water", "Beast"]},
            {"to": "MetalGarurumon", "reliability": [11, 20],
             "digisoul_dna": ["Holy", "Beast", "Dragon", "Machine"]},
            {"to": "Barbamon", "reliability": [11, 20], "digisoul_dna": ["Dark", "Insect", "Water", "Bird"]},
        ]
        pet = make_pet(["Holy", "Holy", "Bird", "Water"], routes)
        pet.reliability = 25
        self.assertEqual(self.target(pet), "Kentaurosmon")
        pet.reliability = 15
        self.assertEqual(self.target(pet), "Barbamon", "two each: Water was fed last")
        pet.dna = ["Bird", "Water", "Holy", "Holy"]
        self.assertEqual(self.target(pet), "MetalGarurumon")

    def test_the_20x_pair_follows_the_digisoul_fed_last(self):
        """The owner's 20X Perfect at Reliability 11-20 (2026-11-06), fed one
        at a time: the form after each feed is the side of the one just fed,
        whatever came before; a forced reverse cleared it (no DigiSoul, no
        evolution) and a second run did the same."""
        routes = [
            {"to": "Ravemon", "reliability": [21, 31], "digisoul_dna": ["Bird", "Insect", "Machine"]},
            {"to": "MetalGarurumon", "reliability": [11, 20],
             "digisoul_dna": ["Holy", "Beast", "Dragon", "Machine"], "digisoul_latest": True},
            {"to": "Barbamon", "reliability": [11, 20],
             "digisoul_dna": ["Dark", "Insect", "Water", "Bird"], "digisoul_latest": True},
        ]
        M, B = "MetalGarurumon", "Barbamon"
        runs = [
            [("Insect", B), ("Dragon", M), ("Holy", M), ("Dark", B), ("Machine", M), ("Beast", M),
             ("Bird", B), ("Water", B)],
            [("Water", B), ("Holy", M), ("Insect", B), ("Beast", M)],
        ]
        for run in runs:
            fed = []
            for kind, form in run:
                fed.append(kind)
                pet = make_pet(list(fed), routes)
                pet.reliability = 15
                self.assertEqual(self.target(pet), form, fed)
        pet = make_pet([], routes)
        pet.reliability = 15
        self.assertIsNone(self.target(pet), "no DigiSoul, no evolution")
        # The group rule would have kept MetalGarurumon at the Bird (4 to 3).
        for route in routes[1:]:
            route.pop("digisoul_latest")
        pet = make_pet([kind for kind, _ in runs[0][:7]], routes)
        pet.reliability = 15
        self.assertEqual(self.target(pet), M)

    def test_a_type_in_no_group_still_competes_alone(self):
        # The Burst: one type a route, and Insect, Machine, Dark in none.
        routes = [{"to": "Agumon", "digisoul_dna": ["Dragon"]},
                  {"to": "Gaomon", "digisoul_dna": ["Beast"]},
                  {"to": "Kudamon", "digisoul_dna": list(constants.DIGISOUL_DNA_TYPES)}]
        self.assertEqual(self.target(make_pet(["Dragon", "Beast", "Beast"], routes)), "Gaomon")
        self.assertEqual(self.target(make_pet(["Dragon", "Insect", "Insect"], routes)), "Kudamon")
        self.assertEqual(self.target(make_pet(["Insect", "Dragon"], routes)), "Agumon")

    def test_an_empty_or_missing_list_is_no_requirement(self):
        pet = make_pet()
        self.assertFalse(pet._has_dna_evolution_criterion({"to": "X", "digisoul_dna": []}))
        self.assertFalse(pet._has_dna_evolution_criterion({"to": "X"}))
        self.assertTrue(pet._has_dna_evolution_criterion({"to": "X", "digisoul_dna": ["Holy"]}))


class EvolutionClearsDnaTests(unittest.TestCase):
    def evolve(self, stage):
        pet = make_pet(["Dragon"], stage=stage)
        pet.name = "Mon"
        module = SimpleNamespace(name="Test", get_monster=lambda n, v: {"name": n, "stage": stage + 1})
        pet.set_data = lambda data: setattr(pet, "stage", data["stage"])
        pet.reset_variables = pet.load_sprite = pet.set_state = Mock()
        with patch("models.game_pet.get_module", return_value=module), \
                patch("models.game_pet.register_digidex_entry"), \
                patch("utils.utils_unlocks.check_digidex_unlocks"), \
                patch("utils.reward_utils.reward_evolution", create=True), \
                patch.object(runtime_globals, "game_sound", SimpleNamespace(play=Mock()), create=True), \
                patch.object(runtime_globals, "game_console", SimpleNamespace(log=Mock())):
            self.assertTrue(pet.evolve_to("Next", 1, reward=False))
        return pet.dna

    def test_an_egg_hatches_with_its_dna(self):
        self.assertEqual(self.evolve(0), ["Dragon"])

    def test_every_other_evolution_starts_clean(self):
        self.assertEqual(self.evolve(1), [])
        self.assertEqual(self.evolve(4), [])


class EggPlateTests(unittest.TestCase):
    def test_an_egg_is_charged_with_its_versions_plate(self):
        from utils import card_utils, utils_unlocks
        cards = {"cards": [{"id": "p101", "type": "Soul Plate", "name": "IC 101", "value": "01101",
                            "lr": "L/R"},
                           {"id": "id1", "type": "iD Plate", "name": "Agumon", "value": "1",
                            "lr": "L/R"}],
                 "effects": [{"tool": "DigiSoul Charge", "value": "01101", "lr": "Any", "effects": [
                     {"type": "DNA", "dna": "Dragon", "amount": 1, "version": 1},
                     {"type": "DNA", "dna": "Bird", "amount": 1, "version": 2}]}],
                 "packs": []}
        module = SimpleNamespace(name="Test", unlocks=[
            {"name": "plate_101", "type": "egg", "version": 1, "card": "p101"},
            {"name": "plate_other", "type": "egg", "version": 2, "card": "p101"},
            {"name": "not_a_plate", "type": "egg", "version": None, "card": "id1"}])
        egg = make_pet(stage=0)
        with patch.dict(card_utils._module_cards_cache, {"Test": cards}), \
                patch.object(runtime_globals, "game_modules", {"Test": module}), \
                patch.object(runtime_globals, "game_console", SimpleNamespace(log=Mock())):
            self.assertEqual(utils_unlocks.charge_egg_plates("Test", egg), 1)
        self.assertEqual(egg.dna, ["Dragon"], "the 10X plate, for the 10X egg only")


@unittest.skipUnless(os.path.exists(os.path.join(IC, "cards.json")), "modules/ is gitignored")
class ICDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load = lambda name: json.load(open(os.path.join(IC, name), encoding="utf-8"))
        cls.cards = load("cards.json")
        cls.monsters = load("monster.json")["monster"]
        cls.unlocks = {u["name"]: u for u in load("module.json")["unlocks"]}
        # (area, round) of every adventure round with its prizes (journeys)
        cls.adventure_rounds = [(a["area"], r) for j in load("battle.json")["journeys"]
                                if j["type"] == "adventure" for a in j["areas"] for r in a["rounds"]]
        cls.shops = {s["name"]: s for s in load("shop.json")["shop"]}

    def name_of(self, card_id):
        return next(c["name"] for c in self.cards["cards"] if c["id"] == card_id)

    def pack_of(self, pack_id):
        return next(p["name"] for p in self.cards["packs"] if p["id"] == pack_id)

    def test_eggs_and_areas_give_their_plates(self):
        wanted = {"plate_ic_101": ("egg", 1, None, "IC 101"),
                  "plate_ic_201": ("egg", 2, None, "IC 201"),
                  "plate_burst_blue": ("egg", 3, None, "Burst Blue"),
                  "plate_ic_102": ("adventure", None, 1, "IC 102"),
                  "plate_ic_202": ("adventure", None, 2, "IC 202"),
                  "plate_burst_orange": ("adventure", None, 3, "Burst Orange")}
        for name, (kind, version, area, card) in wanted.items():
            unlock = self.unlocks[name]
            self.assertEqual((unlock["type"], unlock["version"], unlock["area"],
                              self.name_of(unlock["card"])), (kind, version, area, card), name)

    def test_area_clears_can_drop_a_pack(self):
        drops = {(area, self.pack_of(p["name"]), p.get("chance", 100))
                 for area, r in self.adventure_rounds for p in r.get("prizes") or []
                 if p["type"] == "card_pack"}
        # Areas 5 and 6 are the Burst's Zone 2 (Coliseums 5 and 6, 2026-12-06):
        # their champions' pack is the 10X's Coliseum 4's, ASSUMED (the
        # Burst's guide names none; ic_burst_coliseum_6_20261205.py).
        self.assertEqual(drops, {(1, "iD Plate 01", 10), (2, "iD Plate 02", 10),
                                 (3, "iD Plate 03", 10), (4, "Digimon iD Plate Limited", 10),
                                 (5, "Digimon iD Plate Limited", 10),
                                 (6, "Digimon iD Plate Limited", 10),
                                 # Coliseum 7 is a 1.1 guess (utilities/IC/guesses_1.1.json).
                                 (7, "Digimon iD Plate Limited", 10)})

    def test_the_digishops_sell_packs(self):
        sold = {name: [(self.pack_of(line["card_pack"]), line["price"])
                       for line in shop["items"] if line.get("card_pack")]
                for name, shop in self.shops.items() if name.startswith("DigiShop")}
        self.assertEqual(sold, {"DigiShop 1": [("iD Plate 01", 2000)],
                                "DigiShop 2": [("iD Plate 02", 2000)],
                                "DigiShop 3": [("iD Plate 03", 2000)],
                                "DigiShop 4": [("Digimon iD Plate Limited", 5000)],
                                # The 20X's (owner, 2026-10-17; 8 2026-10-21; 6 and 7
                                # 2026-10-23): no pack.
                                "DigiShop 6": [], "DigiShop 7": [],
                                "DigiShop 8": [], "DigiShop 9": [], "DigiShop 10": [], "DigiShop 13": [],
                                "DigiShop 14": [], "DigiShop 15": [], "DigiShop 16": []})

    def test_the_20x_perfects_metalgarurumon_and_barbamon(self):
        """The owner's feeding test (2026-11-06): every 20X Perfect's pair at
        Reliability 11-20, the measured split, the DigiSoul fed last."""
        split = {"MetalGarurumon": {"Dragon", "Holy", "Machine", "Beast"},
                 "Barbamon": {"Insect", "Dark", "Bird", "Water"}}
        perfects = [m for m in self.monsters if m["version"] == 2 and m["stage"] == 5
                    and m.get("availability") != "Unobtainable" and m.get("evolve")]
        self.assertTrue(perfects)
        for monster in perfects:
            pair = {r["to"]: r for r in monster["evolve"] if r.get("to") in split}
            self.assertEqual(set(pair), set(split), monster["name"])
            for target, route in pair.items():
                with self.subTest(perfect=monster["name"], target=target):
                    self.assertEqual(set(route["digisoul_dna"]), split[target])
                    self.assertTrue(route.get("digisoul_latest"))
                    self.assertEqual(route["reliability"], [11, 20])
        flagged = {m["name"] for m in self.monsters for r in m.get("evolve") or []
                   if r.get("digisoul_latest") and m["version"] != 2}
        self.assertEqual(flagged, set(), "only the 20X was fed this way")

    def test_routes_name_types_only_and_no_dna_routes_come_last(self):
        for monster in self.monsters:
            routes = monster.get("evolve") or []
            self.assertFalse(any("digisoul_amount" in r for r in routes), monster["name"])
            self.assertFalse(any(r.get("digisoul_dna") == [] for r in routes), monster["name"])
            dna = [i for i, r in enumerate(routes) if r.get("digisoul_dna")]
            if not dna:
                continue
            # No plain route stands between two DNA routes of a Digimon
            # unless it asks for something else the DNA routes do not.
            for i in range(dna[0], dna[-1]):
                route = routes[i]
                if not route.get("digisoul_dna"):
                    self.assertTrue(set(route) - {"to", "version"},
                                    f"{monster['name']}: a bare route before a DNA route")


if __name__ == "__main__":
    unittest.main()
