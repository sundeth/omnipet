"""
Art overrides: the basic art every module shares, drawn as each device draws
it (owner, 2026-11-25): the default Food and Vitamin, the poop, the marks
over a Digimon (sleep, mad, cheer, sickness, injury) and the grave; and the
pictures of the Hunger and Thirst meters (owner, 2026-12-19). The traited egg
is still to come.

Each kind has its own number of frames (KIND_FRAMES), one file a frame:
``<name>_1.png`` to ``<name>_<count>.png``. A frame with no file is empty
(owner: "we always consider 4 frames, if a frame is missing (like vitamin 4)
then its empty"): the Vitamin has three of its four, the Cheer one of its two
(it blinks), and a mark the device draws still (Sickness) is the same picture
twice. A meter's (``hunger``, ``thirst``) are a point's picture full, half and
empty, 8 x 8 px at 3x as a heart; the game has no default of these: without a
module's own the meter is hearts (`meter_art`; the DinoKun's bowls of rice and
glasses, from the device's status pages).

The game's defaults are in ``assets/items/`` (Food, Vitamin: the items' own
frames) and ``assets/pet/`` (the rest), a set per sprite format:
``<kind>_<n>.png`` for Color art, ``<kind>_dot_<n>.png`` for Dot,
``<kind>_hd_<n>.png`` for HD (the format the Digimon's sprites were drawn
from, `GamePet.sprite_format`). A format with no set uses the Color one.

Only modules override (owner, 2026-11-26: "modules do the overrides, not
the default system"). A module overrides one or more kinds with sets of the
same names in its own ``overrides/`` folder (owner's choice: files by name, no module.json field).
The art is the device's (owner, 2026-11-26: "it should be device"): for a
Digimon of device D (its ``device_version``, the device it hatched on, kept
through evolutions; devices.json numbers them, DMC Ver.2 is 1) drawn in
format F the first set found wins (a set is found when any of its frames is
there):

    modules/<M>/overrides/<kind>_d<D>_<f>_<n>.png   one device, one format
    modules/<M>/overrides/<kind>_d<D>_<n>.png       one device (DMC Ver.2's Vitamin)
    modules/<M>/overrides/<kind>_<f>_<n>.png        every device, one format
    modules/<M>/overrides/<kind>_<n>.png            every device (DMXW's Food)
    assets/<items|pet>/<kind>_<f>_<n>.png           the default in that format
    assets/<items|pet>/<kind>_<n>.png               the default, Color

where <f> is ``dot`` or ``hd`` (Color has none). The Digimon's own format
comes first and Color is next, as its sprites fall back (owner, 2026-11-26:
"all sprites should follow the pet's sprite style or fallback exactly like
the pet sprites do"). Two devices that draw alike (DMC Ver.2 and Ver.4)
are two sets. The sets come from the owner's sheet (utilities/overrides/over_data.xlsx)
through utilities/claude/build_art_overrides.py.

The inventory's Food and Vitamin icons (assets/items/protein.png,
vitamin.png) are frame 1 of the Color defaults.

KINDS lists the kinds wired today (docs/backlog.md has the rest).
"""
import os

from core import runtime_globals
from utils.asset_utils import image_load, resolve_path

#: The most frames a kind has (Food, Vitamin: a bite each)
FRAMES = 4

#: Frames each kind has (a missing one is empty): a meal's bites, a mark's
#: or a poop's two-beat blink, the grave's one picture, a meter's point full,
#: half and empty
KIND_FRAMES = {
    "food": 4, "vitamin": 4,
    "poop": 2, "jumbo_poop": 2,
    "sleep": 2, "mad": 2, "cheer": 2, "sick": 2, "injury": 2,
    "dead": 1,
    "hunger": 3, "thirst": 3,
}
#: The kinds that are a meter's pictures, by its stat (no default: hearts)
METER_KINDS = ("hunger", "thirst")

