"""The Digimon Twin's battle wire (battle.sim.twin_wire) against every capture.

Each header and turn below is a real Twin's, from utilities/TWIN/TWIN_RESEARCH.md
and the Digimon Database's TWIN ledger (contributions 505-525), the owner's
capture sessions (utilities/TWIN/captures/) and BladeSabre's irplot traces.
"""

import os
import random
import sys
import unittest

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

from battle.sim import twin_wire  # noqa: E402

#: (where, the Twin's header, species number, opener, device L, power byte)
HEADERS = [
    ("E1 R Agumon", "C037 1C47 2C17 D00F", 3, True, False, 0x00),
    ("E2 R Agumon", "0037 0C47 2C17 E00F", 3, False, False, 0x00),
    ("B1 R Agumon", "C037 0847 2C17 C24F", 3, True, False, 0x24),
    ("E5 L Gaomon", "C047 0E57 1507 D24F", 4, True, True, 0x24),
    ("505 L Gaomon", "C047 0257 1507 924F", 4, True, True, 0x24),
    ("506 L Nyaromon", "C027 0237 7007 40EF", 2, True, True, 0x0E),
    ("507 R Nyaromon", "C027 0037 7007 60EF", 2, True, False, 0x0E),
    ("508 L Gabumon", "C067 0A57 29F7 C14F", 6, True, True, 0x14),
    ("509 R Guilmon", "C057 0067 44A7 E14F", 5, True, False, 0x14),
    ("510 L Flymon", "C0D7 02A7 7C37 43AF", 13, True, True, 0x3A),
    ("513 L Puppetmon", "C1C7 0327 4087 5B2F", 28, True, True, 0xB2),
    ("514 R Puppetmon", "C1C7 0927 4087 FB2F", 28, True, False, 0xB2),
    ("525 L Agumon Expert", "C087 1A47 2C17 019F", 8, True, True, 0x19),
    ("527 L Vegiemon, 0 arrows", "C0F7 1AA7 1837 42AF", 15, True, True, 0x2A),
    ("528 L Vegiemon, 0 arrows", "C0F7 0AA7 1837 52AF", 15, True, True, 0x2A),
    ("529 L Vegiemon, 1 arrow", "C0F7 02A7 1837 92EF", 15, True, True, 0x2E),
    ("530 L Vegiemon, 2 arrows", "C0F7 0AA7 1837 C32F", 15, True, True, 0x32),
    ("531 L Vegiemon, 3 arrows", "C0F7 0AA7 1837 836F", 15, True, True, 0x36),
    ("532 L Vegiemon, 3 arrows", "C0F7 12A7 1837 F36F", 15, True, True, 0x36),
    ("533 L Vegiemon, 4 arrows", "C0F7 1AA7 1837 736F", 15, True, True, 0x36),
    ("534 R Growlmon", "C0B7 08A7 2C27 E32F", 11, True, False, 0x32),
    ("865 R Growlmon", "C0B7 10A7 2C27 532F", 11, True, False, 0x32),
    ("866 R Growlmon", "C0B7 18A7 2C27 D32F", 11, True, False, 0x32),
    ("867 R Growlmon", "C0B7 00A7 2C27 632F", 11, True, False, 0x32),
    ("863 L Piximon", "C177 1AD7 35F7 270F", 23, True, True, 0x70),
    ("864 L Piximon", "C177 02D7 35F7 B70F", 23, True, True, 0x70),
    ("11-04 battle 2 L Gabumon", "0067 1A57 29F7 E20F", 6, False, True, 0x20),
    ("11-04 battle 3 L Gabumon", "C067 0257 29F7 720F", 6, True, True, 0x20),
]

#: The species numbers a capture showed, by name.
READ_NUMBERS = {"Nyaromon": 2, "Agumon": 3, "Gaomon": 4, "Guilmon": 5, "Gabumon": 6,
                "Agumon Expert": 8, "Growlmon": 11, "Flymon": 13, "Vegiemon": 15,
                "Piximon": 23, "Puppetmon": 28}

