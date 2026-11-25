"""
Setup board (UI rework 3.0, 2026-11-21: system_mockups.py, SETUP): what the
first-run Setup shows on the BLUE frame over the boot screen's background.

A rail of its five steps (WELCOME, CONTROLS, SCREEN, MODE, ACCOUNT) and the
step's page: a stylised WELCOME TO + the logo's OMNIPET (owner: no logo, "we
could use the Omnipet part of the logo sprite"); the button to press, large,
over a chip for each of the twelve; the graphics test. Its buttons are real
FrameButtons of the scene; ``ModeChooser`` is the two game modes' plates.

Drawn at 1x, scaled whole, and only when what it shows changed: while the
graphics test runs that is three times a second, so the test measures its own
frames and not this picture.
"""
import random

import pygame

from core import constants
from ui import frame_fields, library_kit as kit
from ui import pixel_art, press
from ui.components.component import UIComponent
from ui.scene_palette import TITLE_COLORS, scene_palette
from ui.ui_constants import TITLE_FONT
from utils.asset_utils import base_font, image_load

STEPS = ("WELCOME", "CONTROLS", "SCREEN", "MODE", "ACCOUNT")
STEP_OF = {"welcome": 0, "input_intro": 1, "input_detect": 1, "input_mapping": 1, "input_complete": 1,
           "graphics_test": 2, "graphics_confirm": 2, "game_mode": 3, "account_select": 4}

LOGO_240 = "assets/brand/omnipet_logo_1x.png"
#: The graphics step's preview: the test's twelve sprites, as hearts at the
#: art's own 24 px (the test's canvas is hidden and can be any size)
PREVIEW_HEART = "assets/pet/heart_full.png"
PREVIEW_COUNT = 12
#: In the logo's 240 px picture (the owner's drawing of 2026-11-24): the word
#: OMNIPET and the rule under it, each with its shadow
WORD_RECT, RULE_RECT = (77, 148, 88, 18), (77, 168, 87, 6)

WHITE = (255, 255, 255)
DONE = (150, 205, 235)
#: The game modes' names (owner, 2026-11-24: "more clear"): the frame's bright
#: yellow, apart from the white text under them on the blue plates
MODE_NAME = TITLE_COLORS["YELLOW_BRIGHT"]
SHADE = (10, 52, 92)

MODES = (("PROGRESSION MODE", "Allows access to the Arena and the entire Shop, accumulate Coins by playing the "
          "game and progressing through the modules. Perfect for all players!"),
         ("FREE MODE", "All modules and features unlocked at start, no access to the Arena, limited access to "
          "the Shop. Great for module developers and offline users."))


def palette(manager):
    """The frame's own blue plates, with white where its title colour would
    vanish on the blue background."""
    P = dict(kit.palette(manager))
    own = scene_palette(manager.theme, manager.get_theme_colors())
    for role in ("panel_light", "panel", "panel_shadow", "line", "highlight"):
        P[role] = own[role]
    P["title"], P["text"], P["dim"] = WHITE, (232, 240, 246), (166, 190, 208)
    return P


