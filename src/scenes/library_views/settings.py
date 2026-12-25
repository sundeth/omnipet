"""
The Library's SETTINGS tab (scene_settingsmenu before): the sections down the
left, the focused section's rows beside them, so a setting is one move away
from its section. The sections and their rows are the old scene's own
(``utils.settings_options.get_sections``: what a row shows and what LEFT/RIGHT
do to it); Secrets is a tab of its own.

UP/DOWN choose a section (its rows show at once), RIGHT or A go into them,
LEFT/RIGHT change a value, A changes it forward or opens the row (Change
Mode, Replay Tutorial, Remap Input, Test Graphics leave for their scenes;
Window Size and Backgrounds open here). B steps back to the sections.

No label is cut (owner, 2026-11-20): the sections' column fits "Backgrounds".
A row whose label and "< value >" do not fit side by side (Evolution Music
and Flashy Effects with OFF; the audit of 2026-11-24 found the arrow over
"Evolution Music"'s c) takes two lines: the label, then the value and its
arrows at the right. A toggle is measured with OFF, its wider value, so it
does not change height when it is switched.
"""
import pygame

from core import game_globals, runtime_globals
from scenes.library_views.base import Pane
from ui import library_kit as kit
from utils.utils_unlocks import get_unlocked_backgrounds

NOTES = {"background": "The main screen's background",
         "game_mode": "Free Mode or Progress Mode: choose again"}