#: Every whole battle a Twin opened against an adapter answering 0007 (power
#: 0, species 0), from the Database's TWIN ledger: (contribution, the Twin's
#: header, its turn packets, who its hit flag says was hit: O the adapter,
#: T the Twin). 514's third packet is the resend (its own test).
AGAINST_THE_ADAPTER = [
    (510, "C0D7 02A7 7C37 43AF", "9077 9077", "OO"),
    (513, "C1C7 0327 4087 5B2F", "B057 C047 A067", "OOO"),
    (514, "C1C7 0927 4087 FB2F", "9077 A067", "OO"),
    (525, "C087 1A47 2C17 019F", "9077 9077", "OO"),
    (527, "C0F7 1AA7 1837 42AF", "9077 C047 A067", "OOO"),
    (528, "C0F7 0AA7 1837 52AF", "9077 C047 A067", "OOO"),
    (529, "C0F7 02A7 1837 92EF", "C047 A067 A067", "OOO"),
    (530, "C0F7 0AA7 1837 C32F", "9077 A067", "OO"),
    (531, "C0F7 0AA7 1837 836F", "A067 A067", "OO"),
    (532, "C0F7 12A7 1837 F36F", "C047 A067 A067", "OOO"),
    (533, "C0F7 1AA7 1837 736F", "9077 C047 C047", "OOO"),
    (534, "C0B7 08A7 2C27 E32F", "9077 9077", "OO"),
    (863, "C177 1AD7 35F7 270F", "A067 B057 C047", "OOO"),
    (864, "C177 02D7 35F7 B70F", "A067 A067", "OO"),
    (865, "C0B7 10A7 2C27 532F", "9077 D037 A067", "OTO"),
    (866, "C0B7 18A7 2C27 D32F", "9077 9077", "OO"),
    (867, "C0B7 00A7 2C27 632F", "9077 9077", "OO"),
    (868, "C0B7 00A7 2C27 632F", "A067 9077", "OO"),
    (869, "C177 1AD7 35F7 270F", "9077 9077", "OO"),
    (870, "C177 1AD7 35F7 270F", "9077 A067", "OO"),
]


def answer_battle(header, turns, our_turn="0007", times=None):
    """The adapter's side (answering with *our_turn* each turn) of a Twin's
    battle: a TwinSide fed the Twin's header and turns as they came."""
    side = twin_wire.TwinSide(0, False, 0, opens=False)
    assert side.take_header(header.split()) is not None
    played = []
    for i, packet in enumerate(turns):
        turn = side.take_turn(packet, now=None if times is None else times[i], our_packet=our_turn)
        played.append(turn)
    return side, played


class Headers(unittest.TestCase):
    def test_every_header_on_record_checks_and_reads(self):
        for where, packets, species, opener, device_l, power in HEADERS:
            with self.subTest(where):
                read = twin_wire.parse_header(packets.split())
                self.assertIsNotNone(read)
                self.assertEqual(read["species"], species)
                self.assertEqual(read["opener"], opener)
                self.assertEqual(read["device_l"], device_l)
                self.assertEqual(read["power"], power)

    def test_a_changed_digit_fails_the_check(self):
        packets = "C037 0847 2C17 C24F".split()
        packets[2] = "2C27"
        self.assertIsNone(twin_wire.parse_header(packets))

    def test_ours_checks_in_both_roles(self):
        for opener in (False, True):
            for species, l, power in ((0, False, 0), (3, False, 0x24), (28, True, 0xB2)):
                ours = twin_wire.header(species, l, opener, power)
                read = twin_wire.parse_header(ours)
                self.assertEqual((read["opener"], read["species"], read["device_l"], read["power"],
                                  read["event"]), (opener, species, l, power, False))

    def test_the_adapters_answer_is_ours_for_species_0(self):
        """513's adapter sent 0007 x 0007 000F (the punchbag, P2 echoed):
        ours for species 0 on the R, power 0, is the same but for the echo."""
        self.assertEqual(twin_wire.header(0, False, False, 0), ["0007", "0007", "0007", "000F"])

    def test_p3_is_what_each_species_sent(self):
        for where, packets, species, *_ in HEADERS:
            with self.subTest(where):
                self.assertEqual(twin_wire.header(species, False, False, 0)[2], packets.split()[2])


