# -*- coding: utf-8 -*-
"""An online (Discord) battle from the Battle scene's LINK tab (UI rework
3.0, 2026-11-17), against test_online_battle's in-memory relay and a second
player scripted on it.

DISCORD (link_net_views.DiscordScreen, driving DiscordView): the rooms open
now and HOST A ROOM, the team in the strip; a room hosted is joined by the
other player, or the other player's room is joined from the list; the VS
screen (VersusScreen) and START on both sides open the battle. Not linked:
LINK DISCORD opens the code entry.
"""
import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "online"))
import battle_flow as bf  # noqa: E402
from online_ui import wait_for  # noqa: E402
from test_online_battle import FakeRelay  # noqa: E402

BATTLE_FRAMES = 12000
PLAYER_MODULE, PEER_MODULE = "DMC", "PENC"


@unittest.skipUnless(all(os.path.isdir(os.path.join(bf.MODULES, m))
                         for m in (PLAYER_MODULE, PEER_MODULE)), "modules not present")
class BattleDiscord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self, linked=True):
        from services.discord_service import DiscordModule
        self.relay = FakeRelay()
        relay = self.relay

        def load(module):
            if self.linked:
                module.linked_account, module.account_name, module.user_id = "AB12", "Tamer", "1"
        self.linked = True
        self.patches = [
            patch.object(DiscordModule, "_request", lambda module, m, p, payload=None:
                         relay.request(module, m, p, payload)),
            patch.object(DiscordModule, "_load_data", load),
            patch.object(DiscordModule, "check_connection", lambda module: True),
        ]
        for p in self.patches:
            p.start()
        self.peer = None

    def tearDown(self):
        for p in self.patches:
            p.stop()
        if self.peer is not None:
            self.peer.close()
        if hasattr(self.env.rg, "pvp_battle_data"):
            delattr(self.env.rg, "pvp_battle_data")

    def open_discord(self):
        env = self.env
        for name in (PLAYER_MODULE, PEER_MODULE):
            if bf.installed(name) is None:
                self.skipTest(f"{name} not installed")
        bf.fresh(env, seed=4, input_mode=env.rg.TOUCH_MODE)
        pets = [bf.ensure_battle_record(bf.battle_pet(PLAYER_MODULE)),
                bf.ensure_battle_record(bf.battle_pet(PLAYER_MODULE, stage=4))]
        bf.set_party(env, pets)
        game = env.game("battle")
        env.frames(game, 3)
        tabs = game.scene.current_view
        tabs.turn_to("link")
        env.frames(game, 3)
        env.tap(game, tabs.card_rect("link:discord").center)
        env.frames(game, 30)
        self.assertEqual(game.scene.current_view_name, "discord")
        return game, pets, game.scene.current_view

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

    def fight(self, game, pets):
        from scenes.scene_battle_pvp import SceneBattlePvP
        from scenes.scene_maingame import SceneMainGame
        env, peer = self.env, self.peer
        self.assertTrue(self.frames_until(game, lambda: game.scene.current_view_name == "battle_confirm", peer))
        vs = game.scene.current_view
        self.assertEqual(vs.title, "DISCORD")
        self.assertTrue(self.frames_until(game, lambda: vs.state() == "confirm" and peer.state == "confirm", peer))
        self.assertTrue(self.frames_until(game, lambda: vs.grid.cards[0].key == "start", peer, 60))
        self.tap(game, vs, "start")
        self.assertTrue(peer.press_start())
        self.assertTrue(self.frames_until(game, lambda: isinstance(game.scene, SceneBattlePvP), peer),
                        "the battle never opened")
        data = env.rg.pvp_battle_data
        self.assertEqual((data["my_player_name"], data["enemy_player_name"]), ("Tamer", "Peer"))
        self.assertEqual(data["my_pets"], pets)
        for _ in range(BATTLE_FRAMES):
            if not isinstance(game.scene, SceneBattlePvP):
                break
            env.frames(game, 1)
        self.assertIsInstance(game.scene, SceneMainGame)
        self.assertEqual(bf.battle_errors(env), [])

    def test_hosting_a_room_another_player_joins(self):
        from battle import lan_battle
        game, pets, view = self.open_discord()
        self.tap(game, view, "host")
        self.assertTrue(wait_for(lambda: self.relay.rooms, 5), "no room was made")
        room_id = next(iter(self.relay.rooms))
        with self.relay.lock:
            self.assertEqual(self.relay.join(room_id, "Peer")[0], 200)
        self.peer = lan_battle.Session(self.relay.peer_link(room_id, "guest"), False,
                                       [bf.ensure_battle_record(bf.battle_pet(PEER_MODULE))], name="Peer",
                                       game="test")
        self.fight(game, pets)

    def test_joining_a_listed_room(self):
        from battle import lan_battle
        with self.relay.lock:
            room_id = self.relay.create("Peer", "Peer's Room")
        self.peer = lan_battle.Session(self.relay.peer_link(room_id, "host"), True,
                                       [bf.ensure_battle_record(bf.battle_pet(PEER_MODULE))], name="Peer",
                                       game="test")
        game, pets, view = self.open_discord()
        self.assertTrue(self.frames_until(game, lambda: view.core.available_rooms
                                          and "room:0" in [c.key for c in view.grid.cards], frames=300),
                        "the rooms never came")
        self.tap(game, view, "room:0")
        self.fight(game, pets)

    def test_not_linked_offers_the_code_entry(self):
        self.linked = False
        game, _pets, view = self.open_discord()
        self.assertFalse(view.linked)
        self.assertEqual([c.key for c in view.grid.cards], ["link"])
        self.tap(game, view, "link")
        self.assertEqual(game.scene.current_view_name, "link_dialog")


if __name__ == "__main__":
    unittest.main()
