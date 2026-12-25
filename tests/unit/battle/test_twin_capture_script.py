# -*- coding: utf-8 -*-
"""utilities/TWIN/twin_capture.py's test sessions (2026-11-26), offline.

The adapter's lines are made by the game's own Twin engine
(``twin_wire.TwinSide``) playing the real Twin, so the script's answerer is
held to the same wire the game plays: the opener, the echoed header, the
forced hit bit, the tally against the formula, and the iC side it opens with.
"""
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, "src"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from battle.sim import twin_wire  # noqa: E402

SCRIPT = os.path.join(ROOT, "utilities", "TWIN", "twin_capture.py")


def load_script():
    spec = importlib.util.spec_from_file_location("twin_capture_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Rng:
    """random() from a fixed list, round and round."""

    def __init__(self, values):
        self.values, self.i = list(values), 0

    def random(self):
        value = self.values[self.i % len(self.values)]
        self.i += 1
        return value


def line(theirs, ours):
    """An adapter line: their packets and ours, interleaved as it logs them."""
    parts = []
    for i in range(max(len(theirs), len(ours))):
        if i < len(theirs):
            parts.append("r:" + theirs[i])
        if i < len(ours):
            parts.append("s:" + ours[i])
    return " ".join(parts)


def packets(rom):
    return rom.split("-")[1:]


class TwinCaptureScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tc = load_script()

    def play(self, answer, twin, shots=(3, 2, 1, 0)):
        """The real Twin (``twin``) against the script until the battle ends;
        returns every turn entry the script made."""
        rom = answer.rom()
        ours = packets(rom)
        if answer.opens:
            theirs = twin.header()
            twin.take_header(ours)
        else:
            theirs = twin.header()
            twin.take_header(ours)
        kind, _fields, _lines, rom = answer.take(line(theirs, ours))
        self.assertEqual(kind, "header")
        turns = []
        for n in range(30):
            ours = packets(rom)
            theirs = twin.turn(shots[n % len(shots)])
            twin.take_turn(ours[0])
            settled = answer.take(line([theirs], ours))
            self.assertIsNotNone(settled, "turn %d not settled" % (n + 1))
            kind, fields, _lines, rom = settled
            turns.append(fields)
            if "tally" in fields:
                return turns
        self.fail("the battle never ended")

    def test_the_default_ic_side_is_the_code_every_capture_used(self):
        self.assertEqual("-".join(self.tc.ic_rom()), "C067-4257-0197-0007-5007")
        other = self.tc.ic_rom(family="Dragon", strength=9, mini=40)
        self.assertEqual(other[1:3], ["4097", "0287"])
        self.assertNotEqual(other[4], "5007")      # the check follows the fields

    def test_the_ic_answer_says_whether_it_echoed(self):
        sent = self.tc.ic_rom()
        echoed = self.tc.ic_echo(sent, ["0467"] + sent[1:4] + ["1007"])
        self.assertIn("ECHO", echoed[-1])
        own = self.tc.ic_echo(sent, ["0467", "4097", "0287", "0007", "1007"])
        self.assertIn("its own values", own[-1])

    def test_the_echoed_header_is_joushiikutas(self):
        answer = self.tc.BattleAnswer(31, 0xD2, 0, True, echo=True)
        p1, p2, p3, p4 = packets(answer.rom())
        self.assertTrue(answer.rom().startswith("IC2-"))
        self.assertEqual((p1, p2, p4[:2], p4[2:]), ("01F7", "^0^207", "@4", "D2F"))

    def test_the_options_that_cannot_go_together(self):
        with self.assertRaises(ValueError):
            self.tc.BattleAnswer(31, 0, 0, True, opens=True, echo=True)
        with self.assertRaises(ValueError):
            self.tc.BattleAnswer(31, 0, 0, True, hit="them")

    def test_answering_tallies_the_twins_hits_against_the_formula(self):
        answer = self.tc.BattleAnswer(2, 0x24, 0, False)
        twin = twin_wire.TwinSide(31, True, 0xDE, "Da", opens=True, rng=Rng([0.1, 0.9, 0.2]))
        turns = self.play(answer, twin)
        tally = turns[-1]["tally"]
        hits = sum(1 for t in turns if t["hit"] == "us")
        self.assertEqual((tally["battle"]["turns"], tally["battle"]["opener_hits"]), (len(turns), hits))
        chance = twin_wire.hit_chance(0xDE, "Da", 0x24, "")
        self.assertEqual(tally["battle"]["chance"], chance)
        self.assertAlmostEqual(tally["run"]["expected"], len(turns) * chance / 100)
        # Our side and the Twin's agree on every turn.
        self.assertEqual([t.hit for t in twin.turns], ["them" if t["hit"] == "us" else "us" for t in turns])

    def test_opening_with_a_forced_bit_is_obeyed_by_the_engine(self):
        for hit, who in (("them", "them"), ("us", "us")):
            with self.subTest(hit=hit):
                answer = self.tc.BattleAnswer(31, 0xD2, 3, True, opens=True, hit=hit)
                self.assertTrue(answer.rom().startswith("IC1-"))
                twin = twin_wire.TwinSide(31, False, 0xDE, "Da", opens=False)
                turns = self.play(answer, twin)
                self.assertEqual({t["hit"] for t in turns}, {who})
                self.assertTrue(all(t["their_upper"] is not None for t in turns))
                opener_hits = turns[-1]["tally"]["battle"]["opener_hits"]
                self.assertEqual(opener_hits, len(turns) if hit == "them" else 0)


class BattlePowerHunger(unittest.TestCase):
    def test_an_empty_hunger_meter_keeps_the_power(self):
        """877 (2026-11-26): ZeedGarurumon at 0 Hunger sent DE, its 3-arrow byte."""
        class Pet:
            name, module, power, strength, hunger = "ZeedGarurumon", "TWIN", 240, 15, 0
        self.assertEqual(twin_wire.battle_power(Pet()), 0xDE)


if __name__ == "__main__":
    unittest.main()