class Species(unittest.TestCase):
    def test_the_numbers_read(self):
        for name, number in READ_NUMBERS.items():
            self.assertEqual(twin_wire.species_number(name), number)

    def test_the_rule_r_before_its_l_partner(self):
        """The guide's order from 1, each R species before its L partner:
        the module's index is the device's number (owner, 2026-11-21)."""
        import json
        path = os.path.join(REPO_ROOT, "modules", "TWIN", "monster.json")
        if not os.path.exists(path):
            self.skipTest("the TWIN module is not installed")
        with open(path, encoding="utf-8") as fh:
            monsters = json.load(fh)["monster"]
        seen = set()
        for m in monsters:
            if m["index"] >= 0:
                seen.add(m["name"])
                with self.subTest(m["name"]):
                    self.assertEqual(m["index"], twin_wire.species_number(m["name"]))
        self.assertEqual(len(seen), 31)

    def test_a_species_the_twin_does_not_have_sends_0(self):
        self.assertEqual(twin_wire.species_number("Koromon"), 0)


class Turns(unittest.TestCase):
    def test_every_turn_on_record_checks(self):
        for packet in ("0007 C047 F017 B057 A067 8087 E027 D037 9077".split()):
            with self.subTest(packet):
                self.assertIsNotNone(twin_wire.parse_turn(packet))

    def test_the_shot_is_the_low_two_bits(self):
        # 11-04's third battle: the presses noted against the L's packets.
        for packet, shot in (("0007", 0), ("F017", 1), ("A067", 2), ("E027", 2), ("D037", 3),
                             ("9077", 3), ("C047", 0), ("B057", 1), ("8087", 0)):
            self.assertEqual(twin_wire.parse_turn(packet)["shot"], shot)

    def test_ours_round_trip(self):
        for shot in range(4):
            for hit in (False, True):
                read = twin_wire.parse_turn(twin_wire.turn_packet(shot, hit))
                self.assertEqual((read["shot"], read["hit_other"]), (shot, hit))
        self.assertEqual(twin_wire.turn_packet(0), "0007")
        self.assertEqual(twin_wire.turn_packet(3, True), "9077")


