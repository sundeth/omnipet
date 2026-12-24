"""
Tutorial Focus - the tutorial's pointer (UI rework 3.0, 2026-11-29).

The screen is dimmed but for what a step points at: a hole with cut corners
(the frame's plates' shape), and round the hole the standard cursor of every
reworked scene, four corners that slide from one place to the next and
breathe (WindowMenu, library_kit.Cursor: the same arms, gap, slide and
breath). The corners are the frame's bright yellow
(scene_palette.TITLE_COLORS["YELLOW_BRIGHT"], BACK's highlight): the
tutorial's pointer is never taken for the scene's own cursor, which keeps its
theme's colour inside the hole. Before 1.1 it was a plain yellow rectangle.

Coordinates are the base 240x240 square's. A part of a scene drawn by a
UIManager is given in that manager's square (``set_positioning_mode
("ui_manager", manager)``); the main screen's in the screen's centred square
("global"). Everything is drawn at the screen's whole scale: the corners cut
CUT px and the arms CURSOR_ARM px at 1x, times that scale, as WindowMenu draws
its cursor.

Cost: the dim is one full-screen picture, built when the hole moves and kept
(run-length encoded) while it stands still; the corners are eight small fills
a frame. While it fades in or out the picture is blended at the fade's alpha.
"""

import pygame

from core import game_globals, runtime_globals
from ui.scene_palette import TITLE_COLORS
from ui.ui_constants import BLACK


def to_base(manager, rect):
    """A screen rectangle of a scene drawn by *manager* in the base 240
    coordinates the focus takes (the reworked scenes give their parts' rects
    on screen: a tile, a door)."""
    if rect is None or manager is None:
        return None
    scale = manager.ui_scale or 1
    return ((rect.x - manager.ui_offset_x) / scale, (rect.y - manager.ui_offset_y) / scale,
            rect.w / scale, rect.h / scale)


#: The dim: the frame's background colour, most of the way opaque
DIM = BLACK + (176,)
#: The hole's corners, cut like a plate's (1x)
CUT = 4
#: The pointer's colour: the frame's bright yellow
POINTER = TITLE_COLORS["YELLOW_BRIGHT"]
#: The standard cursor (WindowMenu): arms, gap to the hole, the share of the
#: way it slides a frame at 30 frames a second, one breath in seconds
CURSOR_ARM = 4
CURSOR_GAP = 1
CURSOR_SLIDE = 0.53
BREATH_SECONDS = 1.0