class SettingsPane(Pane):
    COL = 84                 # the sections' column: the longest name whole
    ROW_H, TALL_H, ROW_GAP = 19, 31, 3     # a row, a row of two lines, between them
    ARROW_W = 11

    def _value_w(self, row):
        """The room a row's value takes: its own, or OFF's for a toggle."""
        width = kit.twidth(str(row["get"]()))
        if row.get("type") == "toggle":
            width = max(width, kit.twidth("OFF"), kit.twidth("ON"))
        return width

    def _tall(self, row, w):
        """Whether *row* needs two lines: its label, the value and both
        arrows do not fit side by side in *w*."""
        if not row.get("get"):
            return False
        need = 5 + kit.twidth(row["label"]) + 3 + self.ARROW_W + 2 + self._value_w(row) + 2 + self.ARROW_W + 2
        return need > w

    def __init__(self, view):
        super().__init__(view)
        from utils.settings_options import get_sections
        sections = get_sections()
        self.secs = []
        for main in sections["main"]["options"]:
            if main["key"] == "unlockables":
                continue
            rows = sections.get(main["key"], {}).get("options", [])
            # Change Mode is a button of its own in the sections' column, not
            # a row inside Gameplay (owner, 2026-11-20)
            mode = [row for row in rows if row.get("key") == "game_mode"]
            self.secs.append({"key": main["key"], "label": main["label"],
                              "rows": [row for row in rows if row.get("key") != "game_mode"]})
            if mode:
                self.secs.append({"key": "game_mode", "label": mode[0].get("label", "Change Mode"), "rows": []})
        memory = view.scene.memory.get("settings", (0, 0, 0))
        self.sec = min(memory[0], len(self.secs) - 1)
        self.col = memory[2] if self.secs[self.sec]["rows"] else 0
        self.opt = min(memory[1], max(0, len(self.secs[self.sec]["rows"]) - 1))
        self.level = "rows"                # rows, background, window
        self.swap_t = 0.0
        self.backgrounds = []
        for module in runtime_globals.game_modules.values():
            for bg in get_unlocked_backgrounds(module.name, getattr(module, "backgrounds", [])):
                self.backgrounds.append((module.name, bg["name"], bg.get("label", bg["name"])))
        for bg in (getattr(game_globals, "shop_backgrounds", None) or {}).values():
            name = bg.get("name") or bg.get("id", "")
            self.backgrounds.append(("shop", name, bg.get("label", name)))
        self.bg = 0
        self.presets, self.preset = [], 0

    @property
    def deep(self):
        return self.col == 1 or self.level != "rows"

    def state(self):
        sec = self.secs[self.sec]
        for row in sec["rows"]:
            if row.get("label_now"):          # Updates' button: what it does now
                row["label"] = row["label_now"]()
        return (*(str(row["get"]()) if row.get("get") else row["label"] for row in sec["rows"]),
                self._update_line(sec))

    @staticmethod
    def _update_line(sec):
        """Where a game update stands (the Updates section only)."""
        if sec["key"] != "updates":
            return ""
        from services import update_service
        return update_service.status_text()

    def hidden(self):
        self.view.scene.memory["settings"] = (self.sec, self.opt, self.col)
        if self.level == "background":
            self.level = "rows"
            self.view.scene.show_room(False)

    # ------------------------------------------------------------ input
    def move(self, dx, dy):
        self.line = None
        if self.level == "background":
            if dx:
                self.change_background(dx)
            return True
        if self.level == "window":
            if dx and self.presets:
                self.preset = (self.preset + dx) % len(self.presets)
                self.sound()
            return True
        rows = self.secs[self.sec]["rows"]
        if self.col == 0:
            if dy:
                if not 0 <= self.sec + dy < len(self.secs):
                    return False
                self.sec += dy
                self.opt, self.swap_t = 0, self.t
                self.sound()
                self.busy()
                return True
            if dx > 0 and rows:
                self.col = 1
                self.sound()
            return True
        if dy:
            if dy < 0 and self.opt == 0:
                return False
            if self.opt + dy < len(rows):
                self.opt += dy
                self.sound()
            return True
        self.change(dx)
        return True

    def dragged(self, sx, sy):
        pass

    def waits(self):
        # a value changes in place: at once (and again, quickly)
        return not (self.level == "rows" and self.col == 1
                    and self.secs[self.sec]["rows"][self.opt].get("get"))

    def go_section(self, index):
        if (self.col, self.sec) != (0, index):
            self.col, self.sec, self.opt, self.swap_t, self.line = 0, index, 0, self.t, None
            self.busy()

    def go_row(self, index):
        if (self.col, self.opt) != (1, index):
            self.col, self.opt, self.line = 1, index, None

    def change(self, d):
        """LEFT/RIGHT (or A, forward) on the focused row."""
        row = self.secs[self.sec]["rows"][self.opt]
        self.busy()
        if not row.get("enabled", True):
            return self.nope(f"{row['label']}: not in fullscreen")
        if row["type"] == "action":
            if d > 0 and row.get("run"):
                self.run(row)
            elif d > 0:
                self.activate(row["key"])
            return
        row["set"](d > 0)
        self.sound()

    def press(self):
        self.busy()
        if self.level == "background":
            return self.toggle_highres()
        if self.level == "window":
            return self.apply_window()
        sec = self.secs[self.sec]
        if self.col == 0:
            if sec["rows"]:
                self.col = 1
                self.sound()
            else:
                self.activate(sec["key"])
        else:
            self.change(1)

    def start(self):
        if self.level == "window":
            self.apply_window()

    def select(self):
        if self.level == "background":
            self.toggle_highres()

    def back(self):
        self.busy()
        if self.level == "background":
            self.view.scene.show_room(False)
            self.level = "rows"
        elif self.level == "window":
            self.level = "rows"
        elif self.col == 1:
            self.col, self.line = 0, None
        else:
            return False
        self.sound("cancel")
        return True

    def run(self, row):
        """A row that does its own work; one with ``confirm`` asks first."""
        if row.get("confirm") and self.line != row["confirm"]:
            self.line = row["confirm"]
            return self.sound()
        self.line = None
        if row["run"]():
            self.sound()
        else:
            self.nope()

    def activate(self, key):
        """A row that opens something (the old settings scene's _on_option_activate)."""
        scene = self.view.scene
        self.sound()
        if key == "background":
            if not self.backgrounds:
                return self.nope("No backgrounds unlocked")
            self.bg = next((i for i, (mod, name, _l) in enumerate(self.backgrounds)
                            if name == game_globals.game_background and mod == game_globals.background_module_name), 0)
            self.level = "background"
            scene.show_room(True)
        elif key == "window_size":
            from utils import display_utils
            cfg = game_globals.configuration
            self.presets = display_utils.available_window_presets()
            current = (cfg.window_width, cfg.window_height)
            self.preset = self.presets.index(current) if current in self.presets else 0
            self.level = "window"
        elif key == "game_mode":
            game_globals.setup_input = False
            game_globals.setup_graphics = False
            game_globals.setup_game_mode = True
            game_globals.skip_tutorial_on_mode_switch = bool(game_globals.pet_list)
            scene.leave("setup")
        elif key == "remap_input":
            game_globals.setup_input = True
            game_globals.setup_graphics = False
            scene.leave("setup")
        elif key == "test_graphics":
            game_globals.setup_input = False
            game_globals.setup_graphics = True
            scene.leave("setup")
        elif key == "replay_tutorial":
            game_globals.show_tutorial = True
            scene.leave("tutorial")
        elif key == "notification_settings":
            from services import android_progress
            android_progress.open_notification_settings()

    def change_background(self, d):
        self.bg = (self.bg + d) % len(self.backgrounds)
        mod, name, _label = self.backgrounds[self.bg]
        game_globals.game_background = name
        game_globals.background_module_name = mod
        self.view.scene.window_background.load_sprite(False)
        self.sound()
        self.busy()

    def toggle_highres(self):
        game_globals.background_high_res = not game_globals.background_high_res
        self.view.scene.window_background.load_sprite(False)
        self.sound()

    def apply_window(self):
        if not self.presets:
            return
        from utils import display_utils
        self.sound()
        self.level = "rows"
        # (the scene rebuilds itself when the render resolution changed)
        display_utils.apply_window_size(*self.presets[self.preset])

    def describe(self):
        if self.line:
            return self.line
        if self.level == "background":
            return "LEFT/RIGHT changes it, A high-res"
        if self.level == "window":
            return "LEFT/RIGHT the size, A applies it"
        sec = self.secs[self.sec]
        if sec["key"] == "updates":
            return self._update_line(sec)
        if self.col == 0:
            return NOTES.get(sec["key"]) or f"{sec['label']}: {len(sec['rows'])} settings"
        row = sec["rows"][self.opt]
        return f"{row['label']}: LEFT less, RIGHT more" if row.get("get") else f"{row['label']}: A opens it"

    # ------------------------------------------------------------ drawing
    def draw(self, canvas, ox, oy, P, dt, active):
        if self.level == "background":
            return self.draw_background(canvas, ox, oy, P)
        if self.level == "window":
            return self.draw_window(canvas, ox, oy, P, active)
        focus_rect = None
        # eight sections (Android's, with System and Updates) stand closer
        pitch, height = (24, 21) if len(self.secs) < 8 else (22, 19)
        for i, sec in enumerate(self.secs):
            k = self.pop(i)
            home = pygame.Rect(ox, oy + i * pitch, self.COL, height)
            on = i == self.sec
            r = kit.plate(canvas, home.move(-int((1 - k) * 16), 0), P, dim=not on, cut=3)
            kit.T(canvas, sec["label"], r.x + 4, r.y + 7, P["title"] if on else P["text"])
            self.hit(home, self.press, lambda i=i: self.go_section(i))
            if on:
                canvas.fill(P["title"], (r.right, r.centery - 1, 3, 2))
                if active and self.col == 0:
                    focus_rect = home
        sec = self.secs[self.sec]
        k = kit.ease((self.t - self.swap_t) / 0.14)
        x0 = ox + self.COL + 3
        w = self.w - self.COL - 3
        slide = int((1 - k) * 10)
        if not sec["rows"]:
            r = kit.plate(canvas, (x0 + slide, oy, w, 45), P, dim=True)
            for n, line in enumerate(kit.wrap(NOTES.get(sec["key"], ""), w - 16)):
                kit.T(canvas, line, r.x + 8, r.y + 9 + n * (kit.cap_height() + 4), P["text"])
            b = kit.chip(canvas, P, r.x + 8, r.bottom + 6, "OPEN", width=52, lit=active and self.col == 0)
            self.hit(b, lambda: self.activate(sec["key"]))
        top = oy
        for n, row in enumerate(sec["rows"]):
            tall = self._tall(row, w)
            home = pygame.Rect(x0, top, w, self.TALL_H if tall else self.ROW_H)
            top = home.bottom + self.ROW_GAP
            focused = active and self.col == 1 and n == self.opt
            enabled = row.get("enabled", True)
            r = kit.plate(canvas, home.move(slide + (self.shake() if focused else 0), 0), P, cut=3, dim=not enabled,
                          pressed=focused and self.pressed())
            kit.T(canvas, row["label"], r.x + 5, r.y + 6, (P["highlight"] if focused else P["text"]) if enabled else P["dim"])
            if row.get("get"):
                value = str(row["get"]())
                # < value >: both arrows always there, each its own button
                # (owner, 2026-11-20: "no obvious way to decrease"); the
                # value's room is the row's widest (a toggle's OFF), so the
                # arrows stay put when it changes; a tall row has them under
                # its label
                vw = self._value_w(row)
                vy = r.y + (15 if tall else 3)
                kit.T(canvas, value, r.right - 15 - (vw - kit.twidth(value)) // 2, vy + 3, P["title"], "r")
                less = kit.arrow_button(canvas, P, pygame.Rect(r.right - 15 - vw - 13, vy, self.ARROW_W, 13), -1,
                                        lit=focused, dim=not enabled)
                more = kit.arrow_button(canvas, P, pygame.Rect(r.right - 13, vy, self.ARROW_W, 13), 1,
                                        lit=focused, dim=not enabled)
                self.hit(home, lambda n=n: self.go_row(n), lambda n=n: self.go_row(n), press=False, wait=False)
                self.hit(pygame.Rect(less.right, home.y, vw // 2 + 2, home.h), lambda: self.change(-1),
                         lambda n=n: self.go_row(n), press=False, wait=False)
                self.hit(pygame.Rect(less.right + vw // 2 + 2, home.y, more.x - less.right - vw // 2 - 2, home.h),
                         lambda: self.change(1), lambda n=n: self.go_row(n), press=False, wait=False)
                self.hit(less.inflate(2, 6), lambda: self.change(-1), lambda n=n: self.go_row(n), wait=False)
                self.hit(more.inflate(2, 6), lambda: self.change(1), lambda n=n: self.go_row(n), wait=False)
            else:
                kit.arrow(canvas, r.right - 6, r.centery, 1, P["title"] if enabled else P["dim"], 3)
                self.hit(home, lambda: self.change(1), lambda n=n: self.go_row(n))
            if focused:
                focus_rect = home
        if active and focus_rect is not None:
            self.cursor.draw(canvas, focus_rect, P, self.t, dt)

    def draw_background(self, canvas, ox, oy, P):
        """The background itself shows behind the Library; a plate names it."""
        _mod, _name, label = self.backgrounds[self.bg]
        r = kit.plate(canvas, (ox, oy + self.h - 44, self.w, 44), P)
        less = kit.arrow_button(canvas, P, pygame.Rect(r.x + 5, r.y + 4, 19, 19), -1)
        more = kit.arrow_button(canvas, P, pygame.Rect(r.right - 24, r.y + 4, 19, 19), 1)
        kit.T(canvas, label, r.centerx, r.y + 10, P["title"], "c", maxw=r.w - 56)
        kit.T(canvas, f"{self.bg + 1}/{len(self.backgrounds)}", r.x + 14, r.y + 28, P["dim"])
        on = game_globals.background_high_res
        kit.T(canvas, f"High-Res {'ON' if on else 'OFF'}", r.right - 14, r.y + 28, P["title"] if on else P["text"], "r")
        self.hit(less, lambda: self.change_background(-1), wait=False)
        self.hit(more, lambda: self.change_background(1), wait=False)
        self.hit(pygame.Rect(r.centerx, r.y + 22, r.w // 2, 22), self.toggle_highres, wait=False)

    def draw_window(self, canvas, ox, oy, P, active):
        cfg = game_globals.configuration
        r = kit.plate(canvas, (ox + 16, oy + 20, self.w - 32, 110), P)
        kit.T(canvas, "WINDOW SIZE", r.centerx, r.y + 10, P["title"], "c")
        if self.presets:
            w, h = self.presets[self.preset]
            kit.L(canvas, f"{w}x{h}", r.centerx, r.y + 34, P["highlight"], "c", dot=2)
            if (w, h) == (cfg.window_width, cfg.window_height):
                kit.T(canvas, "current", r.centerx, r.y + 56, P["dim"], "c")
            less = kit.arrow_button(canvas, P, pygame.Rect(r.x + 8, r.y + 31, 19, 21), -1)
            more = kit.arrow_button(canvas, P, pygame.Rect(r.right - 27, r.y + 31, 19, 21), 1)
            self.hit(less, lambda: self.move(-1, 0), wait=False)
            self.hit(more, lambda: self.move(1, 0), wait=False)
        kit.T(canvas, "The game is scaled to fit", r.centerx, r.y + 70, P["dim"], "c")
        b = kit.chip(canvas, P, r.centerx - 26, r.bottom - 28, "APPLY", width=52, lit=active, pressed=self.pressed())
        self.hit(b, self.apply_window)