class BattlesOnRecord(unittest.TestCase):
    """Every battle a Twin played out, settled turn by turn: 6 HP, damage
    1/2/3/4 by the hitter's shot, the opener's bit 2 for the hit."""

    def test_510_flymon_two_hypers(self):
        side, _ = answer_battle("C0D7 02A7 7C37 43AF", ["9077", "9077"])
        self.assertEqual((side.winner, side.our_hp, side.their_hp), ("them", 0, 6))

    def test_513_puppetmon_super_single_double(self):
        side, played = answer_battle("C1C7 0327 4087 5B2F", ["B057", "C047", "A067"])
        self.assertEqual([t.damage for t in played], [2, 1, 3])
        self.assertEqual((side.winner, side.our_hp), ("them", 0))

    def test_514_the_third_packet_is_a_resend(self):
        """The same A067 on the adapter's next cycle (about 5 s on): one turn
        sent twice. Hyper 4 then Double 3 end it at the second turn."""
        side, played = answer_battle("C1C7 0927 4087 FB2F", ["9077", "A067", "A067"],
                                     times=[0.0, 11.8, 16.8])
        self.assertIsNone(played[2])
        self.assertEqual(len(side.turns), 2)
        self.assertEqual((side.winner, side.our_hp), ("them", 0))

    def test_a_repeated_shot_a_turn_later_is_a_new_turn(self):
        side, played = answer_battle("C0D7 02A7 7C37 43AF", ["9077", "9077"], times=[0.0, 9.8])
        self.assertIsNotNone(played[1])

    def test_525_agumon_expert_two_hypers(self):
        side, _ = answer_battle("C087 1A47 2C17 019F", ["9077", "9077"])
        self.assertEqual(side.winner, "them")

    def test_11_04_battle_3_from_the_r(self):
        """L Gabumon opened; R Guilmon fired Singles (0007) every turn. The
        owner's notes: L hit on 1, 2, 4, 5, 6, 7 (1 each), R once by L's
        Double; L lost at turn 7 with R on 3."""
        side, played = answer_battle("C067 0257 29F7 720F",
                                     "0007 F017 A067 F017 E027 E027 D037".split())
        self.assertEqual([t.hit for t in played], ["them", "them", "us", "them", "them", "them", "them"])
        self.assertEqual([t.damage for t in played], [1, 1, 3, 1, 1, 1, 1])
        self.assertEqual((side.winner, side.their_hp, side.our_hp), ("us", 0, 3))

    def test_every_battle_against_the_adapter_ends_at_its_last_turn(self):
        """6 HP and damage 1/2/3/4: each battle ends exactly on its last turn,
        and who was hit follows the Twin's flag (865's turn 2: the Twin)."""
        for number, header, turns, hits in AGAINST_THE_ADAPTER:
            with self.subTest(number):
                side, played = answer_battle(header, turns.split())
                self.assertTrue(all(t is not None for t in played))
                self.assertEqual("".join("O" if t.hit == "us" else "T" for t in played), hits)
                self.assertEqual(side.winner, "them")
                self.assertEqual(side.our_hp, 0)
                self.assertFalse(len(played) > 1 and played[-2].our_hp == 0)

    def test_865_the_adapter_hits_back_once(self):
        side, played = answer_battle("C0B7 10A7 2C27 532F", "9077 D037 A067".split())
        self.assertEqual([(t.hit, t.damage) for t in played], [("us", 4), ("them", 1), ("us", 3)])
        self.assertEqual((side.our_hp, side.their_hp), (0, 5))

    def test_bladesabres_all_singles(self):
        """L opened: hit on turn 1, R on turns 2-5; the trace stops with R on 2."""
        side = twin_wire.TwinSide(5, False, 0x24, opens=False)
        side.take_header("C047 1A57 1507 024F".split())
        for l_packet, r_packet in zip("0007 C047 C047 C047 C047".split(),
                                      "0007 C047 0007 0007 C047".split()):
            side.take_turn(l_packet, our_packet=r_packet)
        self.assertEqual((side.their_hp, side.our_hp, side.winner), (5, 2, None))


