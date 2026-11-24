"""
Code Entry Component
=====================

A component for entering fixed-length alphanumeric codes.
Works like a horizontal list where each position can be edited.

Usage:
    code_entry = CodeEntry(x, y, length=4)
    ui_manager.add_component(code_entry)

Controls:
    Mouse:        LCLICK on a box cycles forward; RCLICK cycles backward.
    Keyboard:     LEFT/RIGHT move between boxes; DOWN cycles forward,
                  UP cycles backward; A also cycles forward.
    Touch mode:   A virtual keyboard overlay is drawn at the bottom of the
                  screen with all 0-9, A-Z keys plus backspace and OK.
                  Tapping a key types it into the selected box and advances.
                  The host scene must call ``draw_keyboard_overlay`` and
                  forward clicks via ``handle_keyboard_click`` (mirroring
                  how TextInput is integrated).
"""

import pygame
import string
from ui.components.component import UIComponent
from core import runtime_globals


class CodeEntry(UIComponent):
    # Virtual keyboard rendering parameters (in base coordinates, scaled by manager)
    VK_HEIGHT = 96
    # Alphanumeric keypad (device pairing / Discord linking codes contain letters)
    VK_ROWS = [
        list("0123456789"),
        list("ABCDEFGHIJ"),
        list("KLMNOPQRST"),
        list("UVWXYZ") + ["BACK", "OK"],
    ]
    # Phone-style digit-only keypad (email verification codes are always numeric)
    VK_ROWS_NUMERIC = [
        list("123"),
        list("456"),
        list("789"),
        ["BACK", "0", "OK"],
    ]

    #: UI rework 3.0, opt-in (the login scene): the frame's boxes and keypad
    #: (ui.frame_fields: sunk boxes with cut corners, the characters in the
    #: devices' LCD dots, drawn at 1x and scaled whole; the keypad above the
    #: description bar). A click or a tap chooses a box instead of stepping
    #: it; LEFT / RIGHT stop at the ends (the scene moves on from there);
    #: without an on-screen keyboard A sends (it stepped the box).
    frame_style = False
    #: frame_style: the code was refused (red rims until the next key)
    frame_error = False

    def __init__(self, x, y, length=4, callback=None, on_focus_callback=None,
                 numeric=False, char_w=40, char_h=50, spacing=10, blank=False, auto_submit=False):
        # Size based on length (each char is char_w x char_h, base coordinates)
        self.base_char_w = char_w
        self.base_char_h = char_h
        self.base_spacing = spacing
        total_w = (self.base_char_w * length) + (self.base_spacing * (length - 1))

        super().__init__(x, y, total_w, self.base_char_h)

        self.length = length
        self.callback = callback
        # Optional callback fired when the entry gains focus — used by the
        # scene to clear stale "Invalid code" messages on the next attempt.
        self.on_focus_callback = on_focus_callback

        # Numeric-only mode: the email verification code is always digits, so
        # restrict the charset and use the digit keypad.  Alphanumeric mode
        # stays the default for device-pairing and Discord-link codes which
        # include letters.
        self.numeric = numeric
        self.charset = string.digits if numeric else (string.digits + string.ascii_uppercase)
        self.default_char = '0' if numeric else 'A'
        #: Opt-in: the boxes start empty (get_text() is shorter until every
        #: box is filled) instead of 0 / A
        self.blank = blank
        if blank:
            self.default_char = ''
        #: Opt-in: typing the last box with every box filled sends the code
        #: (callback), as pressing OK did
        self.auto_submit = auto_submit
        self.vk_rows = self.VK_ROWS_NUMERIC if numeric else self.VK_ROWS

        # State
        self.chars = [self.default_char] * length  # Default to first charset char
        self.selected_index = 0  # Currently selected character position (for keyboard)
        self.mouse_over_index = -1  # Mouse hover tracking

        self.focusable = True
        self.sticky_focus = True  # Same focus rules as TextInput
        self.shadow_mode = "component"
        # A focus click must not also cycle the selected box; cycling only
        # happens once the entry is already focused.  See the UI manager's
        # click-activation guard (activate_on_click).
        self.activate_on_click = False

        # Android native keyboard (open while focused)
        self._android_active = False

        runtime_globals.game_console.log(f"[CodeEntry] Created length={length} numeric={numeric}")

    def reset(self):
        """Reset every box to the default character and select the first one.

        Marks the component for redraw; callers that need the change to appear
        immediately (rather than on the next focus/hover) should also set the
        UI manager's ``master_ui_dirty`` flag so the cached surface rebuilds.
        """
        self.chars = [self.default_char] * self.length
        self.selected_index = 0
        self.mouse_over_index = -1
        self.frame_error = False
        self.needs_redraw = True

    def _typed(self, index):
        """A character was typed into box *index*: move on; the last box with
        every box filled sends the code (auto_submit)."""
        self.frame_error = False
        if index < self.length - 1:
            self.selected_index = index + 1
        elif self.auto_submit and all(self.chars) and self.callback:
            self.callback(self.get_text())

    def press_rect(self, pos=None):
        """ui.press: frame_style presses the box chosen, not the whole row."""
        if not self.frame_style or not self.rect:
            return self.rect
        scale = self.manager.ui_scale if self.manager else 1
        index = self.selected_index
        if pos is not None and self.rect.collidepoint(pos):
            index = int((pos[0] - self.rect.x) / scale // (self.base_char_w + self.base_spacing))
            index = max(0, min(self.length - 1, index))
        box = self._get_char_rect(index)
        return pygame.Rect(self.rect.x + box.x * scale, self.rect.y, box.w * scale, self.rect.h)

    def on_focus_gained(self):
        """Open the phone's keyboard (Android) and notify the host scene so it
        can clear any prior error state.

        Android draws no on-screen keypad (the scenes skip the overlay there),
        so without the native keyboard the only way to enter a code was
        tapping each box through its digits.
        """
        if runtime_globals.IS_ANDROID and not self._android_active:
            self._open_android_keyboard()
        if self.on_focus_callback:
            try:
                self.on_focus_callback()
            except Exception as exc:
                runtime_globals.game_console.log(
                    f"[CodeEntry] on_focus_callback error: {exc}")

    def _open_android_keyboard(self):
        try:
            pygame.key.start_text_input()
            self._android_active = True
        except Exception as exc:
            runtime_globals.game_console.log(
                f"[CodeEntry] Failed to open Android keyboard: {exc}")

    def on_focus_lost(self):
        """Close the phone's keyboard (Android)."""
        if runtime_globals.IS_ANDROID and self._android_active:
            try:
                pygame.key.stop_text_input()
            except Exception as exc:
                runtime_globals.game_console.log(
                    f"[CodeEntry] Failed to close Android keyboard: {exc}")
            self._android_active = False

    def get_text(self):
        """Get current code as string."""
        return "".join(self.chars)
    
    def _get_char_rect(self, index):
        """Get the rect for a specific character box (in component local coordinates)."""
        char_x = index * (self.base_char_w + self.base_spacing)
        return pygame.Rect(char_x, 0, self.base_char_w, self.base_char_h)
    
    def _cycle_character(self, index, direction: int = 1):
        """Cycle to the next/previous character in the charset for the given index.

        Args:
            index: Position to cycle.
            direction: +1 = next character (A->B), -1 = previous (B->A).
        """
        if 0 <= index < self.length:
            current_char = self.chars[index]
            if current_char in self.charset and current_char:
                new_idx = (self.charset.index(current_char) + direction) % len(self.charset)
            else:                       # an empty box (blank): 0 going up, 9 going down
                new_idx = 0 if direction > 0 else len(self.charset) - 1
            self.chars[index] = self.charset[new_idx]
            self.needs_redraw = True
            runtime_globals.game_sound.play("menu")
            runtime_globals.game_console.log(
                f"[CodeEntry] Character {index} cycled to {self.chars[index]}")

    def _set_character(self, index, ch):
        """Set the char at *index* to *ch* (must be in the charset)."""
        if 0 <= index < self.length and ch in self.charset:
            self.chars[index] = ch
            self.needs_redraw = True
            runtime_globals.game_sound.play("menu")

    def _handle_pygame_event(self, event):
        """Capture printable keys and Backspace from a real keyboard.

        Letters and digits set the current box and advance.  Backspace
        clears the current/previous box and steps back.  Enter triggers
        the confirm callback (if set).
        """
        if event.type == pygame.TEXTINPUT:
            ch = (event.text or "").upper()
            if ch and ch[0] in self.charset:
                self._set_character(self.selected_index, ch[0])
                if self.frame_style or self.auto_submit:
                    self._typed(self.selected_index)
                elif self.selected_index < self.length - 1:
                    self.selected_index += 1
                return True
            return False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_BACKSPACE:
                # Clear current box; step back if it was already the default
                if self.chars[self.selected_index] != self.default_char:
                    self._set_character(self.selected_index, self.default_char)
                else:
                    self.selected_index = max(0, self.selected_index - 1)
                    self._set_character(self.selected_index, self.default_char)
                return True
            if event.key == pygame.K_RETURN:
                if self.callback:
                    self.callback(self.get_text())
                return True
            if event.key == pygame.K_LEFT:
                self.selected_index = (self.selected_index - 1) % self.length
                self.needs_redraw = True
                return True
            if event.key == pygame.K_RIGHT:
                self.selected_index = (self.selected_index + 1) % self.length
                self.needs_redraw = True
                return True
        return False

    def update(self):
        """Update component state including mouse hover detection."""
        if not self.frame_style:
            # frame_style: the focus comes from the manager only (see
            # TextInput.update)
            super().update()
        
        # Handle mouse hover for visual feedback
        if (runtime_globals.INPUT_MODE in [runtime_globals.MOUSE_MODE, runtime_globals.TOUCH_MODE]) and self.focused:
            self._handle_mouse_hover()
    
    def _handle_mouse_hover(self):
        """Track which character box the mouse is over."""
        if not self.rect:
            return
        
        mouse_pos = runtime_globals.game_input.get_mouse_position()
        
        # Check if mouse is within component bounds
        if not self.rect.collidepoint(mouse_pos):
            if self.mouse_over_index != -1:
                self.mouse_over_index = -1
                self.needs_redraw = True
            return
        
        # Calculate which character box is being hovered
        local_x = mouse_pos[0] - self.rect.x
        index = int(local_x // (self.base_char_w + self.base_spacing))
        
        if 0 <= index < self.length:
            if self.mouse_over_index != index:
                self.mouse_over_index = index
                self.needs_redraw = True
        else:
            if self.mouse_over_index != -1:
                self.mouse_over_index = -1
                self.needs_redraw = True

    def handle_event(self, event):
        """Handle input events."""
        if not self.visible or not self.focused:
            return False

        # Raw pygame events for physical-keyboard capture (PC and Android IME).
        # Duck-type on ``type`` rather than isinstance(pygame.event.Event):
        # on some pygame builds Event is a factory function, not a class, and
        # isinstance against it raises TypeError.
        if not isinstance(event, tuple) and hasattr(event, 'type'):
            return self._handle_pygame_event(event)

        # Event is a tuple: (event_type, event_data)
        if not isinstance(event, tuple) or len(event) != 2:
            return False

        event_type, event_data = event
        
        # Mouse/Touch: LCLICK cycles forward, RCLICK cycles backward
        if event_type in ("LCLICK", "RCLICK"):
            if event_data and "pos" in event_data:
                mouse_pos = event_data["pos"]
                if self.rect.collidepoint(mouse_pos):
                    local_x = mouse_pos[0] - self.rect.x
                    clicked_index = int(local_x // (self.base_char_w + self.base_spacing))
                    if 0 <= clicked_index < self.length:
                        if runtime_globals.IS_ANDROID:
                            # Back hides the keyboard while the entry keeps
                            # its focus; a tap on a box brings it back.
                            self._open_android_keyboard()
                        direction = 1 if event_type == "LCLICK" else -1
                        if self.frame_style and event_type == "LCLICK":
                            # the box is where the next character goes, never
                            # past the first empty one (a tap on the middle of
                            # empty boxes starts at the first)
                            empty = [i for i, c in enumerate(self.chars) if not c]
                            self.selected_index = min(clicked_index, empty[0]) if empty else clicked_index
                            self.needs_redraw = True
                            return True
                        runtime_globals.game_console.log(
                            f"[CodeEntry] {event_type} box {clicked_index} dir={direction}")
                        self._cycle_character(clicked_index, direction)
                        self.selected_index = clicked_index
                        return True

        # frame_style: LEFT / RIGHT stop at the ends (the scene moves on)
        elif (self.frame_style and event_type in ("LEFT", "RIGHT")
              and self.selected_index == (0 if event_type == "LEFT" else self.length - 1)):
            return False

        # frame_style without an on-screen keyboard: A sends the code
        elif self.frame_style and event_type == "A" and not runtime_globals.use_virtual_keyboard():
            if self.callback:
                self.callback(self.get_text())
            return True

        # Keyboard: LEFT/RIGHT navigate boxes
        elif event_type == "LEFT":
            self.selected_index = (self.selected_index - 1) % self.length
            runtime_globals.game_sound.play("menu")
            runtime_globals.game_console.log(f"[CodeEntry] Selected index: {self.selected_index}")
            self.needs_redraw = True
            return True

        elif event_type == "RIGHT":
            self.selected_index = (self.selected_index + 1) % self.length
            runtime_globals.game_sound.play("menu")
            runtime_globals.game_console.log(f"[CodeEntry] Selected index: {self.selected_index}")
            self.needs_redraw = True
            return True

        # DOWN cycles forward, UP cycles backward
        elif event_type == "DOWN":
            self._cycle_character(self.selected_index, 1)
            return True

        elif event_type == "UP":
            self._cycle_character(self.selected_index, -1)
            return True

        # A advances the character (forward)
        elif event_type == "A":
            self._cycle_character(self.selected_index, 1)
            return True

        return False

    def render(self):
        """Render the code entry widgets."""
        if self.frame_style and self.manager:
            return self._render_frame()
        surface = pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
        
        colors = self.get_colors()
        font = self.get_font("title", 32)
        
        char_w = self.base_char_w
        char_h = self.base_char_h
        spacing = self.base_spacing
        
        for i in range(self.length):
            char_x = i * (char_w + spacing)
            
            # Draw char box
            box_rect = pygame.Rect(char_x, 0, char_w, char_h)
            
            # Determine if this box should be highlighted
            is_selected = (i == self.selected_index) and self.focused
            is_hovered = (i == self.mouse_over_index) and runtime_globals.INPUT_MODE in [runtime_globals.MOUSE_MODE, runtime_globals.TOUCH_MODE]
            
            # Visual settings based on state
            if is_selected:
                # Selected: White Background, Black Text (for keyboard mode)
                bg_color = (255, 255, 255) 
                text_color = (0, 0, 0)     
                border_color = (255, 255, 255) 
            elif is_hovered:
                # Hovered: Light grey background (for mouse mode)
                bg_color = (100, 100, 100)
                text_color = (255, 255, 255)
                border_color = (200, 200, 200)
            elif self.focused:
                # Focused but not selected: Dark grey
                bg_color = (60, 60, 60)
                text_color = (200, 200, 200)
                border_color = (100, 100, 100)
            else:
                # Unfocused: Very dark
                bg_color = colors.get('bg', (20, 20, 20))
                text_color = colors.get('fg', (150, 150, 150))
                border_color = colors.get('fg', (80, 80, 80))
            
            # Background
            pygame.draw.rect(surface, bg_color, box_rect, border_radius=5)
            # Border
            pygame.draw.rect(surface, border_color, box_rect, 2, border_radius=5)
            
            # Selection indicator underline
            if is_selected:
                pygame.draw.line(surface, text_color, 
                               (char_x + 8, char_h - 8), 
                               (char_x + char_w - 8, char_h - 8), 3)
            
            # Text
            char_surf = font.render(self.chars[i], True, text_color)
            char_rect = char_surf.get_rect(center=(char_x + char_w//2, char_h//2))
            surface.blit(char_surf, char_rect)

        return surface

    def _render_frame(self):
        """frame_style: the boxes at 1x (ui.frame_fields), scaled whole: each
        character in the LCD dots, a dash where a box is empty, the box the
        next character goes to rimmed while focused."""
        from ui import frame_fields, library_kit as kit, pixel_art
        P = frame_fields.palette(self.manager)
        w = self.base_char_w * self.length + self.base_spacing * (self.length - 1)
        h = self.base_char_h
        canvas = pygame.Surface((w, h), pygame.SRCALPHA)
        dot = max(1, min(3, (h - 10) // 7))
        for i, ch in enumerate(self.chars):
            r = self._get_char_rect(i)
            lit = self.focused and i == self.selected_index
            frame_fields.well(canvas, P, r, frame_fields.rim(P, lit, self.frame_error))
            if ch:
                rows = 7 if ch.isdigit() else 5
                top = r.y + (r.h - rows * dot) // 2 - (0 if ch.isdigit() else 2 * dot)
                text = ch if ch.isdigit() else frame_fields.lcd_caps(ch)
                kit.L(canvas, text, r.centerx, top, P["title"], "c", dot)
            else:
                dash = P["highlight"] if lit else frame_fields.mix(P["line"], P["background"], 0.55)
                canvas.fill(dash, (r.centerx - 2 * dot, r.bottom - 6 - dot, 4 * dot, dot))
        return pixel_art.upscale(canvas, max(1, int(self.manager.ui_scale)))

    def _frame_rows(self):
        return [[(k, {"BACK": "backspace", "OK": "confirm"}.get(k, "char:" + k), 1) for k in row]
                for row in self.vk_rows]

    # ── Touch-mode virtual keyboard ──────────────────────────────────

    def _keyboard_geometry(self, screen_size):
        """Return (kb_rect, scale, row_h) for the keyboard overlay.

        The keyboard occupies the bottom VK_HEIGHT (in base coords, scaled
        by the manager's ui_scale) of the screen.
        """
        scale = self.manager.ui_scale if self.manager else 1
        sw, sh = screen_size
        kb_h = int(self.VK_HEIGHT * scale)
        kb_rect = pygame.Rect(0, sh - kb_h, sw, kb_h)
        row_h = kb_h / len(self.vk_rows)
        return kb_rect, scale, row_h

    def draw_keyboard_overlay(self, target_surface):
        """Draw a 0-9, A-Z + BACK/OK virtual keyboard at the bottom.

        Mirrors TextInput.draw_keyboard_overlay so the host scene can
        invoke it the same way.  Skipped on Android where the system
        keyboard is used instead.
        """
        if runtime_globals.IS_ANDROID or not self.focused:
            return
        if not runtime_globals.use_virtual_keyboard():
            return

        if self.frame_style and self.manager:
            from ui import frame_fields
            frame_fields.draw_keyboard(target_surface, self.manager, self._frame_rows(), self.VK_HEIGHT,
                                       words={"backspace": "BACK", "confirm": "OK"})
            return

        screen_size = target_surface.get_size()
        kb_rect, scale, row_h = self._keyboard_geometry(screen_size)

        # Backdrop
        backdrop = pygame.Surface((kb_rect.width, kb_rect.height), pygame.SRCALPHA)
        backdrop.fill((20, 20, 20, 230))
        target_surface.blit(backdrop, kb_rect.topleft)

        # ProggySmall at its 16px design grid -- the pygame default font at
        # arbitrary sizes renders ragged with anti-aliasing disabled.
        from utils.asset_utils import font_load
        from ui.ui_constants import TEXT_FONT
        font = font_load(TEXT_FONT, 16 * max(1, int(round(scale))))

        for r, row in enumerate(self.vk_rows):
            key_w = kb_rect.width / len(row)
            y = kb_rect.y + r * row_h
            for c, label in enumerate(row):
                x = kb_rect.x + c * key_w
                key_rect = pygame.Rect(int(x) + 1, int(y) + 1,
                                       int(key_w) - 2, int(row_h) - 2)
                # Highlight OK / BACK distinctly
                if label == "OK":
                    bg = (60, 130, 60)
                elif label == "BACK":
                    bg = (130, 60, 60)
                else:
                    bg = (60, 60, 60)
                pygame.draw.rect(target_surface, bg, key_rect, border_radius=4)
                pygame.draw.rect(target_surface, (180, 180, 180),
                                 key_rect, 1, border_radius=4)
                text_surf = font.render(label, True, (240, 240, 240))
                text_rect = text_surf.get_rect(center=key_rect.center)
                target_surface.blit(text_surf, text_rect)

    def handle_keyboard_click(self, pos, screen_size):
        """Resolve a click at *pos* to a key press on the virtual keyboard.

        Returns True if the click hit a key (and was consumed), False otherwise.
        Mirrors TextInput.handle_keyboard_click.
        """
        if runtime_globals.IS_ANDROID or not self.focused:
            return False
        if not runtime_globals.use_virtual_keyboard():
            return False

        if self.frame_style and self.manager:
            from ui import frame_fields
            inside, key = frame_fields.key_at(self.manager, self._frame_rows(), self.VK_HEIGHT, pos)
            if key is None:
                return inside
            label = key[3]
            if label == "OK":
                runtime_globals.game_sound.play("menu")
                if self.callback:
                    self.callback(self.get_text())
            elif label == "BACK":
                if self.chars[self.selected_index]:
                    self._set_character(self.selected_index, self.default_char)
                elif self.selected_index > 0:
                    self.selected_index -= 1
                    self._set_character(self.selected_index, self.default_char)
            else:
                index = self.selected_index
                self._set_character(index, label)
                self._typed(index)
            return True

        kb_rect, _, row_h = self._keyboard_geometry(screen_size)
        if not kb_rect.collidepoint(pos):
            return False

        local_y = pos[1] - kb_rect.y
        row_idx = int(local_y // row_h)
        if row_idx < 0 or row_idx >= len(self.vk_rows):
            return False
        row = self.vk_rows[row_idx]
        key_w = kb_rect.width / len(row)
        local_x = pos[0] - kb_rect.x
        col_idx = int(local_x // key_w)
        if col_idx < 0 or col_idx >= len(row):
            return False
        label = row[col_idx]

        if label == "OK":
            # Trigger callback / let scene confirm — defocus by leaving as-is
            if self.callback:
                self.callback(self.get_text())
            runtime_globals.game_sound.play("menu")
        elif label == "BACK":
            # Reset selected box back to the default char and step back one
            self._set_character(self.selected_index, self.default_char)
            self.selected_index = max(0, self.selected_index - 1)
        else:
            # Single-letter / digit key
            self._set_character(self.selected_index, label)
            # Auto-advance to the next box
            if self.selected_index < self.length - 1:
                self.selected_index += 1
        return True
