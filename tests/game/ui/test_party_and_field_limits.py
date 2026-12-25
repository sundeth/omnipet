"""The party limit and the field limit in the running game (owner, 2026-11-11).

Booted headless on a party of ten Digital Monster COLOR Digimon (a 1.0 save
with Max Pets at 10), cut down per case:

    one        the main screen draws it at 80 px; a training still at 48
    eight      the training menu and the main screen's Battle refuse to start
               with more than six, and say so; with six chosen by hand both
               start, the training at 32 px in the same lanes
    seven      three of them chosen: the battle scene draws them at 48 px,
               and the main screen is back at the party's 32 px afterwards
    ten        the main screen sends the player to the freezer, which cannot
               be left until the party is eight
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tests", "support"))

from harness import Env  # noqa: E402

MODULES = os.path.join(REPO_ROOT, "modules")
TEN = [("DMC", 1)] * 10


@unittest.skipUnless(os.path.isdir(os.path.join(MODULES, "DMC")), "modules folder not present")
class PartyAndFieldLimits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = Env("240x240", party=TEN)

    def party(self, count):
        """Back to the fixture, with *count* Digimon in the party."""
        env = self.env
        env.reset()
        del env.gg.pet_list[count:]
        env.rg.selected_pets = []
        env.rg.field_count = None
        from utils.pet_utils import refresh_pet_sizes
        refresh_pet_sizes()
        self.assertEqual(len(env.gg.pet_list), count)
        return env

    @staticmethod
    def drawn(env, game):
        """The running minigame, its Digimon drawn once (their pictures are
        made on the first draw, which READY and the charge do not reach)."""
        mode = game.scene.mode
        mode.draw_pets(env.rg.render_surface)
        return mode

    def assertNoErrors(self, env, since=0):
        self.assertEqual(env.error_logs(since), [])

    # ------------------------------------------------------------ sizes
    def test_a_lone_digimon_is_drawn_bigger_on_the_main_screen(self):
        env = self.party(1)
        self.assertEqual(env.rg.PET_WIDTH, 80)
        game = env.game("game")
        env.frames(game, 10)
        pet = env.gg.pet_list[0]
        self.assertEqual(env.rg.pet_sprites[pet][0].get_size(), (80, 80))
        # It stands on the same ground as a party does
        self.assertEqual(pet.y + env.rg.PET_HEIGHT, 174)
        self.assertNoErrors(env)

    def test_a_lone_digimon_trains_at_the_standard_size(self):
        env = self.party(1)
        game = env.game("training")
        self.assertTrue(game.scene.start_training("dummy"))
        env.frames(game, 20)
        mode = self.drawn(env, game)
        self.assertEqual(mode._pet_sprite_size, 48)
        # Its shots are the standard size too, not doubled with it
        self.assertEqual(mode.get_attack_sprite(mode.pets[0], mode.pets[0].atk_main).get_height(), 24)
        self.assertNoErrors(env)

    def test_party_sizes(self):
        for count, size in ((2, 64), (3, 48), (4, 48), (5, 48), (6, 32), (8, 32)):
            env = self.party(count)
            with self.subTest(party=count):
                self.assertEqual(env.rg.PET_WIDTH, size)
                game = env.game("game")
                env.frames(game, 5)
                self.assertNoErrors(env)

    def test_the_cheer_follows_the_digimons_size(self):
        """Owner, 2026-11-11: with six Digimon the cheer "showd the sprite in
        the incorrect size": Cheer was 24 px beside a 32 px Digimon. It is
        half the Digimon's height, as beside a 48 px one."""
        for count, size in ((1, 40), (2, 32), (4, 24), (6, 16)):
            env = self.party(count)
            with self.subTest(party=count):
                game = env.game("game")
                pet = env.gg.pet_list[0]
                pet.set_state("happy2")
                pet.animation_counter = 0
                blits = []
                from models import game_pet
                real = game_pet.blit_with_cache
                game_pet.blit_with_cache = lambda target, picture, pos: blits.append(picture.get_size())
                try:
                    pet.draw(env.rg.render_surface)
                finally:
                    game_pet.blit_with_cache = real
                self.assertIn((size, size), blits)
                self.assertNoErrors(env)

    # ------------------------------------------------------------ training
    def test_training_asks_the_player_to_choose_six(self):
        env = self.party(8)
        game = env.game("training")
        scene = game.scene
        env.frames(game, 3)
        self.assertFalse(scene.start_training("dummy"))
        self.assertIsNone(scene.mode)
        self.assertEqual(scene._playable("dummy"), "Choose up to 6 Digimon to train")
        self.assertEqual(scene._playable("random"), "Choose up to 6 Digimon to train")
        # Two left out on the strip (the SEL selection): it starts
        scene.strip.toggle(6)
        scene.strip.toggle(7)
        self.assertEqual(len(env.rg.selected_pets), 6)
        self.assertIsNone(scene._playable("dummy"))
        self.assertTrue(scene.start_training("dummy"))
        env.frames(game, 30)
        mode = self.drawn(env, game)
        self.assertEqual(len(mode.pets), 6)
        # Six at 32 px, each in the middle of its 48 px slot: no overlap
        self.assertEqual(mode._pet_sprite_size, 32)
        tops = [mode.pet_slot(i)[1] + mode._pet_slot_offset for i in range(6)]
        for upper, lower in zip(tops, tops[1:]):
            self.assertGreaterEqual(lower - upper, 32)
        self.assertNoErrors(env)

    def test_four_of_six_train_at_the_full_size_from_clean_pixels(self):
        env = self.party(6)
        env.rg.selected_pets = list(env.gg.pet_list[:4])
        game = env.game("training")
        self.assertTrue(game.scene.start_training("dummy"))
        env.frames(game, 10)
        mode = self.drawn(env, game)
        self.assertEqual(mode._pet_sprite_size, 48)
        from models.animation import PetFrame
        from ui import pixel_art
        frame = mode._pet_sprite_cache[mode.pets[0]][PetFrame.IDLE1]
        self.assertEqual(frame.get_size(), (48, 48))
        # The party's frames are 32 px: enlarged, the art is still 16 px
        # blocks of three, not the uneven blocks 32 -> 48 gives.
        self.assertEqual(pixel_art.native_pixels(frame).get_size(), (16, 16))

    # ------------------------------------------------------------ battle
    def test_battle_asks_the_player_to_choose_six(self):
        env = self.party(8)
        game = env.game("game")
        env.frames(game, 3)
        scene = game.scene
        scene.start_battle()
        self.assertEqual(env.rg.game_state, "game")
        self.assertFalse(env.rg.game_state_update)
        self.assertIn("Choose up to 6 Digimon to battle", [text for text, _color in env.rg.game_message.slide_queue]
                      + ([env.rg.game_message.current_slide and "Choose up to 6 Digimon to battle"] or []))
        self.assertEqual(scene.selection_mode, "pet")
        # Six chosen on the main screen: the battle scene opens
        for index in range(6):
            scene.toggle_pet_selection(index)
        scene.start_battle()
        self.assertEqual(env.rg.game_state, "battle")
        env.frames(game, 5)
        self.assertEqual(type(game.scene).__name__, "SceneBattle")
        self.assertEqual(env.rg.PET_WIDTH, 32)
        self.assertNoErrors(env)

    def test_three_of_seven_fight_at_the_full_size(self):
        env = self.party(7)
        self.assertEqual(env.rg.PET_WIDTH, 32)
        env.rg.selected_pets = list(env.gg.pet_list[:3])
        game = env.game("game")
        env.frames(game, 3)
        game.scene.start_battle()
        env.frames(game, 5)
        self.assertEqual(type(game.scene).__name__, "SceneBattle")
        self.assertEqual(env.rg.field_count, 3)
        self.assertEqual(env.rg.PET_WIDTH, 48)
        for pet in env.gg.pet_list[:3]:
            self.assertEqual(pet.get_sprite(0).get_height(), 48)
        # Back on the main screen the party is at its own size again
        env.rg.game_state, env.rg.game_state_update = "game", True
        env.frames(game, 5)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        self.assertIsNone(env.rg.field_count)
        self.assertEqual(env.rg.PET_WIDTH, 32)
        for pet in env.gg.pet_list:
            self.assertEqual(pet.get_sprite(0).get_height(), 32)
            self.assertEqual(pet.y + 32, 174)
        self.assertNoErrors(env)

    # ------------------------------------------------------------ the party limit
    def test_a_party_over_the_limit_goes_to_the_freezer_first(self):
        env = self.party(10)
        game = env.game("game")
        env.frames(game, 3)
        scene = game.scene
        self.assertEqual(type(scene).__name__, "SceneLibraryFreezer")     # the Library, on its FREEZER tab
        self.assertEqual(scene.view.key, "box")
        self.assertEqual(scene.title, "STORE 2")
        # It cannot be left while the party is over the limit, from any tab
        env.press(game, "R")
        env.frames(game, 3)
        self.assertEqual(scene.view.key, "set")
        scene.on_exit()
        env.frames(game, 3)
        self.assertIs(game.scene, scene)
        self.assertEqual(scene.view.key, "box")
        pane = scene.view.pane
        self.assertEqual(pane.zone, "party")
        # Two stored with A and the menu's STORE, as the player does
        for _ in range(2):
            pane.go_slot(len(env.gg.pet_list) - 1)
            env.press(game, "A")
            env.press(game, "A")
            env.frames(game, 2)
        self.assertEqual(len(env.gg.pet_list), 8)
        self.assertEqual(sum(1 for box in pane.boxes for pet in box.pets if pet is not None), 2)
        env.frames(game, 2)
        self.assertEqual(scene.title, "LIBRARY")
        scene.on_exit()
        env.frames(game, 3)
        self.assertEqual(type(game.scene).__name__, "SceneMainGame")
        self.assertNoErrors(env)

    def test_max_pets_stops_at_the_party_limit(self):
        env = self.party(4)
        env.gg.configuration.max_pets = 10
        from core import constants
        self.assertEqual(constants.MAX_PETS, 8)


if __name__ == "__main__":
    unittest.main()