class Opening(unittest.TestCase):
    def side(self, power, attribute, their_power, their_attribute, rng=None):
        side = twin_wire.TwinSide(3, False, power, attribute, opens=True, rng=rng)
        theirs = twin_wire.header(6, True, False, their_power)
        side.take_header(theirs)
        side.theirs["attribute"] = their_attribute
        return side

    def test_the_opener_rolls_the_shared_formula(self):
        self.assertEqual(twin_wire.hit_chance(30, "Va", 10, "Va"), 75)
        side = self.side(36, "Da", 12, "Da", rng=random.Random(1))
        hits = sum(twin_wire.parse_turn(side.turn(0))["hit_other"] for _ in range(2000))
        self.assertAlmostEqual(hits / 2000, 0.75, delta=0.04)

    def test_against_power_0_the_ceiling_is_99(self):
        """865: a Growlmon (32) missed the adapter (00) once in 48 turns."""
        self.assertEqual(twin_wire.hit_chance(0x32, "Vi", 0, ""), 99)
        self.assertEqual(twin_wire.hit_chance(0xB2, "Vi", 0, "Vi"), 99)

    def test_the_attribute_is_worth_10(self):
        """INFERENCE, the Mini's rule: Vaccine > Virus > Data > Vaccine."""
        self.assertEqual(twin_wire.hit_chance(36, "Da", 36, "Va"), 60)
        self.assertEqual(twin_wire.hit_chance(36, "Va", 36, "Da"), 40)
        self.assertEqual(twin_wire.hit_chance(36, "Va", 36, "Vi"), 60)
        self.assertEqual(twin_wire.hit_chance(36, "Vi", 36, "Da"), 60)
        self.assertEqual(twin_wire.hit_chance(36, "", 36, "Va"), 50)
        side = self.side(36, "Va", 36, "Vi")
        self.assertIsNotNone(twin_wire.parse_turn(side.turn(0)))

    def test_47_of_48_against_the_adapter_fits_the_roll(self):
        """Every turn the Twin rolled against power 0: 47 hits and one miss,
        which a 99 ceiling gives about one time in three (and 100 never)."""
        turns = sum(len(hits) for *_, hits in AGAINST_THE_ADAPTER)
        misses = sum(hits.count("T") for *_, hits in AGAINST_THE_ADAPTER)
        self.assertEqual((turns, misses), (48, 1))
        chance = twin_wire.hit_chance(0x32, "Vi", 0, "") / 100
        self.assertGreater(turns * chance ** (turns - 1) * (1 - chance), 0.25)

    def test_the_answers_header_must_not_claim_to_open_too(self):
        side = twin_wire.TwinSide(3, False, 0, opens=True)
        self.assertIsNone(side.take_header(twin_wire.header(6, True, True, 0)))


class Resends(unittest.TestCase):
    """A logged battle's turn repeated on the adapter's next cycle (871, 514)."""

    def test_871_the_first_of_two_hypers_did_not_play(self):
        """WarGrowlmon (number 19, P3 2D27): three rounds logged, two played on
        the device (owner, 2026-11-24): 9077 sent twice back to back, then
        A067: Hyper 4 + Double 3 ends it."""
        side, skipped = twin_wire.settle_log("C137 18E7 2D27 F7EF".split(),
                                             ["9077", "9077", None, "A067"])
        self.assertEqual(skipped, [0])
        self.assertEqual([t.damage for t in side.turns], [4, 3])
        self.assertEqual((side.winner, side.our_hp), ("them", 0))
        self.assertEqual(twin_wire.parse_header("C137 18E7 2D27 F7EF".split())["name"], "WarGrowlmon")

    def test_514_the_same_rule(self):
        side, skipped = twin_wire.settle_log("C1C7 0927 4087 FB2F".split(),
                                             ["9077", None, "A067", "A067", None])
        self.assertEqual((skipped, len(side.turns), side.winner), ([2], 2, "them"))

    def test_866_two_real_hypers_back_to_back_stay_two(self):
        side, skipped = twin_wire.settle_log("C0B7 18A7 2C27 D32F".split(), ["9077", "9077", None])
        self.assertEqual((skipped, len(side.turns), side.winner), ([], 2, "them"))

    def test_wargrowlmon_base_is_7e_less_three_arrows(self):
        """INFERENCE: its Growlmon was at four arrows on the owner's log less
        than an hour before (Strength carries over the evolution)."""
        self.assertEqual(twin_wire.BASE_POWER[19] + 12, 0x7E)