class SetupBoard(UIComponent):
    RECT = (0, 24, 240, 200)
    #: The step's page starts here on the canvas (under the rail)
    PAGE_Y = 24

    def __init__(self, scene):
        super().__init__(*self.RECT)
        self.scene = scene
        self.is_dynamic = True
        self.t = 0.0
        self.page_t = 0.0
        self._phase = None
        self._key = None
        self._art = None
        self._heart = None

    # ------------------------------------------------------------ each frame
    def update(self):
        dt = 1.0 / max(1, constants.FRAME_RATE)
        self.t += dt
        phase = self.scene.phase
        if phase != self._phase:
            if STEP_OF.get(phase) != STEP_OF.get(self._phase):
                self.page_t = 0.0
            self._phase = phase
        self.page_t += dt
        key = self._state(phase)
        if key != self._key or (phase == "welcome" and self.page_t < 1.0):
            self._key = key
            self.needs_redraw = True

    def _state(self, phase):
        scene = self.scene
        beat = None
        if phase == "input_mapping":
            beat = int(self.t * 1.6) % 2
        elif phase == "graphics_test":
            beat = int(self.t * 3)
        elif phase == "graphics_confirm":
            beat = scene.test_message_timer // max(1, constants.FRAME_RATE)
        return phase, scene.heading, scene.subheading, scene.current_button_index, beat, scene.show_rail

    # ------------------------------------------------------------ drawing
    def _pictures(self):
        if self._art is None:
            scale = pygame.transform.scale
            logo = image_load(LOGO_240).convert_alpha()
            word = scale(logo.subsurface(WORD_RECT), (WORD_RECT[2] * 2, WORD_RECT[3] * 2))
            rule = scale(logo.subsurface(RULE_RECT), (RULE_RECT[2] * 2, RULE_RECT[3] * 2))
            font = base_font(TITLE_FONT, 16)
            ink, shade = font.render("WELCOME TO", False, WHITE), font.render("WELCOME TO", False, SHADE)
            welcome = pygame.Surface((ink.get_width() + 1, ink.get_height() + 1), pygame.SRCALPHA)
            welcome.blit(shade, (1, 1))
            welcome.blit(ink, (0, 0))
            self._art = (word, rule, welcome)
        return self._art

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        canvas = pygame.Surface(self.RECT[2:], pygame.SRCALPHA)
        if self.manager:
            P = palette(self.manager)
            phase = self.scene.phase
            if self.scene.show_rail:
                self._rail(canvas, P, STEP_OF.get(phase, 0))
            if phase == "welcome":
                self._welcome(canvas)
            elif phase in ("input_intro", "input_detect", "input_mapping", "input_complete"):
                self._controls(canvas, P, phase)
            elif phase in ("graphics_test", "graphics_confirm"):
                self._screen(canvas, P, phase)
            elif phase == "account_select":
                kit.T(canvas, "THIS DEVICE IS LINKED", 120, 36, P["dim"], "c")
        return pixel_art.upscale(canvas, scale)

    @staticmethod
    def _rail(canvas, P, step):
        width = 46
        for i, word in enumerate(STEPS):
            color = P["title"] if i == step else DONE if i < step else P["panel_shadow"]
            canvas.fill(color, (5 + i * width, 4, width - 3, 3))
        kit.T(canvas, STEPS[step], 5, 11, P["title"])
        kit.T(canvas, f"{step + 1}/{len(STEPS)}", 235, 11, P["dim"], "r")

    def _welcome(self, canvas):
        word, rule, welcome = self._pictures()
        grow = kit.ease(self.page_t / 0.22)
        canvas.blit(welcome, (120 - welcome.get_width() // 2, 46 + int((1 - grow) * 4)))
        x, y = 120 - word.get_width() // 2, 70
        shown = int(word.get_width() * kit.ease((self.page_t - 0.15) / 0.45))
        if shown > 0:
            canvas.blit(word, (x, y), (0, 0, shown, word.get_height()))
        opened = int(rule.get_width() * kit.ease((self.page_t - 0.5) / 0.3))
        if opened > 0:
            left = (rule.get_width() - opened) // 2
            canvas.blit(rule, (x + left, y + 40), (left, 0, opened, rule.get_height()))

    def _controls(self, canvas, P, phase):
        scene = self.scene
        buttons = scene.INPUT_BUTTONS
        mapped = scene.current_button_index if phase == "input_mapping" else (
            len(buttons) if phase == "input_complete" else 0)
        if phase == "input_mapping" and mapped < len(buttons):
            kit.T(canvas, "PRESS", 120, 32, P["dim"], "c")
            word = frame_fields.lcd_caps(buttons[mapped])
            bob = 1 if int(self.t * 1.6) % 2 else 0
            kit.L(canvas, word, 120, 40 - bob, P["title"], "c", 4)
        else:
            kit.T(canvas, scene.heading, 120, 42, P["title"], "c", maxw=228)
            for k, line in enumerate(kit.wrap(scene.subheading, 220)[:2]):
                kit.T(canvas, line, 120, 58 + k * 12, P["text"], "c")
        for i, word in enumerate(buttons):
            r = pygame.Rect(6 + (i % 4) * 57, 98 + (i // 4) * 20, 56, 17)
            done, now = i < mapped, phase == "input_mapping" and i == mapped
            kit.plate(canvas, r, P, focused=now, dim=not (done or now), cut=3)
            ink = P["title"] if done else P["highlight"] if now else P["dim"]
            kit.T(canvas, word, r.centerx, r.y + 5, ink, "c")

    def _screen(self, canvas, P, phase):
        scene = self.scene
        stage = pygame.Rect(6, self.PAGE_Y, 228, 112)
        kit.well(canvas, stage, P)
        if self._heart is None:
            self._heart = image_load(PREVIEW_HEART).convert_alpha()
        inner = stage.inflate(-4, -4)
        # A new place for each sprite at each redraw (three a second), still
        # once the test is over
        places = random.Random(int(self.t * 3) if phase == "graphics_test" else 0)
        for _ in range(PREVIEW_COUNT):
            canvas.blit(self._heart, (places.randint(inner.x, inner.right - self._heart.get_width()),
                                      places.randint(inner.y, inner.bottom - self._heart.get_height())))
        if phase == "graphics_test":
            samples = scene.test_fps_samples
            kit.T(canvas, "TESTING...", 10, 143, P["title"])
            if samples:
                kit.T(canvas, f"{int(sum(samples) / len(samples))} FPS", 230, 143, P["dim"], "r")
        else:
            kit.T(canvas, scene.subheading, 120, 143, P["title"], "c", maxw=224)

    def describe(self):
        scene = self.scene
        phase = scene.phase
        if scene.checking_account:
            return "Checking saved account..."
        if phase == "input_mapping" and scene.current_button_index < len(scene.INPUT_BUTTONS):
            return f"Press the button you want as {scene.INPUT_BUTTONS[scene.current_button_index]}"
        if phase in ("input_intro", "input_detect", "input_complete"):
            return scene.subheading
        if phase == "graphics_test":
            return "Testing your screen"
        if phase == "graphics_confirm":
            left = max(0, scene.test_message_timer // max(1, constants.FRAME_RATE))
            return f"Keeping this in {left} s"
        if phase == "game_mode":
            return "Change it later in Settings"
        return ""


class ModeChooser(UIComponent):
    """The two game modes as plates: arrows or hovering choose, A or a press
    on the chosen one confirms (a tap on the other one chooses it first)."""

    RECT = (0, 24, 240, 200)
    PLATES = ((6, 26, 228, 83), (6, 113, 228, 83))

    def __init__(self, on_select_callback=None):
        super().__init__(*self.RECT)
        self.focusable = True
        self.is_dynamic = True
        self.own_press = True
        self.selected_index = 0
        self.on_select_callback = on_select_callback
        self.cursor = kit.Cursor()
        self.t = 0.0
        self._beat = None

    def update(self):
        dt = 1.0 / max(1, constants.FRAME_RATE)
        self.t += dt
        beat = int(self.t * 2)
        if self.t < 0.5 or self.cursor.moving or beat != self._beat:
            self._beat = beat
            self.needs_redraw = True

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        canvas = pygame.Surface(self.RECT[2:], pygame.SRCALPHA)
        if self.manager:
            P = palette(self.manager)
            for i, (name, text) in enumerate(MODES):
                grow = kit.ease((self.t - i * 0.06) / 0.22)
                r = pygame.Rect(self.PLATES[i]).move(int((1 - grow) * 8), 0)
                lit = i == self.selected_index
                kit.plate(canvas, r, P, focused=lit)
                kit.T(canvas, name, r.x + 6, r.y + 4, MODE_NAME if lit else kit.mix(MODE_NAME, P["panel"], 0.3))
                for k, line in enumerate(kit.wrap(text, r.w - 12)):
                    kit.T(canvas, line, r.x + 6, r.y + 15 + k * 11, P["text"] if lit else P["dim"])
            dt = 1.0 / max(1, constants.FRAME_RATE)
            self.cursor.draw(canvas, self.PLATES[self.selected_index], P, self.t, dt)
        return pixel_art.upscale(canvas, scale)

    def _index_at(self, pos):
        scale = self.manager.ui_scale if self.manager else 1
        local = ((pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale)
        for i, plate in enumerate(self.PLATES):
            if pygame.Rect(plate).collidepoint(local):
                return i
        return None

    def _choose(self, index):
        if index != self.selected_index:
            self.selected_index = index
            from core import runtime_globals
            runtime_globals.game_sound.play("menu")
            self.needs_redraw = True

    def _confirm(self):
        from core import runtime_globals
        runtime_globals.game_sound.play("menu")
        index = self.selected_index
        if self.on_select_callback:
            press.then(self, self.PLATES[index], lambda: self.on_select_callback(index))

    def handle_mouse_click(self, mouse_pos, action="LCLICK"):
        return self.handle_event(("LCLICK", {"pos": mouse_pos}))

    def handle_event(self, event):
        if not self.visible or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if event_type == "MOUSE_MOTION":
            index = self._index_at(data["pos"]) if data and "pos" in data else None
            if index is not None:
                self._choose(index)
            return index is not None
        if event_type == "LCLICK":
            index = self._index_at(data["pos"]) if data and "pos" in data else None
            if index is None:
                return False
            if index != self.selected_index:
                self._choose(index)
            else:
                self._confirm()
            return True
        if event_type in ("UP", "DOWN"):
            self._choose(1 - self.selected_index)
            return True
        if event_type in ("A", "START"):
            self._confirm()
            return True
        return False
