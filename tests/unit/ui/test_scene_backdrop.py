"""A reworked scene's motif (ui.scene_backdrop; owner, 2026-11-10: each
scene "can have its own design motif"; the inventory "less blocky").

The frame paints one faint, still motif behind the content; the item list
(opaque, rendered only when it changes) draws over its own piece of it, so
the motif runs on unbroken; the list's rows have cut corners and the row in
focus is framed by the cursor's corners, not a full outline.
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
for path in (SRC, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)
os.chdir(REPO_ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((240, 240))

from core import runtime_globals  # noqa: E402
from ui import pixel_art, scene_backdrop  # noqa: E402
from ui.scene_palette import scene_palette  # noqa: E402
from ui.ui_manager import UIManager  # noqa: E402

KEY = (255, 0, 255)


def manager(motif="grid", theme="BLUE"):
    runtime_globals.SCREEN_WIDTH = runtime_globals.SCREEN_HEIGHT = 240
    runtime_globals.UI_SCALE = 1
    made = UIManager(theme)
    made.scene_motif = motif
    return made


def colours(surface):
    w, h = surface.get_size()
    return {tuple(surface.get_at((x, y)))[:3] for x in range(w) for y in range(h)}


class Backdrop(unittest.TestCase):
    def test_it_fills_the_ui_square_and_is_made_once(self):
        ui = manager()
        picture = scene_backdrop.backdrop(ui, "grid")
        self.assertEqual(picture.get_size(), (240 * ui.ui_scale, 240 * ui.ui_scale))
        self.assertIs(scene_backdrop.backdrop(ui, "grid"), picture)

    def test_every_motif_is_faint(self):
        """The background and one or two tones a small step from it."""
        ui = manager()
        palette = scene_palette(ui.theme, ui.get_theme_colors())
        ground = tuple(palette["background"][:3])
        for motif in scene_backdrop.MOTIFS:
            with self.subTest(motif=motif):
                tones = colours(scene_backdrop.backdrop(ui, motif))
                self.assertIn(ground, tones)
                self.assertIn(len(tones), (2, 3))
                for tone in tones:
                    self.assertLessEqual(max(abs(a - b) for a, b in zip(tone, ground)), 20)

    def test_no_motif_is_the_plain_background(self):
        ui = manager()
        self.assertEqual(len(colours(scene_backdrop.backdrop(ui, None))), 1)

    def test_a_component_takes_its_own_piece(self):
        ui = manager()
        whole = scene_backdrop.backdrop(ui, "grid")
        component = SimpleNamespace(manager=ui, base_rect=pygame.Rect(4, 24, 100, 60),
                                    rect=pygame.Rect(4, 24, 100, 60))
        piece = scene_backdrop.area(component)
        self.assertEqual(piece.get_size(), (100, 60))
        for x, y in ((0, 0), (37, 21), (99, 59)):
            self.assertEqual(piece.get_at((x, y)), whole.get_at((4 + x, 24 + y)))

    def test_a_scene_without_one_gives_none(self):
        ui = manager()
        del ui.scene_motif
        component = SimpleNamespace(manager=ui, base_rect=pygame.Rect(0, 0, 10, 10), rect=pygame.Rect(0, 0, 10, 10))
        self.assertIsNone(scene_backdrop.area(component))


class Shapes(unittest.TestCase):
    def test_a_cut_a_side(self):
        colors = ((1, 1, 1), (2, 2, 2), (3, 3, 3), (4, 4, 4))
        block = pixel_art.bevel_shape(40, 20, colors, left="point", right="point", cut=(4, 6))
        self.assertEqual(block.get_at((3, 0))[3], 0)        # the left corner cut 4
        self.assertNotEqual(block.get_at((4, 0))[3], 0)
        self.assertEqual(block.get_at((34, 0))[3], 0)       # the right one cut 6
        self.assertNotEqual(block.get_at((33, 0))[3], 0)
        same = pixel_art.bevel_shape(40, 20, colors, left="point", right="point", cut=5)
        self.assertEqual(same.get_at((4, 0))[3], 0)
        self.assertEqual(same.get_at((35, 0))[3], 0)


class ItemListLook(unittest.TestCase):
    def make(self, motif="grid"):
        from ui.components.item_list import ItemList
        ui = manager(motif)
        items = [SimpleNamespace(game_item=SimpleNamespace(name=f"Item {n}", id=f"i{n}"), icon=None, quantity=n + 1,
                                 amount_text=str(n + 1)) for n in range(2)]
        widget = ItemList(4, 24, 232, 156)
        ui.add_component(widget)
        widget.set_items(items)
        return ui, widget

    def test_the_motif_runs_on_under_the_list(self):
        ui, widget = self.make()
        picture = widget.render()
        self.assertNotIn(KEY, colours(picture))
        whole = scene_backdrop.backdrop(ui, "grid")
        # Below the two rows the list shows the scene's backdrop, pixel for pixel
        for x, y in ((40, 130), (120, 150), (200, 120)):
            self.assertEqual(tuple(picture.get_at((x, y)))[:3], tuple(whole.get_at((4 + x, 24 + y)))[:3])

    def test_rows_have_cut_corners(self):
        _ui, widget = self.make()
        picture = widget.render()
        row = widget._row_rect(0)
        palette = widget._palette()
        ground = {tuple(palette["background"][:3])} | colours(scene_backdrop.backdrop(widget.manager, "grid"))
        for corner in ((row.left, row.top), (row.right - 1, row.top),
                       (row.left, row.bottom - 1), (row.right - 1, row.bottom - 1)):
            self.assertIn(tuple(picture.get_at(corner))[:3], ground, corner)
        self.assertNotIn(tuple(picture.get_at((row.right - 1, row.centery)))[:3], ground)
        self.assertNotIn(tuple(picture.get_at((row.left, row.centery)))[:3], ground)

    def test_the_cursor_is_four_corners_not_an_outline(self):
        _ui, widget = self.make()
        widget.focus_visible = lambda: True
        widget.selected_index = 0
        for _ in range(20):
            widget.update()
        picture = widget.render()
        palette = widget._palette()
        highlight = tuple(palette["highlight"][:3])
        row = widget._row_rect(0)
        breath = widget._cursor_breath()
        top = row.top + breath
        lit = [x for x in range(row.left, row.right) if tuple(picture.get_at((x, top)))[:3] == highlight]
        self.assertTrue(lit)
        self.assertLessEqual(len(lit), 2 * widget.CURSOR_ARM)       # two arms, not the whole edge
        self.assertNotEqual(tuple(picture.get_at((row.centerx, top)))[:3], highlight)


if __name__ == "__main__":
    unittest.main()
