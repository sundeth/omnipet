# -*- coding: utf-8 -*-
"""Game-level smoke of the iC's shops: buy with Fight Money, use what was
bought, and a DigiShop opened by a connection win.

The real game, headless (tests/support/harness.py), with the harness party
(DMC, PENC, IC and VB pets) and the iC Digimon selected. The shops are the
Shop scene's (scenes.scene_shop, ui.components.shop_board: the iC's band of
doors on the front; the Battle scene's Specials hub that held them was
removed on 2026-11-21, this file ported on 2026-11-24):

    shop         the iC's Item Shop door -> the Afro (300P) -> A, the panel's BUY
    inventory    USE the Afro: the iC Digimon wears it, the Afro stays (reusable)
    main game    the pet is drawn wearing it without an error
    connection   a lost battle against a 20X opens nothing; a win against a
                 10X (device 1) opens DigiShop 1 for good (events.json
                 "connection", utils.event_utils.after_connection, the call
                 every connection battle's result makes)
    DigiShop 1   its door appears; BUY Level Reverse (800P, the 10X price);
                 USE it: the Child returns to its Baby II

Rules protected: ICX-05 (shops, version-specific stock), ICX-06 (Fight Money
spent, never below 0), ICX-07 (a connection win against device 1 opens
DigiShop 1), ICX-04 (accessory and Level Reverse used from the inventory).
"""
import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))
MODULES = os.path.join(REPO_ROOT, "modules")

AFRO = "1c000040-0000-4000-8000-000000000040"
LEVEL_REVERSE = "1c000037-0000-4000-8000-000000000037"


