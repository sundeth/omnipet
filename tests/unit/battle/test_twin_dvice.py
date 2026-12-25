"""The Twin's D-VICE link with a Digivice iC (2026-12-05).

Both ends, without hardware:

* a Twin pet on the IC line answers an iC with the Twin's captured code
  (battle/dcom/twin_dvice.py: the Database's captures 511, 512, 583, 657);
* an iC pet opens as a real iC does (twin_dvice.IcOpener: P1's flags 11,
  its hits rolled into P5 before sending, as the owner's Burst opened), since
  a Twin never opens (owner, 2026-12-05);
* an iC pet that hears that answer reads a Twin, not a 20X: the connection
  counts as TWIN for the iC module's events ("DigiShop 16 (Twin)" on a 20X,
  "DigiShop 4 (Twin)" on a Burst), opens no 20X DigiShop, and the Twin lands
  where the iC misses (its P5 echoes the iC's hits rather than inverting).

The game flow (the D-COM screen, the Bomb in the inventory, START opening
as an iC) is tests/game/battle/test_dcom_fake_device.py's.
"""
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[3] / "src"))
sys.path.insert(0, str(HERE.parent))
from core import runtime_globals  # noqa: E402
from battle.dcom import twin_dvice  # noqa: E402
from battle.sim import protocol_constants as pc  # noqa: E402
from battle.sim.dcom_battle_simulator import DComBattleSimulator  # noqa: E402
from battle.sim.exchange import PacketExchange  # noqa: E402
from test_protocol_exchange_regressions import mon  # noqa: E402

#: The capture's iC side and the Twin's answer (Database rows 511/512/583/657).
#: (the adapter played the iC: ``IC1-C067-4257-0197-0007-@F007``, its @F
#: resolved to 5).
CAPTURED_IC = ["C067", "4257", "0197", "0007", "5007"]
CAPTURED_TWIN = ["1467", "4257", "0197", "0007", "0007"]


def ic_opener(index=27, version=1, power=4):
    """A real iC opener's five packets (Omnipet's own; *version* is the
    wire's: 0 a 10X, 1 a 20X, 2 a Burst)."""
    digimon = mon("Agumon Expert", index=index, power=power)
    digimon.version = version
    return PacketExchange("IC", digimon, opens=True)


def answer(rom, opener):
    """The adapter's packets for *rom* against *opener*, its ^ and @
    resolved as the stock firmware does. Returns (theirs, ours) in hex."""
    templates = rom.split("-")[1:]
    theirs, ours = [], []
    for index, template in enumerate(templates):
        packet = opener.next_packet()
        theirs.append(packet)
        context = types.SimpleNamespace(sent=theirs, received=ours)
        mine = bytes.fromhex(PacketExchange._resolve_incoming(context, template, index))
        ours.append(mine)
        opener.receive(mine)
    return [p.hex().upper() for p in theirs], [p.hex().upper() for p in ours]


def nibble_sum(packets):
    return sum(int(d, 16) for p in packets for d in p) % 16


class Quiet(unittest.TestCase):
    def setUp(self):
        console = patch.object(runtime_globals, "game_console", SimpleNamespace(log=lambda *a: None))
        console.start()
        self.addCleanup(console.stop)


