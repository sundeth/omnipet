# -*- coding: utf-8 -*-
"""A DCom battle on every battle format, against a fake adapter and device.

Checklist BAT-04 (every battle mode works: DCom once per protocol family),
BAT-02 (Omnipet can start a battle and answer one, here without hardware)
and BAT-06 (TWIN held back for 1.0). The battle contract in CLAUDE.md says a
DCom battle is fought on the SELECTED physical protocol.

No serial port is opened: DComView's ``DComController`` is replaced by
battle_flow.FakeAdapter, which takes the DigiROM command the view sends,
resolves its ``@``/``^`` operators the way stock firmware does and replies
with the ``r:``/``s:`` report line dmcomm prints. The device behind it is
Omnipet's own responder (PacketExchange, as WiFiCom and a second Omnipet
answer) fed a Digimon of the format's native module, so its packets have the
line's real layout, checksums and EOLs. ``serial.Serial`` is patched to
refuse, and the view's ``time`` reads the harness's fake clock.

Each format is played the way a player does it from the Battle scene's
LINK tab (UI rework 3.0): the D-COM screen hands the chosen Digimon and line
to the link screen (link_device_views.DComLinkView, its core DComView's own
logic), which opens here directly on them; the charge minigame is mashed
while it runs, the exchange completes, the PvP battle scene plays the result
and the game returns to the main scene. (The D-COM screen itself, the line
picked along its device row and the DigiXros chooser on the way, is
test_battle_dcom.py's.) Each run must:

* send one command, as the turn and signal letter the format's cable role uses;
* hand the battle scene the exchange on the chosen format (skip_charge, the
  wire's HP), with no exception and no error logged;
* end on the verdict the device reads from the same packets (the device's
  own PacketExchange result is the mirror of ours);
* count the connection battle (pvp_battles, pvp_wins on a win) and, as any
  battle (owner, 2026-10-21), the battle record (battles, win, totalBattles,
  totalWin), and charge the pet's module battle cost once.

Every format is fought by a native pet (OEM) and by a VB pet (a module with
no protocol: compatibility). Known defects are expectedFailure
(tests/findings/battle.md): BAT-F2 (a press after the charge cancels the
battle) and BAT-F8 (TWIN is still offered). Ported 2026-11-21 from the old
Connect scene (removed) to the Battle scene's D-COM screens.
"""
import copy
import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import battle_flow as bf  # noqa: E402

#: Charge plus exchange, then the battle scene; both bounded.
CONNECT_FRAMES = 3000
BATTLE_FRAMES = 12000


