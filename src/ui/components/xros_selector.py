"""
XrosSelector — pre-battle temporary-evolution picker.

Layout:
    [pet1][pet2][pet...n]
    [Confirm]

Each box shows the pet's current choice (its normal form, or one of its
available temporary evolutions).  LEFT/RIGHT change the focused box's choice
— the same thing the < > arrows either side of it do — and UP/DOWN move the
focus down the list of boxes and on to the Confirm button.  There is no
cancel: confirming with every box on its normal form just skips the
transformation.

All sprites are pre-scaled once at construction (low-power friendly).

UI rework 3.0 (owner, 2026-11-21: "it should be similar to the current one"):
the same chooser, with the emblem of the focused Digimon's team behind it
(TEAM_EMBLEMS; the `_high` picture when the HD backgrounds are on). The arrows
stand in the gaps between the boxes, on small plates, and never over the next
box; a name wider than its box scrolls.
"""

import os

import pygame

from core import game_globals, runtime_globals
from models.animation import PetFrame
from ui import library_kit as kit
from ui import pixel_art
from ui.components.button import Button
from utils.asset_utils import image_load, resolve_path
from utils.module_utils import get_module
from utils.pygame_utils import blit_with_cache, get_font
from utils.xros_utils import load_form_sprite, xros_cost

#: The picture behind a Digimon, by module and version (the DMXW's eggs: Xros
#: Heart is version 1, Blue Flare version 2); other modules keep the default.
TEAM_EMBLEMS = {"DMXW": {1: "bg_xros_heart_emblem", 2: "bg_blue_flare_emblem"}}
#: An arrow's plate (1x): one shows at a time, so a gap between boxes holds it.
#: Five or more boxes need the narrower plate for the Digimon to fit.
ARROW_W, ARROW_W_TIGHT, ARROW_H = 8, 6, 18
#: How long the emblems take to wipe across, and a long name's pace.
WIPE_MS = 200
NAME_HOLD_MS, NAME_PX_PER_SECOND = 1000, 30


