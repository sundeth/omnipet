"""The Twin's item scenes (ui.item_scenes), the same in an Event and when
the item is fed (owner, 2026-12-04: the Banana "plays the same animation in
the event itself and feeding it too"; the Bomb's is "the same as the event
communication bomb").

* The Banana's scene (the owner's video and dot captures): the Digimon
  comes in from the right, stands, the Banana comes in from the left to
  the bottom left corner; the fall's first picture (the Digimon turned over,
  the Banana kicked up, the fall marks), then the Digimon lying in NAP1 a
  dot down, until 6.6 s.
* What comes in moves a whole dot at a time, from wholly past the edge.
* The main screen (ui.item_use_anim._Scene): the scene draws the Digimon,
  which stays put; the bombed one comes back in LOSE (no cheer), after the
  Banana it is idle; the Banana's Digimon is moved in so the Banana fits.
* The Twin's items: the Banana has the slip scene, the Bomb the hit, the
  Apple none (eaten as any meal).
"""
import os
import sys
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT, os.path.join(REPO_ROOT, "tests", "support")):
    if path not in sys.path:
        sys.path.insert(0, path)
os.chdir(REPO_ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((240, 240))

from core import constants, runtime_globals  # noqa: E402
from models.animation import PetFrame  # noqa: E402
from ui import item_scenes as scenes  # noqa: E402
from ui import item_use_anim  # noqa: E402

MODULES = os.path.join(REPO_ROOT, "modules")


def parts(seconds):
    return {part: (frame, at, entering) for part, frame, at, entering in scenes.slip_at(seconds)}


class BananaTimeline(unittest.TestCase):
    def test_comes_in_stands_slips_lies(self):
        walking = parts(0.3)
        self.assertEqual(set(walking), {"pet"})
        self.assertEqual(walking["pet"][2][0], "right", "in from the right edge")
        standing = parts(1.5)
        self.assertEqual(set(standing), {"pet"})
        self.assertIsNone(standing["pet"][2])
        self.assertIn(standing["pet"][0], (PetFrame.IDLE1.value, PetFrame.IDLE2.value))
        coming = parts(2.3)
        self.assertEqual(coming["banana"][2][0], "left", "the Banana in from the left edge")
        self.assertEqual(coming["banana"][1], scenes.SLIP_BANANA_AT)
        both = parts(2.7)
        self.assertEqual(set(both), {"pet", "banana"}, "both on screen, the owner's first capture")
        self.assertIsNone(both["banana"][2])
        fall = parts(3.0)
        self.assertEqual(set(fall), {"banana", "marks", "turned"})
        self.assertEqual(fall["turned"][0], PetFrame.EAT2.value)
        self.assertEqual(fall["banana"][1], (-10, 0), "kicked up, two columns past the edge")
        self.assertEqual(fall["marks"][1], (-7, 9))
        lying = parts(5.0)
        self.assertEqual(lying, {"pet": (PetFrame.NAP1.value, (0, 1), None)})
        self.assertEqual(scenes.slip_at(scenes.SLIP_SECONDS), [])
        self.assertEqual(scenes.scene_seconds("slip"), 6.6)
        self.assertAlmostEqual(scenes.scene_seconds("hit"), 7.05)

    def test_coming_in_a_whole_dot_at_a_time(self):
        dot = 3
        # A Digimon standing at 100 (48 wide) on a screen to 240
        self.assertEqual(scenes.entering_shift(("right", 0.0), 100, 48, 0, 240, dot), 141)
        self.assertGreaterEqual(100 + 141, 240, "wholly past the right edge")
        self.assertEqual(scenes.entering_shift(("right", 1.0), 100, 48, 0, 240, dot), 0)
        # The Banana standing at 20 (24 wide), from the left edge
        shift = scenes.entering_shift(("left", 0.0), 20, 24, 0, 240, dot)
        self.assertLessEqual(20 + shift + 24, 0, "wholly past the left edge")
        for progress in (0.1, 0.33, 0.5, 0.9):
            self.assertEqual(scenes.entering_shift(("right", progress), 100, 48, 0, 240, dot) % dot, 0)
            self.assertEqual(scenes.entering_shift(("left", progress), 20, 24, 0, 240, dot) % dot, 0)
        self.assertEqual(scenes.entering_shift(None, 20, 24, 0, 240, dot), 0)


class FakePet:
    def __init__(self, x=100):
        self.x, self.y = x, 90
        self.state = "eat"
        self.frames_asked = []
        size = runtime_globals.PET_WIDTH
        self.sprite = pygame.Surface((size, size), pygame.SRCALPHA)
        self.sprite.fill((200, 0, 0, 255))

    def set_state(self, state, force=False):
        self.state = state

    def get_sprite(self, index):
        self.frames_asked.append(index)
        return self.sprite

    def get_right_sprite(self, index):
        return self.get_sprite(index)


def art(kind):
    picture = pygame.Surface((15, 15), pygame.SRCALPHA)
    picture.fill((0, 0, 0, 255))
    out = {"hit": [], "slip": [], kind: [picture]}
    out["kind"] = kind
    return out


class MainScreenScene(unittest.TestCase):
    def play(self, show, pet, seconds):
        surface = pygame.Surface((runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT), pygame.SRCALPHA)
        alive = True
        for _ in range(int(seconds * constants.FRAME_RATE)):
            alive = show.update(pet)
            if not alive:
                break
            show.draw(surface, pet, 0)
        return alive

    def show(self, kind):
        icon = pygame.Surface((48, 48), pygame.SRCALPHA)
        icon.fill((250, 220, 0, 255))
        return item_use_anim._Scene({"kind": "scene", "scene": art(kind), "icon": icon})

    def test_the_banana(self):
        pet = FakePet(x=0)
        show = self.show("slip")
        self.assertTrue(show.alive())
        self.assertTrue(show.hides_pet(), "the scene draws the Digimon")
        self.assertTrue(self.play(show, pet, 3.0))
        dot = runtime_globals.PET_WIDTH // 16
        self.assertEqual(pet.x, 8 * dot, "moved in: the Banana before it fits")
        self.assertIn(PetFrame.EAT2.value, pet.frames_asked, "turned over")
        self.assertTrue(self.play(show, pet, 0.6))
        del pet.frames_asked[:]
        self.assertTrue(self.play(show, pet, 2.0))
        self.assertEqual(set(pet.frames_asked), {PetFrame.NAP1.value}, "lying down")
        self.assertFalse(self.play(show, pet, 1.5), "over at 6.6 s")
        self.assertEqual(pet.state, "idle")

    def test_the_bomb(self):
        """The chase, the explosion, then the Digimon in its LOSE frame
        (owner, 2026-12-06: no flat shape)."""
        pet = FakePet(x=120)
        show = self.show("hit")
        self.assertTrue(self.play(show, pet, scenes.FLIGHT_SECONDS + scenes.HIT_SECONDS + 0.1))
        del pet.frames_asked[:]
        self.assertTrue(self.play(show, pet, 6.5 - scenes.FLIGHT_SECONDS - scenes.HIT_SECONDS - 0.1))
        self.assertEqual(set(pet.frames_asked), {PetFrame.LOSE.value}, "after the explosion: its LOSE frame")
        self.assertEqual(pet.x, 120, "it stays put")
        self.assertFalse(self.play(show, pet, 1.0), "over at 7.05 s")
        self.assertEqual(pet.state, "lose", "no cheer after the Bomb")

    def test_the_device_sounds(self):
        """The Bomb's sound as it comes, the Banana's as it falls (owner,
        2026-12-05: "missing sound"), once each."""
        from unittest.mock import patch
        self.assertEqual(scenes.scene_sound("hit"), ("twin_event_bomb", 0.0))
        self.assertEqual(scenes.scene_sound("slip"), ("twin_event_slip", 2.9))
        self.assertIsNone(scenes.scene_sound(None))
        for kind, label, before, after in (("hit", "twin_event_bomb", 0.0, 0.1),
                                           ("slip", "twin_event_slip", 2.8, 3.0)):
            with self.subTest(kind=kind), patch.object(runtime_globals.game_sound, "play") as play:
                show, pet = self.show(kind), FakePet(x=120)
                if before:
                    self.play(show, pet, before)
                    play.assert_not_called()
                self.play(show, pet, after - before)
                play.assert_called_once_with(label)
                self.play(show, pet, 1.0)
                play.assert_called_once_with(label)

    def test_loaded_from_the_inventorys_entry(self):
        anims = item_use_anim.ItemUseAnimations()
        icon = pygame.Surface((48, 48), pygame.SRCALPHA)
        anims.load({0: {"kind": "scene", "scene": art("slip"), "icon": icon}})
        self.assertIsInstance(anims.shows.get(0), item_use_anim._Scene)
        self.assertTrue(anims.hides(0))


class BurpmonTimeline(unittest.TestCase):
    """The owner's video (2026-12-06, burpmon.mp4), the same both ways: the
    form it leaves shakes 2 s, a place every 0.125 s (where it stands, a dot
    left, where it stands, a dot right), then three smoke pictures, 0.5 s
    each, then the new form."""

    def test_shake_then_smoke(self):
        shake = [scenes.burpmon_at(0.0625 + k * 0.125, 3) for k in range(16)]
        self.assertEqual(shake, [("shake", d) for d in (0, -1, 0, 1) * 4])
        self.assertEqual(scenes.burpmon_at(2.1, 3), ("smoke", 0))
        self.assertEqual(scenes.burpmon_at(2.6, 3), ("smoke", 1))
        self.assertEqual(scenes.burpmon_at(3.4, 3), ("smoke", 2))
        self.assertIsNone(scenes.burpmon_at(3.5, 3))
        self.assertEqual(scenes.burpmon_seconds(3), 3.5)
        self.assertIsNone(scenes.burpmon_at(2.1, 0), "no smoke art: over after the shake")
        self.assertEqual(scenes.BURPMON_SOUND, "twin_burpmon")


def burpmon_info():
    frames = []
    for k in range(15):
        picture = pygame.Surface((runtime_globals.PET_WIDTH, runtime_globals.PET_HEIGHT), pygame.SRCALPHA)
        picture.fill((k, 0, 0, 255))
        frames.append(picture)
    smoke = [pygame.Surface((72, 48), pygame.SRCALPHA) for _ in range(3)]
    return {"frames": frames, "module": "TWIN", "smoke": smoke}


class MainScreenBurpmon(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        patcher = patch.object(runtime_globals, "burpmon_changes", {}, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_it_waits_for_the_meal_then_shakes_and_smokes(self):
        """A change waits for the Digimon's meal (the food that made it
        Burpmon), then plays: the leaving form's ANGRY frame, a dot left and
        right of its place, the smoke, the device's sound once."""
        from unittest.mock import patch
        pet, other = FakePet(x=120), FakePet(x=10)
        info = burpmon_info()
        runtime_globals.burpmon_changes[pet] = {"frames": info["frames"], "module": "TWIN"}
        runtime_globals.burpmon_changes[FakePet()] = {"frames": info["frames"], "module": "TWIN"}

        class Meal:
            left = 2

            def update(self, _pet):
                self.left -= 1
                return self.left > 0

            def draw(self, *_):
                pass

        anims = item_use_anim.ItemUseAnimations()
        anims.shows[1] = Meal()
        drawn = []
        with patch.object(item_use_anim, "burpmon_smoke", lambda module: info["smoke"]), \
                patch.object(item_use_anim, "blit_with_cache",
                             lambda surface, picture, at: drawn.append((picture, at))), \
                patch.object(runtime_globals.game_sound, "play") as play:
            anims.update([other, pet])
            self.assertIsInstance(anims.shows[1], Meal, "the meal first")
            self.assertEqual(len(runtime_globals.burpmon_changes), 1, "a pet out of the party is dropped")
            anims.update([other, pet])
            anims.update([other, pet])
            show = anims.shows.get(1)
            self.assertIsInstance(show, item_use_anim._BurpmonChange, "then the change")
            self.assertTrue(anims.hides(1))
            self.assertEqual(runtime_globals.burpmon_changes, {})
            surface = pygame.Surface((240, 240), pygame.SRCALPHA)
            places = []
            for _ in range(int(2.0 * constants.FRAME_RATE) - 2):
                anims.update([other, pet])
                del drawn[:]
                anims.draw(surface, [other, pet])
                picture, (x, _y) = drawn[-1]
                self.assertIs(picture, info["frames"][PetFrame.ANGRY.value])
                places.append(x)
            dot = runtime_globals.PET_WIDTH // 16
            self.assertEqual(sorted(set(places)), [120 - dot, 120, 120 + dot])
            self.assertEqual(pet.x, 120, "it stays put")
            pictures = []
            for _ in range(int(1.6 * constants.FRAME_RATE)):
                anims.update([other, pet])
                del drawn[:]
                anims.draw(surface, [other, pet])
                if drawn and show.seconds > scenes.BURPMON_SHAKE_SECONDS:
                    pictures.append(drawn[-1][0].get_size())
            self.assertEqual(set(pictures), {(24 * dot, 16 * dot)}, "the smoke, the device's whole screen")
            self.assertNotIn(1, anims.shows, "over at 3.5 s: the new form drawn again")
            play.assert_called_once_with("twin_burpmon")

    def test_the_shake_is_motion_not_a_flash(self):
        """WCAG 2.3.1 as test_flash_safety checks the banners: at most six
        opposing 10% swings a second in any sixteenth of the screen."""
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "flash", os.path.join(REPO_ROOT, "tests", "unit", "training", "test_flash_safety.py"))
        flash = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(flash)
        info = burpmon_info()
        light = (230, 230, 230, 255)
        for picture in info["frames"]:
            picture.fill((0, 0, 0, 0))
            picture.fill((20, 20, 20, 255), picture.get_rect().inflate(-8, -8))
        for picture in info["smoke"]:
            picture.fill((25, 26, 33, 255))
        show = item_use_anim._BurpmonChange(info)
        pet = FakePet(x=96)
        frame = pygame.Surface((240, 240))
        series = [[] for _ in range(flash.GRID * flash.GRID)]
        from unittest.mock import patch
        with patch.object(runtime_globals.game_sound, "play"):
            while show.update(pet):
                frame.fill(light)
                show.draw(frame, pet, 0)
                small = pygame.transform.smoothscale(frame, (flash.GRID, flash.GRID))
                for y in range(flash.GRID):
                    for x in range(flash.GRID):
                        series[y * flash.GRID + x].append(flash.luminance(small.get_at((x, y))))
        rate = constants.FRAME_RATE
        for region, values in enumerate(series):
            times = flash.changes(values)
            worst = max([sum(1 for t in times[k:] if t - s < rate) for k, s in enumerate(times)] or [0])
            self.assertLessEqual(worst, flash.MOST, f"region {region}")


@unittest.skipUnless(os.path.isdir(os.path.join(MODULES, "TWIN")), "modules/ is gitignored")
class TwinBurpmonSmoke(unittest.TestCase):
    def test_the_twin_has_its_three_smoke_pictures(self):
        from utils.module_utils import load_modules
        if "TWIN" not in runtime_globals.game_modules:
            load_modules()
        smoke = item_use_anim.burpmon_smoke("TWIN")
        self.assertEqual([p.get_size() for p in smoke], [(72, 48)] * 3, "24 x 16 dots, 3 pixels a dot")
        self.assertEqual(item_use_anim.burpmon_smoke("NO_SUCH_MODULE"), [])


@unittest.skipUnless(os.path.isdir(os.path.join(MODULES, "TWIN")), "modules/ is gitignored")
class TwinItems(unittest.TestCase):
    def test_which_item_has_which_scene(self):
        from utils.module_utils import load_modules
        from scenes import scene_inventory
        from utils.inventory_utils import get_item_by_name
        if "TWIN" not in runtime_globals.game_modules:
            load_modules()
        for name, kind in (("Banana", "slip"), ("Bomb", "hit"), ("Apple", None)):
            with self.subTest(item=name):
                item = SimpleNamespace(game_item=get_item_by_name("TWIN", name), icon=None)
                scene = scene_inventory._item_scene(item)
                self.assertEqual(scene and scene["kind"], kind)


if __name__ == "__main__":
    unittest.main()
