"""
Healing Plates - the Healing scene's two choices (UI rework 3.0, the owner's
pick of 2026-11-20: the CLINIC mockup, utilities/claude/ui_rework/
healing_mockups.py): SICK (Dots) and INJURED (Skull) side by side, each a
plate with the old scene's icon, its word, the Digimon a dose of it reaches
(1x, a pip a dose still needed under each) and a syringe lying along the
bottom with that medicine in it.

The syringe holds the most doses any Digimon of the kind needs in its form
(``heal_doses``, a mark between doses) and is filled as far as the doses
still needed; it fills as the plates arrive, a drop blinks at the needle while
there is medicine, and a dose pushes the plunger one mark. A kind nobody has
is a dim plate: NONE, the syringe empty.

The standard motions (docs/ui-rework.md "The scene's motif"): the plates
arrive one after the other, the cursor's four corners slide between them and
breathe, the focused icon bobs, a press is ui.press's (flash and swell); a plate that has
nothing to treat shakes.

Input: LEFT/RIGHT choose, A gives the medicine; the mouse chooses by hovering
and gives by a click, a tap gives at once. The scene does the healing:
``on_dose(kind)`` when the medicine is chosen (it may refuse: return False),
``on_land(kind)`` when the plunger has pushed the dose (0.45 s later), and
``needs(kind)`` says which Digimon still need that kind's medicine.
"""
import math

import pygame

from ui.components.component import UIComponent
from ui.scene_palette import scene_palette, dim
from ui import pixel_art, scene_backdrop
from utils.asset_utils import base_font
from ui.ui_constants import TEXT_FONT
from core import runtime_globals
from core import constants
from utils import ailments

KINDS = ("sick", "injury")
#: The old scene's icons (assets/ui), one a kind
ICONS = {"sick": "Healing_Dots", "injury": "Healing_Skull"}
WORDS = {"sick": "SICK", "injury": "INJURED"}
#: The medicine's colour, a kind each (the syringe, the drops, the pips)
LIQUID = {"sick": (170, 140, 255), "injury": (255, 120, 110)}
#: Seconds: the plunger's push (the dose lands at its end), the fill as the
#: plates arrive, a plate's shake
PUSH, FILL, SHAKE = 0.45, 0.45, 0.3


def _ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def pips(count, color, size=2, gap=1):
    """A row of *count* dose pips at 1x (an empty surface for none)."""
    width = max(1, count * (size + gap) - gap)
    surface = pygame.Surface((width, size), pygame.SRCALPHA)
    for k in range(count):
        surface.fill(color, (k * (size + gap), 0, size, size))
    return surface