class Live(unittest.TestCase):
    """battle.twin_live.TwinLiveBattle: the battle screen's turn source."""

    class Transport:
        def __init__(self):
            self.shots, self.queue, self.closed = [], [], False

        def send_shot(self, shot):
            self.shots.append(shot)

        def poll(self):
            out, self.queue = self.queue, []
            return out

        def close(self):
            self.closed = True

    def live(self, clock):
        from battle import twin_live
        side = twin_wire.TwinSide(0, False, 0, opens=False)
        side.take_header("C0B7 10A7 2C27 532F".split())          # 865's Growlmon opens
        transport = self.Transport()
        return twin_live.TwinLiveBattle(side, "Us", "Growlmon", transport, clock=clock), side, transport

    def test_a_turn_a_charge_until_it_ends(self):
        now = [0.0]
        live, side, transport = self.live(lambda: now[0])
        self.assertTrue(live.wants_shot and not live.has_turn(1))
        for number, packet in enumerate(["9077", "D037", "A067"], 1):
            live.set_shot(twin_wire.SINGLE)
            self.assertFalse(live.wants_shot)
            now[0] += 10
            transport.queue.append(side.take_turn(packet, now=now[0], our_packet="0007"))
            live.update()
            self.assertTrue(live.has_turn(number))
        self.assertTrue(live.finished and transport.closed)
        self.assertEqual((live.winner, live.result.winner), ("them", "device1"))
        hits = [[a.hit for a in t.attacks] for t in live.battle_log]   # [the Twin's, ours]
        self.assertEqual(hits, [[True, False], [False, True], [True, False]])
        self.assertEqual([t.attacks[0].hp_damage for t in live.battle_log], [4, 4, 3])

    def test_a_turn_that_never_comes_back_ends_it(self):
        now = [0.0]
        live, _side, transport = self.live(lambda: now[0])
        live.set_shot(twin_wire.HYPER)
        now[0] += 61
        live.update()
        self.assertTrue(live.finished)
        self.assertIsNotNone(live.failed)
        self.assertTrue(transport.closed)

    def test_versus_is_whole_and_fair(self):
        from battle import twin_live

        class P:
            def __init__(self, name, power):
                self.name, self.module, self.power, self.hunger, self.strength = name, "TWIN", power, 4, 0
                self.attribute = "Da"

        result = twin_live.versus_result(P("Gabumon", 30), P("Gaomon", 40), rng=random.Random(2))
        self.assertIn(result.winner, ("device1", "device2"))
        for turn in result.battle_log:
            shots = [a.damage for a in turn.attacks]
            self.assertEqual(shots[0], shots[1])
            self.assertEqual(sum(a.hit for a in turn.attacks), 1)


class TwinPet:
    def __init__(self, name, power, strength=0, hunger=4, module="TWIN"):
        self.name, self.power, self.strength, self.hunger, self.module = (
            name, power, strength, hunger, module)

    def strength_cap(self):
        return 15


class Power(unittest.TestCase):
    """The P4 byte: the species' base, 4 a full Strength arrow (3 pay), 0 hungry."""

    def test_the_vegiemon_sweep(self):
        """527-533: 0 arrows 2A, 1 arrow 2E, 2 arrows 32, 3 arrows 36, and 36
        again at 4 (a full meter)."""
        for strength, byte in ((0, 0x2A), (3, 0x2A), (4, 0x2E), (7, 0x2E), (8, 0x32),
                               (11, 0x32), (12, 0x36), (15, 0x36)):
            with self.subTest(strength=strength):
                self.assertEqual(twin_wire.battle_power(TwinPet("Vegiemon", 60, strength)), byte)

    def test_every_byte_on_record_is_a_base_plus_arrows_or_0(self):
        bonuses = {0, 4, 8, 12}
        readings = [(species, power) for _, _, species, _, _, power in HEADERS]
        # BladeSabre's Nyaromons (16, 00) and the 11-02 Events' Agumon (00).
        readings += [(2, 0x16), (2, 0x00), (3, 0x00)]
        for species, power in readings:
            with self.subTest(species=species, power=power):
                self.assertTrue(power == 0 or power - twin_wire.BASE_POWER[species] in bonuses)

    def test_a_species_never_read_takes_8_a_point_of_tsuyosa(self):
        # Gaogamon: nhoko's 強さ 8, the module's power 80.
        self.assertEqual(twin_wire.battle_power(TwinPet("Gaogamon", 80)), 64)
        self.assertEqual(twin_wire.battle_power(TwinPet("ZeedGarurumon", 240, 15)), 192 + 12)

    def test_an_empty_hunger_meter_sends_0(self):
        self.assertEqual(twin_wire.battle_power(TwinPet("Agumon", 40, 15, hunger=0)), 0)

    def test_another_lines_digimon_reads_its_own_meter(self):
        class Other(TwinPet):
            def strength_cap(self):
                return 4
        # A DMC Agumon (power 50) at 4 hearts of 4: no Twin base, 3 arrows.
        self.assertEqual(twin_wire.battle_power(Other("Agumon", 50, 4, module="DMC")), 40 + 12)
        self.assertEqual(twin_wire.battle_power(Other("Agumon", 50, 2, module="DMC")), 40 + 4)


