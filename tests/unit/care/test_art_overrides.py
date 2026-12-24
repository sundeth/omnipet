"""Art overrides: a module's own Food and Vitamin (utils.art_overrides;
owner, 2026-11-25/26: defaults are the items' frames in assets/items/ in
Color, Dot and HD; only a module overrides, any of them with files by name in its overrides/ folder;
"we always consider 4 frames, if a frame is missing (like vitamin 4) then
its empty").

A set is four frame files <name>_1.png .. <name>_4.png. For a Digimon of
device D (device_version) drawn in format F the first set found wins:
overrides/<kind>_v<V>_<f>, overrides/<kind>_v<V>, overrides/<kind>_<f>,
overrides/<kind>, then assets/items/<kind>_<f>, assets/items/<kind>.
The eater shows frame k + 1 after k bites, the fourth kept; an empty frame
draws nothing.
"""

import os
import sys
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(REPO_ROOT, "src")
for path in (SRC, REPO_ROOT, os.path.join(REPO_ROOT, "tests", "support")):
    if path not in sys.path:
        sys.path.insert(0, path)
os.chdir(REPO_ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((240, 240))

from paths import temp_dir  # noqa: E402
from core import game_globals, runtime_globals  # noqa: E402
from ui import item_use_anim  # noqa: E402
from utils import art_overrides  # noqa: E402

DEFAULTS = os.path.join("assets", "items")


def frames(base, numbers=(1, 2, 3, 4), size=24, colour=(200, 40, 40)):
    """Frame files *numbers* of the set *base*, each a different shade."""
    os.makedirs(os.path.dirname(base), exist_ok=True)
    for n in numbers:
        surface = pygame.Surface((size, size), pygame.SRCALPHA)
        surface.fill((colour[0], colour[1], min(255, colour[2] + 40 * n), 255), (3, 3, size - 6, size - 6))
        pygame.image.save(surface, art_overrides.frame_path(base, n))
    return base


class Lookup(unittest.TestCase):
    def setUp(self):
        self.root = temp_dir("art_overrides_")
        self.module = os.path.join(self.root, "MOD")
        art_overrides.clear_cache()

    def own(self, name, numbers=(1, 2, 3, 4)):
        return frames(os.path.join(self.module, art_overrides.FOLDER, name), numbers)

    def test_order_most_specific_first(self):
        own = os.path.join(self.module, "overrides")
        self.assertEqual(art_overrides.candidates("food", self.module, 2, "Dot"),
                         [os.path.join(own, "food_d2_dot"), os.path.join(own, "food_d2"),
                          os.path.join(own, "food_dot"), os.path.join(own, "food"),
                          os.path.join(DEFAULTS, "food_dot"), os.path.join(DEFAULTS, "food")])

    def test_colour_has_no_format_suffix(self):
        self.assertEqual(art_overrides.candidates("vitamin", None, None, "Color"),
                         [os.path.join(DEFAULTS, "vitamin")])

    def test_each_level_wins_over_the_next(self):
        order = ["food_d2_hd", "food_d2", "food_hd", "food"]
        for name in order:
            self.own(name)
        for name in order:
            with self.subTest(name=name):
                found = art_overrides.set_for("food", self.module, 2, "HD")
                self.assertEqual(os.path.basename(found), name)
                for n in range(1, 5):
                    os.remove(art_overrides.frame_path(found, n))
        self.assertEqual(art_overrides.set_for("food", self.module, 2, "HD"), os.path.join(DEFAULTS, "food_hd"))

    def test_a_set_is_found_by_any_frame(self):
        self.own("vitamin_d3", numbers=(2,))
        self.assertEqual(os.path.basename(art_overrides.set_for("vitamin", self.module, 3, "Color")), "vitamin_d3")

    def test_other_device_gets_the_module_wide_set_or_default(self):
        self.own("vitamin_d2")
        self.assertEqual(art_overrides.set_for("vitamin", self.module, 3, "Color"), os.path.join(DEFAULTS, "vitamin"))
        self.own("vitamin")
        self.assertEqual(os.path.basename(art_overrides.set_for("vitamin", self.module, 3, "Color")), "vitamin")
        self.assertEqual(os.path.basename(art_overrides.set_for("vitamin", self.module, 2, "Color")), "vitamin_d2")

    def test_missing_frames_are_empty(self):
        base = self.own("food", numbers=(1, 3))
        loaded = art_overrides.load_frames(base)
        self.assertEqual(len(loaded), art_overrides.FRAMES)
        self.assertEqual([f is not None for f in loaded], [True, False, True, False])

    def test_pet_lookup_uses_its_module_device_and_format(self):
        self.own("food_d4")
        runtime_globals.game_modules["ARTOVR"] = SimpleNamespace(folder_path=self.module)
        try:
            pet = SimpleNamespace(module="ARTOVR", device_version=4, sprite_format="Color")
            self.assertEqual(os.path.basename(art_overrides.pet_set("food", pet)), "food_d4")
            pet.device_version = 1
            self.assertEqual(art_overrides.pet_set("food", pet), os.path.join(DEFAULTS, "food"))
            # A module not loaded (a pet of a removed module) gets the default
            self.assertEqual(art_overrides.pet_set("food", SimpleNamespace(module="GONE", device_version=1)),
                             os.path.join(DEFAULTS, "food"))
        finally:
            runtime_globals.game_modules.pop("ARTOVR", None)

    def test_the_device_not_the_egg_line(self):
        # A Digimon of egg line 4 on device 1 (an egg from another device)
        self.own("food_d1")
        self.own("food_d4")
        runtime_globals.game_modules["ARTOVR"] = SimpleNamespace(folder_path=self.module)
        try:
            pet = SimpleNamespace(module="ARTOVR", version=4, device_version=1, sprite_format="Color")
            self.assertEqual(os.path.basename(art_overrides.pet_set("food", pet)), "food_d1")
        finally:
            runtime_globals.game_modules.pop("ARTOVR", None)

    def test_only_default_items_have_a_kind(self):
        self.assertEqual(art_overrides.kind_of_item(runtime_globals.default_items["protein"]), "food")
        self.assertEqual(art_overrides.kind_of_item(runtime_globals.default_items["vitamin"]), "vitamin")
        self.assertIsNone(art_overrides.kind_of_item(SimpleNamespace(id="twin-apple")))
        self.assertIsNone(art_overrides.kind_of_item(None))


class Defaults(unittest.TestCase):
    """The owner's art (2026-11-25): Food four frames, Vitamin three (its
    fourth empty), in Color, Dot and HD; the inventory icons are Color
    frame 1."""

    EXPECTED = {"food": [True] * 4, "vitamin": [True, True, True, False]}

    def test_every_format_has_its_set(self):
        for kind, present in self.EXPECTED.items():
            for fmt in ("Color", "Dot", "HD"):
                with self.subTest(kind=kind, fmt=fmt):
                    base = art_overrides.set_for(kind, sprite_format=fmt)
                    suffix = art_overrides.FORMAT_SUFFIX.get(fmt)
                    self.assertEqual(os.path.basename(base), f"{kind}_{suffix}" if suffix else kind)
                    self.assertEqual([f is not None for f in art_overrides.load_frames(base)], present)


class Eating(unittest.TestCase):
    def setUp(self):
        runtime_globals.PET_WIDTH = runtime_globals.PET_HEIGHT = 48
        art_overrides.clear_cache()

    def meal(self, kind, fmt="Color"):
        loaded = art_overrides.load_frames(art_overrides.set_for(kind, sprite_format=fmt))
        icon = pygame.Surface((48, 48), pygame.SRCALPHA)
        return item_use_anim._Meal({"item": None, "icon": icon, "item_frames": loaded, "kind": "food"})

    def test_frame_a_bite_the_fourth_kept(self):
        self.assertEqual([item_use_anim.sheet_frame(k) for k in range(item_use_anim.BITES + 1)],
                         [0, 1, 2, 3, 3])

    def test_food_shows_all_four_then_its_bone(self):
        pictures = self.meal("food")._pictures("left")
        self.assertEqual([p is not None for p in pictures], [True] * 5)

    def test_vitamin_is_gone_at_its_empty_fourth(self):
        pictures = self.meal("vitamin")._pictures("left")
        self.assertEqual([p is not None for p in pictures], [True, True, True, False, False])

    def test_every_format_eats(self):
        for kind in ("food", "vitamin"):
            for fmt in ("Color", "Dot", "HD"):
                with self.subTest(kind=kind, fmt=fmt):
                    meal = self.meal(kind, fmt)
                    self.assertTrue(meal.alive())
                    self.assertIsNotNone(meal._pictures("right")[0])

    def test_pixel_art_lands_on_whole_pixels(self):
        # Color art is 8 px drawn at 3x: eaten on its own 8 px grid
        meal = self.meal("food")
        self.assertEqual(meal.sheet[0].get_size(), (8, 8))

    def test_the_meal_plays_its_frames_not_the_inventory_icon(self):
        """Owner, 2026-12-03: "the icons are for the inventory, animations
        should play the animation frames": protein.png and vitamin.png are
        the inventory's own art, and eating plays the set's frames."""
        for kind, icon in (("food", "protein.png"), ("vitamin", "vitamin.png")):
            with self.subTest(kind=kind):
                frames = art_overrides.load_frames(art_overrides.set_for(kind))
                picture = pygame.image.load(os.path.join("assets", "items", icon))
                meal = item_use_anim._Meal({"item": None, "icon": picture, "item_frames": frames, "kind": "food"})
                first = frames[0]
                block = first.get_width() // meal.sheet[0].get_width()
                expected = pygame.transform.scale(first, (first.get_width() // block, first.get_height() // block))
                self.assertEqual(pygame.image.tostring(meal.sheet[0], "RGBA"),
                                 pygame.image.tostring(expected, "RGBA"))

    def test_module_anim_sheet_still_plays(self):
        sheet = pygame.Surface((96, 24), pygame.SRCALPHA)
        sheet.fill((255, 0, 0, 255), (3, 3, 18, 18))
        meal = item_use_anim._Meal({"item": None, "icon": pygame.Surface((48, 48), pygame.SRCALPHA),
                                    "anim_sheet": sheet, "kind": "food"})
        self.assertTrue(meal.alive())
        self.assertEqual(len(meal.sheet), 4)


class MarksPoopAndGraves(unittest.TestCase):
    """The other kinds (owner's sheet, 2026-11-26): the game's own in
    assets/pet, a count of frames each, a module's own first."""

    def setUp(self):
        self.root = temp_dir("art_overrides_marks_")
        self.module = os.path.join(self.root, "MOD")
        art_overrides.clear_cache()
        runtime_globals.game_modules["ARTMRK"] = SimpleNamespace(folder_path=self.module)
        self.addCleanup(runtime_globals.game_modules.pop, "ARTMRK", None)

    #: frames present in the game's own Color set
    PRESENT = {"poop": [True, True], "jumbo_poop": [True, True], "sleep": [True, True],
               "mad": [True, True], "cheer": [True, False], "sick": [True, True],
               "injury": [True, True], "dead": [True]}

    def test_defaults_are_the_pets_folder_with_their_frames(self):
        for kind, present in self.PRESENT.items():
            with self.subTest(kind=kind):
                base = art_overrides.set_for(kind)
                self.assertEqual(base, os.path.join("assets", "pet", kind))
                loaded = art_overrides.load_frames(base, art_overrides.frames_of(kind))
                self.assertEqual([f is not None for f in loaded], present)

    def test_formats_fall_back_to_colour(self):
        # Dot for every kind; HD where the sheet drew it, else Color
        hd = {"poop", "sleep", "mad", "cheer", "injury"}
        for kind in self.PRESENT:
            with self.subTest(kind=kind):
                self.assertEqual(os.path.basename(art_overrides.set_for(kind, sprite_format="Dot")), kind + "_dot")
                self.assertEqual(os.path.basename(art_overrides.set_for(kind, sprite_format="HD")),
                                 kind + "_hd" if kind in hd else kind)

    def test_a_still_mark_is_one_picture_twice(self):
        first, second = art_overrides.load_frames(art_overrides.set_for("sick"), 2)
        self.assertEqual(pygame.image.tostring(first, "RGBA"), pygame.image.tostring(second, "RGBA"))

    def test_module_mark_wins_and_follows_the_pet(self):
        frames(os.path.join(self.module, "overrides", "injury_d1_dot"), numbers=(1, 2))
        pet = SimpleNamespace(module="ARTMRK", device_version=1, sprite_format="Dot")
        self.assertEqual(os.path.basename(art_overrides.pet_set("injury", pet)), "injury_d1_dot")
        self.assertIsNotNone(art_overrides.pet_frame("injury", pet, 1))
        self.assertIsNone(art_overrides.pet_frame("injury", pet, 2))     # it has two
        pet.device_version = 2
        self.assertEqual(art_overrides.pet_set("injury", pet), os.path.join("assets", "pet", "injury_dot"))

    def test_an_empty_mark_is_found_and_draws_nothing(self):
        # A module whose frames draw their own marks (DINOKUN's sparkles and
        # anger, 2026-12-18) ships them fully transparent: the set is found,
        # so the game's own never shows, and each frame draws nothing.
        base = os.path.join(self.module, "overrides", "cheer_dot")
        os.makedirs(os.path.dirname(base), exist_ok=True)
        for n in (1, 2):
            pygame.image.save(pygame.Surface((24, 24), pygame.SRCALPHA), art_overrides.frame_path(base, n))
        pet = SimpleNamespace(module="ARTMRK", device_version=0, sprite_format="Dot")
        self.assertEqual(os.path.basename(art_overrides.pet_set("cheer", pet)), "cheer_dot")
        for phase in (0, 1):
            frame = art_overrides.pet_frame("cheer", pet, phase)
            self.assertIsNotNone(frame)
            self.assertEqual(frame.get_bounding_rect(min_alpha=1).size, (0, 0))

    def test_grave_at_the_pets_size(self):
        frames(os.path.join(self.module, "overrides", "dead"), numbers=(1,), size=48)
        pet = SimpleNamespace(module="ARTMRK", device_version=1, sprite_format="HD")
        grave = art_overrides.grave(pet, (64, 64))
        self.assertEqual(grave.get_size(), (64, 64))
        self.assertIs(art_overrides.grave(pet, (64, 64)), grave)          # cached
        self.assertEqual(art_overrides.grave().get_size(), (48, 48))       # the game's own

    def test_poop_is_its_digimons_modules(self):
        frames(os.path.join(self.module, "overrides", "jumbo_poop"), numbers=(1, 2), size=48)
        from models.game_poop import GamePoop
        mine = GamePoop(0, 0, jumbo=True, module="ARTMRK", device_version=1)
        self.assertTrue(art_overrides.poop_frames(mine)[0] is not None)
        self.assertNotEqual(art_overrides.poop_frames(mine),
                            art_overrides.load_frames(art_overrides.set_for("jumbo_poop"), 2))
        old = GamePoop(0, 0, use_dot_sprite=True)
        del old.module, old.device_version
        old.patch()                                     # a poop saved before overrides
        self.assertEqual(art_overrides.poop_frames(old),
                         art_overrides.load_frames(art_overrides.set_for("poop", sprite_format="Dot"), 2))


class SheetSets(unittest.TestCase):
    """The modules' own sets the builder wrote (build_art_overrides.py, from
    the owner's sheet); skipped where the modules are not here."""

    def setUp(self):
        art_overrides.clear_cache()

    def pet(self, module, device=0, fmt="Color"):
        folder = os.path.join("modules", module)
        if not os.path.isdir(os.path.join(folder, "overrides")):
            self.skipTest("modules/%s/overrides is not here" % module)
        runtime_globals.game_modules["SHEET_" + module] = SimpleNamespace(folder_path=folder)
        self.addCleanup(runtime_globals.game_modules.pop, "SHEET_" + module, None)
        return SimpleNamespace(module="SHEET_" + module, device_version=device, sprite_format=fmt)

    def name(self, kind, pet):
        return os.path.relpath(art_overrides.pet_set(kind, pet)).replace(os.sep, "/")

    def test_devices_that_differ(self):
        # The sheet's "Ver N" is devices.json's device_version N - 1
        self.assertEqual(self.name("dead", self.pet("DMC", 1)), "modules/DMC/overrides/dead_d1")
        self.assertEqual(self.name("dead", self.pet("DMC", 2)), "assets/pet/dead")
        self.assertEqual(self.name("injury", self.pet("DMOG", 0, "Dot")), "modules/DMOG/overrides/injury_d0_dot")
        self.assertEqual(self.name("injury", self.pet("DMOG", 2, "Dot")), "assets/pet/injury_dot")
        self.assertEqual(self.name("vitamin", self.pet("DMOG", 5, "Dot")), "modules/DMOG/overrides/vitamin_d5_dot")

    def test_pill_has_three_frames_in_both_formats(self):
        for fmt in ("Color", "Dot"):
            with self.subTest(fmt=fmt):
                loaded = art_overrides.pet_frames("vitamin", self.pet("DMC", 3, fmt))
                self.assertEqual([f is not None for f in loaded], [True, True, True, False])

    def test_an_hd_digimon_takes_its_modules_colour_grave(self):
        self.assertEqual(self.name("dead", self.pet("DMH", 1, "HD")), "modules/DMH/overrides/dead")

    def test_ic_food_three_frames_on_its_icons_canvas(self):
        loaded = art_overrides.pet_frames("food", self.pet("IC"))
        self.assertEqual([f is not None for f in loaded], [True, True, True, False])
        self.assertEqual(loaded[0].get_size(), (56, 56))

    def test_dw1_balloons_bob(self):
        pet = self.pet("DW1")
        for kind in ("mad", "cheer"):
            with self.subTest(kind=kind):
                a, b = art_overrides.pet_frames(kind, pet)
                self.assertIsNotNone(b)
                self.assertNotEqual(pygame.image.tostring(a, "RGBA"), pygame.image.tostring(b, "RGBA"))

    def test_unknown_modules_keep_the_games(self):
        # ACCEL is "Unknown" in the sheet: no overrides folder at all
        self.assertFalse(os.path.isdir(os.path.join("modules", "ACCEL", "overrides")))
        pet = SimpleNamespace(module="ACCEL", device_version=1, sprite_format="Dot")
        for kind in ("food", "dead", "injury"):
            with self.subTest(kind=kind):
                self.assertTrue(self.name(kind, pet).startswith("assets/"))

    def test_xwm_eats_its_diginoir_in_every_format(self):
        # Not in the sheet: read off the owner's device (build_art_overrides
        # DEVICE_ROWS, 2026-12-10). The Diginoir's Dot frames are its Color
        # ones too, so a Color XWM Digimon does not eat the default meat.
        for fmt in ("Dot", "Color"):
            with self.subTest(fmt=fmt):
                pet = self.pet("XWM", 2, fmt)
                suffix = "_dot" if fmt == "Dot" else ""
                self.assertEqual(self.name("food", pet), "modules/XWM/overrides/food" + suffix)
                loaded = art_overrides.pet_frames("food", pet)
                self.assertEqual([f is not None for f in loaded], [True] * 4)
                self.assertEqual(pygame.image.tostring(loaded[0], "RGBA"), pygame.image.tostring(
                    art_overrides.pet_frames("food", self.pet("XWM", 2, "Dot"))[0], "RGBA"))
                # Its injury mark is Injury_Variant3's; it has no grave of its own
                self.assertEqual(self.name("injury", pet), "modules/XWM/overrides/injury" + suffix)
                self.assertTrue(self.name("dead", pet).startswith("assets/"))
        dot = os.path.join("modules", "XWM", "overrides", "injury_dot_1.png")
        variant3 = os.path.join("modules", "D-3", "overrides", "injury_dot_1.png")
        if os.path.isfile(variant3):
            with open(dot, "rb") as a, open(variant3, "rb") as b:
                self.assertEqual(a.read(), b.read())

    def test_dinokun_grave_and_no_mark_its_frames_draw(self):
        # Not in the sheet (build_art_overrides DEVICE_ROWS, 2026-12-18): the
        # device's dead screen as its grave; Cheer and Mad empty, as its
        # frames draw their own; the game's Sleep and Sick marks kept.
        for fmt in ("Dot", "Color"):
            with self.subTest(fmt=fmt):
                pet = self.pet("DINOKUN", 0, fmt)
                suffix = "_dot" if fmt == "Dot" else ""
                self.assertEqual(self.name("dead", pet), "modules/DINOKUN/overrides/dead" + suffix)
                self.assertEqual(art_overrides.grave(pet, (48, 48)).get_size(), (48, 48))
                for kind in ("cheer", "mad"):
                    self.assertEqual(self.name(kind, pet), "modules/DINOKUN/overrides/%s%s" % (kind, suffix))
                    for frame in art_overrides.pet_frames(kind, pet):
                        self.assertEqual(frame.get_bounding_rect(min_alpha=1).size, (0, 0))
                for kind in ("sleep", "sick"):
                    self.assertTrue(self.name(kind, pet).startswith("assets/"))


    def test_dinokun_meters_are_bowls_and_glasses(self):
        # Its status screen's bowls of rice and glasses (owner, 2026-12-19:
        # "replace the hearts for hunger and thirst with the icons used in
        # the game's status menu"); every other meter stays hearts.
        import numpy
        for fmt in ("Dot", "Color"):
            pet = self.pet("DINOKUN", 0, fmt)
            for stat in ("hunger", "thirst"):
                with self.subTest(fmt=fmt, stat=stat):
                    art = art_overrides.meter_art(stat, pet)
                    self.assertEqual(set(art), {"full", "half", "empty"})
                    drawn = [int((pygame.surfarray.array_alpha(art[k]) > 0).sum()) for k in ("full", "half", "empty")]
                    self.assertGreater(min(drawn), 0, "an empty bowl is still drawn")
                    looks = {numpy.asarray(pygame.surfarray.array3d(art[k])).tobytes() for k in art}
                    self.assertEqual(len(looks), 3, "the three differ")
        pet = self.pet("DINOKUN", 0, "Color")
        self.assertIsNone(art_overrides.meter_art("strength", pet))
        self.assertIsNone(art_overrides.meter_art("happiness", pet))
        self.assertIsNone(art_overrides.meter_art("hunger", None))

    def test_a_module_with_no_meter_art_keeps_hearts(self):
        for module in ("TWIN", "IC"):
            pet = self.pet(module)
            self.assertIsNone(art_overrides.meter_art("hunger", pet), module)


class InventoryHandsEachPetItsOwn(unittest.TestCase):
    """The default Food is one inventory entry; each Digimon that eats it
    gets its own module's frames, or the default in its format."""

    def test_two_modules_two_sets(self):
        from scenes.scene_inventory import SceneInventory
        root = temp_dir("art_inv_")
        own = os.path.join(root, "OWN")
        frames(os.path.join(own, "overrides", "food"), numbers=(1, 2, 3))
        runtime_globals.game_modules["ARTOWN"] = SimpleNamespace(folder_path=own)
        runtime_globals.game_modules["ARTDEF"] = SimpleNamespace(folder_path=os.path.join(root, "DEF"))
        pets = [SimpleNamespace(module="ARTOWN", device_version=1, sprite_format="Color"),
                SimpleNamespace(module="ARTDEF", device_version=1, sprite_format="HD")]
        saved = game_globals.pet_list
        game_globals.pet_list = pets
        art_overrides.clear_cache()
        try:
            item = SimpleNamespace(game_item=runtime_globals.default_items["protein"],
                                   icon=pygame.Surface((48, 48), pygame.SRCALPHA), anim_path=None)
            SceneInventory._setup_use_animation(None, item, pets, "food")
            entries = runtime_globals.game_pet_eating
            self.assertEqual([f is not None for f in entries[0]["item_frames"]], [True, True, True, False])
            self.assertIs(entries[1]["item_frames"][0],
                          art_overrides.load_frames(os.path.join(DEFAULTS, "food_hd"))[0])
        finally:
            game_globals.pet_list = saved
            runtime_globals.game_pet_eating = {}
            runtime_globals.game_modules.pop("ARTOWN", None)
            runtime_globals.game_modules.pop("ARTDEF", None)


if __name__ == "__main__":
    unittest.main()
