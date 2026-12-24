"""
Sleep room - the lights on the main screen (utilities/claude/docs/sleep-lights-plan.md;
owner, 2026-11-19, after the DM20 and PEN20: "when both digimon go to sleep
they sleep together, the bed sprites became unified").

    one sleeper     its own nap frames, where it stands
    two or more     one bed in the lower left corner, a tile each (L, C...,
                    R; ui.sleep_art), each sleeper's nap frame cut at the
                    blanket; the awake ones walk the rest of the screen
    frozen          its device's fridge instead of the Digimon (Cold Mode)
    awake, dark     drawn darker, no Zz (the iC's screen off)
    lights off      the bed's corner darker when its sleepers' lights are
                    off; the whole room when every light is, from under the
                    top icon row down to the Digimon's feet (owner,
                    2026-11-20: not where the menus sit; 2026-11-24: its
                    bottom on the Digimon's, like the poop)

``arrange(pets)`` runs once a frame from SceneMainGame.update: when who
shares the bed changes, it lays the bed out and keeps the awake ones off it
(their x_range). ``draw_room(surface)`` goes under the menu,
``draw_pet(surface, pet)`` replaces a pet's own draw where the room draws it
(True), and ``draw_bed(surface)`` draws the bed.
"""
import time

import pygame

from core import game_globals, runtime_globals
from ui import sleep_art
from utils import sleep_rules
from utils.module_utils import get_module

#: The room's shade when every light is off, and the bed corner's
SHADE = (70, 76, 120)
#: The gap (1x) between the bed and the screen's edge, and between the bed and
#: an awake Digimon walking beside it
BED_MARGIN = 6

_state = {"key": None, "bed": [], "rect": None, "size": 0}
_shades = {}


def _has_lights(pet):
    return sleep_rules.has_lights(get_module(pet.module))


def _alive(pet):
    return pet.state != "dead" and pet.stage > 0


def sleepers(pets):
    """The Digimon sharing the bed: two or more asleep (not frozen)."""
    asleep = [p for p in pets if _alive(p) and p.state == "nap" and not sleep_rules.frozen(p)]
    return asleep if len(asleep) >= 2 else []


def _span():
    """(left, width) of the pets' area: the full width on a square screen,
    the central square on a wide one (pet_utils.distribute_pets_evenly)."""
    width = runtime_globals.SCREEN_WIDTH
    span = min(width, runtime_globals.SCREEN_HEIGHT)
    return (width - span) // 2, span