def _cover(picture, width, height, smooth=False):
    """*picture* scaled to cover width x height, centred and cropped."""
    source_w, source_h = picture.get_size()
    if not source_w or not source_h:
        return None
    factor = max(width / source_w, height / source_h)
    size = (max(1, int(source_w * factor)), max(1, int(source_h * factor)))
    scaled = (pygame.transform.smoothscale if smooth else pygame.transform.scale)(picture, size)
    canvas = pygame.Surface((width, height))
    canvas.blit(scaled, ((width - scaled.get_width()) // 2, (height - scaled.get_height()) // 2))
    return canvas


class XrosSelector:
    def __init__(self, candidates, ui_manager):
        """
        Args:
            candidates: list of (pet, [temp_evo, ...]) — options must be non-empty.
            ui_manager: battle UI manager (used for theme colors).
        """
        self.ui_manager = ui_manager
        self.entries = []          # one per pet
        self.focus = 0             # 0..n-1 = boxes, n = confirm button
        self.confirmed = False

        sw, sh = runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT
        scale = runtime_globals.UI_SCALE
        n = max(1, len(candidates))

        # Box layout: side by side, centered, an arrow's room outside the
        # first and last boxes and between each two
        self._whole = max(1, int(scale))
        arrow_w = (ARROW_W if n < 5 else ARROW_W_TIGHT) * self._whole
        self._arrow_size = (arrow_w // self._whole, ARROW_H)
        gap = arrow_w
        box_w = min(int(72 * scale), (sw - arrow_w * (n + 1)) // n)
        box_h = int(96 * scale)
        total_w = n * box_w + (n - 1) * gap
        start_x = (sw - total_w) // 2
        box_y = (sh - box_h) // 2 - int(16 * scale)

        # The emblems (loaded the first time a team shows), the one on screen
        # and the one wiping away
        self._screen = (sw, sh)
        self._team_pictures = {}
        self._team = None
        self._team_old = None
        self._team_at = -WIPE_MS
        self._team_shown = False
        self._panels = {}
        self._arrows = {}

        # Pets are shown at the size they are everywhere else in the game.
        sprite_size = runtime_globals.PET_WIDTH
        self.font = get_font(int(16 * scale))

        # Screen-filling background (scaled to cover, cropped centrally).
        self.background = self._load_background(sw, sh)

        for i, (pet, options) in enumerate(candidates):
            module = get_module(pet.module)
            # Option 0 = keep normal form; 1..n = temporary evolutions
            option_sprites = []
            option_names = [pet.name]
            base = None
            try:
                base = pet.get_sprite(PetFrame.IDLE1.value)
            except Exception:
                pass
            if base is not None:
                base = pygame.transform.scale(base, (sprite_size, sprite_size))
            option_sprites.append(base)

            # A form that costs DP (`xros_cost`) shows it above its name.
            option_costs = [None]
            for evo in options:
                option_names.append(evo.get("to", "?"))
                cost = xros_cost(evo)
                option_costs.append(
                    self.font.render(f"DP {cost}", True, (255, 220, 0)) if cost else None)
                sprite = load_form_sprite(module, evo.get("to"),
                                          PetFrame.IDLE1.value, sprite_size)
                option_sprites.append(sprite)

            rect = pygame.Rect(start_x + i * (box_w + gap), box_y, box_w, box_h)
            # Hit boxes for the < > arrows either side of the focused box:
            # the gap the arrow stands in and a strip of the box's own edge,
            # tall enough to be a real touch target, never the next box.
            ah = int(8 * scale)
            edge = int(6 * scale)
            self.entries.append({
                "pet": pet,
                "options": [None] + list(options),
                "names": option_names,
                "sprites": option_sprites,
                "labels": [self.font.render(nm, True, (255, 255, 255))
                           for nm in option_names],
                "costs": option_costs,
                "index": 0,
                "rect": rect,
                "module": module,
                "left_rect": pygame.Rect(rect.x - arrow_w, rect.centery - ah * 2,
                                         arrow_w + edge, ah * 4),
                "right_rect": pygame.Rect(rect.right - edge, rect.centery - ah * 2,
                                          arrow_w + edge, ah * 4),
            })

        # Confirm: the game's own Button, so it matches every other button
        # rather than being a hand-drawn rectangle. Registered with the battle
        # UI manager purely to get the theme and scaling it needs — the
        # selector draws it itself, since the battle never draws that manager.
        btn_w, btn_h = 74, 22
        self.confirm_button = Button(
            0, 0, btn_w, btn_h, "CONFIRM",
            cut_corners={'tl': True, 'tr': False, 'bl': False, 'br': True},
        )
        # Attached to the manager for its theme and scale, but not registered
        # with it: the battle never draws that manager, and registering would
        # put the button into its focus list. Scaled here instead, the same way
        # the battle's own result labels are.
        ui_scale = self.ui_manager.ui_scale if self.ui_manager else 1
        self.confirm_button.manager = self.ui_manager
        self.confirm_button.base_rect = pygame.Rect(0, 0, btn_w, btn_h)
        self.confirm_button.rect = pygame.Rect(
            0, box_y + box_h + int(14 * scale), btn_w * ui_scale, btn_h * ui_scale)
        self.confirm_button.rect.centerx = sw // 2
        try:
            self.confirm_button.on_manager_set()
        except Exception:
            pass
        self.confirm_rect = self.confirm_button.rect

    @staticmethod
    def _load_background(sw, sh):
        """The xros background, scaled to cover the screen."""
        try:
            img = image_load("assets/ui/xros/background.png").convert()
        except Exception as exc:
            runtime_globals.game_console.log(f"[Xros] background load failed: {exc}")
            return None
        # Cover: scale by the larger ratio so no edge shows, then centre-crop.
        return _cover(img, sw, sh)

    def _team_of(self, entry):
        """(module name, version) of *entry*'s team, or None."""
        module = entry.get("module")
        name = getattr(module, "name", None)
        version = getattr(entry["pet"], "version", None)
        return (name, version) if version in TEAM_EMBLEMS.get(name, {}) else None

    def _team_picture(self, team):
        """A team's emblem at the screen's size: its `_high` file when the HD
        backgrounds are on and it has one. Kept for the view's life."""
        if team is None:
            return self.background
        if team not in self._team_pictures:
            picture = None
            module = get_module(team[0])
            stem = os.path.join(module.folder_path, "backgrounds", TEAM_EMBLEMS[team[0]][team[1]])
            high = stem + "_high.png"
            use_high = bool(game_globals.background_high_res) and os.path.exists(resolve_path(high))
            try:
                art = image_load(high if use_high else stem + ".png").convert()
                picture = _cover(art, *self._screen, smooth=use_high)
            except Exception as exc:
                runtime_globals.game_console.log(f"[Xros] emblem {stem} failed: {exc}")
            self._team_pictures[team] = picture or self.background
        return self._team_pictures[team]

    def _draw_background(self, surface):
        """The focused Digimon's team; CONFIRM keeps the last one. A change
        wipes across."""
        now = pygame.time.get_ticks()
        if self.focus < len(self.entries):
            team = self._team_of(self.entries[self.focus])
            if not self._team_shown:
                self._team_shown = True
                self._team = self._team_old = team
            elif team != self._team:
                self._team_old, self._team, self._team_at = self._team, team, now
        picture = self._team_picture(self._team)
        if picture is not None:
            blit_with_cache(surface, picture, (0, 0))
        elapsed = now - self._team_at
        if self._team_old != self._team and elapsed < WIPE_MS:
            old = self._team_picture(self._team_old)
            if old is not None:
                x = old.get_width() * elapsed // WIPE_MS
                surface.blit(old, (x, 0), (x, 0, old.get_width() - x, old.get_height()))

    def _arrow(self, direction, lit):
        """An arrow on its plate, at 1x and scaled whole."""
        key = (direction, lit)
        if key not in self._arrows:
            width, height = self._arrow_size
            canvas = pygame.Surface((width, height), pygame.SRCALPHA)
            kit.arrow_button(canvas, kit.palette(self.ui_manager), (0, 0, width, height), direction, lit=lit)
            self._arrows[key] = pixel_art.upscale(canvas, self._whole)
        return self._arrows[key]

    def _draw_label(self, surface, label, rect, y):
        """A name centred in its box; one too wide scrolls to and fro."""
        room = rect.width - 4 * self._whole
        if label.get_width() <= room:
            blit_with_cache(surface, label, (rect.x + (rect.width - label.get_width()) // 2, y))
            return
        reach = label.get_width() - room
        travel = reach * 1000 // NAME_PX_PER_SECOND
        now = pygame.time.get_ticks() % (2 * (NAME_HOLD_MS + travel))
        if now < NAME_HOLD_MS:
            offset = 0
        elif now < NAME_HOLD_MS + travel:
            offset = (now - NAME_HOLD_MS) * NAME_PX_PER_SECOND // 1000
        elif now < 2 * NAME_HOLD_MS + travel:
            offset = reach
        else:
            offset = reach - (now - 2 * NAME_HOLD_MS - travel) * NAME_PX_PER_SECOND // 1000
        clip = surface.get_clip()
        surface.set_clip(pygame.Rect(rect.x + 2 * self._whole, y, room, label.get_height()))
        surface.blit(label, (rect.x + 2 * self._whole - offset, y))
        surface.set_clip(clip)

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def get_selections(self):
        """[(pet, temp_evo_or_None), ...] in party order."""
        return [(e["pet"], e["options"][e["index"]]) for e in self.entries]

    def has_any_selection(self) -> bool:
        return any(e["index"] > 0 for e in self.entries)

    def _cycle(self, entry, step=1):
        entry["index"] = (entry["index"] + step) % len(entry["options"])
        runtime_globals.game_sound.play("menu")

    # ------------------------------------------------------------------
    # Input — returns "confirm" when the player confirms
    # ------------------------------------------------------------------

    def handle_event(self, event):
        if not isinstance(event, tuple) or len(event) != 2:
            return None
        event_type, event_data = event
        total = len(self.entries) + 1  # boxes + confirm

        # LEFT/RIGHT change the focused box's choice — the same thing its
        # < > arrows do, which is what they look like they should do. Moving
        # between the boxes and Confirm is UP/DOWN.
        if event_type in ("LEFT", "RIGHT"):
            if self.focus < len(self.entries):
                self._cycle(self.entries[self.focus],
                            -1 if event_type == "LEFT" else 1)
            return None
        if event_type == "DOWN":
            self.focus = min(self.focus + 1, total - 1)
            runtime_globals.game_sound.play("menu")
            return None
        if event_type == "UP":
            self.focus = max(0, self.focus - 1)
            runtime_globals.game_sound.play("menu")
            return None

        if event_type == "A":
            if self.focus < len(self.entries):
                self._cycle(self.entries[self.focus])
            else:
                self.confirmed = True
                runtime_globals.game_sound.play("menu")
                return "confirm"
            return None

        if event_type == "LCLICK" and event_data and "pos" in event_data:
            pos = event_data["pos"]
            if self.confirm_rect.collidepoint(pos):
                self.confirmed = True
                runtime_globals.game_sound.play("menu")
                return "confirm"
            # The arrows only exist on the focused box, so only its arrows are
            # clickable — left steps back through the options, right forward.
            if self.focus < len(self.entries):
                focused = self.entries[self.focus]
                if focused["left_rect"].collidepoint(pos):
                    self._cycle(focused, -1)
                    return None
                if focused["right_rect"].collidepoint(pos):
                    self._cycle(focused, 1)
                    return None
            for i, entry in enumerate(self.entries):
                if entry["rect"].collidepoint(pos):
                    self.focus = i
                    self._cycle(entry)
                    return None
        return None

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def draw(self, surface):
        colors = self.ui_manager.get_theme_colors() if self.ui_manager else \
            {"bg": (0, 60, 0), "fg": (0, 200, 80), "highlight": (120, 255, 160)}
        fg = colors.get("fg", (0, 200, 80))
        highlight = colors.get("highlight", fg)
        scale = runtime_globals.UI_SCALE
        border = max(1, int(2 * scale))

        self._draw_background(surface)

        for i, entry in enumerate(self.entries):
            rect = entry["rect"]
            focused = (i == self.focus)

            # Box: a dimmed panel over the background, plus the theme border.
            panel = self._panels.get(rect.size)
            if panel is None:
                panel = self._panels[rect.size] = pygame.Surface(rect.size, pygame.SRCALPHA)
                panel.fill((0, 0, 0, 170))
            blit_with_cache(surface, panel, rect.topleft)
            pygame.draw.rect(surface, highlight if focused else fg, rect, border)

            # Current option sprite + name
            sprite = entry["sprites"][entry["index"]]
            if sprite:
                sx = rect.x + (rect.width - sprite.get_width()) // 2
                sy = rect.y + int(6 * scale)
                blit_with_cache(surface, sprite, (sx, sy))
            label = entry["labels"][entry["index"]]
            ly = rect.bottom - label.get_height() - int(4 * scale)
            self._draw_label(surface, label, rect, ly)
            cost = entry["costs"][entry["index"]]
            if cost is not None:
                blit_with_cache(surface, cost, (rect.x + (rect.width - cost.get_width()) // 2,
                                                ly - cost.get_height()))

            # The focused box's arrows, each in the gap on its side
            if focused and len(entry["options"]) > 1:
                left, right = self._arrow(-1, True), self._arrow(1, True)
                y = rect.centery - left.get_height() // 2
                blit_with_cache(surface, left, (rect.x - left.get_width(), y))
                blit_with_cache(surface, right, (rect.right, y))

        # Confirm: the game's own Button, drawn in its focused state so it
        # matches the buttons in every other scene.
        self.confirm_button.focused = (self.focus == len(self.entries))
        try:
            blit_with_cache(surface, self.confirm_button.render(),
                            self.confirm_button.rect.topleft)
        except Exception as exc:
            runtime_globals.game_console.log(f"[Xros] confirm draw failed: {exc}")
