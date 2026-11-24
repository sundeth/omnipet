# -*- coding: utf-8 -*-
"""A D-Com battle from the Battle scene's LINK tab (UI rework 3.0,
2026-11-17), against the fake adapter and device of test_dcom_fake_device.

LINK -> D-COM (link_device_views.DComFrontView): the adapter is found (READY
on its port), the line is tapped along the device row inside BATTLE, BATTLE
is tapped; the DigiXros chooser skips itself; the link screen
(DComLinkView, driving DComView's own logic) plays the charge, the exchange
completes and the PvP battle scene plays it.

* the line chosen on the front screen is the one fought (no protocol grid);
* one command goes out, the adapter is let go, the battle reaches the PvP
  scene and the game comes back to the main scene;
* no adapter: NO ADAPTER and RETRY, nothing opened;
* CANCEL on the link screen goes back to the LINK tab.
"""
import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import battle_flow as bf  # noqa: E402

CONNECT_FRAMES = 3000
BATTLE_FRAMES = 6000


@unittest.skipUnless(os.path.isdir(bf.MODULES), "modules folder not present")
class BattleDCom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def tearDown(self):
        if hasattr(self.env.rg, "pvp_battle_data"):
            delattr(self.env.rg, "pvp_battle_data")
        bf.FakeAdapter.device = None

    def patched(self, adapter=True):
        import scenes.connect_views.dcom_view as dcom_view
        patches = [patch.object(dcom_view, "time", bf.FakeClock(self.env))] + bf.no_real_serial()
        if adapter:
            patches.append(patch.object(dcom_view, "DComController", bf.FakeAdapter))
        else:
            class NoAdapter(bf.FakeAdapter):
                def find_dcom_devices(self):
                    return []
            patches.append(patch.object(dcom_view, "DComController", NoAdapter))
        return patches

    def until(self, game, cond, frames=600):
        for _ in range(frames):
            if cond():
                return True
            self.env.frames(game, 1)
        return bool(cond())

    def open_front(self, module="DMC", device_format=None):
        from battle.sim.dcom_battle_simulator import pet_to_digimon
        if bf.installed(module) is None:
            self.skipTest(f"{module} not installed")
        env = self.env
        bf.fresh(env, seed=5, input_mode=env.rg.TOUCH_MODE)
        pet = bf.ensure_battle_record(bf.battle_pet(module))
        bf.set_party(env, [pet])
        if device_format:
            other = bf.battle_pet(module, skip=(pet.name,))
            bf.FakeAdapter.device = bf.FakeDevice(device_format, pet_to_digimon(other, device_format, 2))
        bf.FakeAdapter.made = []
        game = env.game("battle")
        env.frames(game, 3)
        tabs = game.scene.current_view
        tabs.turn_to("link")
        env.frames(game, 3)
        env.tap(game, tabs.card_rect("link:dcom").center)
        env.frames(game, 30)
        self.assertEqual(game.scene.current_view_name, "dcom")
        return game, pet, game.scene.current_view

    def test_a_dcom_battle_on_the_line_chosen_inside_battle(self):
        from scenes.scene_battle_pvp import SceneBattlePvP
        from scenes.scene_maingame import SceneMainGame
        from harness import quiet
        patches = self.patched()
        for p in patches:
            p.start()
        try:
            game, pet, front = self.open_front("DMC", "DMC")
            self.assertTrue(self.until(game, lambda: front.state == "ready"), "no adapter found")
            self.assertEqual(front.pick.line, "DMC", "the Digimon's own line first")
            self.assertTrue(bf.choose_line(self.env, game, front, "DMC"))
            rect = front.card_rect("go")
            self.env.tap(game, (rect.centerx, rect.bottom - 6))
            self.assertTrue(self.until(game, lambda: game.scene.current_view_name == "dcom_link"),
                            game.scene.current_view_name)
            link = game.scene.current_view
            core = link.core
            self.assertEqual(core.battle_format, "DMC", "the line was not the one chosen")
            press = bf.CHARGE_PRESS.get(getattr(core.simulator, "minigame", "None"))
            phases = [core.phase]
            for frame in range(CONNECT_FRAMES):
                if isinstance(game.scene, SceneBattlePvP) or game.scene.current_view is not link:
                    break
                charging = core.minigame is not None and core.minigame.phase == "charge"
                if press and charging and frame % bf.PRESS_EVERY == 0:
                    with quiet():
                        game.scene.handle_event((press, None))
                self.env.frames(game, 1)
                if core.phase != phases[-1]:
                    phases.append(core.phase)
            self.assertIsInstance(game.scene, SceneBattlePvP, f"no battle: {phases} {bf.battle_errors(self.env)}")
            adapter = bf.FakeAdapter.made[-1]
            self.assertEqual(len(adapter.commands), 1, adapter.commands)
            self.assertFalse(adapter.connected, "the adapter was left connected")
            self.assertEqual(self.env.rg.pvp_battle_data["battle_format"], "DMC")
            for _ in range(BATTLE_FRAMES):
                if not isinstance(game.scene, SceneBattlePvP):
                    break
                self.env.frames(game, 1)
            self.assertIsInstance(game.scene, SceneMainGame)
            self.assertEqual(bf.battle_errors(self.env), [])
        finally:
            for p in patches:
                p.stop()

    def test_no_adapter_offers_retry(self):
        patches = self.patched(adapter=False)
        for p in patches:
            p.start()
        try:
            game, _pet, front = self.open_front("DMC")
            self.assertTrue(self.until(game, lambda: front.state == "none"))
            self.assertEqual(front.grid.cards[0].name, "RETRY")
            self.env.tap(game, front.card_rect("go").center)
            self.env.frames(game, 30)
            self.assertEqual(game.scene.current_view_name, "dcom")
        finally:
            for p in patches:
                p.stop()

    def test_cancel_on_the_link_goes_back_to_link(self):
        patches = self.patched()
        for p in patches:
            p.start()
        try:
            game, _pet, front = self.open_front("DMC")
            self.assertTrue(self.until(game, lambda: front.state == "ready"))
            rect = front.card_rect("go")
            self.env.tap(game, (rect.centerx, rect.bottom - 6))
            self.assertTrue(self.until(game, lambda: game.scene.current_view_name == "dcom_link"))
            link = game.scene.current_view
            game.scene.handle_event(("ESC", None)) if link.core.phase == "minigame" else None
            self.until(game, lambda: game.scene.current_view_name != "dcom_link" or link.core.phase == "communicating",
                       60)
            if game.scene.current_view_name == "dcom_link":
                game.scene.on_back()
                self.env.frames(game, 3)
            self.assertIn(game.scene.current_view_name, ("main_menu", "dcom"))
            if game.scene.current_view_name == "main_menu":
                self.assertEqual(game.scene.current_view.tab, "link")
        finally:
            for p in patches:
                p.stop()


if __name__ == "__main__":
    unittest.main()
