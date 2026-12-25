"""
Code form (UI rework 3.0, 2026-11-21): the frame's code screen, the Discord
pairing (Battle > LINK > DISCORD) and a device's codes (scenes.scene_codes).

The boxes are the real CodeEntry in the frame's look (``frame_style``, as the
login scene's) and CONFIRM a FrameButton; what the scene draws round them is a
``FormPicture``. UP / DOWN change the character, LEFT / RIGHT the box, RIGHT
past the last box goes to CONFIRM; a real keyboard types; a mouse or a touch
screen has the on-screen keypad, whose OK sends. An answer goes in the
description bar; a wrong code shakes with a red rim.
"""
import pygame

from core import runtime_globals
from ui import frame_fields, library_kit as kit
from ui import pixel_art, press
from ui.components.code_entry import CodeEntry
from ui.components.component import UIComponent
from ui.components.frame_button import FrameButton


class FormPicture(UIComponent):
    """What a scene paints round the form, once, at 1x: ``paint(canvas, P)``
    on a canvas of the content's size (its y 0 is the screen's y 24)."""

    RECT = (0, 24, 240, 200)

    def __init__(self, paint):
        super().__init__(*self.RECT)
        self.paint = paint

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        canvas = pygame.Surface(self.RECT[2:], pygame.SRCALPHA)
        if self.manager:
            self.paint(canvas, kit.palette(self.manager))
        return pixel_art.upscale(canvas, scale)


class CodeForm:
    #: The longest row of boxes (1x)
    ROOM = 224

    def __init__(self, manager, y, length, on_send, hint, confirm_y, char_h=42):
        self.manager = manager
        self.on_send = on_send
        self.hint = hint
        self.message = None
        spacing = 6 if length <= 4 else 4
        char_w = min(40 if length <= 4 else 32, (self.ROOM - spacing * (length - 1)) // length)
        total = char_w * length + spacing * (length - 1)
        self.entry = CodeEntry((240 - total) // 2, y, length=length, callback=lambda _code: on_send(),
                               char_w=char_w, char_h=char_h, spacing=spacing, blank=True)
        self.entry.frame_style = True
        self.entry.description = hint
        self.confirm = FrameButton(60, confirm_y, 120, "CONFIRM", callback=on_send)
        self.confirm.centered = True
        self.confirm.label_role = "icon"
        self.confirm.description = hint
        manager.add_component(self.entry)
        manager.add_component(self.confirm)
        manager.set_focused_component(self.entry)

    # ------------------------------------------------------------ answers
    def text(self):
        return self.entry.get_text()

    def filled(self):
        return len(self.text()) == self.entry.length

    def say(self, words, wrong=True, bar=None):
        """*words* in the description bar until the next key; *wrong*: in
        red, the boxes rimmed red and shaken."""
        self.message = words
        self.entry.description = self.confirm.description = words
        if bar is not None:
            bar.text_color = frame_fields.palette(self.manager)["error"] if wrong else None
            bar.needs_redraw = True
        self._bar = bar
        if wrong:
            self.entry.frame_error = True
            self.entry.needs_redraw = True
            press.refuse(self.manager, self.entry.rect)

    def _clear(self):
        if self.message is None:
            return
        self.message = None
        self.entry.description = self.confirm.description = self.hint
        self.entry.frame_error = False
        self.entry.needs_redraw = True
        bar = getattr(self, "_bar", None)
        if bar is not None:
            bar.text_color = None
            bar.needs_redraw = True

    # ------------------------------------------------------------ input
    def _on_screen(self):
        return runtime_globals.use_virtual_keyboard() and not runtime_globals.IS_ANDROID

    def _focused(self):
        manager = self.manager
        if 0 <= manager.focused_index < len(manager.focusable_components):
            return manager.focusable_components[manager.focused_index]
        return None

    def _go(self, component):
        self.manager.set_focused_component(component)
        runtime_globals.game_sound.play("menu")
        return True

    def handle_raw(self, event):
        """A real keyboard's keys (and the phone's) go to the boxes."""
        if self.entry.focused:
            self._clear()
            return self.entry.handle_event(event)
        return False

    def handle_event(self, event):
        """What the form takes; False leaves the event to the scene (B, the
        header's buttons)."""
        event_type, data = event
        if event_type in ("MOUSE_MOTION", "SCROLL", "DRAG_START", "DRAG_MOTION", "DRAG_END"):
            return False
        if event_type == "B":
            return False
        self._clear()
        focused = self._focused()
        if event_type == "LCLICK" and data and "pos" in data and focused is self.entry and self._on_screen():
            if self.entry.handle_keyboard_click(data["pos"], self.manager.get_scaled_resolution()):
                return True
        if event_type == "START":
            self.on_send()
            return True
        if focused is self.entry:
            if event_type == "RIGHT" and self.entry.selected_index == self.entry.length - 1:
                return self._go(self.confirm)
        elif focused is self.confirm and event_type in ("LEFT", "UP"):
            return self._go(self.entry)
        return False

    def draw(self, surface):
        """The on-screen keypad, over the finished frame."""
        if not runtime_globals.IS_ANDROID and self.entry.focused and self.entry.visible:
            self.entry.draw_keyboard_overlay(surface)

    def remove(self):
        for component in (self.entry, self.confirm):
            if component in self.manager.components:
                self.manager.remove_component(component)
        self.manager.master_ui_dirty = True