#: A module's folder of override art
FOLDER = "overrides"
#: Where the game's own frames are: the items' (Food, Vitamin) ...
DEFAULTS = os.path.join("assets", "items")
#: ... and the rest
PET_DEFAULTS = os.path.join("assets", "pet")

#: The kinds of art the game draws through overrides
KINDS = tuple(KIND_FRAMES)

#: The default items (runtime_globals.default_items) by id, and their kind
ITEM_KINDS = {"default-protein": "food", "default-vitamin": "vitamin"}

#: Sprite format (GamePet.sprite_format) -> file suffix
FORMAT_SUFFIX = {"Dot": "dot", "HD": "hd"}

_frames = {}


def frames_of(kind):
    """How many frames *kind* has."""
    return KIND_FRAMES.get(kind, FRAMES)


def default_folder(kind):
    """Where the game's own *kind* is."""
    return DEFAULTS if kind in ("food", "vitamin") else PET_DEFAULTS


def kind_of_item(item):
    """The override kind of a default item (Food, Vitamin), or None for any
    other item: a module's own items keep their own art."""
    return ITEM_KINDS.get(getattr(item, "id", None))


def _device(pet):
    """The device *pet* (or a poop) belongs to: its device_version."""
    try:
        return int(getattr(pet, "device_version", None))
    except (TypeError, ValueError):
        return None


def frame_path(base, n):
    """Frame *n* (1..FRAMES) of the set *base*."""
    return f"{base}_{n}.png"


def candidates(kind, module_folder=None, device=None, sprite_format=None):
    """The sets *kind* is looked for in (paths without ``_<n>.png``), first
    wins (see the module doc)."""
    fmt = FORMAT_SUFFIX.get(sprite_format)
    names = []
    if device is not None:
        if fmt:
            names.append(f"{kind}_d{device}_{fmt}")
        names.append(f"{kind}_d{device}")
    if fmt:
        names.append(f"{kind}_{fmt}")
    names.append(kind)
    bases = []
    if module_folder:
        bases += [os.path.join(module_folder, FOLDER, n) for n in names]
    if kind in KINDS:
        folder = default_folder(kind)
        if fmt:
            bases.append(os.path.join(folder, f"{kind}_{fmt}"))
        bases.append(os.path.join(folder, kind))
    return bases


def _exists(base):
    return any(os.path.isfile(resolve_path(frame_path(base, n))) for n in range(1, FRAMES + 1))


def set_for(kind, module_folder=None, device=None, sprite_format=None):
    """The set that holds *kind* for this module, device and format
    (a path without ``_<n>.png``), or None when there is none."""
    for base in candidates(kind, module_folder, device, sprite_format):
        if _exists(base):
            return base
    return None


def pet_set(kind, pet):
    """The set that holds *kind* for *pet* (its module, its device and
    the format its sprites were drawn from)."""
    module = runtime_globals.game_modules.get(getattr(pet, "module", None))
    return set_for(kind, getattr(module, "folder_path", None), _device(pet),
                   getattr(pet, "sprite_format", None))


