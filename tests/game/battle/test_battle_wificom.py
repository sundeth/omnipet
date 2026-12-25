# -*- coding: utf-8 -*-
"""A WiFiCom battle from the Battle scene (UI rework 3.0, 2026-11-17),
against the fake wificom.dev of test_wificom_fake.

WIFICOM (link_device_views.WiFiComFrontView): the warning over the screen
(NO first; YES once a session), GO ONLINE with the line inside it; the
online screen (WiFiComOnlineView, driving WiFiComView's own logic) plays the
charge, goes online, and when the app's turn-2 DigiROM arrives BATTLE! starts
it; the PvP scene plays the battle. LEAVE stops the service.
"""
import os
import sys
import time
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "support"))
import battle_flow as bf  # noqa: E402

CONNECT_FRAMES = 3000
WAIT_FRAMES = 1500
BATTLE_FRAMES = 6000


@unittest.skipUnless(os.path.isdir(bf.MODULES), "modules folder not present")
class BattleWiFiCom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        import fake_wificom as fw
        from wificom import transport
        import services.wificom_service as ws
        import scenes.connect_views.wificom_view as wv
        from scenes.battle_views.link_device_views import WiFiComFrontView
        self.fw, self.ws = fw, ws
        self.broker = fw.FakeBroker()
        self.site = fw.FakeWiFiComDev(self.broker)
        self.patches = [patch.object(transport, "create_client", self.site.client_factory()),
                        patch.object(ws, "transport_available", lambda: True),
                        patch.object(wv, "time", bf.FakeClock(self.env))] + bf.no_real_serial()
        for p in self.patches:
            p.start()
        WiFiComFrontView._agreed = False
        bf.fresh(self.env, seed=5, input_mode=self.env.rg.TOUCH_MODE)
        self.fw.write_secrets(self.env.save_root)

    def tearDown(self):
        self.ws.wificom_service.stop()
        for p in self.patches:
            p.stop()
        if hasattr(self.env.rg, "pvp_battle_data"):
            delattr(self.env.rg, "pvp_battle_data")

    def pump(self, game, until, frames=WAIT_FRAMES):
        from harness import quiet
        for _ in range(frames):
            if until():
                return True
            self.env.frames(game, 1)
            with quiet():
                time.sleep(0.003)
        return until()

    def tap(self, game, view, key, bottom=False, frames=30):
        rect = view.card_rect(key)
        self.assertIsNotNone(rect, key)
        self.env.tap(game, (rect.centerx, rect.bottom - 6) if bottom else rect.center)
        self.env.frames(game, frames)

    def open_front(self, module="DMC"):
        if bf.installed(module) is None:
            self.skipTest(f"{module} not installed")
        pet = bf.ensure_battle_record(bf.battle_pet(module))
        bf.set_party(self.env, [pet])
        game = self.env.game("battle")
        self.env.frames(game, 3)
        game.scene._change_view("wificom")
        self.env.frames(game, 20)
        return game, pet, game.scene.current_view

    def test_the_warning_first_then_online_and_a_battle(self):
        from battle.sim.dcom_battle_simulator import pet_to_digimon
        from battle.sim.exchange import PacketExchange
        from scenes.scene_battle_pvp import SceneBattlePvP
        from scenes.scene_maingame import SceneMainGame
        from harness import quiet
        game, pet, front = self.open_front("DMC")
        self.assertTrue(front.warning)
        self.assertEqual([c.key for c in front.grid.cards], ["no", "yes"])
        self.assertEqual(front.grid.current().key, "no", "NO is not first")
        self.tap(game, front, "yes")
        self.assertFalse(front.warning)
        self.assertTrue(bf.choose_line(self.env, game, front, "DMC"))
        self.tap(game, front, "go", bottom=True)
        self.assertTrue(self.pump(game, lambda: game.scene.current_view_name == "wificom_online"),
                        game.scene.current_view_name)
        online = game.scene.current_view
        core = online.core
        self.assertEqual(core.battle_format, "DMC")
        press = bf.CHARGE_PRESS.get(__import__("battle.sim.protocol_constants", fromlist=["x"])
                                    .get_constants("DMC").MINIGAME)
        for frame in range(CONNECT_FRAMES):
            if core.phase == "online":
                break
            if core.minigame is not None and core.minigame.phase == "charge" and press and frame % bf.PRESS_EVERY == 0:
                with quiet():
                    game.scene.handle_event((press, None))
            self.env.frames(game, 1)
        self.assertEqual(core.phase, "online")
        self.assertTrue(self.pump(game, lambda: self.site.connected()), "never reached the broker")
        other = bf.battle_pet("DMC", skip=(pet.name,))
        digimon = pet_to_digimon(other, "DMC", 2)
        rom = PacketExchange("DMC", digimon, opens=PacketExchange.cable_opens("DMC")).cable_command()
        from wificom.digirom import parse_command
        self.site.send_digirom(rom)
        if parse_command(rom).turn == 2:
            self.assertTrue(self.pump(game, lambda: core.pending is not None), "the DigiROM never arrived")
            self.pump(game, lambda: online.grid.cards and online.grid.cards[0].name == "BATTLE!", 60)
            self.assertEqual(online.grid.cards[0].name, "BATTLE!")
            self.tap(game, online, "go", frames=1)
        self.assertTrue(self.pump(game, lambda: isinstance(game.scene, SceneBattlePvP)), "no battle")
        for _ in range(BATTLE_FRAMES):
            if not isinstance(game.scene, SceneBattlePvP):
                break
            self.env.frames(game, 1)
        self.assertIsInstance(game.scene, SceneMainGame)
        self.assertEqual(bf.battle_errors(self.env), [])

    def test_no_goes_back_to_link(self):
        game, _pet, front = self.open_front("DMC")
        self.tap(game, front, "no")
        self.assertEqual(game.scene.current_view_name, "main_menu")
        self.assertEqual(game.scene.current_view.tab, "link")


if __name__ == "__main__":
    unittest.main()
