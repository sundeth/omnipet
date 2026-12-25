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
    ("879 R Nyaromon, 0 arrows", "C027 1837 7007 10AF", 2, True, False, 0x0A),
    ("880 L Nyaromon, 0 arrows", "C027 0237 7007 80AF", 2, True, True, 0x0A),
    ("881 L Gabumon, 0 arrows", "C067 0A57 29F7 C14F", 6, True, True, 0x14),
    ("882 R Gotsumon, 0 arrows", "C077 0057 4057 A10F", 7, True, False, 0x10),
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
READ_NUMBERS = {"Nyaromon": 2, "Agumon": 3, "Gaomon": 4, "Guilmon": 5, "Gabumon": 6, "Gotsumon": 7,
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
            # A side in Panic that did not escape fires nothing; an escape is a Hyper
            if turn.panicked:
                self.assertEqual(len(shots), 1)
            elif len(set(shots)) > 1:
                self.assertIn(twin_live.shot_value(twin_wire.HYPER), shots)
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
        self.assertEqual(twin_wire.battle_power(TwinPet("Minervamon", 240, 15)), 192 + 12)

    def test_zeedgarurumon_is_read(self):
        # 872-876 (2026-11-26): D2 at 0 arrows, +4 an arrow, 3 paying.
        self.assertEqual([twin_wire.battle_power(TwinPet("ZeedGarurumon", 240, s)) for s in (0, 4, 8, 12, 15)],
                         [0xD2, 0xD6, 0xDA, 0xDE, 0xDE])

    def test_an_empty_hunger_meter_keeps_the_power(self):
        # 877 (2026-11-26): ZeedGarurumon at 0 Hunger still sent DE.
        # 887 (2026-12-18): an Agumon with a full Strength meter sends 24.
        self.assertEqual(twin_wire.battle_power(TwinPet("Agumon", 40, 15, hunger=0)), 0x24)

    def test_the_bases_read_with_their_arrows_stated(self):
        # (species, the arrows' Strength, the byte sent, the Database's capture)
        for name, strength, byte, capture in (("Garurumon", 0, 0x32, 883), ("Flymon", 0, 0x2E, 884),
                                              ("Flymon", 12, 0x3A, 582), ("Agumon", 15, 0x24, 887),
                                              ("Gotsumon", 15, 0x1C, 888)):
            with self.subTest(name=name, capture=capture):
                self.assertEqual(twin_wire.battle_power(TwinPet(name, 0, strength)), byte)

    def test_mirrors_share_a_base(self):
        # An R species and the L one numbered after it (INFERENCE where one is unread).
        for r, l in ((3, 4), (5, 6), (11, 12), (19, 20), (30, 31)):
            with self.subTest(r=r, l=l):
                self.assertEqual(twin_wire.BASE_POWER[r], twin_wire.BASE_POWER[l])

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
            # The same shot, but a side in Panic fires a Single (not escaped) or a Hyper
            if not (turn.our_panic or turn.their_panic or turn.our_escaped or turn.their_escaped):
                self.assertEqual(turn.our_shot, turn.their_shot)
        # A shot's damage is its own; HP stops at 0 (a Hyper at 2 HP still says 4).
        self.assertEqual(max(0, 6 - sum(t.damage for t in turns if t.hit == "them")), first.their_hp)
        self.assertEqual(max(0, 6 - sum(t.damage for t in turns if t.hit == "us")), first.our_hp)
        again = twin_wire.versus(twin_wire.TwinSide(3, False, 40, "Da"),
                                 twin_wire.TwinSide(6, True, 40, "Da"), rng=random.Random(7))
        self.assertEqual([(t.our_shot, t.hit) for t in again], [(t.our_shot, t.hit) for t in turns])


class Rolls:
    """A stand-in rng: random() gives the values queued, then 0.99."""

    def __init__(self, *values):
        self.values = list(values)

    def random(self):
        return self.values.pop(0) if self.values else 0.99

    def randrange(self, n):
        return n - 1


class Panic(unittest.TestCase):
    """Panic, captured 2026-12-07 (TWIN_RESEARCH "Panic, captured"): bit 3
    marks a turn played in Panic, a Single not escaped and a Hyper escaped;
    the escape decides the turn's hit; the rate follows the hitter's shot
    (the owner's account, ASSUMED numbers: PANIC_BY_SHOT)."""

    def test_the_captured_panic_turns(self):
        # The R answering in Panic: two not escaped (Singles), one escaped (a Hyper)
        for packet, shot in (("40C7", twin_wire.SINGLE), ("8087", twin_wire.SINGLE),
                             ("10F7", twin_wire.HYPER)):
            read = twin_wire.parse_turn(packet)
            self.assertTrue(read["panic"], packet)
            self.assertEqual(read["shot"], shot, packet)
        # Every other turn on record has bit 3 clear
        for packet in ("9077", "A067", "D037", "0007", "C047", "E027", "B057"):
            self.assertFalse(twin_wire.parse_turn(packet)["panic"], packet)
        # Our packets build the same
        self.assertEqual(twin_wire.turn_packet(twin_wire.HYPER, True, panic=True), "10F7")
        self.assertEqual(twin_wire.turn_packet(twin_wire.SINGLE, True, panic=True), "40C7")
        self.assertEqual(twin_wire.turn_packet(twin_wire.SINGLE, False, panic=True), "8087")

    def test_the_rate_follows_the_shot_not_the_power(self):
        chance = twin_wire.panic_chance
        # "no 1 arrow attack triggered a panic": a Single or a Super never
        self.assertEqual(chance(twin_wire.SINGLE, 200, "", 10, ""), 0.0)
        self.assertEqual(chance(twin_wire.SUPER, 200, "", 10, ""), 0.0)
        self.assertEqual(chance(twin_wire.DOUBLE, 40, "", 40, ""), twin_wire.PANIC_BY_SHOT[twin_wire.DOUBLE])
        self.assertEqual(chance(twin_wire.HYPER, 40, "", 40, ""), twin_wire.PANIC_BY_SHOT[twin_wire.HYPER])
        # The power does not count: both sides panicked at 54 against 42
        self.assertEqual(chance(twin_wire.HYPER, 10, "", 200, ""), chance(twin_wire.HYPER, 200, "", 10, ""))
        self.assertLess(chance(twin_wire.DOUBLE, 40, "", 40, ""), chance(twin_wire.HYPER, 40, "", 40, ""))

    def test_the_attribute_moves_it_5(self):
        chance = twin_wire.panic_chance
        base = chance(twin_wire.HYPER, 120, "", 40, "")
        # Vaccine beats Virus, Virus beats Data, Data beats Vaccine (nhoko)
        self.assertAlmostEqual(chance(twin_wire.HYPER, 120, "Vi", 40, "Va"), base - 5)
        self.assertAlmostEqual(chance(twin_wire.HYPER, 120, "Va", 40, "Vi"), base + 5)
        self.assertAlmostEqual(chance(twin_wire.HYPER, 120, "Da", 40, "Va"), base + 5)
        # No chance stays none: the attribute moves a rate, it makes none
        self.assertEqual(chance(twin_wire.SINGLE, 40, "Va", 40, "Vi"), 0.0)

    def opened(self, opens, rng):
        side = twin_wire.TwinSide(6, True, 0x14, "Da", opens=opens, rng=rng)
        side.take_header(twin_wire.header(8, False, not opens, 0x19))
        return side

    def panicked(self, opens):
        """A side the Twin's Hyper hit and panicked (answering) or, opening,
        one whose own roll said it was hit by a Double."""
        if opens:
            side = self.opened(True, Rolls(0.99, 0.0))
            side.turn(twin_wire.HYPER)
            side.take_turn(twin_wire.turn_packet(twin_wire.DOUBLE))
        else:
            side = self.opened(False, Rolls(0.0))
            side.turn(twin_wire.SINGLE)
            side.take_turn(twin_wire.turn_packet(twin_wire.HYPER, hit_other=True))
        self.assertTrue(side.panicked)
        return side

    def test_a_hit_that_leaves_us_standing_may_panic_us(self):
        side = self.opened(False, Rolls(0.0))
        side.turn(twin_wire.SINGLE)
        # The Twin opened and hit us with a Hyper (its bit 2 set: the other side)
        turn = side.take_turn(twin_wire.turn_packet(twin_wire.HYPER, hit_other=True))
        self.assertEqual(turn.hit, "us")
        self.assertTrue(turn.panic_next and side.panicked)
        # The next turn it is over, whatever happens
        side.turn(twin_wire.HYPER)
        turn = side.take_turn(twin_wire.turn_packet(twin_wire.SINGLE, hit_other=False))
        self.assertFalse(side.panicked or turn.panic_next)
        self.assertTrue(turn.our_escaped and not turn.our_panic, "4 arrows escaped it")
        # A Single's hit never panics
        side = self.opened(False, Rolls(0.0))
        side.turn(twin_wire.SINGLE)
        side.take_turn(twin_wire.turn_packet(twin_wire.SINGLE, hit_other=True))
        self.assertFalse(side.panicked)

    def test_opening_in_panic_not_escaped_we_fire_a_single_and_are_hit(self):
        side = self.panicked(True)
        packet = side.turn(twin_wire.SINGLE)
        read = twin_wire.parse_turn(packet)
        self.assertEqual((read["shot"], read["hit_other"], read["panic"]), (twin_wire.SINGLE, False, True))
        turn = side.take_turn(twin_wire.turn_packet(twin_wire.SUPER))
        self.assertTrue(turn.our_panic)
        self.assertEqual((turn.hit, turn.damage), ("us", 2))

    def test_opening_in_panic_escaped_our_hyper_lands(self):
        side = self.panicked(True)
        packet = side.turn(twin_wire.HYPER)
        read = twin_wire.parse_turn(packet)
        self.assertEqual((read["shot"], read["hit_other"], read["panic"]), (twin_wire.HYPER, True, True))
        turn = side.take_turn(twin_wire.turn_packet(twin_wire.DOUBLE))
        self.assertTrue(turn.our_escaped)
        self.assertEqual((turn.hit, turn.damage), ("them", 4))

    def test_answering_in_panic_our_escape_overrides_the_openers_roll(self):
        # Not escaped: hit, though the Twin's roll said it was (bit 2 clear)
        side = self.panicked(False)
        packet = side.turn(twin_wire.DOUBLE)
        self.assertEqual(packet, twin_wire.turn_packet(twin_wire.SINGLE, panic=True))
        turn = side.take_turn(twin_wire.turn_packet(twin_wire.SUPER, hit_other=False))
        self.assertTrue(turn.our_panic)
        self.assertEqual((turn.hit, turn.damage), ("us", 2))
        # Escaped: our Hyper lands, though the Twin's roll said we were hit
        side = self.panicked(False)
        side.turn(twin_wire.HYPER)
        turn = side.take_turn(twin_wire.turn_packet(twin_wire.DOUBLE, hit_other=True))
        self.assertTrue(turn.our_escaped)
        self.assertEqual((turn.hit, turn.damage), ("them", 4))

    def test_the_twin_answering_in_panic_decides_our_roll_too(self):
        # We open and roll that the Twin is hit; its answer says it panicked
        # and did not escape (8087): it is hit. 10F7, escaped: we are.
        for theirs, hit, damage in (("8087", "them", 3), ("10F7", "us", 4)):
            side = self.opened(True, Rolls(0.99))
            side.turn(twin_wire.DOUBLE)
            turn = side.take_turn(theirs)
            self.assertEqual((turn.hit, turn.damage), (hit, damage), theirs)
            self.assertEqual((turn.their_panic, turn.their_escaped), (hit == "them", hit == "us"))

    def test_both_ends_read_one_turn(self):
        # A panicked answerer and the opener settle the same hit from the same packets
        opener = twin_wire.TwinSide(3, False, 40, "Va", opens=True, rng=Rolls(0.0))
        answerer = twin_wire.TwinSide(6, True, 40, "Da", opens=False, rng=Rolls(0.0))
        opener.take_header(answerer.header())
        answerer.take_header(opener.header())
        answerer.panicked = True
        for shot in (twin_wire.DOUBLE, twin_wire.HYPER):
            ours, theirs = opener.turn(twin_wire.SUPER), answerer.turn(shot)
            a, b = opener.take_turn(theirs), answerer.take_turn(ours)
            self.assertEqual(a.hit, "them" if b.hit == "us" else "us")
            answerer.panicked = True

    def test_the_screen_shows_no_shot_from_a_panicked_side_that_is_hit(self):
        from battle import twin_live
        turn = twin_wire.Turn(2, "8087", "D037", 0, 3, "us", 4, 2, 6, our_panic=True)
        logged = twin_live.turn_log(turn, "Gabumon", "Agumon Expert")
        self.assertEqual(logged.panicked, ["device2"])
        self.assertEqual([a.device for a in logged.attacks], ["device1"])
        # Escaped: both shots fly, ours lands, theirs misses; no mark
        turn = twin_wire.Turn(2, "10F7", "D037", 3, 3, "them", 4, 6, 2, our_escaped=True)
        logged = twin_live.turn_log(turn, "Gabumon", "Agumon Expert")
        self.assertEqual(logged.panicked, [])
        self.assertEqual({a.device: a.hit for a in logged.attacks}, {"device1": False, "device2": True})
        # A Versus names the other side too (device1 is ours there)
        turn = twin_wire.Turn(3, "C047", "8087", 0, 0, "them", 1, 6, 5, their_panic=True)
        logged = twin_live.turn_log(turn, "A", "B", us="device1")
        self.assertEqual(logged.panicked, ["device2"])
        self.assertEqual([a.device for a in logged.attacks], ["device1"])

    def test_a_versus_plays_panic(self):
        # Every hit that leaves a side standing panics it; the turn's shot
        # (the same for both) escapes it only when it is a Hyper
        first = twin_wire.TwinSide(3, False, 40, "Da")
        second = twin_wire.TwinSide(6, True, 40, "Da")
        original = twin_wire.panic_chance
        twin_wire.panic_chance = lambda *a: 100.0
        try:
            turns = twin_wire.versus(first, second, rng=random.Random(5))
        finally:
            twin_wire.panic_chance = original
        self.assertTrue(first.finished)
        self.assertTrue(any(t.panic_next for t in turns))
        self.assertTrue(any(t.our_panic or t.their_panic for t in turns))
        for turn in turns:
            if turn.our_panic or turn.their_escaped:
                self.assertEqual(turn.hit, "us")
            if turn.their_panic or turn.our_escaped:
                self.assertEqual(turn.hit, "them")
        # Both sides kept the same count
        self.assertEqual((first.our_hp, first.their_hp), (second.their_hp, second.our_hp))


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

    def test_opening_pauses_the_adapter_until_the_charge_is_over(self):
        """An opening ROM sends as soon as it is read: between turns the
        adapter is paused, and the charge's turn ROM goes out alone."""
        link = self.link(power=0x24, rng=random.Random(3))
        link.opening = True
        link.take("s:C067 r:0067 s:0207 r:1A57 s:29F7 r:29F7 s:620F r:E20F t", now=0.0)
        self.assertEqual(link.between_turns_command(), "P")
        link.set_shot(twin_wire.DOUBLE)
        self.assertTrue(link.cable_command().startswith("IC1-"))
        self.assertEqual(twin_wire.parse_turn(link.cable_command()[4:])["shot"], twin_wire.DOUBLE)

    def test_answering_pauses_the_adapter_from_the_header(self):
        """Every turn, turn 1 too, waits for the charge's ROM on a paused
        adapter: the owner's battle of 2026-12-04 answered every turn with a
        Single, the charges' ROMs still queued, and his of 2026-12-05 had no
        minigame in round 1 while a Single kept ready answered it."""
        link = self.link()
        link.take("r:C1C7 s:0067 r:0327 s:0007 r:4087 s:29F7 r:5B2F s:E20F t", now=0.0)
        self.assertEqual(link.between_turns_command(), "P")
        self.assertTrue(link.awaiting_answer)
        link.take("r:9077 s:0007 t", now=8.0)
        self.assertEqual(link.between_turns_command(), "P")
        self.assertTrue(link.awaiting_answer)

    def test_a_twin_started_as_start_was_pressed_is_answered(self):
        """The owner's first battle with a real Twin (2026-12-04): START
        queued our opening ROM, but the answering ROM still running caught
        the Twin's opening (an R Agumon, power 24) and answered it. The
        header was refused, as both were taken to open, and the Twin errored
        after its charge."""
        link = self.link()
        link.opening = True                         # START
        read = link.take("r:C037 s:0067 r:1847 s:0207 r:2C17 s:29F7 r:B24F s:C20F t", now=0.0)
        self.assertIsNotNone(read)
        self.assertEqual((read["name"], read["power"], read["device_l"]), ("Agumon", 0x24, False))
        self.assertFalse(link.opening)
        self.assertTrue(link.role_changed)
        self.assertEqual(link.between_turns_command(), "P")
        self.assertTrue(link.awaiting_answer)

    def test_both_opening_is_no_battle(self):
        link = self.link()
        link.opening = True
        self.assertIsNone(link.take("r:C037 s:C067 r:1847 s:0207 r:2C17 s:29F7 r:B24F s:C20F t"))
        self.assertEqual(link.phase, "header")


class DComTransport(unittest.TestCase):
    """battle.twin_live.TwinDComTransport over a scripted adapter: what goes
    out between turns, and the Single a late charge leaves. No Panic here
    (the link's rng is the game's): the Panic test turns it on."""

    def setUp(self):
        original = twin_wire.panic_chance
        twin_wire.panic_chance = lambda *a: 0.0
        self.addCleanup(setattr, twin_wire, "panic_chance", original)

    class Port:
        def __init__(self):
            self.lines = []

        @property
        def in_waiting(self):
            return len(self.lines)

        def readline(self):
            return (self.lines.pop(0) + "\n").encode()

    class Controller:
        def __init__(self):
            self.serial_port = DComTransport.Port()
            self.sent = []

        def _send_raw(self, data):
            self.sent.append(data.strip())

        def disconnect(self):
            self.serial_port = None

    def transport(self):
        from battle import twin_live
        from battle.dcom.twin_battle import TwinBattleLink
        now = [0.0]
        link = TwinBattleLink(None, Pet(), power=0x20, clock=lambda: now[0])
        # The owner's second battle (2026-12-04): the R Agumon opened.
        link.take("r:C037 s:0067 r:1847 s:0207 r:2C17 s:29F7 r:B24F s:C20F t", now=0.0)
        controller = self.Controller()
        transport = twin_live.TwinDComTransport(controller, link, clock=lambda: now[0])
        transport.between_turns()
        return transport, controller, now

    def test_the_charge_goes_out_alone(self):
        transport, controller, now = self.transport()
        self.assertEqual(controller.sent, ["P"])                       # turn 1's charge
        now[0] = 5.0
        transport.send_shot(twin_wire.DOUBLE)
        ours = controller.sent[-1]
        self.assertTrue(ours.startswith("IC2-"))
        self.assertEqual(twin_wire.parse_turn(ours[4:])["shot"], twin_wire.DOUBLE)
        now[0] = 8.0
        controller.serial_port.lines.append("r:9077 s:%s t" % ours[4:])
        self.assertEqual(len(transport.poll()), 1)
        self.assertEqual(controller.sent[-1], "P")
        now[0] = 15.0                                                  # the charge: a Hyper
        transport.send_shot(twin_wire.HYPER)
        self.assertEqual(controller.sent[-1], "IC2-D037")
        now[0] = 30.0
        transport.poll()
        self.assertEqual(controller.sent[-1], "IC2-D037", "no Single after the charge")

    def test_a_late_charge_leaves_a_single_answering(self):
        transport, controller, now = self.transport()
        now[0] = 8.0
        controller.serial_port.lines.append("r:C047 s:0007 t")        # its Single hit us
        transport.poll()
        now[0] = 16.4
        transport.poll()
        self.assertEqual(controller.sent[-1], "P")
        now[0] = 16.6                                                  # 8.6 s after the turn
        transport.poll()
        self.assertEqual(controller.sent[-1], "IC2-0007")
        transport.poll()
        self.assertEqual(controller.sent.count("IC2-0007"), 1, "the Single goes out once")

    def test_a_late_charge_in_panic_is_a_single_not_escaped(self):
        twin_wire.panic_chance = lambda *a: 100.0                     # setUp puts it back
        transport, controller, now = self.transport()
        now[0] = 8.0
        controller.serial_port.lines.append("r:9077 s:0007 t")        # its Hyper hit us
        transport.poll()
        now[0] = 16.6
        transport.poll()
        self.assertEqual(controller.sent[-1], "IC2-8087")              # bit 3, a Single

    def test_turn_1_has_its_own_deadline(self):
        """The Twin sends turn 1 8.1 s after the header: a charge not over
        6.8 s after it is answered with a Single, and the screen's charge is
        spent (its ROM would queue behind the Single and answer the next
        turn too, as in the owner's battle of 2026-12-05)."""
        from battle import twin_live
        transport, controller, now = self.transport()
        live = twin_live.TwinLiveBattle(transport.link.side, "Us", "Agumon", transport,
                                        clock=lambda: now[0])
        self.assertTrue(live.clocked)
        self.assertAlmostEqual(live.answer_left(), 6.8)
        now[0] = 6.7
        live.update()
        self.assertEqual(controller.sent, ["P"])
        self.assertTrue(live.wants_shot)
        now[0] = 6.9
        live.update()
        self.assertEqual(controller.sent, ["P", "IC2-0007"])
        self.assertFalse(live.wants_shot, "the charge is spent")
        self.assertIsNone(live.answer_left())
        live.set_shot(twin_wire.HYPER)                                 # the charge, late
        self.assertEqual(controller.sent, ["P", "IC2-0007"], "no second ROM")
        # Turn 1 comes in: turn 2 is charged, with the later deadline
        now[0] = 8.1
        controller.serial_port.lines.append("r:9077 s:0007 t")
        live.update()
        self.assertTrue(live.has_turn(1) and live.wants_shot)
        self.assertEqual(controller.sent[-1], "P")
        self.assertAlmostEqual(live.answer_left(), 8.5)

    def test_wificom_keeps_no_clock(self):
        from battle import twin_live
        self.assertFalse(twin_live.TwinWiFiComTransport.clocked)
        live = twin_live.TwinLiveBattle(None, transport=twin_live.TwinWiFiComTransport(None, None))
        self.assertFalse(live.clocked)
        self.assertIsNone(live.answer_left())

    def test_opening_has_no_deadline(self):
        from battle import twin_live
        from battle.dcom.twin_battle import TwinBattleLink
        now = [0.0]
        link = TwinBattleLink(None, Pet(), power=0x24, rng=random.Random(3), clock=lambda: now[0])
        link.opening = True
        link.take("s:C067 r:0067 s:0207 r:1A57 s:29F7 r:29F7 s:620F r:E20F t", now=0.0)
        controller = self.Controller()
        transport = twin_live.TwinDComTransport(controller, link, clock=lambda: now[0])
        transport.between_turns()
        now[0] = 60.0
        transport.poll()
        self.assertEqual(controller.sent, ["P"], "the Twin waits for the opener")

    def test_closing_pauses_the_adapter(self):
        transport, controller, _now = self.transport()
        transport.close()
        self.assertEqual(controller.sent[-1], "P")


class EventLink(unittest.TestCase):
    """battle.dcom.twin_event: an Event with a real Twin (the owner's two of
    2026-12-04, a Gabumon claiming L; START pressed in both, both answered
    by the ROM before it, as the Twin had started)."""

    class Module:
        devices = [{"device_version": 1, "name": "Digimon Twin L"},
                   {"device_version": 2, "name": "Digimon Twin R"}]
        event_communication_outcomes = [
            {"outcome": "item", "item": "Banana", "chance": 100, "cross_version": False},
            {"outcome": "fill_strength", "chance": 50, "cross_version": True},
            {"outcome": "item", "item": "Bomb", "chance": 50, "cross_version": True},
        ]

    def link(self):
        from battle.dcom.twin_event import TwinEventLink
        from utils.event_communication import EventResult
        link = TwinEventLink(self.Module(), Pet(), rng=random.Random(2))
        link.opening = True                                       # START
        link.planned = EventResult("fill_strength", True)         # its roll
        return link

    def test_two_ls_get_the_banana(self):
        link = self.link()
        result = link.take("r:C087 s:0007 r:1E47 s:1607 r:2C17 s:0007 r:600F s:900F r:FC0F s:0000 t")
        self.assertEqual((result.outcome, result.items), ("item", ("Banana",)))
        self.assertFalse(link.opening)
        self.assertTrue(link.role_changed)

    def test_an_r_twins_random_feed_is_the_pets_too(self):
        """The R Agumon started a Random Feed (P2 1C47) and drew a Bomb; the
        pet took START's roll (Strength) before 2026-12-04."""
        link = self.link()
        result = link.take("r:C037 s:0007 r:1C47 s:1607 r:2C17 s:0007 r:D00F s:900F r:F003 s:0000 t")
        self.assertEqual(result.outcome, "item")
        self.assertEqual(result.items, ("Bomb",))
        self.assertFalse(link.opening)

    def test_a_burpmon_pet_gets_the_banana(self):
        """Owner, 2026-12-06: "if one side is burpmon, both get the banana",
        an L with an R too: the R's Random Feed gives a Burpmon pet the
        Banana."""
        from battle.dcom.twin_event import TwinEventLink
        module = self.Module()
        module.care_99g_effect = "Burpmon"
        pet = Pet()
        pet.weight, pet.burpmon_active = 85, True
        link = TwinEventLink(module, pet, rng=random.Random(2))
        result = link.take("r:C037 s:0007 r:1C47 s:1607 r:2C17 s:0007 r:D00F s:900F r:F003 s:0000 t")
        self.assertEqual((result.outcome, result.items), ("item", ("Banana",)))

    def test_we_started_keeps_our_outcome(self):
        link = self.link()
        result = link.take("s:C007 r:0037 s:1E07 r:0C47 s:0007 r:2C17 s:100F r:E00F t")
        self.assertEqual(result.outcome, "fill_strength")
        self.assertTrue(link.opening)
        self.assertFalse(link.role_changed)

    def test_both_starting_is_no_event(self):
        link = self.link()
        self.assertIsNone(link.take("r:C037 s:C007 r:1C47 s:1E07 r:2C17 s:0007 r:D00F s:100F t"))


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