class TheTwinsAnswer(Quiet):
    def test_the_capture_holds_the_irc_rules(self):
        """The capture's Twin side sums to 3 with flags 00, as an iC's."""
        self.assertEqual(nibble_sum(CAPTURED_TWIN), pc.IC.CHECKSUM_REMAINDER)
        self.assertEqual(twin_dvice.read_ic(CAPTURED_TWIN),
                         {"flags": 0, "version": pc.IC.TWIN_DVICE_VERSION, "index": pc.IC.TWIN_DVICE_INDEX})

    def test_the_rom_reproduces_the_capture(self):
        """Against the capture's own iC packets the ROM sends the Twin's."""
        templates = twin_dvice.ANSWER_ROM.split("-")
        self.assertEqual(templates[0], "IC2", "the Twin answers; the iC opens")
        ours = []
        theirs = [bytes.fromhex(p) for p in CAPTURED_IC]
        for index, template in enumerate(templates[1:]):
            context = types.SimpleNamespace(sent=theirs[:index + 1], received=[bytes.fromhex(p) for p in ours])
            ours.append(PacketExchange._resolve_incoming(context, template, index).upper())
        self.assertEqual(ours, CAPTURED_TWIN)

    def test_against_any_ic_it_echoes_p2_to_p5(self):
        """P1 is the opener's index plus 0x40 (2026-12-06: C017 -> 1417,
        the Burst's E067 -> 1467)."""
        for index, version in ((27, 1), (5, 0), (0x10, 2), (6, 2), (1, 0)):
            with self.subTest(index=index, version=version):
                theirs, ours = answer(twin_dvice.ANSWER_ROM, ic_opener(index, version))
                self.assertEqual(ours[0], "1%02X7" % (index | pc.IC.TWIN_DVICE_INDEX_BIT))
                self.assertEqual(ours[1:4], theirs[1:4])
                self.assertEqual(ours[4][1:], theirs[4][1:3] + "7", "P5 echoes the iC's hits")
                self.assertEqual(nibble_sum(ours), 3)
                self.assertIsNotNone(twin_dvice.read_ic(theirs), "an iC's own packets did not read")

    def test_the_real_burst_and_twin_read(self):
        """The owner's real pair (2026-12-05, listened one side a link): the
        Burst's side opens with flags 11 and holds its check; the Twin's
        echoes the same P2-P4 and its P5 makes 3."""
        burst = ["E067", "4317", "0B37", "0007", "61B7"]
        twin = ["1467", "4317", "0B37", "0007", "8077"]
        self.assertEqual(twin_dvice.read_ic(burst), {"flags": 3, "version": 2, "index": 6})
        self.assertEqual(nibble_sum(twin), 3)
        self.assertEqual(twin[1:4], burst[1:4])
        sim = DComBattleSimulator(None, battle_format="IC")
        self.assertIsNotNone(sim.parse_opponent(twin, None))
        self.assertEqual(sim.connection_format, "TWIN")

    def test_a_broken_exchange_is_not_a_link(self):
        theirs = list(CAPTURED_IC)
        self.assertIsNotNone(twin_dvice.read_ic(theirs))
        self.assertIsNone(twin_dvice.read_ic(theirs[:4]), "four packets")
        self.assertIsNone(twin_dvice.read_ic(theirs[:4] + ["F008"]), "no iC end")
        self.assertIsNone(twin_dvice.read_ic(theirs[:4] + ["E007"]), "the check")

    def test_the_link_takes_a_whole_exchange_only(self):
        link = twin_dvice.TwinDviceLink(None, SimpleNamespace(name="Agumon"))
        self.assertEqual(link.cable_command(), twin_dvice.ANSWER_ROM)
        self.assertEqual(link.expected_packet_count, 5)
        self.assertFalse(link.goes_first)
        half = " ".join(f"r:{t} s:{o}" for t, o in zip(CAPTURED_IC[:3], CAPTURED_TWIN[:3]))
        self.assertIsNone(link.take(half))
        whole = " ".join(f"r:{t} s:{o}" for t, o in zip(CAPTURED_IC, CAPTURED_TWIN))
        self.assertEqual(link.take(whole), {"flags": 3, "version": 0, "index": 6})
        self.assertEqual(link.describe_ic(), "a 10X (index 6)")
        # No module: nothing to give, and no error.
        self.assertIsNone(link.give())