@unittest.skipUnless(os.path.exists(os.path.join(MODULES, "IC", "shop.json")), "modules/ is gitignored")
class ICShopSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import Env
        cls.env = Env("240x240")

    def setUp(self):
        from models.game_pet import GamePet
        env = self.env
        env.reset(input_mode=env.rg.TOUCH_MODE)
        self.gg, self.rg = env.gg, env.rg
        self.ic = next(p for p in self.gg.pet_list if p.module == "IC")
        self.rg.selected_pets = [self.ic]
        # The wall clock must not put anyone to bed mid-test.
        sleep = patch.object(GamePet, "should_sleep", return_value=False)
        sleep.start()
        self.addCleanup(sleep.stop)

    # ------------------------------------------------------------ helpers
    def open_shop_scene(self):
        """The Shop scene's front, moved about by keys (online_ui.shop's way)."""
        env = self.env
        env.rg.INPUT_MODE = env.rg.KEYBOARD_MODE
        game = env.game("shop")
        env.frames(game, 3)
        return game, game.scene.board

    @staticmethod
    def ic_doors(board):
        """The iC's shops on the front, by title, in their order."""
        return [door.title for band in board.bands if band["module"].name == "IC" for door in band["doors"]]

    def open_shop(self, game, board, shop_name):
        """Through the iC's door *shop_name*."""
        for b, band in enumerate(board.bands):
            for d, door in enumerate(band["doors"]):
                if band["module"].name == "IC" and door.title == shop_name:
                    board.fb, board.fc = b + 1, d
                    board.enter()
                    self.env.frames(game, 3)
                    self.assertEqual((board.place, board.shelf.title), ("shop", shop_name))
                    return board.shelf
        self.fail(f"no iC door {shop_name!r}: {self.ic_doors(board)}")

    @staticmethod
    def price(shelf, name):
        return [shelf.amount(shelf.price(g)) for g in shelf.goods if g.name == name]

    def press(self, game, action, frames=16):
        """A button as the input manager hands it on; its action comes when
        the press is over (ui.press)."""
        self.env.press(game, action)
        self.env.frames(game, frames)

    def buy(self, game, board, item_name):
        names = [g.name for g in board.shelf.goods]
        self.assertIn(item_name, names)
        board.set_i(names.index(item_name))
        board._busy_until = 0
        self.env.frames(game, 2)
        self.press(game, "A")
        if board.panel is not None:
            self.press(game, "A")             # the panel opens on BUY

    def use_from_inventory(self, item_id):
        env = self.env
        game = env.game("feeding")
        env.frames(game, 3)
        inventory = game.scene
        # Every item shows under the "all" filter (the inventory remembers
        # the last one); USE is the chip on the chosen row (UI rework 3.0).
        inventory.item_list.set_filter("all", sound=False)
        ids = [row.id for row in inventory.item_list.items]
        self.assertIn(item_id, ids, "the bought item is listed")
        inventory.item_list.set_selected_index(ids.index(item_id))
        env.frames(game, 12)
        chip = inventory.item_list.use_chip_rect()
        self.assertIsNotNone(chip, "the chosen row shows USE")
        env.tap(game, chip.center)
        env.frames(game, 4)
        return game

    def balance(self):
        from utils import currency_utils
        return currency_utils.get_balance("IC", "Fight Money")

    # ------------------------------------------------------------ tests
    def test_buy_the_afro_and_wear_it(self):
        from utils import currency_utils
        env = self.env
        currency_utils.add_currency("IC", "Fight Money", 1000)
        game, board = self.open_shop_scene()
        self.assertEqual(self.ic_doors(board), ["Item Shop", "Weapon Shop", "Rare Shop"],
                         "no DigiShop before a connection")
        shelf = self.open_shop(game, board, "Item Shop")
        self.assertEqual(self.price(shelf, "Afro"), ["300P"])
        self.buy(game, board, "Afro")
        self.assertEqual(self.balance(), 700)
        self.assertEqual(self.gg.inventory.get(AFRO), 1)
        self.assertIn("happy2", env.sounds)
        self.press(game, "B")
        self.assertEqual(board.place, "front", "BACK leaves the shop for the front")

        game = self.use_from_inventory(AFRO)
        self.assertEqual(self.ic.accessory, AFRO)
        self.assertEqual(self.gg.inventory.get(AFRO), 1, "the Afro is worn, not used up")
        self.assertEqual(self.rg.game_state, "game")
        since = len(env.logs)
        main = env.game("game")
        env.frames(main, 20)                     # drawn wearing it
        self.assertEqual(env.error_logs(since), [])
        self.assertEqual(env.unpainted(), 0)

    def test_not_enough_fight_money_buys_nothing(self):
        from utils import currency_utils
        currency_utils.add_currency("IC", "Fight Money", 299)
        game, board = self.open_shop_scene()
        self.open_shop(game, board, "Item Shop")
        self.buy(game, board, "Afro")
        self.assertEqual((self.balance(), self.gg.inventory.get(AFRO, 0)), (299, 0))
        self.assertIn("fail", self.env.sounds)

    def test_a_connection_win_opens_digishop_1_and_its_level_reverse_works(self):
        from utils import currency_utils, event_utils
        env = self.env
        currency_utils.add_currency("IC", "Fight Money", 1000)
        event_utils.after_connection([(self.ic, False)], 1, battle_format="IC")   # lost to a 20X (wire 1)
        self.assertEqual(self.gg.shop_access.get("IC", {}), {})
        event_utils.after_connection([(self.ic, True)], 0, battle_format="DMM")  # a Mini on the 10X's number: not a 10X
        self.assertEqual(self.gg.shop_access.get("IC", {}), {})
        event_utils.after_connection([(self.ic, True)], 0, battle_format="IC")   # beat a 10X (wire 0)
        self.assertEqual(self.gg.shop_access["IC"], {"DigiShop 1": 0}, "for good")
        self.assertEqual(self.ic.connect_points, 3, "a point for each battle")

        game, board = self.open_shop_scene()
        self.assertEqual(self.ic_doors(board), ["Item Shop", "Weapon Shop", "Rare Shop", "DigiShop 1"])
        shelf = self.open_shop(game, board, "DigiShop 1")
        self.assertEqual(self.price(shelf, "Level Reverse"), ["800P"], "the 10X's price only")
        self.buy(game, board, "Level Reverse")
        self.assertEqual(self.balance(), 200)
        self.assertEqual(self.gg.inventory.get(LEVEL_REVERSE), 1)

        pet = self.ic
        pet.evolution_history = ["iC 10X", "Botamon", "Koromon"]
        pet.hunger, weight = 1, pet.weight
        self.use_from_inventory(LEVEL_REVERSE)
        # A random Baby II, not only the one it came from (owner, 2026-11-06).
        self.assertIn(pet.name, ("Koromon", "Wanyamon", "Budmon"))
        self.assertEqual(pet.stage, 2)
        self.assertEqual(self.gg.inventory.get(LEVEL_REVERSE, 0), 0, "used up")
        self.assertEqual(pet.weight, min(99, weight + 10), "Weight +10")
        self.assertEqual(pet.hunger, 5, "Hunger +4")
        self.assertEqual(env.error_logs(), [])

    def test_an_after_battle_digishop_is_one_visit(self):
        """Owner, 2026-10-17: the 20X's DigiShops after a connection open
        there and then and cannot be reached afterwards. The roll lands on
        DigiShop 10 (a 10X beaten): the alert, accepted, goes straight into
        the shop; leaving it goes back to the game and leaves nothing open."""
        from utils import currency_utils, event_utils
        env = self.env
        self.ic.version = 2                                   # a 20X
        currency_utils.add_currency("IC", "Fight Money", 1000)
        with patch("random.random", return_value=0.10):      # inside DigiShop 10's 25
            done = event_utils.after_connection([(self.ic, True)], 0, battle_format="IC")   # a 10X
        self.assertIsNotNone(self.gg.event)
        self.assertEqual((self.gg.event.shop, self.gg.event.access_minutes), ("DigiShop 10", -1))
        self.assertNotIn("DigiShop 10", self.gg.shop_access.get("IC", {}))

        game = env.game("game")
        game.scene.event_stage = 2                            # the player answered the alert
        env.frames(game, 4)
        self.assertEqual(self.rg.game_state, "shop", "straight into the shop")
        board = game.scene.board
        self.assertTrue(board.visiting)
        self.assertEqual(board.shelf.title, "DigiShop 10")
        env.rg.INPUT_MODE = env.rg.KEYBOARD_MODE
        self.buy(game, board, "Weapon MAX")
        self.assertEqual(self.balance(), 800)
        self.press(game, "B")                                 # a visit has no front: BACK leaves it
        env.frames(game, 4)
        self.assertEqual(self.rg.game_state, "game")
        self.assertIsNone(self.gg.event)
        self.assertNotIn("DigiShop 10", self.gg.shop_access.get("IC", {}), "gone once left")
        self.assertEqual(env.error_logs(), [])


if __name__ == "__main__":
    unittest.main()
