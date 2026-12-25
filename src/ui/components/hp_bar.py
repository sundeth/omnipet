import math
import random

import pygame
from ui.components.component import UIComponent
from core import runtime_globals
from ui.ui_constants import *
from utils.asset_utils import image_load
from ui.fx_settings import flashy
from utils.pygame_utils import blit_with_cache


class HPBar(UIComponent):
    def __init__(self, x, y, width, height, left_progress=1.0, right_progress=1.0,
                 left_theme="GREEN", right_theme="BLUE"):
        super().__init__(x, y, width, height)
        self.base_bar_width = 100
        self.base_bar_height = 14
        self.base_center_size = 29

        self.left_progress = max(0.0, min(1.0, left_progress))
        self.right_progress = max(0.0, min(1.0, right_progress))

        self.left_theme = left_theme.upper() if isinstance(left_theme, str) else "GREEN"
        self.right_theme = right_theme.upper() if isinstance(right_theme, str) else "BLUE"

        self.center_image = None
        self.center_image_scaled = None

        self.left_bar_surface = None
        self.right_bar_surface = None

        self.surface_needs_rebuild = True
        self.needs_redraw = True

        self.mode = None
        self._auto_themes = True
        self.top_image = None
        self.top_image_scaled = None
        self._center_sprite_name = None

        # Animation state
        self._anim_damage_left = 0
        self._anim_damage_right = 0
        self._anim_start_left = None
        self._anim_start_right = None
        self._flash_left_until = 0
        self._flash_right_until = 0
        self._flash_duration_ms = 160
        self._anim_duration_ms = 800

        self.left_total = 100
        self.right_total = 100
        self.left_current = int(self.left_total * self.left_progress)
        self.right_current = int(self.right_total * self.right_progress)
        
        # Track end positions of filled bars (in base coordinates)
        self.left_end_x = 0
        self.right_end_x = 0

    # -----------------------
    # Public API
    # -----------------------
    def set_values(self, left_progress: float, right_progress: float):
        left_progress = max(0.0, min(1.0, left_progress))
        right_progress = max(0.0, min(1.0, right_progress))
        if left_progress != self.left_progress or right_progress != self.right_progress:
            self.left_progress = left_progress
            self.right_progress = right_progress
            self.surface_needs_rebuild = True
            self.needs_redraw = True
            self.left_current = int(self.left_total * self.left_progress)
            self.right_current = int(self.right_total * self.right_progress)

    def set_totals(self, left_total: int, right_total: int):
        self.left_total = max(1, int(left_total))
        self.right_total = max(1, int(right_total))
        self.left_current = max(0, min(self.left_current, self.left_total))
        self.right_current = max(0, min(self.right_current, self.right_total))
        self.left_progress = self.left_current / float(self.left_total)
        self.right_progress = self.right_current / float(self.right_total)
        self.surface_needs_rebuild = True
        self.needs_redraw = True
        self._arrive_pending = True     # a battle opens: the bars fill in

    def set_current_hp(self, left_current: int = None, right_current: int = None):
        if left_current is not None:
            self.left_current = max(0, min(int(left_current), self.left_total))
            self.left_progress = self.left_current / float(self.left_total)
        if right_current is not None:
            self.right_current = max(0, min(int(right_current), self.right_total))
            self.right_progress = self.right_current / float(self.right_total)
        self.surface_needs_rebuild = True
        self.needs_redraw = True

    def add_damage(self, side, amount: int):
        if isinstance(side, int):
            side = 'left' if side == 0 else 'right'
        side = (side or '').lower()
        dmg = int(amount)
        if dmg <= 0:
            return 0
        now = pygame.time.get_ticks()
        if side == 'left':
            pre_progress = self.left_current / float(self.left_total)
            applied = min(dmg, self.left_current)
            self.left_current -= applied
            self.left_progress = self.left_current / float(self.left_total)
            self._anim_damage_left += applied
            self._anim_start_left = now
            self._flash_left_until = now + self._flash_duration_ms
            self._spawn_chips('left', pre_progress, self.left_progress, now)
        else:
            pre_progress = self.right_current / float(self.right_total)
            applied = min(dmg, self.right_current)
            self.right_current -= applied
            self.right_progress = self.right_current / float(self.right_total)
            self._anim_damage_right += applied
            self._anim_start_right = now
            self._flash_right_until = now + self._flash_duration_ms
            self._spawn_chips('right', pre_progress, self.right_progress, now)
        self.surface_needs_rebuild = True
        self.needs_redraw = True
        return applied

    def set_mode(self, mode: str, module=None):
        """Set the HPBar mode and optionally a module for adventure mode.
        
        Args:
            mode: One of 'versus', 'adventure', 'pvp_host', 'pvp_client'
            module: Module object for adventure mode to display BattleIcon
        """
        mode = (mode or "").lower()
        if mode == self.mode:
            return
        self.mode = mode
        if mode == "versus":
            self._center_sprite_name = "HPVersus"
            if self._auto_themes:
                self.left_theme = "GREEN"
                self.right_theme = "BLUE"
        elif mode == "adventure":
            # In adventure mode, always load base HPLeft sprite first
            self._center_sprite_name = "HPLeft"
            if module and hasattr(module, 'folder_path'):
                self._module = module
            else:
                self._module = None
            if self._auto_themes:
                self.left_theme = "RED"
                self.right_theme = "BLUE"
        elif mode == "pvp_host":
            self._center_sprite_name = "HPLeft"
            if self._auto_themes:
                self.left_theme = "RED"
                self.right_theme = "BLUE"
        elif mode == "pvp_client":
            self._center_sprite_name = "HPRight"
            if self._auto_themes:
                self.left_theme = "BLUE"
                self.right_theme = "RED"
        else:
            self._center_sprite_name = None

        # Load center sprite
        if self.manager:
            if self._center_sprite_name:
                # Load standard UI sprite (base sprite)
                try:
                    sprite = self.manager.load_sprite_integer_scaling("Battle", self._center_sprite_name, "")
                    if sprite:
                        self.center_image = sprite
                        self.center_image_scaled = None
                except Exception as e:
                    runtime_globals.game_console.log(f"[HPBar] Failed to load center sprite: {e}")
                
                # For adventure mode, also load BattleIcon as overlay
                if mode == "adventure" and hasattr(self, '_module') and self._module:
                    try:
                        battle_icon_path = f"{self._module.folder_path}/BattleIcon.png"
                        icon = image_load(battle_icon_path).convert_alpha()
                        self.top_image = icon
                        self.top_image_scaled = None
                        runtime_globals.game_console.log(f"[HPBar] Loaded module BattleIcon overlay for {self._module.name}")
                    except Exception as e:
                        runtime_globals.game_console.log(f"[HPBar] Failed to load module BattleIcon overlay: {e}")
                        self.top_image = None
                        
        self.surface_needs_rebuild = True
        self.needs_redraw = True

    def on_manager_set(self):
        if self.manager and self._center_sprite_name and not self.center_image:
            try:
                sprite = self.manager.load_sprite_integer_scaling("Battle", self._center_sprite_name, "")
                if sprite:
                    self.center_image = sprite
                    self.center_image_scaled = None
            except Exception as e:
                runtime_globals.game_console.log(f"[HPBar] Failed to load center sprite on manager set: {e}")
        self.surface_needs_rebuild = True
        self.needs_redraw = True

    def get_theme_colors(self, theme_name: str):
        name = (theme_name or "").upper()
        if name == "GREEN":
            return {"shadow": GREEN_DARK, "primary": GREEN, "highlight": GREEN_LIGHT}
        elif name == "BLUE":
            return {"shadow": BLUE_DARK, "primary": BLUE, "highlight": BLUE_LIGHT}
        elif name in ("YELLOW", "YELLOW_BRIGHT", "YELLOWBRIGHT", "YELLOW_BRIGHT"):
            return {"shadow": YELLOW_BRIGHT_DARK, "primary": YELLOW_BRIGHT, "highlight": YELLOW_BRIGHT_LIGHT}
        elif name == "RED":
            return {"shadow": RED_DARK, "primary": RED, "highlight": RED_LIGHT}
        else:
            return {"shadow": GREY, "primary": GREY, "highlight": GREY}

    # -----------------------
    # Build half bar surface
    # -----------------------
    # A half bar is drawn at base size (100 x 14, a dot 2 x 2) for the right
    # side, filling from the centre (x 0) outwards, and mirrored for the left.
    # Rows (2 px each): 0 rim, 2 the top edge, 4/6/8 the body, 10 the bottom
    # edge, 12 rim; the 14 rows whole (the old bar started a row down and
    # lost the bottom rim's lower row);
    # the edges and the rims mirror each other (owner, 2026-11-19).
    #
    # Touches (owner, 2026-11-19: "it does animate nicely as is, still take a
    # look if it can get some visual touches"): the body carries a gloss row
    # and a shaded row (no segments: the modules' HP scales differ); the
    # fill's end is capped as its tip is; the drain trail is white in the
    # bar's shape. With Flashy Effects on: the bars fill in when a battle opens,
    # chips fly off a hit, a glint runs along a bar now and then and a bar
    # under a quarter breathes (all slower than 0.2 s a state).

    BODY = 97           #: the body's length (rows 5-9), the scale of the fill
    TIP = 95            #: where the body's light rows end (the tip: a dot of the side's colour)
    ARRIVE_MS = 500
    GLINT_EVERY_MS = 3600
    GLINT_MS = 600
    BREATHE_MS = 1400   #: a full breath; 0.7 s a way
    LOW = 0.25
    CHIP_MS = 520

    @staticmethod
    def _mix(a, b, k):
        return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))

    def _palette(self, theme_name, trail=False):
        c = self.get_theme_colors(theme_name)
        shadow, primary, highlight = c["shadow"], c["primary"], c["highlight"]
        if trail:
            # The lost stretch: white, edged in the side's light colour
            white = (255, 255, 255)
            return {"shadow": primary, "primary": highlight, "body": white,
                    "gloss": white, "shade": self._mix(white, highlight, 0.5)}
        return {"shadow": shadow, "primary": primary, "body": highlight,
                "gloss": self._mix(highlight, (255, 255, 255), 0.75),
                "shade": self._mix(highlight, primary, 0.22)}

    def _cached(self, key, build):
        cache = self.__dict__.setdefault("_surface_cache", {})
        if key not in cache:
            cache[key] = build()
        return cache[key]

    @staticmethod
    def _orient(surface, direction):
        return pygame.transform.flip(surface, True, False) if direction == "left" else surface

    def _empty_bar(self, theme_name, direction):
        def build():
            s = pygame.Surface((100, 14), pygame.SRCALPHA)
            shadow = self.get_theme_colors(theme_name)["shadow"]
            # The fill's shape grown by a dot on every row: rims 95, edges
            # 97, body 99 (the fill: edges 95, body 97)
            pygame.draw.rect(s, shadow, (0, 0, 95, 2))
            pygame.draw.rect(s, shadow, (0, 2, 97, 2))
            pygame.draw.rect(s, shadow, (0, 4, 99, 6))
            pygame.draw.rect(s, shadow, (0, 10, 97, 2))
            pygame.draw.rect(s, shadow, (0, 12, 95, 2))
            return self._orient(s, direction)
        return self._cached(("empty", theme_name, direction), build)

    def _full_fill(self, theme_name, direction, trail=False):
        def build():
            p = self._palette(theme_name, trail)
            s = pygame.Surface((100, 14), pygame.SRCALPHA)
            # The edges end a dot short of the body: the track (a dot
            # outside on every row) outlines the fill evenly
            pygame.draw.rect(s, p["shadow"], (0, 2, 2, 10))
            pygame.draw.rect(s, p["primary"], (2, 2, 93, 2))
            pygame.draw.rect(s, p["primary"], (2, 4, 95, 6))
            pygame.draw.rect(s, p["body"], (4, 4, 91, 6))
            pygame.draw.rect(s, p["gloss"], (4, 4, 91, 2))
            pygame.draw.rect(s, p["shade"], (4, 8, 91, 2))
            pygame.draw.rect(s, p["primary"], (2, 10, 93, 2))
            return self._orient(s, direction)
        return self._cached(("fill", theme_name, direction, trail), build)

    def build_half_bar_surface(self, base_width, base_height, progress, theme_name, direction="right"):
        """The half bar at base size and the base x where its fill ends.

        direction: "right" fills from the centre (x 0) to the right (the
        player's bar), "left" from the centre (x 100) to the left. The fill
        is the full bar cut at its length, its end shaped as the tip is (a
        dot of the side's colour, the edges a dot shorter).
        """
        surface = self._empty_bar(theme_name, direction).copy()
        progress = max(0.0, min(1.0, progress))
        fill = int(self.BODY * progress)
        if fill <= 0:
            return surface, 0
        full = self._full_fill(theme_name, direction)
        x0 = 0 if direction == "right" else 100 - fill
        surface.blit(full, (x0, 0), pygame.Rect(x0, 0, fill, 14))
        if 4 < fill < self.BODY:
            colors = self.get_theme_colors(theme_name)
            edge = fill - 2 if direction == "right" else 100 - fill
            pygame.draw.rect(surface, colors["primary"], (edge, 4, 2, 6))
            pygame.draw.rect(surface, colors["shadow"], (edge, 2, 2, 2))
            pygame.draw.rect(surface, colors["shadow"], (edge, 10, 2, 2))
        end_x = fill if direction == "right" else 100 - fill
        return surface, end_x

    def _flash_bar(self, theme_name, direction, size):
        """The half bar's outline in white (a hit), scaled to *size*."""
        def build():
            empty = pygame.transform.scale(self._empty_bar(theme_name, direction), size)
            return pygame.mask.from_surface(empty).to_surface(
                setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))
        return self._cached(("flash", theme_name, direction, size), build)

    def _trail_bar(self, theme_name, direction, size):
        return self._cached(("trail", theme_name, direction, size),
                            lambda: pygame.transform.scale(self._full_fill(theme_name, direction, True), size))

    # -----------------------
    # Rendering
    # -----------------------
    def _arrival(self, now):
        """How far the bars have filled in (1.0 once arrived)."""
        start = getattr(self, "_arrive_start", None)
        if start is None:
            return 1.0
        k = (now - start) / float(self.ARRIVE_MS)
        if k >= 1.0:
            self._arrive_start = None
            self.surface_needs_rebuild = True
            return 1.0
        k = max(0.0, k)
        return 1.0 - (1.0 - k) ** 3

    def _geometry(self):
        scale = self.manager.ui_scale if self.manager else 1
        left_bar_w = int(self.base_bar_width * scale)
        right_bar_w = int(self.base_bar_width * scale)
        bar_h = int(self.base_bar_height * scale)
        center_s = int(self.base_center_size * scale)
        total_w = left_bar_w + center_s + right_bar_w
        left_x = (self.rect.width - total_w) // 2
        bar_y = (self.rect.height - bar_h) // 2
        center_left = left_x + left_bar_w
        right_left = center_left + center_s
        return scale, left_bar_w, right_bar_w, bar_h, center_s, left_x, bar_y, center_left, right_left

    def render(self):
        # Reuse a cached render surface to avoid per-frame allocations
        target_size = (self.rect.width, self.rect.height)
        if not hasattr(self, "_render_surface") or self._render_surface is None or self._render_surface.get_size() != target_size:
            self._render_surface = pygame.Surface(target_size, pygame.SRCALPHA)
        surface = self._render_surface
        surface.fill((0, 0, 0, 0))
        (scale, left_bar_w, right_bar_w, bar_h, center_s,
         left_x, bar_y, center_left, right_left) = self._geometry()
        now = pygame.time.get_ticks()
        shown = self._arrival(now)

        # Rebuild surfaces if needed
        if (self.surface_needs_rebuild or shown < 1.0
                or self.left_bar_surface is None or self.right_bar_surface is None):
            left_surface, self.left_end_x = self.build_half_bar_surface(
                self.base_bar_width, self.base_bar_height, self.left_progress * shown, self.left_theme, "left")
            self.left_bar_surface = pygame.transform.scale(left_surface, (left_bar_w, bar_h))
            right_surface, self.right_end_x = self.build_half_bar_surface(
                self.base_bar_width, self.base_bar_height, self.right_progress * shown, self.right_theme, "right")
            self.right_bar_surface = pygame.transform.scale(right_surface, (right_bar_w, bar_h))
            self.surface_needs_rebuild = shown < 1.0

        # A hit: the bar goes white and jumps up then down (2 px each)
        def get_shake_offset(flash_until):
            if flash_until <= now:
                return 0
            flash_progress = 1.0 - ((flash_until - now) / self._flash_duration_ms)
            if flash_progress < 0.33:
                return int(-2 * scale)
            if flash_progress < 0.66:
                return int(2 * scale)
            return 0

        for side, bar_left, bar_w, theme, bar_surface in (
                ("left", left_x, left_bar_w, self.left_theme, self.left_bar_surface),
                ("right", right_left, right_bar_w, self.right_theme, self.right_bar_surface)):
            flash_until = getattr(self, f"_flash_{side}_until", 0)
            if flash_until > now:
                blit_with_cache(surface, self._flash_bar(theme, side, (bar_w, bar_h)),
                                (bar_left, bar_y + get_shake_offset(flash_until)))
                continue
            blit_with_cache(surface, bar_surface, (bar_left, bar_y))

            # The drain: the stretch just lost, in the bar's shape, shrinking
            # back to the fill's end
            anim_damage = getattr(self, f"_anim_damage_{side}", 0)
            anim_start = getattr(self, f"_anim_start_{side}", None)
            if anim_damage <= 0 or anim_start is None:
                continue
            shrink = max(0.0, 1.0 - (now - anim_start) / float(self._anim_duration_ms))
            if shrink <= 0.0:
                setattr(self, f"_anim_damage_{side}", 0)
                setattr(self, f"_anim_start_{side}", None)
                continue
            total_hp = self.left_total if side == "left" else self.right_total
            end_x = self.left_end_x if side == "left" else self.right_end_x
            length = int(anim_damage / float(total_hp) * self.BODY * shrink)
            if side == "left":
                x0 = max(3, end_x - length) if end_x else max(3, 100 - length)
                x1 = end_x if end_x else 100
            else:
                x0 = end_x
                x1 = min(self.BODY, end_x + length)
            if x1 - x0 <= 0:
                continue
            trail = self._trail_bar(theme, side, (bar_w, bar_h))
            area = pygame.Rect(int(x0 * scale), int(2 * scale), int((x1 - x0) * scale), int(10 * scale))
            surface.blit(trail, (bar_left + area.x, bar_y + area.y), area)

        # Draw center image (base sprite at 29x29 centered)
        if self.center_image:
            center_img_size = int(29 * scale)
            if not self.center_image_scaled or self.center_image_scaled.get_width() != center_img_size:
                try:
                    self.center_image_scaled = pygame.transform.scale(self.center_image, (center_img_size, center_img_size))
                except Exception as e:
                    runtime_globals.game_console.log(f"[HPBar] Failed to scale center image: {e}")
                    self.center_image_scaled = self.center_image
            img_x = center_left + (center_s - center_img_size) // 2
            img_y = bar_y + (bar_h - center_img_size) // 2
            blit_with_cache(surface, self.center_image_scaled, (img_x, img_y))

            # For adventure mode, draw BattleIcon overlay with 2px margin
            if self.mode == "adventure" and self.top_image:
                margin = int(2 * scale)
                overlay_size = center_img_size - (margin * 2)
                if overlay_size > 0:
                    if not self.top_image_scaled or self.top_image_scaled.get_width() != overlay_size:
                        try:
                            self.top_image_scaled = pygame.transform.scale(self.top_image, (overlay_size, overlay_size))
                        except Exception as e:
                            runtime_globals.game_console.log(f"[HPBar] Failed to scale overlay image: {e}")
                            self.top_image_scaled = self.top_image
                    blit_with_cache(surface, self.top_image_scaled, (img_x + margin, img_y + margin))
        else:
            placeholder = pygame.Surface((center_s, center_s), pygame.SRCALPHA)
            pygame.draw.rect(placeholder, (60, 60, 60), placeholder.get_rect(), border_radius=4)
            blit_with_cache(surface, placeholder, (center_left, (self.rect.height - center_s) // 2))

        return surface

    # -----------------------
    # Flair (Flashy Effects on), drawn over the cached bar
    # -----------------------
    def draw(self, surface, ui_local=False):
        if not self.visible:
            return
        now = pygame.time.get_ticks()
        lively = flashy()
        if getattr(self, "_arrive_pending", False):
            self._arrive_pending = False
            self._arrive_start = now if lively else None
            self.surface_needs_rebuild = True
        if getattr(self, "_arrive_start", None) is not None or self.is_animating():
            self.needs_redraw = True
        super().draw(surface, ui_local)
        if not lively or getattr(self, "_arrive_start", None) is not None:
            if not lively:
                self._chips = []
            return
        if ui_local and self.manager:
            ox, oy = self.rect.x - self.manager.ui_offset_x, self.rect.y - self.manager.ui_offset_y
        else:
            ox, oy = self.rect.topleft
        (scale, left_bar_w, right_bar_w, bar_h, _center_s,
         left_x, bar_y, _center_left, right_left) = self._geometry()
        sides = (("left", ox + left_x, self.left_theme, self.left_end_x, self.left_progress, 0),
                 ("right", ox + right_left, self.right_theme, self.right_end_x, self.right_progress,
                  self.GLINT_EVERY_MS // 2))
        for side, bar_left, theme, end_x, progress, offset in sides:
            if getattr(self, f"_flash_{side}_until", 0) > now or progress <= 0:
                continue
            # The fill's body, centre edge to end, in screen pixels
            # The fill from the centre to its end cap, top edge and body
            if side == "right":
                x0, x1 = 2, min(end_x - 2, self.TIP)
            else:
                x0, x1 = max(end_x + 2, 100 - self.TIP), 98
            if x1 <= x0:
                continue
            body = pygame.Rect(bar_left + int(x0 * scale), oy + bar_y + int(2 * scale),
                               int((x1 - x0) * scale), int(10 * scale))
            colors = self.get_theme_colors(theme)
            if progress <= self.LOW:
                self._breathe(surface, body, colors["primary"], now)
            else:
                self._glint(surface, body, side, scale, (now + offset) % self.GLINT_EVERY_MS)
        self._draw_chips(surface, ox, oy + bar_y, now)

    def _breathe(self, surface, body, color, now):
        """Under a quarter the bar's body sways to its deeper colour and back."""
        k = 0.5 - 0.5 * math.cos(2 * math.pi * (now % self.BREATHE_MS) / self.BREATHE_MS)
        tint = self._cached(("tint", color, body.height), lambda: self._solid(color, body.height))
        tint.set_alpha(int(190 * k))
        surface.blit(tint, body.topleft, pygame.Rect(0, 0, body.width, body.height))

    def _glint(self, surface, body, side, scale, t):
        """Now and then a glint runs from the centre to the bar's end."""
        if t >= self.GLINT_MS:
            return
        k = t / float(self.GLINT_MS)
        band = int(6 * scale)
        travel = body.width + band
        x = body.left + int(travel * k) - band if side == "right" else body.right - int(travel * k)
        shine = self._cached(("glint", band, body.height), lambda: self._glint_band(band, body.height, scale))
        clip = surface.get_clip()
        surface.set_clip(body.clip(clip) if clip else body)
        surface.blit(shine, (x, body.top))
        surface.set_clip(clip)

    @staticmethod
    def _solid(color, height):
        s = pygame.Surface((height * 20, height))
        s.fill(color)
        return s

    @staticmethod
    def _glint_band(band, height, scale):
        """A slanted band of light, a dot a row."""
        s = pygame.Surface((band + height, height), pygame.SRCALPHA)
        dot = max(1, int(2 * scale))
        for row in range(0, height, dot):
            lean = (height - row) // 2
            s.fill((255, 255, 255, 230), (lean, row, band - dot, dot))
            s.fill((255, 255, 255, 120), (lean + band - dot, row, dot, dot))
        return s

    def _spawn_chips(self, side, before, after, now):
        """A hit knocks chips off the stretch just lost."""
        if not flashy():
            return
        rng = random.Random(now * 7 + (1 if side == "left" else 2))
        a = int(self.BODY * after)
        b = int(self.BODY * before)
        if side == "left":
            a, b = 100 - b, 100 - a
        lo, hi = min(a, b), max(a, b)
        outward = -1 if side == "left" else 1
        chips = self.__dict__.setdefault("_chips", [])
        chips[:] = [c for c in chips if now - c["at"] < self.CHIP_MS]
        for i in range(5):
            chips.append({
                "side": side, "at": now,
                "x": rng.uniform(lo, max(lo + 1, hi)), "y": rng.choice((4, 6)),
                "vx": outward * rng.uniform(10, 60), "vy": rng.uniform(-70, -30),
                "light": i % 2 == 0,
            })

    def _draw_chips(self, surface, ox, top, now):
        chips = getattr(self, "_chips", None)
        if not chips:
            return
        (scale, _lw, _rw, _bh, _cs, left_x, _by, _cl, right_left) = self._geometry()
        g = 260.0
        alive = []
        for c in chips:
            t = (now - c["at"]) / 1000.0
            if t * 1000 >= self.CHIP_MS:
                continue
            alive.append(c)
            x = c["x"] + c["vx"] * t
            y = c["y"] + c["vy"] * t + 0.5 * g * t * t
            colors = self.get_theme_colors(self.left_theme if c["side"] == "left" else self.right_theme)
            color = colors["highlight"] if c["light"] else colors["primary"]
            size = 2 if t * 1000 < self.CHIP_MS * 0.6 else 1
            bar_left = left_x if c["side"] == "left" else right_left
            px = ox + bar_left + int(int(x / 2) * 2 * scale)
            py = top + int(int(y / 2) * 2 * scale)
            d = max(1, int(size * scale))
            surface.fill(colors["shadow"], (px - max(1, int(scale)), py - max(1, int(scale)),
                                            d + 2 * max(1, int(scale)), d + 2 * max(1, int(scale))))
            surface.fill(color, (px, py, d, d))
        self._chips = alive

    def is_animating(self) -> bool:
        """Is the bar still draining, or flashing the hit that drained it?

        The battle screen waits on this before handing over to the result, so
        the blow that ends a fight is watched rather than glimpsed.
        """
        now = pygame.time.get_ticks()
        draining = ((self._anim_damage_left and self._anim_start_left)
                    or (self._anim_damage_right and self._anim_start_right))
        flashing = (self._flash_left_until > now
                    or self._flash_right_until > now)
        return bool(draining or flashing)

    def update(self):
        """Update per-frame; ensure animated HPBar keeps re-rendering while active."""
        anim_active = self.is_animating()

        # if any animation/flash is active, force redraw every frame
        if anim_active:
            self.needs_redraw = True


# ---------------------------------------------------------------------------
# A combatant's own bar (the battle's small bar under each Digimon, shown for
# a moment after a hit; UI rework, 2026-11-29; it was a red and a green
# rectangle). Kept plain because it is small (owner, 2026-11-29: the big bar's
# look shrunk to 5 rows "did not look good", "simpler versions", made for
# 240x240): 8 dots high as the old one, a dark rim with cut corners, the fill
# one solid colour of the side's theme with a single light row on top, the
# empty track dark; the stretch just lost white while it drains. Drawn at 1x,
# *width* dots wide, scaled whole by the caller.
# ---------------------------------------------------------------------------
_MINI_CACHE = {}
MINI_HEIGHT = 8


def mini_bar(theme_name, width, progress, trail=None):
    """A combatant's bar at 1x: *progress* (0..1) filled, *trail* (0..1, at
    least *progress*) the white stretch lost to the last hit. Cached."""
    width = max(6, int(width))
    inner = width - 2
    rows = MINI_HEIGHT - 2
    fill = max(0, min(inner, int(round(inner * max(0.0, min(1.0, progress))))))
    if progress > 0 and fill == 0:
        fill = 1
    lost = fill if trail is None else max(fill, min(inner, int(round(inner * max(0.0, min(1.0, trail))))))
    key = (theme_name, width, fill, lost)
    surface = _MINI_CACHE.get(key)
    if surface is not None:
        return surface
    colors = HPBar.get_theme_colors(None, theme_name)
    shadow, primary, highlight = colors["shadow"], colors["primary"], colors["highlight"]
    rim = HPBar._mix(shadow, (0, 0, 0), 0.5)
    track = HPBar._mix(shadow, (0, 0, 0), 0.75)
    surface = pygame.Surface((width, MINI_HEIGHT), pygame.SRCALPHA)
    # The rim, its corners cut
    surface.fill(rim, (1, 0, width - 2, 1))
    surface.fill(rim, (1, MINI_HEIGHT - 1, width - 2, 1))
    surface.fill(rim, (0, 1, 1, rows))
    surface.fill(rim, (width - 1, 1, 1, rows))
    surface.fill(track, (1, 1, inner, rows))
    if lost > fill:
        surface.fill((255, 255, 255), (1 + fill, 1, lost - fill, rows))
    if fill:
        surface.fill(primary, (1, 1, fill, rows))
        surface.fill(highlight, (1, 1, fill, 1))
    if len(_MINI_CACHE) > 256:
        _MINI_CACHE.clear()
    _MINI_CACHE[key] = surface
    return surface
