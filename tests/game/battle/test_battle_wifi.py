# -*- coding: utf-8 -*-
"""A WiFi battle from the Battle scene's LINK tab (UI rework 3.0,
2026-11-17), against a second Omnipet scripted over this computer's loopback
(as test_wifi_battle.py does through the Connect scene).

WIFI (link_net_views.WifiView, driving WifiHostingView): the strip picks the
team, HOST shows the code and waits, JOIN lists the Omnipets nearby; the VS
screen (VersusScreen, driving BattleConfirmView) shows both teams and each
READY; START on both sides opens the battle, which ends on the host's log.
"""
import os
import socket
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "online"))
import battle_flow as bf  # noqa: E402
from online_ui import wait_for  # noqa: E402

BATTLE_FRAMES = 12000
PLAYER_MODULE, PEER_MODULE = "DMC", "PENC"


@unittest.skipUnless(os.path.isdir(bf.MODULES), "modules folder not present")
class BattleWifi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240", network="local")

    def setUp(self):
        from battle import lan_link
        self.lan_link = lan_link
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        self.patches = [patch.object(lan_link, "broadcast_targets", lambda: ["127.0.0.1"]),
                        patch.object(lan_link, "DISCOVERY_PORT", port)]
        for p in self.patches:
            p.start()
        self.peer = self.peer_host = None

    def tearDown(self):
        for p in self.patches:
            p.stop()
        for thing in (self.peer, self.peer_host):
            if thing is not None:
                thing.close()
        if hasattr(self.env.rg, "pvp_battle_data"):
            delattr(self.env.rg, "pvp_battle_data")

    def open_wifi(self):
        env = self.env
        for name in (PLAYER_MODULE, PEER_MODULE):
            if bf.installed(name) is None:
                self.skipTest(f"{name} not installed")
        bf.fresh(env, seed=3, input_mode=env.rg.TOUCH_MODE)
        pets = [bf.ensure_battle_record(bf.battle_pet(PLAYER_MODULE)),
                bf.ensure_battle_record(bf.battle_pet(PLAYER_MODULE, stage=4))]
        bf.set_party(env, pets)
        game = env.game("battle")
        env.frames(game, 3)
        tabs = game.scene.current_view
        tabs.turn_to("link")
        env.frames(game, 3)
        env.tap(game, tabs.card_rect("link:wifi").center)
        env.frames(game, 30)
        self.assertEqual(game.scene.current_view_name, "wifi")
        view = game.scene.current_view
        self.assertEqual(view.strip.chosen, pets, "the party did not open chosen")
        return game, pets, view

    def frames_until(self, game, cond, peer=None, frames=900):
        for _ in range(frames):
            if peer is not None:
                peer.update()
            if cond():
                return True
            self.env.frames(game, 1)
            wait_for(lambda: False, 0.005)
        return bool(cond())

    def tap(self, game, view, key, frames=30):
        rect = view.card_rect(key)
        self.assertIsNotNone(rect, key)
        self.env.tap(game, rect.center)
        self.env.frames(game, frames)

    def confirm_and_fight(self, game, peer, pets):
        from scenes.scene_battle_pvp import SceneBattlePvP
        from scenes.scene_maingame import SceneMainGame
        env = self.env
        self.assertTrue(self.frames_until(game, lambda: game.scene.current_view_name == "battle_confirm", peer))
        vs = game.scene.current_view
        self.assertTrue(self.frames_until(game, lambda: vs.state() == "confirm" and peer.state == "confirm", peer),
                        f"no hello: {vs.state()}/{peer.state}")
        self.assertTrue(self.frames_until(game, lambda: vs.grid.cards and vs.grid.cards[0].key == "start", peer, 60))
        self.tap(game, vs, "start")
        self.assertEqual(vs.state(), "waiting")
        self.assertTrue(peer.press_start())
        self.assertTrue(self.frames_until(game, lambda: isinstance(game.scene, SceneBattlePvP), peer),
                        "the battle never opened")
        self.assertEqual(env.rg.pvp_battle_data["my_pets"], pets)
        for _ in range(BATTLE_FRAMES):
            if not isinstance(game.scene, SceneBattlePvP):
                break
            env.frames(game, 1)
        self.assertIsInstance(game.scene, SceneMainGame)
        self.assertEqual(bf.battle_errors(env), [])

    def test_hosting_a_battle_another_omnipet_joins(self):
        from battle import lan_battle
        game, pets, view = self.open_wifi()
        self.tap(game, view, "host")
        self.assertEqual(view.core.phase, "hosting")
        found = self.lan_link.discover(seconds=1.0, interval=0.2)
        self.assertEqual([h["code"] for h in found], [view.core.host_code])
        self.assertEqual(found[0]["pets"], len(pets))
        link = self.lan_link.connect(found[0]["address"], found[0]["port"])
        self.peer = lan_battle.Session(link, False, [bf.ensure_battle_record(bf.battle_pet(PEER_MODULE))],
                                       name="Peer", game="test")
        self.confirm_and_fight(game, self.peer, pets)

    def test_joining_another_omnipets_battle(self):
        from battle import lan_battle
        game, pets, view = self.open_wifi()
        self.peer_host = self.lan_link.LanHost({"code": "PEER", "name": "Peer", "pets": 1}).start()
        self.tap(game, view, "join")
        self.assertTrue(self.frames_until(game, lambda: view.core.phase == "device_list"), view.core.phase)
        self.assertTrue(self.frames_until(game, lambda: [c.key for c in view.grid.cards][:1] == ["host:0"], frames=60))
        self.tap(game, view, "host:0")
        self.assertTrue(self.frames_until(game, lambda: self.peer_host._joined is not None), view.core.phase)
        link = self.peer_host.poll()
        self.peer = lan_battle.Session(link, True, [bf.ensure_battle_record(bf.battle_pet(PEER_MODULE))],
                                       name="Peer", game="test")
        self.confirm_and_fight(game, self.peer, pets)

    def test_back_from_hosting_then_from_wifi(self):
        game, _pets, view = self.open_wifi()
        self.tap(game, view, "host")
        self.assertEqual(view.core.phase, "hosting")
        game.scene.on_back()
        self.env.frames(game, 3)
        self.assertEqual(view.core.phase, "host_join_menu")
        game.scene.on_back()
        self.env.frames(game, 3)
        self.assertEqual(game.scene.current_view_name, "main_menu")
        self.assertEqual(game.scene.current_view.tab, "link")


if __name__ == "__main__":
    unittest.main()