class Versus(unittest.TestCase):
    def test_both_sides_fire_the_same_shot_and_it_ends_at_0(self):
        first = twin_wire.TwinSide(3, False, 40, "Da")
        second = twin_wire.TwinSide(6, True, 40, "Da")
        turns = twin_wire.versus(first, second, rng=random.Random(7))
        self.assertTrue(first.finished and second.finished)
        self.assertEqual(first.winner, "us" if second.winner == "them" else "them")
        for turn in turns:
            self.assertEqual(turn.our_shot, turn.their_shot)
        # A shot's damage is its own; HP stops at 0 (a Hyper at 2 HP still says 4).
        self.assertEqual(max(0, 6 - sum(t.damage for t in turns if t.hit == "them")), first.their_hp)
        self.assertEqual(max(0, 6 - sum(t.damage for t in turns if t.hit == "us")), first.our_hp)
        again = twin_wire.versus(twin_wire.TwinSide(3, False, 40, "Da"),
                                 twin_wire.TwinSide(6, True, 40, "Da"), rng=random.Random(7))
        self.assertEqual([(t.our_shot, t.hit) for t in again], [(t.our_shot, t.hit) for t in turns])


class Pet:
    def __init__(self, name="Gabumon", attribute="Da"):
        self.name = name
        self.attribute = attribute
        self.device_version = 1


class DComLink(unittest.TestCase):
    """battle.dcom.twin_battle: the adapter's lines, as dmcomm printed them."""

    def link(self, **kw):
        from battle.dcom.twin_battle import TwinBattleLink
        return TwinBattleLink(None, Pet(), power=kw.pop("power", 0x20), **kw)

    def test_without_a_given_power_it_sends_the_pets(self):
        from battle.dcom.twin_battle import TwinBattleLink
        pet = Pet()
        pet.module, pet.hunger, pet.strength, pet.power = "TWIN", 4, 12, 30
        link = TwinBattleLink(None, pet)
        self.assertEqual(link.side.power, 0x14 + 12)
        self.assertEqual(twin_wire.parse_header(link.side.header())["power"], 0x20)

    def test_answering_sends_our_header_then_one_turn_rom(self):
        link = self.link()
        self.assertEqual(link.cable_command(), "IC2-0067-0007-29F7-E20F")
        link.take("r:C1C7 s:0067 r:0327 s:0007 r:4087 s:29F7 r:5B2F s:E20F t", now=0.0)
        self.assertEqual(link.phase, "turns")
        self.assertEqual(link.opponent["name"], "Puppetmon")
        self.assertEqual(link.cable_command(), "IC2-0007")
        link.set_shot(twin_wire.HYPER)
        self.assertEqual(link.cable_command(), "IC2-D037")

    def test_capture_513_session_through_the_link(self):
        link = self.link()
        lines = ["r:C1C7 s:0007 r:0327 s:0107 r:4087 s:0007 r:5B2F s:F00F t", "t",
                 "r:B057 s:0007 t", "t", "r:C047 s:0007 t", "t", "r:A067 s:0007 t", "t"]
        turns = [link.take(line, now=10.0 * i) for i, line in enumerate(lines)]
        played = [t for t in turns[1:] if t is not None]
        self.assertEqual([t.damage for t in played], [2, 1, 3])
        self.assertTrue(link.finished)
        self.assertEqual(link.winner, "them")

    def test_capture_514_resend_is_one_turn(self):
        link = self.link()
        link.take("r:C1C7 s:0007 r:0927 s:0B07 r:4087 s:0007 r:FB2F s:500F t", now=0.0)
        link.take("r:9077 s:0007 t", now=8.0)
        link.take("r:A067 s:0007 t", now=18.0)
        self.assertIsNone(link.take("r:A067 s:0007 t", now=23.0))
        self.assertEqual(len(link.side.turns), 2)

    def test_opening_sends_flags_11_and_rolls_once_a_turn(self):
        link = self.link(power=0x24, rng=random.Random(3))
        link.opening = True
        self.assertTrue(link.cable_command().startswith("IC1-C067-"))
        # A Twin of the same attribute answers (Gabumon against Gabumon).
        # 11-04's second battle: L Gabumon answering.
        self.assertIsNotNone(
            link.take("s:C067 r:0067 s:0207 r:1A57 s:29F7 r:29F7 s:620F r:E20F t", now=0.0))
        first = link.cable_command()
        self.assertEqual(first, link.cable_command())      # the roll is kept
        turn = link.take("s:%s r:0007 t" % first.split("-")[1], now=10.0)
        self.assertIsNotNone(turn)