class TutorialFocus:
    """The dim, its holes and the pointer's corners (see the module's note)."""

    STATE_OFF = 0
    STATE_FADE_IN = 1
    STATE_ACTIVE = 2
    STATE_FADE_OUT = 3

    def __init__(self):
        self.state = self.STATE_OFF
        #: Where the holes are going: (x, y, w, h) in base coordinates, padded
        self.focus_rects = []
        #: Where they are drawn now (sliding toward focus_rects)
        self._shown = []
        self.alpha = 0
        self.max_alpha = DIM[3]
        fps = max(1, game_globals.configuration.frame_rate)
        self.fade_frames = max(1, fps // 4)
        self.fade_counter = 0
        self._slide = 1 - (1 - CURSOR_SLIDE) ** (30 / fps)
        self._breath_frames = max(2, int(BREATH_SECONDS * fps))
        self._tick = 0

        # The dim over the whole screen, with the holes cut out
        self.overlay_surface = None
        self._overlay_key = None

        # Positioning mode: "global" (the main screen) or "ui_manager"
        self.positioning_mode = "global"
        self.ui_manager_ref = None

    # ------------------------------------------------------------ pointing
    def focus_on(self, x: int, y: int, w: int, h: int, padding: int = 4):
        """Point at one region (base coordinates); *padding* round it. From
        another region the hole and the corners slide over."""
        self._aim([(x, y, w, h)], padding)

    def _aim(self, rects, padding):
        targets = [(x - padding, y - padding, w + padding * 2, h + padding * 2) for x, y, w, h in rects]
        slide = (self.state in (self.STATE_FADE_IN, self.STATE_ACTIVE)
                 and len(self._shown) == len(targets) == 1)
        self.focus_rects = targets
        if not slide:
            self._shown = [list(map(float, r)) for r in targets]
        # Always fade in when pointing anew, even while fading out
        if self.state in (self.STATE_OFF, self.STATE_FADE_OUT):
            self.state = self.STATE_FADE_IN
            self.fade_counter = 0
            self.alpha = 0
        self._overlay_key = None

    def set_positioning_mode(self, mode: str, ui_manager=None):
        """"global" (the screen's centred square) or "ui_manager" (the square
        *ui_manager* draws its scene in)."""
        self.positioning_mode = mode
        self.ui_manager_ref = ui_manager
        self._overlay_key = None

    def focus_off(self):
        """Fade the dim away."""
        if self.state in (self.STATE_FADE_IN, self.STATE_ACTIVE):
            self.state = self.STATE_FADE_OUT
            self.fade_counter = 0

    # ------------------------------------------------------------ the square
    def _square(self):
        """(scale, x, y) of the 240 square on the screen, and the whole scale
        lines are drawn at."""
        manager = self.ui_manager_ref if self.positioning_mode == "ui_manager" else None
        if manager is not None:
            scale = manager.ui_scale or 1
            x0 = manager.ui_offset_x + (manager.ui_width - int(240 * scale)) // 2
            y0 = manager.ui_offset_y + (manager.ui_height - int(240 * scale)) // 2
        else:
            scale = runtime_globals.UI_SCALE or 1
            x0 = (runtime_globals.SCREEN_WIDTH - int(240 * scale)) // 2
            y0 = (runtime_globals.SCREEN_HEIGHT - int(240 * scale)) // 2
        return scale, x0, y0, max(1, int(scale))

    def _screen_rect(self, rect):
        scale, x0, y0, _whole = self._square()
        x, y, w, h = rect
        return pygame.Rect(x0 + int(round(x * scale)), y0 + int(round(y * scale)),
                           int(round(w * scale)), int(round(h * scale)))

    @property
    def moving(self):
        """Whether the hole is still sliding to its place."""
        return any(abs(a - b) >= 0.5 for shown, goal in zip(self._shown, self.focus_rects)
                   for a, b in zip(shown, goal))

    # ------------------------------------------------------------ each frame
    def update(self):
        self._tick += 1
        if self.state == self.STATE_FADE_IN:
            self.fade_counter += 1
            self.alpha = min(self.max_alpha, int(self.max_alpha * self.fade_counter / self.fade_frames))
            if self.fade_counter >= self.fade_frames:
                self.state = self.STATE_ACTIVE
                self.alpha = self.max_alpha
        elif self.state == self.STATE_FADE_OUT:
            self.fade_counter += 1
            self.alpha = max(0, int(self.max_alpha * (1 - self.fade_counter / self.fade_frames)))
            if self.fade_counter >= self.fade_frames:
                self.state = self.STATE_OFF
                self.alpha = 0
                self.focus_rects = []
                self._shown = []
                self._overlay_key = None
        if self.state != self.STATE_OFF and self.moving:
            for shown, goal in zip(self._shown, self.focus_rects):
                for k in range(4):
                    shown[k] += (goal[k] - shown[k]) * self._slide
            if not self.moving:
                self._shown = [list(map(float, r)) for r in self.focus_rects]

    def _holes(self):
        """The holes where they are now, kept inside the screen by the
        corners' reach (an icon at the screen's edge keeps all four)."""
        whole = self._square()[3]
        reach = (CURSOR_GAP + 1) * whole
        screen = pygame.Rect(0, 0, runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT)
        inside = screen.inflate(-2 * reach, -2 * reach)
        return [self._screen_rect(r).clip(inside) for r in self._shown]

    def _rebuild_overlay(self):
        """The dim with the holes cut out, for the holes where they are now."""
        holes = self._holes()
        size = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT)
        key = (size, tuple(tuple(h) for h in holes), self._square()[3])
        if key == self._overlay_key and self.overlay_surface is not None:
            return
        self._overlay_key = key
        whole = key[2]
        overlay = pygame.Surface(size, pygame.SRCALPHA)
        overlay.fill(DIM)
        cut = CUT * whole
        for r in holes:
            x, y, w, h = r
            if w <= 2 * cut or h <= 2 * cut:
                overlay.fill((0, 0, 0, 0), r)
                continue
            pygame.draw.polygon(overlay, (0, 0, 0, 0), [
                (x + cut, y), (x + w - 1 - cut, y), (x + w - 1, y + cut), (x + w - 1, y + h - 1 - cut),
                (x + w - 1 - cut, y + h - 1), (x + cut, y + h - 1), (x, y + h - 1 - cut), (x, y + cut)])
        if not self.moving:
            # Blitted every frame while it stands still: RLE skips the holes
            from utils.pygame_utils import rle_accelerate
            rle_accelerate(overlay)
        self.overlay_surface = overlay

    def _draw_corners(self, surface):
        """The standard cursor round each hole: four corners, breathing."""
        whole = self._square()[3]
        breath = 1 if self._tick % self._breath_frames < self._breath_frames // 2 else 0
        grow = (CURSOR_GAP + breath) * whole
        arm = CURSOR_ARM * whole
        fill = surface.fill
        for hole in self._holes():
            x, y = hole.x - grow, hole.y - grow
            right = hole.right - 1 + grow - (whole - 1)
            bottom = hole.bottom - 1 + grow - (whole - 1)
            for corner_x, arm_x in ((x, x), (right, right + whole - arm)):
                for corner_y, arm_y in ((y, y), (bottom, bottom + whole - arm)):
                    fill(POINTER, (arm_x, corner_y, arm, whole))
                    fill(POINTER, (corner_x, arm_y, whole, arm))

    def draw(self, surface: pygame.Surface):
        if self.state == self.STATE_OFF or not self._shown:
            return
        self._rebuild_overlay()
        if self.alpha >= self.max_alpha:
            # Steady: the picture as built (copying and re-fading a
            # full-screen surface every frame cost the Pi Zero 2W dearly)
            surface.blit(self.overlay_surface, (0, 0))
        else:
            faded = self.overlay_surface.copy()
            faded.fill((255, 255, 255, int(255 * self.alpha / self.max_alpha)),
                       special_flags=pygame.BLEND_RGBA_MULT)
            surface.blit(faded, (0, 0))
        if self.state == self.STATE_ACTIVE:
            self._draw_corners(surface)

    # ------------------------------------------------------------ asking
    def is_active(self) -> bool:
        """Whether the dim shows (fading included)."""
        return self.state != self.STATE_OFF

    def is_fully_visible(self) -> bool:
        """Whether the dim has faded in and the hole stands where it points."""
        return self.state == self.STATE_ACTIVE and not self.moving

    def screen_rects(self):
        """Where the holes point (screen), wherever they are on their way."""
        return [self._screen_rect(r) for r in self.focus_rects]

    def is_click_inside_focus(self, screen_x: int, screen_y: int) -> bool:
        """Whether a click at a screen position lands in a hole (True with
        nothing pointed at)."""
        if self.state == self.STATE_OFF or not self.focus_rects:
            return True
        return any(r.collidepoint(screen_x, screen_y) for r in self.screen_rects())