@unittest.skipUnless(os.path.isdir(bf.MODULES), "modules folder not present")
class DComFakeDevice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def tearDown(self):
        # The battle scene leaves its hand-off behind; nothing else may see it.
        if hasattr(self.env.rg, "pvp_battle_data"):
            delattr(self.env.rg, "pvp_battle_data")
        bf.FakeAdapter.device = None

    # ------------------------------------------------------------ the flow
    def open_dcom(self, battle_format, player_module, device_module, seed=5, debug=False, device=None):
        """The Battle scene's D-COM link screen open on a pet of
        *player_module* and *battle_format* (as the D-COM screen hands them
        over), a device of *device_module* on the far side (or *device*, a
        fake of the test's own). Returns (game, pet, device)."""
        from battle.sim.dcom_battle_simulator import pet_to_digimon
        for name in {player_module, device_module} - {None}:
            if bf.installed(name) is None:
                self.skipTest(f"{name} not installed")
        env = self.env
        bf.fresh(env, seed=seed, input_mode=env.rg.TOUCH_MODE)
        env.gg.configuration.debug_mode = debug
        pet = bf.ensure_battle_record(bf.battle_pet(player_module))      # BAT-F1
        if device_module:
            other = bf.battle_pet(device_module, skip=(pet.name,))
            device = bf.FakeDevice(battle_format, pet_to_digimon(other, battle_format, 2))
        bf.set_party(env, [pet])
        bf.FakeAdapter.device = device
        bf.FakeAdapter.made = []
        env.rg.scene_battle_initial_view = ("dcom_link", {"selected_pets": [pet], "battle_format": battle_format,
                                                          "port": "FAKE0"})
        game = env.game("battle")
        # (No frames yet: a line with no charge reaches the battle in a few.)
        self.assertEqual(game.scene.current_view_name, "dcom_link")
        core = game.scene.current_view.core
        self.assertEqual(type(core).__name__, "DComView")
        self.assertIsNotNone(core.dcom_selected_device, "no adapter found or connected")
        return game, pet, device

    def open_front(self, debug=False):
        """The D-COM screen (the line's choice) with a DMC pet, the adapter
        found."""
        if bf.installed("DMC") is None:
            self.skipTest("DMC not installed")
        env = self.env
        bf.fresh(env, seed=5, input_mode=env.rg.TOUCH_MODE)
        env.gg.configuration.debug_mode = debug
        bf.set_party(env, [bf.ensure_battle_record(bf.battle_pet("DMC"))])
        bf.FakeAdapter.made = []
        env.rg.scene_battle_initial_view = ("dcom", {})
        game = env.game("battle")
        front = game.scene.current_view
        for _ in range(300):
            if front.state == "ready":
                break
            env.frames(game, 1)
        self.assertEqual(front.state, "ready", "no adapter found")
        return game, front

    def patched(self):
        import scenes.connect_views.dcom_view as dcom_view
        return [patch.object(dcom_view, "DComController", bf.FakeAdapter),
                patch.object(dcom_view, "time", bf.FakeClock(self.env))] + bf.no_real_serial()

    def charge_and_connect(self, game, battle_format, press_after_charge=False):
        """Mash the format's charge, wait for the exchange. Returns the
        phases the DCom view (the link screen's core) went through."""
        from scenes.scene_battle import SceneBattle
        from harness import quiet
        env = self.env
        screen = game.scene.current_view
        view = screen.core
        self.assertEqual(view.battle_format, battle_format)
        phases = [view.phase]
        press = bf.CHARGE_PRESS.get(getattr(view.simulator, "minigame", "None"))
        charged = False
        for frame in range(CONNECT_FRAMES):
            if not isinstance(game.scene, SceneBattle) or game.scene.current_view is not screen:
                break
            charging = view.minigame is not None and view.minigame.phase == "charge"
            charged = charged or charging
            mashing = charging or (press_after_charge and charged and view.phase == "minigame")
            if press and mashing and frame % bf.PRESS_EVERY == 0:
                with quiet():
                    game.scene.handle_event((press, None))
            env.frames(game, 1)
            if view.phase != phases[-1]:
                phases.append(view.phase)
        return phases

    def fight(self, battle_format, player_module, device_module):
        from battle.battle_encounter_dcom import BattleEncounterDCom
        from battle.sim import protocol_constants
        from battle.sim.exchange import PacketExchange
        from scenes.scene_battle_pvp import SceneBattlePvP
        from scenes.scene_maingame import SceneMainGame
        from utils.module_utils import get_module
        patches = self.patched()
        for p in patches:
            p.start()
        try:
            game, pet, device = self.open_dcom(battle_format, player_module, device_module)
            before = (pet.pvp_battles, pet.pvp_wins, pet.dp, pet.hunger)
            record = (pet.battles, pet.win, pet.totalBattles, pet.totalWin)
            phases = self.charge_and_connect(game, battle_format)
            minigame = protocol_constants.get_constants(battle_format).MINIGAME
            if minigame != "None":
                self.assertIn("minigame", phases, f"the {minigame} charge was not played")
            self.assertIsInstance(game.scene, SceneBattlePvP,
                                  f"the exchange never reached the battle: {phases}, "
                                  f"{bf.battle_errors(self.env)}")

            adapter = bf.FakeAdapter.made[-1]
            self.assertEqual(len(adapter.commands), 1, adapter.commands)
            wire = protocol_constants.get_wire(battle_format)
            # The wait's role: the stock cable's.
            turn = 1 if PacketExchange.cable_opens(battle_format) else 2
            op = getattr(wire, "DCOM_OP", protocol_constants.DCOM_OP)
            self.assertTrue(adapter.commands[0].startswith(f"{op}{turn}-"), adapter.commands[0])
            self.assertFalse(adapter.connected, "the adapter was left connected")

            data = self.env.rg.pvp_battle_data
            encounter = game.scene.battle_encounter
            self.assertIsInstance(encounter, BattleEncounterDCom)
            self.assertEqual(data["battle_format"], battle_format)
            self.assertEqual(encounter.battle_format, battle_format)
            self.assertTrue(encounter.skip_charge and encounter.is_dcom_mode)
            self.assertEqual(data["is_oem_mode"], player_module in bf.native_modules_of(battle_format))
            self.assertEqual(encounter.battle_player.team1_max_hp[:1], [data["my_team_data"][0]["hp"]])

            for _ in range(BATTLE_FRAMES):
                if not isinstance(game.scene, SceneBattlePvP):
                    break
                self.env.frames(game, 1)
            self.assertIsInstance(game.scene, SceneMainGame, f"still in the battle after {BATTLE_FRAMES} frames")
            self.assertEqual(bf.battle_errors(self.env), [])

            # Both ends read the same battle out of the same packets.
            ours = data["original_battle_log"]
            theirs = device.exchanges[-1]["device"].result()
            self.assertIsNotNone(theirs, "the device could not read the exchange")
            self.assertEqual(encounter.victory_status, "Victory" if ours.winner == "device2" else "Defeat")
            self.assertEqual(ours.winner, {"device1": "device2", "device2": "device1"}.get(theirs.winner))
            self.assertEqual(ours.device1_final[0].hp, theirs.device2_final[0].hp)
            self.assertEqual(ours.device2_final[0].hp, theirs.device1_final[0].hp)

            battles, wins, dp, hunger = before
            won = encounter.victory_status == "Victory"
            self.assertEqual((pet.pvp_battles, pet.pvp_wins), (battles + 1, wins + (1 if won else 0)))
            self.assertEqual((pet.battles, pet.win, pet.totalBattles, pet.totalWin),
                             (record[0] + 1, record[1] + won, record[2] + 1, record[3] + won),
                             "a connection battle counts toward the battle record")
            module = get_module(pet.module)
            cost_type = getattr(module, "battle_cost_type", "DP")
            cost = getattr(module, "battle_cost_amount", 1.0)
            if cost_type == "DP":
                self.assertEqual((pet.dp, pet.hunger), (max(0, dp - cost), hunger))
            elif cost_type == "Hunger":
                self.assertEqual((pet.dp, pet.hunger), (dp, max(0, hunger - cost)))
            else:
                self.assertEqual((pet.dp, pet.hunger), (dp, hunger))
        finally:
            for p in patches:
                p.stop()

    # ------------------------------------------------------------ TWIN (BAT-06)
    def test_a_twin_battle_is_fought_turn_by_turn(self):
        """TWIN (2026-11-24): the header in the D-Com view, then the battle
        screen keeps the adapter, plays the Command charge before every turn
        and waits for the Twin's turn (battle/twin_live.py). The fake Twin
        opens and answers each turn ROM: the adapter is paused from the
        header on, so every one is a charge's, turn 1's too (2026-12-05)."""
        from battle.sim import twin_wire
        from scenes.scene_battle_pvp import SceneBattlePvP
        from scenes.scene_maingame import SceneMainGame
        from harness import quiet
        import battle.twin_live as twin_live
        # The live battle's clock is the harness's too: real turns come 8 s
        # or more apart, and a packet repeated sooner is a resend. The
        # harness steps 33 ms a frame, the game's cooldowns count frames at
        # FRAME_RATE (60): a turn plays twice as long on the harness clock,
        # so the late-charge deadline is stretched the same.
        from core import constants
        from harness import FRAME_MS
        stretch = constants.FRAME_RATE * FRAME_MS / 1000.0
        patches = self.patched() + [
            patch.object(twin_live, "time", bf.FakeClock(self.env)),
            # No Panic here (a Hyper's hit panics 3 times in 4): the Panic
            # tests below play it
            patch.object(twin_wire, "panic_chance", lambda *a: 0.0),
            patch.object(twin_live.TwinDComTransport, "ANSWER_DEADLINE",
                         twin_live.TwinDComTransport.ANSWER_DEADLINE * stretch),
            patch.object(twin_live.TwinDComTransport, "FIRST_ANSWER_DEADLINE",
                         twin_live.TwinDComTransport.FIRST_ANSWER_DEADLINE * stretch)]
        for p in patches:
            p.start()
        try:
            game, pet, _ = self.open_dcom("TWIN", "TWIN", None)
            twin = FakeTwin()
            bf.FakeAdapter.device = twin
            before = pet.pvp_battles
            core = game.scene.current_view.core
            # The header went out before the Twin was held to the adapter;
            # the adapter repeats its ROM, so it is heard on the next cycle.
            core._send_packets()
            phases = self.charge_and_connect(game, "TWIN")
            self.assertIsInstance(game.scene, SceneBattlePvP, (
                phases, [a.commands for a in bf.FakeAdapter.made],
                core.status_label.text, bf.battle_errors(self.env)))
            encounter = game.scene.battle_encounter
            live = encounter.turn_source
            self.assertIsNotNone(live)
            charges = 0
            seen = []           # every charge the screen opened, in order
            for frame in range(BATTLE_FRAMES):
                if not isinstance(game.scene, SceneBattlePvP):
                    break
                if encounter.turn_charge is not None:
                    if not seen or seen[-1] is not encounter.turn_charge:
                        seen.append(encounter.turn_charge)
                    charges += frame % bf.PRESS_EVERY == 0
                    if frame % bf.PRESS_EVERY == 0:
                        with quiet():
                            game.scene.handle_event(("A", None))
                self.env.frames(game, 1)
            player = encounter.battle_player
            self.assertIsInstance(game.scene, SceneMainGame, (
                f"still fighting: {len(live.battle_log)} turn(s)", encounter.phase, player.phase,
                player.turns, live.wants_shot, encounter.turn_charge, bf.FakeAdapter.made[-1].commands))
            self.assertEqual(bf.battle_errors(self.env), [])
            self.assertTrue(live.finished and live.failed is None)
            self.assertEqual(len(live.battle_log), len(twin.side.turns), (
                [(t.our_packet, t.their_packet, t.hit, t.our_hp, t.their_hp) for t in live.side.turns],
                [(t.our_packet, t.their_packet, t.hit, t.our_hp, t.their_hp) for t in twin.side.turns],
                bf.FakeAdapter.made[-1].commands))
            self.assertEqual(live.winner, "us" if twin.side.winner == "them" else "them")
            self.assertGreater(charges, 0, "no turn was charged")
            self.assertEqual(pet.pvp_battles, before + 1)
            adapter = bf.FakeAdapter.made[-1]
            self.assertFalse(adapter.connected, "the adapter was left open")
            # Two headers, then turn ROMs and the pauses between turns, and the
            # pause the battle ends with (the adapter would go on running its
            # last ROM). Every turn was charged: none answered by a deadline
            # Single, each charge's ROM answered.
            self.assertEqual(adapter.commands[-1], "P", adapter.commands)
            turn_roms = [c for c in adapter.commands[2:] if c != "P"]
            self.assertTrue(all(twin_wire.parse_turn(c.split("-")[1]) for c in turn_roms),
                            adapter.commands)
            self.assertEqual(len(turn_roms), len(twin.side.turns), adapter.commands)
            self.assertEqual(len(seen), len(twin.side.turns), (
                "a charge for every turn", [c.presses for c in seen], adapter.commands,
                [(t.our_packet, t.their_packet) for t in twin.side.turns]))
            self.assertTrue(all(c.presses for c in seen), [c.presses for c in seen])
            # The intro was the device's OK! alone (the Twin keeps its own
            # time), and no turn was left to a deadline Single
            self.assertTrue(any("Live battle: OK for 1.00 s, READY for" in l for l in self.env.logs),
                            "not the device's OK! and READY")
            self.assertIn("twin_ready", self.env.sounds)
            self.assertFalse(any("our charge is not over" in l for l in self.env.logs))
            # Each turn went out with its own charge's shot, turn 1's too (no
            # stock Single, no deadline Single: 2026-12-05)
            self.assertEqual([twin_wire.parse_turn(c.split("-")[1])["shot"] for c in turn_roms],
                             [c.shot() for c in seen], adapter.commands)
        finally:
            for p in patches:
                p.stop()

    def twin_battle_in_panic(self, panic_presses):
        """A Twin battle where every hit that leaves a side standing panics
        it (twin_wire.panic_chance forced to 100). Our charges press 2 times,
        *panic_presses* in Panic. Returns (live, turns, the charges seen)."""
        from battle.sim import twin_wire
        from scenes.scene_battle_pvp import SceneBattlePvP
        from scenes.scene_maingame import SceneMainGame
        from harness import quiet
        import battle.twin_live as twin_live
        from core import constants
        from harness import FRAME_MS
        stretch = constants.FRAME_RATE * FRAME_MS / 1000.0
        patches = self.patched() + [
            patch.object(twin_live, "time", bf.FakeClock(self.env)),
            patch.object(twin_wire, "panic_chance", lambda *a: 100.0),
            patch.object(twin_live.TwinDComTransport, "ANSWER_DEADLINE",
                         twin_live.TwinDComTransport.ANSWER_DEADLINE * stretch),
            patch.object(twin_live.TwinDComTransport, "FIRST_ANSWER_DEADLINE",
                         twin_live.TwinDComTransport.FIRST_ANSWER_DEADLINE * stretch)]
        for p in patches:
            p.start()
        try:
            game, pet, _ = self.open_dcom("TWIN", "TWIN", None)
            twin = FakeTwin(seed=3)
            bf.FakeAdapter.device = twin
            core = game.scene.current_view.core
            core._send_packets()
            self.charge_and_connect(game, "TWIN")
            self.assertIsInstance(game.scene, SceneBattlePvP, bf.battle_errors(self.env))
            encounter = game.scene.battle_encounter
            live = encounter.turn_source
            seen = []
            for frame in range(BATTLE_FRAMES):
                if not isinstance(game.scene, SceneBattlePvP):
                    break
                charge = encounter.turn_charge
                if charge is not None:
                    if not seen or seen[-1] is not charge:
                        seen.append(charge)
                    wanted = panic_presses if charge.panicked else 2
                    if frame % 2 == 0 and charge.presses < wanted:
                        with quiet():
                            game.scene.handle_event(("A", None))
                self.env.frames(game, 1)
            self.assertIsInstance(game.scene, SceneMainGame, encounter.phase)
            self.assertEqual(bf.battle_errors(self.env), [])
            return live, live.side.turns, seen
        finally:
            for p in patches:
                p.stop()

    def test_a_twin_battle_in_panic(self):
        """Panic (owner, 2026-12-07): less than 4 arrows does not escape it.
        Each turn in Panic shows the mark in place of the call and sends a
        Single with bit 3; we are hit, and our Digimon fires nothing (the
        log's turn has no shot of ours and names us)."""
        from battle.sim import twin_wire
        live, turns, seen = self.twin_battle_in_panic(3)
        self.assertTrue([t for t in turns if t.our_panic], [(t.hit, t.our_hp) for t in turns])
        for index, turn in enumerate(turns):
            charge = seen[index]
            self.assertEqual(charge.panicked, turn.our_panic, index)
            read = twin_wire.parse_turn(turn.our_packet)
            logged = live.battle_log[index]
            self.assertEqual(read["panic"], turn.our_panic, turn)
            if turn.our_panic:
                self.assertFalse(charge.recovered)
                self.assertEqual(read["shot"], twin_wire.SINGLE, turn)
                self.assertEqual(turn.hit, "us", "a guaranteed hit")
                self.assertIn("device2", logged.panicked)
                self.assertFalse([a for a in logged.attacks if a.device == "device2"])
            else:
                self.assertEqual(read["shot"], charge.shot(), turn)
                self.assertNotIn("device2", logged.panicked)
            # A hit that left us standing put us in Panic for the next
            self.assertEqual(turn.panic_next, turn.hit == "us" and turn.our_hp > 0)
        self.assertTrue(any("(Panic: not escaped)" in l for l in self.env.logs))
        self.assertFalse(any("(Panic: escaped)" in l for l in self.env.logs))
        # The panicked charge has no call: one call a charge not in Panic
        calls = self.env.sounds.count("twin_call")
        self.assertEqual(calls, len([t for t in turns if not t.our_panic]))
        self.assertIn("twin_happy", self.env.sounds, "the laugh a press in Panic")

    def test_a_twin_battle_escaping_panic(self):
        """4 arrows (12 presses) escape it: a Hyper with bit 3 goes out, it
        lands and the Twin's shot misses; both shots fly on the screen."""
        from battle.sim import twin_wire
        live, turns, seen = self.twin_battle_in_panic(13)
        escaped = [t for t in turns if t.our_escaped]
        self.assertTrue(escaped, [(t.hit, t.our_hp) for t in turns])
        for index, turn in enumerate(turns):
            self.assertFalse(turn.our_panic, "never a failed escape")
            if not turn.our_escaped:
                continue
            self.assertTrue(seen[index].panicked and seen[index].recovered)
            read = twin_wire.parse_turn(turn.our_packet)
            self.assertEqual((read["shot"], read["panic"]), (twin_wire.HYPER, True))
            self.assertEqual(turn.hit, "them")
            logged = live.battle_log[index]
            self.assertNotIn("device2", logged.panicked)
            self.assertEqual({a.device: a.hit for a in logged.attacks},
                             {"device1": False, "device2": True})
        self.assertTrue(any("(Panic: escaped)" in l for l in self.env.logs))

    def test_a_twin_pet_links_with_an_ic_by_d_vice(self):
        """A Twin pet on the IC line links as its device's D-VICE menu does
        (2026-12-05, battle/dcom/twin_dvice.py): the iC opens, the pet's side
        answers with the Twin's captured code (P1 the opener's index plus
        0x40, 1467 against a Burst's 6, as the owner's Twin answered the
        game's 0x01 with 0x41 on 2026-12-06; P2-P5 the iC's echoed, the check
        making 3), no battle is fought, the pet receives
        the Bomb, counted at once, and the screen plays what the Twin's does:
        the Event's Bomb and nothing else (owner, 2026-12-05), BACK to D-COM."""
        from battle.dcom import twin_dvice
        from utils.inventory_utils import get_inventory_value, get_item_by_name
        if bf.installed("IC") is None:
            self.skipTest("IC not installed")
        patches = self.patched()
        for p in patches:
            p.start()
        try:
            ic = FakeIC()
            game, pet, _ = self.open_dcom("IC", "TWIN", None, device=ic)
            bomb = get_item_by_name("TWIN", "Bomb")
            self.assertIsNotNone(bomb, "the TWIN module has no Bomb")
            held = get_inventory_value(bomb.id)
            counted = dict(getattr(pet, "item_uses", None) or {}).get("Bomb", 0)
            view = game.scene.current_view.core
            self.assertTrue(view._dvice_link, "a Twin pet on the IC line did not link by D-VICE")
            self.assertIsNone(view.dvice_gift, "the counts above were read after the link")
            for _ in range(CONNECT_FRAMES):
                if game.scene.current_view_name != "dcom_link":
                    break
                self.env.frames(game, 1)
            self.assertEqual(game.scene.current_view_name, "event_communication",
                             f"no link: {view.status_label.text}")

            adapter = bf.FakeAdapter.made[-1]
            self.assertEqual(adapter.commands[0], twin_dvice.ANSWER_ROM)
            self.assertFalse(adapter.connected, "the adapter was left connected")
            sent = ic.exchanges[-1]["sent"]
            theirs = ic.exchanges[-1]["received"]
            self.assertEqual(sent[0], "1%02X7" % (int(theirs[0][1:3], 16) | 0x40),
                             "P1: the opener's index plus 0x40")
            self.assertEqual(sent[1:4], theirs[1:4], "the Twin echoes the iC's P2-P4")
            self.assertEqual(sent[4][1:], theirs[4][1:3] + "7", "the Twin echoes the iC's hits")
            self.assertEqual(sum(int(d, 16) for p in sent for d in p) % 16, 3)

            self.assertEqual(view.dvice_gift, "Bomb")
            self.assertEqual(get_inventory_value(bomb.id), held + 1)
            self.assertEqual(pet.item_uses.get("Bomb", 0), counted + 1, "the Bomb counts when received")

            shown = game.scene.current_view
            self.assertTrue(shown.dvice, "the Event view was not opened for D-VICE")
            self.assertIsNone(shown._partner, "no Twin stands opposite on a D-VICE link")
            self.assertEqual((shown.result.outcome, shown.result.items), ("item", ("Bomb",)))
            self.assertEqual(shown.phase, "show", "no ACCESS, no OK!: the Bomb at once")
            from core import constants
            for _ in range(int(20 * constants.FRAME_RATE) // 30 + 1):
                if shown.phase == "result":
                    break
                self.env.frames(game, 30)
            self.assertEqual(shown.phase, "result")
            self.assertEqual(shown.result_labels, ["D-VICE!", f"{pet.name}: Bomb"])
            self.assertIsNone(shown.again_button, "another link is the iC's to start")
            self.assertEqual(get_inventory_value(bomb.id), held + 1, "the show gave a second Bomb")
            game.scene.on_back()
            self.env.frames(game, 3)
            self.assertEqual(game.scene.current_view_name, "dcom", "BACK: the D-COM screen")
            self.assertEqual(bf.battle_errors(self.env), [])
        finally:
            for p in patches:
                p.stop()

    def test_an_ic_pet_opens_for_a_twin_d_vice(self):
        """START on the IC line opens as an iC does (2026-12-05, the owner:
        "the ic indeed seem to have to start the battle"): one IC1 command
        after the wait's IC2, P1's flags 11 and the check making 3 plus 12,
        our hits pre-rolled in P5. A Twin in D-VICE (FakeDviceTwin) answers with
        our index plus 0x40 and our P2-P5 echoed; the battle is read with its hits the complement of ours
        (it lands where we miss), and the verdict follows."""
        from battle.sim import protocol_constants
        from battle.sim.battle_simulator import ICDevice
        from scenes.scene_battle_pvp import SceneBattlePvP
        if bf.installed("IC") is None:
            self.skipTest("IC not installed")
        patches = self.patched()
        for p in patches:
            p.start()
        try:
            twin = FakeDviceTwin()
            game, pet, _ = self.open_dcom("IC", "IC", None, device=twin)
            view = game.scene.current_view.core
            self.assertFalse(view._dvice_link, "an iC pet is not a Twin")
            self.assertIsNotNone(view.start_button, "no START on the IC line")
            for _ in range(600):
                if view.start_button.enabled and view.start_button.visible:
                    break
                self.env.frames(game, 1)
            view._on_start()
            for _ in range(CONNECT_FRAMES):
                if isinstance(game.scene, SceneBattlePvP):
                    break
                self.env.frames(game, 1)
            self.assertIsInstance(game.scene, SceneBattlePvP,
                                  f"the opener never reached the battle: {view.status_label.text}, "
                                  f"{bf.battle_errors(self.env)}")

            # The wait listens (IC2, a device that opens); START sends one opener.
            adapter = bf.FakeAdapter.made[-1]
            openers = [c for c in adapter.commands if c.startswith("IC1-")]
            self.assertEqual(len(openers), 1, adapter.commands)
            self.assertEqual(adapter.commands[-1], openers[0], "nothing was sent after the opener")
            self.assertNotIn("@", openers[0], "the opener is fixed: no operator to resolve mid-exchange")
            self.assertNotIn("^", openers[0])
            ours = twin.exchanges[-1]["received"]
            self.assertEqual(int(ours[0], 16) >> 14, protocol_constants.IC.OPENER_FLAGS)
            self.assertEqual(sum(int(d, 16) for p in ours for d in p) % 16, (3 + 12) % 16)
            answer = twin.exchanges[-1]["sent"]
            self.assertEqual(answer[0], "1%02X7" % (int(ours[0][1:3], 16) | 0x40),
                             "the Twin's D-VICE answer: our index plus 0x40")
            hits = ICDevice.parse([bytes.fromhex(p) for p in ours])["hits"]

            data = self.env.rg.pvp_battle_data
            self.assertEqual(data["connection_format"], "TWIN")
            log = data["original_battle_log"]
            self.assertTrue(log.battle_log, "no rounds")
            for turn in log.battle_log[:protocol_constants.IC.TURNS]:
                landed = {a.device: a.hit for a in turn.attacks}
                bit = bool((hits >> (turn.turn - 1)) & 1)
                self.assertEqual(landed["device2"], bit, f"round {turn.turn}: our hits {hits:05b}")
                self.assertEqual(landed["device1"], not bit,
                                 f"round {turn.turn}: the Twin lands where we miss ({hits:05b})")
            mine, theirs = log.device2_final[0].hp, log.device1_final[0].hp
            if mine != theirs:
                self.assertEqual(log.winner, "device2" if mine > theirs else "device1")

            from scenes.scene_maingame import SceneMainGame
            for _ in range(BATTLE_FRAMES):
                if not isinstance(game.scene, SceneBattlePvP):
                    break
                self.env.frames(game, 1)
            self.assertIsInstance(game.scene, SceneMainGame, f"still in the battle after {BATTLE_FRAMES} frames")
            self.assertEqual(bf.battle_errors(self.env), [])
        finally:
            for p in patches:
                p.stop()

    def test_twin_is_offered_on_the_dcom_screen(self):
        """TWIN is a battle format (2026-11-24; it was locked for 1.0)."""
        from battle.sim import protocol_constants
        patches = self.patched()
        for p in patches:
            p.start()
        try:
            _game, front = self.open_front()
            if "TWIN" in front.pick.lines:
                self.assertIn("TWIN", front.pick.open, "TWIN cannot be chosen")
            self.assertEqual(front.pick.open, set(protocol_constants.BATTLE_FORMATS) & set(front.pick.lines))
        finally:
            for p in patches:
                p.stop()

    # ------------------------------------------------------------ known defects
    # Fixed 2026-10-13 (UIManager: a hidden component never takes a press); kept as a regression test.
    def test_a_press_after_the_charge_does_not_cancel_the_battle(self):
        """Mashing A a moment past the end of a Dummy Bar charge (the view's
        half-second settle) must not land on the hidden CANCEL button: the
        exchange still runs and the battle still starts."""
        from scenes.scene_battle_pvp import SceneBattlePvP
        natives = bf.native_modules_of("DM20")
        if not natives:
            self.skipTest("no DM20 module installed")
        patches = self.patched()
        for p in patches:
            p.start()
        try:
            game, _, _ = self.open_dcom("DM20", natives[0], natives[0])
            phases = self.charge_and_connect(game, "DM20", press_after_charge=True)
            self.assertIsInstance(game.scene, SceneBattlePvP,
                                  f"the battle was abandoned: {phases}, view now "
                                  f"{getattr(game.scene, 'current_view_name', None)}")
        finally:
            for p in patches:
                p.stop()


class FakeTwin:
    """A Digimon Twin held to the fake adapter: it opens (the adapter's
    IC2 listens), sends its header, then a turn packet a turn with its own
    roll (twin_wire.TwinSide). The adapter is paused from the header on
    (2026-12-04, turn 1 too since 2026-12-05), so every turn ROM is our
    charge's and is answered."""

    def __init__(self, seed=11):
        import random
        from battle.sim import twin_wire
        self.rng = random.Random(seed)
        # Capture 513's Puppetmon, at 0 arrows: strong enough to finish soon.
        self.side = twin_wire.TwinSide(28, True, 0xB2, "Vi", opens=True, rng=self.rng)
        self.turn_roms = 0

    def answer(self, command):
        op, *packets = command.split("-")
        if op != "IC2":
            return "t"
        if len(packets) == 4:
            theirs = self.side.header()
            self.side.take_header(packets)
            return " ".join(f"r:{t} s:{o}" for t, o in zip(theirs, packets)) + " t"
        self.turn_roms += 1
        if self.side.finished:
            return "t"
        mine = self.side.turn(self.rng.randrange(4))
        self.side.take_turn(packets[0], our_packet=mine)
        return f"r:{mine} s:{packets[0]} t"


class FakeIC:
    """A Digivice iC held to the fake adapter: it opens (the adapter's IC2
    answers) with a 20X's five packets, Omnipet's own iC opener
    (PacketExchange), and the adapter resolves our ^/@ against them as the
    stock firmware does."""

    def __init__(self):
        import sys as _sys
        _sys.path.insert(0, os.path.join(bf.REPO_ROOT, "tests", "unit", "battle"))
        from test_protocol_exchange_regressions import mon
        self.digimon = mon("Agumon Expert", index=27, power=4)
        self.digimon.version = 2
        self.exchanges = []

    def answer(self, command):
        import types
        from battle.sim.exchange import PacketExchange
        op, *templates = command.split("-")
        if op != "IC2" or len(templates) != 5:
            return "t"
        device = PacketExchange("IC", copy.deepcopy(self.digimon), opens=True)
        theirs, ours, tokens = [], [], []
        for index, template in enumerate(templates):
            packet = device.next_packet()
            theirs.append(packet)
            tokens.append("r:" + packet.hex().upper())
            context = types.SimpleNamespace(sent=theirs, received=ours)
            mine = bytes.fromhex(PacketExchange._resolve_incoming(context, template.upper(), index))
            ours.append(mine)
            device.receive(mine)
            tokens.append("s:" + mine.hex().upper())
        self.exchanges.append({"command": command, "sent": [p.hex().upper() for p in ours],
                               "received": [p.hex().upper() for p in theirs]})
        return " ".join(tokens)


class FakeDviceTwin:
    """A Digimon Twin in its D-VICE link held to the fake adapter: it never
    opens, and answers an iC's five packets with its captured code
    (twin_dvice.ANSWER_ROM: P1 the opener's index plus 0x40, P2-P5 the
    iC's echoed, the check making 3), resolved against ours as its firmware does."""

    def __init__(self):
        self.exchanges = []

    def answer(self, command):
        import types
        from battle.dcom import twin_dvice
        from battle.sim.exchange import PacketExchange
        op, *packets = command.split("-")
        if op != "IC1" or len(packets) != 5:
            return "t"
        templates = twin_dvice.ANSWER_ROM.split("-")[1:]
        ours, theirs, tokens = [], [], []
        for index, (packet, template) in enumerate(zip(packets, templates)):
            ours.append(bytes.fromhex(packet))
            tokens.append("s:" + packet.upper())
            context = types.SimpleNamespace(sent=ours, received=theirs)
            mine = bytes.fromhex(PacketExchange._resolve_incoming(context, template.upper(), index))
            theirs.append(mine)
            tokens.append("r:" + mine.hex().upper())
        self.exchanges.append({"command": command, "received": [p.hex().upper() for p in ours],
                               "sent": [p.hex().upper() for p in theirs]})
        return " ".join(tokens)


def _dcom_test(battle_format, compatibility):
    def test(self):
        natives = bf.native_modules_of(battle_format)
        if not natives:
            self.skipTest(f"no module native to {battle_format} installed")
        from battle.sim import protocol_constants
        try:
            protocol_constants.get_wire(battle_format)
        except ValueError:
            # No common packet layout to fake (the Twin's battle is its own
            # header exchange; a 1.1 module since 2026-12-22): covered by
            # the TWIN tests above (header, D-VICE, Bomb)
            self.skipTest(f"{battle_format} has no common wire; its own tests cover it")
        self.fight(battle_format, "VB" if compatibility else natives[0], natives[0])
    who = "a VB pet (compatibility)" if compatibility else "a native pet"
    test.__doc__ = f"{battle_format}: {who} fights a device of the line over the fake adapter."
    return test


def _formats():
    try:
        sys.path.insert(0, os.path.join(bf.REPO_ROOT, "src"))
        from battle.sim import protocol_constants
        return protocol_constants.BATTLE_FORMATS
    except Exception:
        return ()


for _format in _formats():
    setattr(DComFakeDevice, f"test_{_format}_native", _dcom_test(_format, False))
    setattr(DComFakeDevice, f"test_{_format}_compatibility", _dcom_test(_format, True))


if __name__ == "__main__":
    unittest.main()