class AnIcHearsATwin(Quiet):
    def parse(self, packets):
        sim = DComBattleSimulator(None, battle_format="IC")
        opponent = sim.parse_opponent(packets, None)
        self.assertIsNotNone(opponent, packets)
        return sim, opponent

    def test_a_twin_is_a_connection_with_a_twin(self):
        """The Twin sends no Digimon of its own (P2-P5 echo ours): it
        resolves to no roster entry, the attribute stand-in is drawn."""
        theirs, ours = answer(twin_dvice.ANSWER_ROM, ic_opener())
        sim, opponent = self.parse(ours)
        self.assertEqual(opponent.index, 0)
        self.assertEqual(sim.connection_format, "TWIN")
        self.assertIsNone(sim.opponent_device_version, "a Twin opened a 20X DigiShop")

    def battle(self, ic_packets, opens=True):
        """The iC side's battle against a D-VICE Twin answering
        *ic_packets* (hex), as the adapter's transcript gives it."""
        twin = []
        sent = [bytes.fromhex(p) for p in ic_packets]
        for index, template in enumerate(twin_dvice.ANSWER_ROM.split("-")[1:]):
            context = types.SimpleNamespace(sent=sent, received=[bytes.fromhex(p) for p in twin])
            twin.append(PacketExchange._resolve_incoming(context, template, index).upper())
        sim = DComBattleSimulator(None, battle_format="IC")
        sim.opening = opens
        digimon = mon("Agumon Expert", index=6, power=4)
        digimon.version = 2
        exchange = PacketExchange.from_transcript("IC", digimon, sent, twin, simulator=sim)
        return sim, twin, exchange.result()

    def test_the_twin_lands_where_the_ic_misses(self):
        """The owner's Burst, round for round (2026-12-05): its hits 11011,
        so the Twin's echo lands once (round 3) and the Burst won, as it did
        on the device (a higher-level Digimon)."""
        burst = ["E067", "4317", "0B37", "0007", "61B7"]
        sim, twin, result = self.battle(burst)
        self.assertEqual(twin[0], "1467")
        self.assertEqual(sim.connection_format, "TWIN")
        self.assertIsNotNone(result, "the exchange did not read")
        ours = list(result.battle_log)
        self.assertTrue(ours, "no rounds")
        expected = 0b11011
        for turn in ours[:pc.IC.TURNS]:
            landed = {a.device: a.hit for a in turn.attacks}
            bit = bool((expected >> (turn.turn - 1)) & 1)
            self.assertEqual(landed["device2"], bit, f"round {turn.turn}")
            self.assertEqual(landed["device1"], not bit, f"round {turn.turn}")
        self.assertEqual(result.winner, "device2", "the Burst won both of the owner's links")

    def test_an_echo_is_not_read_as_the_twin_hitting_every_round_we_do(self):
        """Read as a 20X's (the complement of ours), the echo would make the
        Twin land exactly where we land; it must not."""
        opener = ic_opener(6, 2)
        packets = [p.hex().upper() for p in opener._planned]
        _sim, _twin, result = self.battle(packets)
        self.assertIsNotNone(result)
        for turn in result.battle_log:
            landed = {a.device: a.hit for a in turn.attacks}
            self.assertFalse(landed["device1"] and landed["device2"],
                             f"round {turn.turn}: both sides landed")


    def test_the_owners_twin_against_omnipet_opening(self):
        """2026-12-06, the owner's log: Paildramon opened as an iC (index
        1) and the real Twin answered 1417 -- index 0x41, not 0x46 -- with
        the rest echoed. The answer ROM gives the same, and it reads as a
        Twin, not an unknown 20X Digimon."""
        sent = ["C017", "40C7", "0727", "0557", "6067"]
        heard = ["1417", "40C7", "0727", "0557", "1067"]
        twin = []
        for index, template in enumerate(twin_dvice.ANSWER_ROM.split("-")[1:]):
            context = types.SimpleNamespace(sent=[bytes.fromhex(p) for p in sent],
                                            received=[bytes.fromhex(p) for p in twin])
            twin.append(PacketExchange._resolve_incoming(context, template, index).upper())
        self.assertEqual(twin, heard)
        sim, opponent = self.parse(heard)
        self.assertEqual(sim.connection_format, "TWIN")
        self.assertIsNone(sim.opponent_device_version)
        self.assertEqual(opponent.index, 0)

    def test_index_0x57_is_a_twin_only_when_it_echoes_our_opening(self):
        """A Twin answers an opener of index 0x17 with 0x57, the
        DigiWindow's own: our P2-P4 echoed tell them apart."""
        from battle.dcom.twin_dvice import IcOpener
        digimon = mon("Agumon Expert", index=0x17, power=4)
        digimon.version = 0
        sim = DComBattleSimulator(None, battle_format="IC")
        opener = IcOpener(sim, digimon, rng=SimpleNamespace(randint=lambda a, b: 0))
        twin = []
        for index, template in enumerate(twin_dvice.ANSWER_ROM.split("-")[1:]):
            context = types.SimpleNamespace(sent=opener.packets, received=[bytes.fromhex(p) for p in twin])
            twin.append(PacketExchange._resolve_incoming(context, template, index).upper())
        self.assertEqual(twin[0], "1577")
        sim.opening = True
        sim.parse_opponent(twin, None)
        self.assertEqual(sim.connection_format, "TWIN")
        window = [p.hex().upper() for p in ic_opener(pc.IC.DIGIWINDOW_INDEX, 1)._planned]
        sim.connection_format = None
        sim.parse_opponent(window, None)
        self.assertIsNone(sim.connection_format, "the DigiWindow's own packets are no echo")
        self.assertEqual(sim.opponent_device_version, pc.IC.DIGIWINDOW_DEVICE)

    def test_a_20x_and_a_digiwindow_stay_what_they_were(self):
        sim, _ = self.parse([p.hex().upper() for p in ic_opener(27, 1)._planned])
        self.assertIsNone(sim.connection_format)
        self.assertEqual(sim.opponent_device_version, 1)
        window = ic_opener(pc.IC.DIGIWINDOW_INDEX, 1)
        sim, _ = self.parse([p.hex().upper() for p in window._planned])
        self.assertIsNone(sim.connection_format)
        self.assertEqual(sim.opponent_device_version, pc.IC.DIGIWINDOW_DEVICE)

    def test_the_payload_and_the_result_carry_it(self):
        from battle.battle_encounter_dcom import connection_format as pick
        scene = SimpleNamespace(dcom_simulator=None, battle_format="IC")
        self.assertEqual(pick(scene, {"battle_format": "IC", "connection_format": "TWIN"}), "TWIN")
        self.assertEqual(pick(scene, {"battle_format": "IC", "connection_format": None}), "IC")
        self.assertEqual(pick(SimpleNamespace(dcom_simulator=None, battle_format=None), {"battle_format": "DMC"}),
                         "DMC")

    def test_the_twin_event_of_the_ic_module_matches_it(self):
        """The IC module's Twin events name protocol TWIN: "DigiShop 16
        (Twin)" a 20X's one visit, "DigiShop 4 (Twin)" the Burst's for good
        (owner, 2026-12-05: a Burst that beat a Twin had DigiShop 4)."""
        import json
        from utils import event_utils
        event = SimpleNamespace(protocol="TWIN")
        self.assertTrue(event_utils._protocol_ok(event, "TWIN"))
        self.assertFalse(event_utils._protocol_ok(event, "IC"))
        path = HERE.parents[3] / "modules" / "IC" / "events.json"
        if not path.exists():               # modules/ is gitignored
            return
        events = {e["name"]: e for e in json.loads(path.read_text(encoding="utf-8"))["events"]}
        for name, shop, versions in (("DigiShop 16 (Twin)", "DigiShop 16", [2]),
                                     ("DigiShop 4 (Twin)", "DigiShop 4", [3])):
            with self.subTest(name):
                row = events[name]
                self.assertEqual((row["trigger"], row["outcome"], row["protocol"]), ("connection", "win", "TWIN"))
                self.assertEqual((row["shop"], row["versions"]), (shop, versions))