class WiFiComToy(unittest.TestCase):
    """wificom.twin_toy: Omnipet as the Twin for the app's ROMs, header then rounds."""

    def toy(self, power=0x20, attribute="Da"):
        from wificom.twin_toy import TwinToy
        return TwinToy(twin_wire.TwinSide(6, True, power, attribute, rng=random.Random(5)))

    def rom(self, text):
        from wificom.digirom import parse_command
        return parse_command(text)

    def test_the_app_opens_as_capture_510s_flymon(self):
        toy = self.toy()
        played = toy.play(self.rom("IC1-C0D7-02A7-7C37-43AF"))
        self.assertEqual(played.header["name"], "Flymon")
        self.assertEqual(played.result, "s:C0D7 r:0067 s:02A7 r:0207 s:7C37 r:29F7 s:43AF r:C20F")
        ours = [p.split(":")[1] for p in played.result.split() if p.startswith("r:")]
        self.assertEqual(twin_wire.parse_header(ours)["power"], 0x20)
        toy.set_shot(twin_wire.DOUBLE)
        first = toy.play(self.rom("IC1-9077"))
        # An answerer's Double: value 2, bits 2-3 clear (A067 is an opener's, hit set).
        self.assertEqual(first.result, "s:9077 r:E027")
        self.assertEqual((first.turn.hit, first.turn.damage), ("us", 4))
        toy.play(self.rom("IC1-9077"))
        self.assertTrue(toy.finished)
        self.assertEqual(toy.winner, "them")
        self.assertIsNotNone(toy.play(self.rom("IC1-9077")).refused)

    def test_the_app_listens_so_we_open(self):
        toy = self.toy()
        played = toy.play(self.rom("IC2-0067-^0^207-29F7-@420F"))
        self.assertIsNone(played.refused, played.refused)
        self.assertTrue(played.result.startswith("r:C067 s:"))
        self.assertTrue(played.result.endswith(" t"))
        round_one = toy.play(self.rom("IC2-0007"))
        self.assertTrue(round_one.result.startswith("r:"))
        self.assertIsNotNone(round_one.turn)

    def test_a_round_on_the_other_turn_is_refused(self):
        toy = self.toy()
        toy.play(self.rom("IC1-C0D7-02A7-7C37-43AF"))
        self.assertIn("turn 2", toy.play(self.rom("IC2-9077")).refused)

    def test_a_twenty_packet_event_rom_is_not_a_battle_header(self):
        toy = self.toy()
        self.assertIsNotNone(toy.play(self.rom("IC2-0007-^0^207-0007-@400F" + "-0000" * 16)).refused)


if __name__ == "__main__":
    unittest.main()
