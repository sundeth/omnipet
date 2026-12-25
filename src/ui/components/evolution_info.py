"""
Evolution Info - the small window over the Library's evolution tree: what it
takes to become the Digimon the view is on (owner, 2026-11-20: "add with A
press a small window with the evolution requirements").

A page a way in (a route of a Digimon that evolves into it, in the routes'
own order): where from, the two pictures, and what the route asks for
(utils.evolution_text.route_lines). LEFT/RIGHT (or the wheel, or a tap on the
arrows) the next way; A, B or a tap elsewhere closes. The scene sends it every
event while it is open.

Drawn at 1x with the Library's kit and scaled whole; only when it changes.
"""
import pygame

from core import runtime_globals
from ui import library_kit as kit
from ui import pixel_art
from ui.components.component import UIComponent


class EvolutionInfo(UIComponent):
    RECT = (16, 44, 208, 140)
    HEAD = 30                  # the pictures and the names
    ROW = 11
    ROWS = 9

    def __init__(self):
        super().__init__(*self.RECT)
        self.focusable = True
        self.is_dynamic = True
        self.visible = False
        self.on_close = None
        self.title = ""
        self.picture = None
        self.note = ""
        self.pages = []
        self.page = 0
        self._arrows = None        # (left rect, right rect) at 1x, when there are pages to turn

    # ------------------------------------------------------------ state
    def show(self, title, picture, pages, note=""):
        """*pages*: dicts of source (its name as shown), picture, kind and
        lines [(label, value)]; *note* is written when there are none."""
        self.title, self.picture, self.pages, self.note = title, picture, list(pages), note
        self.page = 0
        self.visible = True
        self.needs_redraw = True

    def hide(self):
        self.visible = False
        self.needs_redraw = True

    def describe(self):
        if len(self.pages) > 1:
            return "LEFT/RIGHT: next, A: close"
        return "A or B closes"

    def turn(self, step):
        if len(self.pages) < 2:
            return False
        self.page = (self.page + step) % len(self.pages)
        runtime_globals.game_sound.play("menu")
        self.needs_redraw = True
        return True

    def close(self):
        runtime_globals.game_sound.play("cancel")
        self.hide()
        if self.on_close:
            self.on_close()

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        if not self.visible or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if event_type in ("LEFT", "UP"):
            self.turn(-1)
        elif event_type in ("RIGHT", "DOWN"):
            self.turn(1)
        elif event_type == "SCROLL":
            self.turn(-1 if (data or {}).get("direction") == "UP" else 1)
        elif event_type in ("A", "B", "ENTER", "START", "BACK"):
            self.close()
        elif event_type == "LCLICK":
            pos = (data or {}).get("pos")
            where = self._local(pos) if pos else None
            if where and self._arrows and self._arrows[0].collidepoint(where):
                self.turn(-1)
            elif where and self._arrows and self._arrows[1].collidepoint(where):
                self.turn(1)
            else:
                self.close()
        return True

    def _local(self, pos):
        scale = self.manager.ui_scale if self.manager else 1
        return (pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale

    # ------------------------------------------------------------ drawing
    def _rows(self):
        """The page's lines as rows of (label, value): a value that does not
        fit beside its label goes under it, on as many rows as it needs."""
        lines = self.pages[self.page]["lines"] if self.pages else []
        room = self.RECT[2] - 16
        rows = []
        for label, value in lines:
            if not value or kit.twidth(label) + kit.twidth(value) + 8 <= room:
                rows.append((label, value))
                continue
            rows.append((label, ""))
            rows.extend(("", part) for part in kit.wrap(value, room - 8))
        if len(rows) > self.ROWS:
            rows = rows[:self.ROWS - 1] + [("..", "")]
        return rows

    def _box(self):
        rows = max(1, len(self._rows()))
        h = self.HEAD + 8 + rows * self.ROW + 5
        w = self.RECT[2]
        return pygame.Rect(0, (self.RECT[3] - h) // 2, w, h)

    @staticmethod
    def _sprite(canvas, picture, x, y, P):
        kit.well(canvas, (x, y, 20, 20), P)
        if picture is not None:
            small = kit.fitted(picture, 16)
            canvas.blit(small, (x + 10 - small.get_width() // 2, y + 10 - small.get_height() // 2))

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager:
            return pixel_art.upscale(canvas, scale)
        P = kit.palette(self.manager)
        box = self._box()
        # a dark edge, so the tree's lines do not run into the plate
        canvas.fill(P["background"], box.inflate(4, 4))
        kit.plate(canvas, box, P)
        page = self.pages[self.page] if self.pages else None
        x, y, w = box.x, box.y, box.w
        self._arrows = None
        if page is not None:
            self._sprite(canvas, page["picture"], x + 6, y + 5, P)
            kit.arrow(canvas, x + 33, y + 15, 1, P["title"])
            self._sprite(canvas, self.picture, x + 37, y + 5, P)
            tx = x + 62
            room = w - 62 - 8
            if len(self.pages) > 1:
                count = f"{self.page + 1}/{len(self.pages)}"
                cw = kit.lcd(count, P["dim"]).get_width()
                more = kit.arrow_button(canvas, P, pygame.Rect(x + w - 19, y + 4, 13, 13), 1)
                kit.L(canvas, count, more.x - 3, y + 7, P["dim"], "r")
                less = kit.arrow_button(canvas, P, pygame.Rect(more.x - 3 - cw - 16, y + 4, 13, 13), -1)
                self._arrows = (less.inflate(4, 8), more.inflate(4, 8))
                room -= cw + 38
            kit.T(canvas, "FROM " + page["source"], tx, y + 6, P["text"], maxw=room)
            kind = page.get("kind") or ""
            kw = kit.twidth(kind) + 6 if kind else 0
            kit.T(canvas, self.title, tx, y + 17, P["yellow"], maxw=w - 62 - 8 - kw)
            if kind:
                kit.T(canvas, kind, x + w - 8, y + 17, P["dim"], "r")
        else:
            self._sprite(canvas, self.picture, x + 6, y + 5, P)
            kit.T(canvas, self.title, x + 32, y + 11, P["yellow"], maxw=w - 40)
        canvas.fill(P["line"], (x + 6, y + self.HEAD - 1, w - 12, 1))
        ry = y + self.HEAD + 5
        lines = self._rows()
        if not lines:
            kit.T(canvas, self.note if page is None else "Nothing else is asked", x + 8, ry, P["dim"], maxw=w - 16)
        for label, value in lines:
            if value:
                kit.T(canvas, value, x + w - 8, ry, P["yellow"], "r", maxw=w - 16)
            if label:
                kit.T(canvas, label, x + 8, ry, P["text"], maxw=w - 16)
            ry += self.ROW
        return pixel_art.upscale(canvas, scale)