def bleed(surface):
    """*surface* with each fully transparent pixel next to the art given its
    opaque neighbours' average colour, still transparent. Nothing changes on
    screen, but HD art that is smooth-scaled (24 px into a 32 px box) no
    longer blends in the colour the transparent pixels hid: the defaults'
    are pure green (0, 255, 0, 0), which came out as a green rim."""
    w, h = surface.get_size()
    if w * h > 128 * 128:
        return surface
    out = surface.copy()
    for y in range(h):
        for x in range(w):
            if surface.get_at((x, y)).a:
                continue
            rgb, count = [0, 0, 0], 0
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    if (dx or dy) and 0 <= nx < w and 0 <= ny < h:
                        c = surface.get_at((nx, ny))
                        if c.a:
                            rgb[0] += c.r
                            rgb[1] += c.g
                            rgb[2] += c.b
                            count += 1
            out.set_at((x, y), (rgb[0] // count, rgb[1] // count, rgb[2] // count, 0) if count else (0, 0, 0, 0))
    return out


def load_frames(base, count=FRAMES):
    """The *count* frames of the set *base* (cached): a Surface each, None
    for a frame with no file; [] for no set."""
    if not base:
        return []
    key = (base, count)
    if key not in _frames:
        frames = []
        for n in range(1, count + 1):
            path = frame_path(base, n)
            frame = None
            if os.path.isfile(resolve_path(path)):
                try:
                    frame = bleed(image_load(path).convert_alpha())
                except Exception as exc:         # never stop a meal over art
                    runtime_globals.game_console.log(f"[ArtOverrides] {path}: {exc}")
            frames.append(frame)
        _frames[key] = frames
    return _frames[key]


def pet_frames(kind, pet):
    """*kind*'s frames for *pet* (None for an empty one), or []."""
    return load_frames(pet_set(kind, pet), frames_of(kind))


def pet_frame(kind, pet, n):
    """Frame *n* (from 0) of *kind* for *pet*, or None (an empty frame)."""
    frames = pet_frames(kind, pet)
    return frames[n] if 0 <= n < len(frames) else None


def _sized(frame, size):
    if frame is None or size is None or frame.get_size() == tuple(size):
        return frame
    import pygame
    key = ("sized", id(frame), tuple(size))
    entry = _frames.get(key)
    if entry is None or entry[0] is not frame:
        entry = _frames[key] = (frame, pygame.transform.scale(frame, tuple(int(v) for v in size)))
    return entry[1]


def scaled(frame, factor):
    """*frame* at *factor* times its size (the UI scale), cached."""
    if frame is None or factor == 1:
        return frame
    w, h = frame.get_size()
    return _sized(frame, (max(1, int(w * factor)), max(1, int(h * factor))))


def grave(pet=None, size=None, module_folder=None):
    """The grave a dead *pet* shows (its module's, in its format), at *size*
    when given; the game's own without a pet. None when there is none."""
    if pet is not None:
        base = pet_set("dead", pet)
    else:
        base = set_for("dead", module_folder)
    frames = load_frames(base, frames_of("dead"))
    return _sized(frames[0], size) if frames and frames[0] is not None else None


def meter_art(stat, pet):
    """The pictures of *pet*'s *stat* meter on its module, {"full", "half",
    "empty"}, or None where it is hearts: a stat with no such art, a module
    with none, an incomplete set."""
    if stat not in METER_KINDS or pet is None:
        return None
    frames = pet_frames(stat, pet)
    if len(frames) < 3 or any(f is None for f in frames):
        return None
    return dict(zip(("full", "half", "empty"), frames))


def poop_frames(poop):
    """A poop's two frames: its Digimon's module's poop (or Jumbo poop) in
    the format that Digimon was drawn in. A poop from before overrides knows
    only its format."""
    kind = "jumbo_poop" if getattr(poop, "jumbo", False) else "poop"
    fmt = ("HD" if getattr(poop, "use_hd_sprite", False)
           else "Dot" if getattr(poop, "use_dot_sprite", False) else "Color")
    module = runtime_globals.game_modules.get(getattr(poop, "module", None))
    return load_frames(set_for(kind, getattr(module, "folder_path", None), _device(poop), fmt),
                       frames_of(kind))


def split(sheet, count=FRAMES):
    """The frames of an item's ``_anim`` sheet (square frames side by side),
    padded with empty ones to *count*."""
    if sheet is None:
        return []
    w, h = sheet.get_size()
    n = w // h if h > 0 and w >= h and w % h == 0 else 1
    frames = ([sheet.subsurface((i * h, 0, h, h)).copy() for i in range(n)] if n > 1 else [sheet])
    return (frames + [None] * count)[:max(count, len(frames))]


def clear_cache():
    _frames.clear()