class ATwinPetOnTheTwinLine(Quiet):
    """2026-12-06, the owner's log: a Twin pet on the TWIN line, a real
    Burst opening -- both devices errored. The Twin's link with an iC is the
    IC line's (D-VICE), and the message says so."""

    LINE = "r:E067 s:0067 r:4317 s:0207 r:0B37 s:29F7 r:3FF7 s:C20F r:1007"

    def message(self, twin_pet):
        from scenes.connect_views.dcom_view import DComView
        view = SimpleNamespace(_turn_link=True, _event_link=False, battle_format="TWIN",
                               TWIN_PACKETS=DComView.TWIN_PACKETS, _twin_pet=lambda: twin_pet)
        return DComView._other_device(view, self.LINE)

    def test_a_twin_pet_is_sent_to_the_d_vice_link(self):
        message = self.message(True)
        self.assertIn("IC line", message)
        self.assertIn("D-VICE", message)

    def test_another_pet_is_told_to_battle_on_the_ic_line(self):
        self.assertEqual(self.message(False), "That is an iC-series Digivice, not a Twin: pick IC to battle it.")


class AnIcOpensForATwin(Quiet):
    """START on the IC line (owner, 2026-12-05: "the ic indeed seem to have
    to start the battle"): one fixed ROM, as a real iC opens."""

    def opener(self, rolls=(0, 99, 0, 99, 0), version=2, index=6):
        from battle.dcom.twin_dvice import IcOpener
        digimon = mon("Agumon Expert", index=index, power=4)
        digimon.version = version
        values = iter(rolls)
        rng = SimpleNamespace(randint=lambda a, b: next(values))
        return IcOpener(DComBattleSimulator(None, battle_format="IC"), digimon, rng=rng)

    def test_p1_carries_the_opener_flags_and_the_check_follows(self):
        opener = self.opener()
        packets = [p.hex().upper() for p in opener.packets]
        self.assertEqual(len(packets), pc.IC.PACKET_COUNT)
        self.assertEqual(twin_dvice.read_ic(packets)["flags"], pc.IC.OPENER_FLAGS)
        self.assertEqual(nibble_sum(packets), (pc.IC.CHECKSUM_REMAINDER + 12) % 16,
                         "a real opener's check makes 3 plus 12 (E067 ... 61B7)")
        self.assertEqual(opener.turn, pc.DCOM_TURN_GO_FIRST)

    def test_the_command_is_fixed(self):
        """Stock dmcomm cannot compute P5 mid-exchange, so nothing in the
        ROM waits on the device."""
        command = self.opener().cable_command()
        self.assertTrue(command.startswith("IC1-"), command)
        self.assertNotIn("@", command)
        self.assertNotIn("^", command)
        self.assertEqual(len(command.split("-")), 1 + pc.IC.PACKET_COUNT)

    def test_the_hits_are_rolled_before_sending(self):
        """At our own stats against our own (ASSUMED: a Twin brings no
        power to the iC's roll), LSB-first per round, into P5."""
        from battle.sim.battle_simulator import ICDevice
        opener = self.opener(rolls=(0, 99, 0, 99, 0))
        self.assertEqual(opener.rate, 50, "equal stats: the mirror's 50%")
        self.assertEqual(opener.hits, 0b10101)
        self.assertEqual(ICDevice.parse(opener.packets)["hits"], 0b10101)
        self.assertEqual(self.opener(rolls=(99,) * 5).hits, 0)
        self.assertEqual(self.opener(rolls=(0,) * 5).hits, 0b11111)

    def test_a_twin_answers_it(self):
        """The Twin's ROM resolves against the opener: 1467, our P2-P5."""
        opener = self.opener()
        ours = [p.hex().upper() for p in opener.packets]
        twin = []
        for index, template in enumerate(twin_dvice.ANSWER_ROM.split("-")[1:]):
            context = types.SimpleNamespace(sent=opener.packets, received=[bytes.fromhex(p) for p in twin])
            twin.append(PacketExchange._resolve_incoming(context, template, index).upper())
        self.assertEqual(twin[0], "1467")
        self.assertEqual(twin[1:4], ours[1:4])
        self.assertEqual(nibble_sum(twin), pc.IC.CHECKSUM_REMAINDER)