def _tile_size(count, awake=0):
    """The bed's tile: the pets' own size (owner, 2026-11-24: asleep they
    looked smaller than awake), smaller (in 16-dot steps of the UI scale) only
    when the bed cannot fit at all: the span less its margins and, with
    *awake* Digimon, a pet's room beside it."""
    scale = max(1, int(runtime_globals.UI_SCALE))
    step = 16 * scale
    size = max(step, (runtime_globals.PET_WIDTH // step) * step)
    _, span = _span()
    room = span - 2 * BED_MARGIN * scale
    if awake:
        room -= runtime_globals.PET_WIDTH + BED_MARGIN * scale
    while size > step and count * size > room:
        size -= step
    return size


def arrange(pets):
    """Lay the bed out when who shares it changes; keep the awake ones off it."""
    bed = sleepers(pets)
    key = (tuple(id(p) for p in bed), len(pets), runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT,
           runtime_globals.PET_WIDTH)
    if key == _state["key"]:
        return
    _state["key"] = key
    _state["bed"] = bed
    full = (0, runtime_globals.SCREEN_WIDTH - runtime_globals.PET_WIDTH)
    if not bed:
        _state["rect"] = None
        for pet in pets:
            if hasattr(pet, "x_range") and pet.x_range != full:
                pet.x_range = full
        return
    awake = [p for p in pets if p.state != "dead" and not any(p is b for b in bed)]
    size = _tile_size(len(bed), len(awake))
    scale = max(1, int(runtime_globals.UI_SCALE))
    left, span = _span()
    ground = bed[0].y + runtime_globals.PET_HEIGHT
    rect = pygame.Rect(left + BED_MARGIN * scale, ground - size, size * len(bed), size)
    _state["rect"], _state["size"] = rect, size
    # The awake ones: the screen right of the bed, spread over it.
    lo = rect.right + BED_MARGIN * scale
    hi = max(lo, runtime_globals.SCREEN_WIDTH - runtime_globals.PET_WIDTH)
    for k, pet in enumerate(awake):
        pet.x_range = (lo, hi)
        if not lo <= pet.x <= hi:
            section = (hi - lo) / max(1, len(awake))
            pet.x = max(lo, min(hi, int(lo + section * k + section / 2)))
            pet.subpixel_x = float(pet.x)
    for pet in bed:
        pet.x_range = full


def in_bed(pet):
    return any(pet is p for p in _state["bed"])


def _shade(size):
    """A cut-corner patch of SHADE on white (multiplied over the screen)."""
    if size not in _shades:
        w, h = size
        cut = max(4, min(w, h) // 8)
        s = pygame.Surface(size)
        s.fill((255, 255, 255))
        pygame.draw.polygon(s, SHADE, [(cut, 0), (w - 1 - cut, 0), (w - 1, cut), (w - 1, h - 1 - cut),
                                       (w - 1 - cut, h - 1), (cut, h - 1), (0, h - 1 - cut), (0, cut)])
        if len(_shades) > 8:
            _shades.clear()
        _shades[size] = s
    return _shades[size]


def all_dark(pets):
    """Every hatched, living Digimon with a light has it off (one at least)."""
    lit = [p for p in pets if _alive(p) and _has_lights(p)]
    return bool(lit) and all(sleep_rules.lights_off(p) or sleep_rules.frozen(p) for p in lit)


def room_band(menu):
    """The dark room (screen pixels): from a little under the menu's top
    icon row down to the line the Digimon and the poop stand on (owner,
    2026-11-24: its bottom with the Digimon's, "just like the poop";
    pet_utils._ground_baseline_y), never over the top menu."""
    from utils.pet_utils import _ground_baseline_y
    scale = max(1, int(runtime_globals.UI_SCALE))
    icons = runtime_globals.MENU_ICON_SIZE * 2
    top = (menu.top_y + icons + 2 * scale) if menu is not None else 0
    bottom = min(_ground_baseline_y(), runtime_globals.SCREEN_HEIGHT)
    return pygame.Rect(0, top, runtime_globals.SCREEN_WIDTH, max(0, bottom - top))


def draw_room(surface, pets, menu=None):
    """The darkness, before the menu and the pets are drawn; never over the
    menu's icon rows (*menu*: the main screen's WindowMenu)."""
    band = room_band(menu)
    if all_dark(pets):
        surface.fill(SHADE, band, special_flags=pygame.BLEND_MULT)
        return
    rect = _state["rect"]
    bed = _state["bed"]
    if rect is not None and bed and all(sleep_rules.lights_off(p) or not _has_lights(p) for p in bed):
        scale = max(1, int(runtime_globals.UI_SCALE))
        alcove = pygame.Rect(rect.x - 4 * scale, rect.y - rect.h // 2 - 2 * scale,
                             rect.w + 8 * scale, rect.h + rect.h // 2 + 6 * scale).clip(band)
        if alcove.width and alcove.height:
            surface.blit(_shade(alcove.size), alcove.topleft, special_flags=pygame.BLEND_MULT)


def _nap_frame(pet, phase):
    sprites = runtime_globals.pet_sprites.get(pet)
    if not sprites:
        return None
    from models.animation import PetFrame
    index = (PetFrame.NAP1 if phase else PetFrame.NAP2).value
    return sprites[index] if index < len(sprites) and sprites[index] is not None else sprites[0]


def draw_bed(surface):
    """The shared bed and its Zz."""
    bed, rect = _state["bed"], _state["rect"]
    if not bed or rect is None:
        return
    size = _state["size"]
    now = time.monotonic()
    phase = int(now * 2) % 2
    frames = [_nap_frame(p, (phase + k) % 2) for k, p in enumerate(bed)]
    sleep_art.draw_bed(surface, rect.topleft, frames, [sleep_art.is_dot(p) for p in bed], size)
    # The first sleeper's module's Zz (utils.art_overrides)
    from utils import art_overrides
    overlay = art_overrides.pet_frame("sleep", bed[0], phase)
    if overlay is not None:
        from models.game_pet import _overlay_at
        overlay = _overlay_at(overlay, size // 2)
        x = min(rect.right - overlay.get_width() // 2, runtime_globals.SCREEN_WIDTH - overlay.get_width())
        surface.blit(overlay, (x, rect.y - overlay.get_height()))


def draw_pet(surface, pet):
    """Draw *pet* where the room changes it; False leaves it to pet.draw."""
    if in_bed(pet):
        return True                         # draw_bed draws it
    if sleep_rules.frozen(pet) and _alive(pet):
        art = sleep_art.fridge_for(pet, runtime_globals.PET_WIDTH, None)
        if art is not None:
            surface.blit(art, (pet.x, pet.y + runtime_globals.PET_HEIGHT - art.get_height()))
            return True
        return False
    if (_alive(pet) and pet.state != "nap" and sleep_rules.lights_off(pet)
            and not all_dark(game_globals.pet_list)):
        sprites = runtime_globals.pet_sprites.get(pet)
        if not sprites:
            return False
        frame_key = pet.animation_frames[pet.frame_index].value
        frame = sprites[frame_key] if frame_key < len(sprites) and sprites[frame_key] is not None else sprites[0]
        if pet.direction == 1:
            from utils.sprite_utils import right_facing
            frame = right_facing(frame, runtime_globals.pet_sprites_right.get(pet))
        surface.blit(sleep_art.darkened(frame), pet.place(frame))
        return True
    return False


def reset():
    _state.update(key=None, bed=[], rect=None, size=0)