class HealingPlates(UIComponent):
    #: The plates inside the component (1x): room round them for the
    #: cursor's corners and the arrival
    PLATES = {"sick": pygame.Rect(6, 6, 106, 140), "injury": pygame.Rect(120, 6, 106, 140)}
    ARRIVE = 6

    def __init__(self, x, y, width, height, needs, full):
        super().__init__(x, y, width, height)
        self.focusable = True
        self.is_dynamic = True
        #: needs(kind) -> the Digimon that still need that medicine
        self.needs = needs
        #: kind -> doses the syringe holds (the most a Digimon of it needs)
        self.full = dict(full)
        self.on_dose = None
        self.on_land = None
        self.index = next((i for i, k in enumerate(KINDS) if self.needs(k)), 0)
        self.description = ""
        self._tick = 0
        self._cursor = None             # the corners' rect, sliding (1x floats)
        self._pressed = -99             # tick of the last press
        self._shake = {}                # kind -> tick its shake began
        self._dose = None               # (kind, tick) of the dose being pushed
        self._render_key = None
        self._icons = {}
        self._font = base_font(TEXT_FONT, 16)
        self._describe()

    # ------------------------------------------------------------ state
    def kind(self):
        return KINDS[self.index]

    def busy(self):
        """A dose is being pushed."""
        return self._dose is not None

    def _seconds(self, since):
        return (self._tick - since) / max(1, constants.FRAME_RATE)

    def _describe(self):
        kind = self.kind()
        pets = self.needs(kind)
        if not pets:
            self.description = "Nobody is " + ("sick" if kind == "sick" else "injured")
            return
        names = [p.name for p in pets]
        who = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        most = max(ailments.doses(p, kind) for p in pets)
        self.description = f"Medicine for {who}" + (f" ({most} doses)" if most > 1 else "")

    def refresh(self):
        """After the party changed: the description, a redraw."""
        self._describe()
        self.needs_redraw = True

    def go_to(self, index):
        if index != self.index and not self.busy():
            self.index = index
            runtime_globals.game_sound.play("menu")
            self._describe()
            self.needs_redraw = True

    def give(self):
        """A, a click or a tap: the focused plate's medicine."""
        if self.busy():
            return True
        kind = self.kind()
        if not self.needs(kind):
            runtime_globals.game_sound.play("cancel")
            self._shake[kind] = self._tick
            return True
        if self.on_dose and self.on_dose(kind) is False:
            return True
        self._pressed = self._tick
        self._dose = (kind, self._tick)
        return True

    def shown(self, kind):
        """Doses of medicine drawn in *kind*'s syringe now."""
        shown = float(max([ailments.doses(p, kind) for p in self.needs(kind)] or [0]))
        if self._dose and self._dose[0] == kind:
            shown -= _ease(self._seconds(self._dose[1]) / (PUSH * 0.8))
        return max(0.0, shown) * _ease((self._seconds(0) - 0.35) / FILL)

    def tip(self, kind):
        """The needle's tip of *kind*'s syringe, in the scene's 1x coordinates."""
        base = self.base_rect or self.rect
        x, y = self._syringe_origin(self.PLATES[kind])
        return base.x + x + 77, base.y + y + 6

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        if not self.visible or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if event_type == "LCLICK":
            if data and "pos" in data and self.rect.collidepoint(data["pos"]):
                kind = self._plate_at(self._local(data["pos"]))
                if kind is None:
                    return True
                self.go_to(KINDS.index(kind))
                return self.give()
            return False
        if not self.focused:
            return False
        if event_type in ("LEFT", "RIGHT"):
            if self.busy():
                return True
            self.go_to((self.index + (1 if event_type == "RIGHT" else -1)) % len(KINDS))
            return True
        if event_type in ("A", "ENTER"):
            return self.give()
        return False

    def _local(self, pos):
        scale = self.manager.ui_scale if self.manager else 1
        return (pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale

    def _plate_at(self, local):
        for kind, rect in self.PLATES.items():
            if rect.collidepoint(local):
                return kind
        return None

    def press_rect(self, pos=None):
        """ui.press: the plate a press lands on (screen). A plate nobody
        needs shakes by itself (give), so nothing more is shown for it."""
        if not self.manager:
            return None
        scale = self.manager.ui_scale
        kind = self.kind()
        if pos is not None:
            kind = self._plate_at(((pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale))
        if kind is None or kind in self._shake and self._seconds(self._shake[kind]) < SHAKE:
            return None
        plate = self.PLATES[kind]
        return pygame.Rect(self.rect.x + plate.x * scale, self.rect.y + plate.y * scale, plate.w * scale, plate.h * scale)

    def get_mouse_sub_rect(self, mouse_pos):
        """Hovering a plate chooses it (UI coordinates, 1x)."""
        base = self.base_rect or self.rect
        if not base.collidepoint(mouse_pos):
            return None
        kind = self._plate_at((mouse_pos[0] - base.x, mouse_pos[1] - base.y))
        if kind is None:
            return None
        if runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE:
            self.go_to(KINDS.index(kind))
        return self.PLATES[kind].move(base.x, base.y)

    # ------------------------------------------------------------ each frame
    def update(self):
        UIComponent.update(self)
        self._tick += 1
        if self._dose and self._seconds(self._dose[1]) >= PUSH:
            kind = self._dose[0]
            self._dose = None
            self._describe()
            if self.on_land:
                self.on_land(kind)          # it may say more (the scene: who is well)
        goal = [float(v) for v in self.PLATES[self.kind()]]
        if self._cursor is None:
            self._cursor = goal
        else:
            k = min(1.0, 0.45 * 30 / max(1, constants.FRAME_RATE))
            moved = [c + (g - c) * k for c, g in zip(self._cursor, goal)]
            self._cursor = goal if all(abs(m - g) < 0.5 for m, g in zip(moved, goal)) else moved
        seconds = self._seconds(0)
        key = (self.index, self.focus_visible(), tuple(int(v) for v in self._cursor),
               min(99, int(seconds * 20)) if seconds < 1.5 else 99,       # the arrival and the fill
               self._bob(), math.sin(seconds * math.pi * 2) > 0,       # the bob, the corners' breath
               int(seconds * 1.25) % 2,                                # the drop at the needle
               self._dose and int(self._seconds(self._dose[1]) * 20),
               self._tick - self._pressed < self._frames(0.15),
               tuple((k, int(self._seconds(t) / 0.05)) for k, t in self._shake.items()
                     if self._seconds(t) < SHAKE),
               tuple((k, tuple(ailments.doses(p, k) for p in self.needs(k))) for k in KINDS))
        if key != self._render_key:
            self._render_key = key
            self.needs_redraw = True

    def _frames(self, seconds):
        return max(1, int(constants.FRAME_RATE * seconds))

    def _bob(self):
        return int(math.sin(self._seconds(0) * 4) * 1.5)

    # ------------------------------------------------------------ drawing
    def _icon(self, kind, size, grey):
        key = (kind, size, grey)
        if key not in self._icons:
            art = pixel_art.base_sprite(ICONS[kind])
            if art is None:
                surface = pygame.Surface((size, size), pygame.SRCALPHA)
            else:
                surface = pixel_art.fit_whole(pixel_art.native_pixels(art), size)
                if grey:
                    surface = pixel_art.tint(surface, (90, 90, 90))
            self._icons[key] = surface
        return self._icons[key]

    @staticmethod
    def _syringe_origin(plate):
        """Where the syringe (78 wide, 12 high) lies in *plate*."""
        return plate.centerx - 39, plate.y + 116

    def _lit(self):
        return self.focus_visible() or runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager:
            return pixel_art.upscale(canvas, scale)
        palette = scene_palette(self.manager.theme, self.manager.get_theme_colors())
        seconds = self._seconds(0)
        for n, kind in enumerate(KINDS):
            arrive = _ease((seconds - 0.1 - n * 0.08) / 0.18)
            if arrive <= 0:
                continue
            self._draw_plate(canvas, palette, kind, int(round((1 - arrive) * self.ARRIVE)))
        if self._lit() and self._cursor is not None:
            self._draw_corners(canvas, palette)
        picture = pixel_art.upscale(canvas, scale)
        ground = scene_backdrop.area(self)
        if ground is not None and ground.get_size() == picture.get_size():
            ground.blit(picture, (0, 0))
            return ground
        return picture

    def _draw_plate(self, canvas, palette, kind, drop):
        pets = self.needs(kind)
        focused = kind == self.kind()
        rect = self.PLATES[kind].move(0, drop)
        shake = self._shake.get(kind)
        if shake is not None and self._seconds(shake) < SHAKE:
            rect = rect.move((1, 0, -1, 0)[int(self._seconds(shake) / 0.05) % 4], 0)
        pressed = False                 # the press is ui.press's (press_rect)
        lit = focused and self._lit()
        line = palette["highlight"] if lit else palette["line"]
        fill = palette["panel_shadow"] if pressed else palette["panel"]
        light = palette["panel_shadow"] if pressed else palette["panel_light"]
        if not pets:
            line = dim(line, 0.5, palette["background"]) if not lit else line
            fill = dim(fill, 0.5, palette["background"])
            light = dim(light, 0.5, palette["background"])
        colors = (line, light, fill, dim(palette["panel_shadow"], 0.45, (0, 0, 0)))
        key = ("plate", rect.size, colors)
        if key not in self._icons:
            self._icons[key] = pixel_art.bevel_shape(rect.w, rect.h, colors, left="point", right="point", cut=4)
        canvas.blit(self._icons[key], rect.topleft)
        # The icon, bobbing while chosen
        icon = self._icon(kind, 48, not pets)
        bob = self._bob() if focused and pets and self._lit() else 0
        canvas.blit(icon, (rect.centerx - icon.get_width() // 2, rect.y + 10 + bob))
        faded = dim(palette["line"], 0.5, palette["background"])
        word = self._font.render(WORDS[kind], False, (palette["highlight"] if lit else palette["text"]) if pets
                                 else faded)
        ink = pixel_art.ink_rect(word)
        canvas.blit(word, (rect.centerx - ink.width // 2 - ink.x, rect.y + 64 - ink.y + 3))
        if pets:
            # The Digimon a dose reaches, 1x, a pip a dose still needed
            x = rect.centerx - (len(pets) * 18 - 2) // 2
            for pet in pets:
                face = self._face(pet)
                if face is not None:
                    canvas.blit(face, (x, rect.y + 84))
                row = pips(ailments.doses(pet, kind), LIQUID[kind])
                canvas.blit(row, (x + 8 - row.get_width() // 2, rect.y + 102))
                x += 18
        else:
            none = self._font.render("NONE", False, faded)
            ink = pixel_art.ink_rect(none)
            canvas.blit(none, (rect.centerx - ink.width // 2 - ink.x, rect.y + 88 - ink.y + 3))
        self._draw_syringe(canvas, palette, rect, kind, not pets)

    def _face(self, pet):
        """The Digimon's sick frame at 1x (its idle one when it has none)."""
        from models.animation import PetFrame
        for frame in (PetFrame.SICK, PetFrame.IDLE1):
            try:
                art = pet.get_sprite(frame.value)
            except (IndexError, TypeError, AttributeError, KeyError):
                art = None
            if art is not None:
                key = ("face", id(art))
                if key not in self._icons or self._icons[key][0] is not art:
                    self._icons[key] = (art, pixel_art.fit_whole(pixel_art.native_pixels(art), 16))
                return self._icons[key][1]
        return None

    def _draw_syringe(self, canvas, palette, plate, kind, empty):
        """The syringe lying needle right: the barrel holds ``full`` doses (a
        mark between doses), the medicine against the needle, the plunger
        behind it; a drop hangs at the tip, blinking, while there is
        medicine."""
        x, y = self._syringe_origin(plate)
        glass = dim(palette["panel_light"], 0.35, (255, 255, 255))
        if empty:
            glass = dim(palette["line"], 0.5, palette["background"])
        liquid = LIQUID[kind]
        full = max(1, self.full.get(kind, 1))
        shown = 0.0 if empty else self.shown(kind)
        barrel = pygame.Rect(x + 16, y + 1, 50, 10)
        inner = barrel.inflate(-4, -4)
        length = int(round(inner.w * max(0.0, min(full, shown)) / full))
        canvas.fill(palette["panel_shadow"], barrel)
        if length:
            canvas.fill(liquid, (inner.right - length, inner.y, length, inner.h))
            canvas.fill(dim(liquid, 0.45, (255, 255, 255)), (inner.right - length, inner.y, length, 1))
        pygame.draw.rect(canvas, glass, barrel, 1)
        for m in range(1, full):
            canvas.fill(glass, (inner.right - int(inner.w * m / full), barrel.y, 1, 3))
        canvas.fill(glass, (barrel.x - 2, y - 1, 2, 14))                  # the flange
        rod = glass if empty else palette["panel_light"]
        head = inner.right - length - 2
        canvas.fill(rod, (head, inner.y, 2, inner.h))                    # the seal
        canvas.fill(rod, (head - 14, y + 5, 14, 2))                      # the rod
        canvas.fill(glass, (head - 16, y, 2, 12))                        # the thumb rest
        canvas.fill(glass, (barrel.right, y + 4, 3, 4))                  # the hub
        canvas.fill(glass if empty else (220, 220, 220), (barrel.right + 3, y + 5, 9, 1))
        if not empty and shown > 0 and int(self._seconds(0) * 1.25) % 2 == 0:
            canvas.fill(liquid, (barrel.right + 11, y + 7, 2, 2))

    def _draw_corners(self, canvas, palette):
        """The cursor: four corners in the highlight colour, breathing."""
        x, y, w, h = (int(round(v)) for v in self._cursor)
        grow = 2 + (1 if math.sin(self._seconds(0) * math.pi * 2) > 0 else 0)
        x, y, w, h = x - grow, y - grow, w + 2 * grow, h + 2 * grow
        color, arm = palette["highlight"], 4
        for cx, cy, sx, sy in ((x, y, 1, 1), (x + w - 1, y, -1, 1), (x, y + h - 1, 1, -1),
                               (x + w - 1, y + h - 1, -1, -1)):
            canvas.fill(color, (min(cx, cx + sx * (arm - 1)), cy, arm, 1))
            canvas.fill(color, (cx, min(cy, cy + sy * (arm - 1)), 1, arm))