class ATwinAnswersOverWiFiCom(Quiet):
    """twin_dvice.DviceToy: a Twin pet behind a WiFiCom on the IC line
    (owner, 2026-12-05: "wificom can have the bomb")."""

    def play(self, command):
        from wificom.digirom import parse_command
        toy = twin_dvice.DviceToy(None, SimpleNamespace(name="Agumon"))
        return toy, toy.play(parse_command(command))

    def test_the_capture_is_answered_with_the_twins_packets(self):
        toy, played = self.play("IC1-C067-4257-0197-0007-@F007")
        self.assertIsNone(played.refused)
        self.assertTrue(played.complete)
        self.assertEqual(played.result, " ".join("s:%s r:%s" % pair for pair in zip(CAPTURED_IC, CAPTURED_TWIN)))
        self.assertEqual(played.ic, {"flags": 3, "version": 0, "index": 6})
        self.assertEqual(toy.describe_ic(), "a 10X (index 6)")
        self.assertIsNone(toy.give(), "no module: nothing to give, and no error")

    def test_any_ic_opener_is_answered_by_echo(self):
        opener = AnIcOpensForATwin.opener(self)
        command = opener.cable_command()
        _toy, played = self.play(command)
        ours = [p for kind, p in played.entries if kind == "r"]
        theirs = [p for kind, p in played.entries if kind == "s"]
        self.assertTrue(played.complete, played.result)
        self.assertEqual(ours[0], "1467")
        self.assertEqual(ours[1:4], theirs[1:4])
        self.assertEqual(ours[4][1:3], theirs[4][1:3], "P5 echoes the iC's hits")
        self.assertEqual(nibble_sum(ours), pc.IC.CHECKSUM_REMAINDER)

    def test_it_never_opens(self):
        _toy, played = self.play("IC2-0067-4257-0197-0007-D087")
        self.assertIn("only answers", played.refused)
        self.assertFalse(played.complete)
        self.assertEqual(played.result, "t", "turn 2 only waits")

    def test_another_line_or_a_broken_link_gives_nothing(self):
        _toy, played = self.play("X1-0159-4379-2E49-@4009")
        self.assertIsNotNone(played.refused)
        _toy, played = self.play("IC1-C067-4257")
        self.assertIsNone(played.refused)
        self.assertFalse(played.complete, "three packets are not a link")
        _toy, played = self.play("IC1-C067-4257-0197-0007-6007")
        self.assertFalse(played.complete, "the iC's check does not hold (5007 would)")


if __name__ == "__main__":
    unittest.main()
