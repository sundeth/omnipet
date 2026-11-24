# -*- coding: utf-8 -*-
"""The account settings the Connect scene's CONFIG held, where they live now
(UI rework 3.0; ported 2026-11-21 when the Connect scene was removed): the
Shop's account panel (its USER button) for Omninet and the game mode, the
Battle scene's LINK > DISCORD for the Discord link.

The owner (2026-10-21) saw both CONFIG sections "blanked out" in Free Mode.
Free Mode has no Omninet account, so the panel says FREE MODE and its one
button opens the game-mode choice; Discord does not need Progress Mode.
(The blanked-out text itself was utils/pygame_utils.get_shadow on the pixel
font: tests/unit/ui/test_pixel_text.py.)
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "online"))
import online_ui  # noqa: E402,F401  (puts tests/support on the path)


class AccountSettings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def open_account(self, free):
        env = self.env
        env.reset(input_mode=env.rg.TOUCH_MODE)
        env.gg.game_mode = env.gg.GAME_MODE_FREE if free else env.gg.GAME_MODE_PROGRESS
        game = env.game("shop")
        env.frames(game, 2)
        env.tap(game, game.scene.user_button.rect.center)
        env.frames(game, 20)
        panel = game.scene.board.panel
        self.assertEqual(type(panel).__name__, "Account", "USER did not open the account panel")
        return game, panel

    def test_free_mode_names_itself_and_offers_the_switch(self):
        env = self.env
        game, panel = self.open_account(free=True)
        self.assertEqual(panel.buttons(), [("mode", "GAME MODE")], "no sign-in in Free Mode")
        panel.choose("mode")
        self.assertTrue(env.gg.setup_game_mode, "the game-mode choice was not opened")
        self.assertEqual(env.rg.game_state, "setup")
        env.frames(game, 1)
        self.assertEqual(type(game.scene).__name__, "SceneSetup")

    def test_progress_mode_offers_the_sign_in(self):
        _game, panel = self.open_account(free=False)
        self.assertEqual(panel.buttons(), [("sign", "SIGN IN"), ("mode", "GAME MODE")])
        self.assertEqual(panel.describe(), "Opens the Omninet sign-in")

    def test_discord_works_in_any_mode(self):
        env = self.env
        for free in (True, False):
            with self.subTest(free=free):
                env.reset(input_mode=env.rg.TOUCH_MODE)
                env.gg.game_mode = env.gg.GAME_MODE_FREE if free else env.gg.GAME_MODE_PROGRESS
                game = env.game("battle")
                env.frames(game, 3)
                tabs = game.scene.current_view
                tabs.turn_to("link")
                env.frames(game, 3)
                card = next(c for c in tabs.grid.cards if c.key == "link:discord")
                self.assertIsNone(card.disabled, "DISCORD is dimmed")
                env.tap(game, tabs.card_rect("link:discord").center)
                env.frames(game, 30)
                self.assertEqual(game.scene.current_view_name, "discord")
                self.assertEqual(env.error_logs(), [])


if __name__ == "__main__":
    unittest.main()
