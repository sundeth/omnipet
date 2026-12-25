"""
Shows for real evolutions: a record queued by `utils.evolution_shows` becomes
an `EvolutionShow` with the forms' sprites, read from their modules when it
plays. The demo playlist reads its sprites the same way.
"""
import os

from core import runtime_globals
from models.animation import PetFrame, frame_or_fallback
from ui.evolution import audio
from ui.evolution.cutscene import KUN_STYLES, EvolutionShow
from utils.asset_utils import image_load
from utils import chi_format, kun_format
from utils.sprite_utils import load_pet_sprites


def _module_sprites(module, name):
    return load_pet_sprites(
        name, module.folder_path, getattr(module, "name_format", "$_dmc"),
        primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
        secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD")) or {}


def sprite_set(module, name):
    """*name*'s sprites ({frame: surface}, at their own size) from *module*;
    when it has none, from another installed module that has the form
    (XWM's DigiXros materials are drawn only on the DMXW)."""
    sprites = _module_sprites(module, name)
    if sprites:
        return sprites
    for other in runtime_globals.game_modules.values():
        if other is not module and other.find_monster(name):
            sprites = _module_sprites(other, name)
            if sprites:
                return sprites
    return {}


def native_frames(module, name, count=2):
    """*name*'s first *count* frames (an egg's 0-2: idle, hatching)."""
    sprites = sprite_set(module, name)
    return [sprites[i] for i in range(count) if i in sprites]


def pet_frames(module, name):
    """*name*'s idle frames 0 and 1 and its happy and angry ones (2, 3: the
    reveal's moods), each falling back as the main screen's do
    (models.animation.FRAME_FALLBACKS); [] when it has no sprites."""
    sprites = sprite_set(module, name)
    frames = [frame_or_fallback(sprites.get, index) for index in range(4)]
    return frames if all(frame is not None for frame in frames) else []


def pose_frames(module, name, frame):
    """*name*'s one *frame* (models.animation.PetFrame: a death's dying pet
    shows LOSE), falling back as the main screen's does (LOSE to SICK), or
    [] when its set has none of them."""
    picture = frame_or_fallback(sprite_set(module, name).get, frame)
    return [picture] if picture is not None else []


def item_frames(module, item_name):
    """An item's sprite from the module's items/ folder, or []."""
    from utils.inventory_utils import get_item_by_name
    item = get_item_by_name(module.name, item_name)
    sprite = getattr(item, "sprite_name", "") if item else ""
    if not sprite:
        return []
    if not sprite.lower().endswith(".png"):
        sprite += ".png"
    path = os.path.join(module.folder_path, "items", sprite)
    return [image_load(path).convert_alpha()] if os.path.exists(path) else []


def digisoul_frame(name):
    """A DigiSoul's icon (assets/digisoul/), or None."""
    from ui.components.digisoul_icon import normalize_digisoul
    known = normalize_digisoul(name)
    path = os.path.join("assets", "digisoul", known.casefold() + ".png") if known else ""
    try:
        return image_load(path).convert_alpha() if path else None
    except Exception as error:
        runtime_globals.game_console.log(f"[EvolutionShow] DigiSoul {name}: {error}")
        return None


def _frames(module_name, name):
    """*name*'s frames from its module, or [] (the cutscene draws a
    placeholder): a serial partner the roster cannot name has none."""
    module = runtime_globals.game_modules.get(module_name)
    if module is None or not name:
        return []
    try:
        return pet_frames(module, name)
    except Exception as error:
        runtime_globals.game_console.log(f"[EvolutionShow] {name} ({module_name}): {error}")
        return []


#: The kinds a `_kun` pet's form change plays as its egg of light (kind
#: "kun"), a hatching included
KUN_KINDS = ("evolution", "item", "digimental", "hatch")


def kun_variant(kind, style, module=None):
    """The variant (cutscene.KUN_BEATS) a `_kun` pet's record of *kind* plays,
    its route's choice *style*: for a hatching "burst", the device's own (its
    drawings in *module*'s props: ui.evolution.kun_burst), or the egg of
    light's "hatch" where the module has none; else the Angel's or the
    Demon's by the route's cutscene (KUN_STYLES), else ""."""
    if kind == "hatch":
        from ui.spa_art import hatching_screens
        return "burst" if module is not None and hatching_screens(module) else "hatch"
    return KUN_STYLES.get(style or "", "")


#: The kinds a `_chi` pet's form change plays as its own (kind "chi",
#: ui.evolution.chi_evolution), a hatching included
CHI_KINDS = ("evolution", "item", "digimental", "hatch")


def _chi_set(module, name):
    """*name*'s whole `_chi` set ({frame: surface}) in the format its pet is
    drawn in, and that format ({}, None: none)."""
    from utils.sprite_utils import load_pet_sprites_resolved
    own = {}
    try:
        _sprites, fmt = load_pet_sprites_resolved(
            name, module.folder_path, getattr(module, "name_format", "$_dmc"),
            primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
            secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"), own=own)
    except Exception as error:
        runtime_globals.game_console.log(f"[EvolutionShow] {name}: {error}")
        return {}, None
    return own, fmt


def _chi_colour(module, name):
    """*name*'s colour for its show, from its Color set (a Dot set is all
    ink), or None where it has none of its own (a black Babytchi: its white
    eyes would make the glow white)."""
    from ui.evolution.hero import HeroSprite
    try:
        sprites = load_pet_sprites(name, module.folder_path, getattr(module, "name_format", "$_dmc"),
                                   primary_sprite_format="Color", secondary_sprite_format="Dot") or {}
    except Exception as error:
        runtime_globals.game_console.log(f"[EvolutionShow] {name}'s colour: {error}")
        return None
    frame = sprites.get(0)
    if frame is None:
        return None
    return HeroSprite(name, [frame]).own_colour()


def chi(record, kind, module):
    """A Tamagotchi's form change or hatching (kind "chi", ui.evolution.
    chi_evolution): the forms' own `_chi` drawings in the format the pet is
    drawn in (the old form's idle, an egg's wobble; the new one's idle and
    joy), an egg's burst, the module's stars and the new form's colour."""
    from ui import spa_art
    from utils import chi_format
    hatch = kind == "hatch"
    old_set, fmt = _chi_set(module, record.get("from", ""))
    new_set, new_fmt = _chi_set(module, record.get("to", ""))
    fmt = new_fmt or fmt

    def pick(own, numbers):
        return [own[n] for n in numbers if n in own]
    old = pick(old_set, chi_format.SLOTS["idle"])
    new = pick(new_set, chi_format.SLOTS["idle"])
    show = EvolutionShow(record.get("from", ""), old, record.get("to", ""), new,
                         to_stage=record.get("to_stage", 1), kind="chi",
                         music="" if hatch else audio.module_song(module, "evolution"),
                         module=record.get("module", ""))
    show.style = "hatch" if hatch else ""
    show.pet_index = int(record.get("pet", -1))
    song = record.get("music") or ""
    if song and not hatch and audio.song(song, module):
        show.music = song
    show.chi = {
        "old": old, "new": new, "joy": pick(new_set, chi_format.SLOTS["happy"]),
        "burst": old_set.get(5) if hatch else None,
        "stars": spa_art.ending_stars(module, fmt == "Dot"),
        "colour": _chi_colour(module, record.get("to", "")),
        "dot": fmt == "Dot",
    }
    return show


def farewell(record, module):
    """A Tamagotchi's farewell (kind "farewell", ui.evolution.chi_farewell):
    its sick drawings from its own `_chi` set, and its module's angel (the
    grave), skull and stars, in the format the pet was drawn in."""
    from core.pet_stats import weight_text
    from ui import spa_art
    from utils import art_overrides, chi_format
    from utils.sprite_utils import load_pet_sprites_resolved
    name = record.get("from", "")
    sick, fmt = [], record.get("format")
    if module is not None:
        own = {}
        try:
            sprites, fmt = load_pet_sprites_resolved(
                name, module.folder_path, getattr(module, "name_format", "$_dmc"),
                primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
                secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"), own=own)
        except Exception as error:
            runtime_globals.game_console.log(f"[EvolutionShow] farewell {name}: {error}")
            sprites = {}
        sick = [own[n] for n in chi_format.SLOTS["sick"] if n in own]
        if not sick and 0 in sprites:
            sick = [sprites[0]]
    folder = getattr(module, "folder_path", None)

    def first(kind, count):
        frames = art_overrides.load_frames(art_overrides.set_for(kind, folder, None, fmt), count)
        return frames[0] if frames else None
    show = EvolutionShow(name, sick, to_name="", to_frames=[], to_stage=int(record.get("to_stage", 0) or 0),
                         kind="farewell", module=record.get("module", ""))
    show.pet_index = int(record.get("pet", -1))
    show.farewell = {
        "angel": first("dead", art_overrides.frames_of("dead")),
        "skull": first("sick", art_overrides.frames_of("sick")),
        "stars": spa_art.ending_stars(module, fmt == "Dot") if module is not None else [],
        "age": record.get("age"),
        "weight": weight_text(record["weight"], module) if record.get("weight") is not None else "",
        "dot": fmt == "Dot",
    }
    return show


def build(record):
    """The `EvolutionShow` of a queued record (utils.evolution_shows)."""
    kind, module_name = record.get("kind", "evolution"), record.get("module", "")
    module = runtime_globals.game_modules.get(module_name)
    if kind == "farewell":
        return farewell(record, module)
    # Every form change of a `_chi` pet, its hatching too, is its own
    # (owner, 2026-12-21: "evolution we want a custom scene with its own
    # music")
    if (module is not None and kind in CHI_KINDS
            and chi_format.is_chi(getattr(module, "name_format", ""))):
        return chi(record, kind, module)
    # Every form change of a `_kun` pet plays the egg of light (owner,
    # 2026-12-18); its hatching the device's burst in the dark where the
    # module has it (owner, 2026-12-19: "can we replace the hatch animation
    # with an analogous to the real device?"); its route's cutscene picks the Angel's or the Demon's
    # variant, any other is the plain one. The module's song is its kind's.
    kun = (module is not None and kind in KUN_KINDS
           and kun_format.is_kun(getattr(module, "name_format", "")))
    song_kind = kind
    if kun:
        variant, kind = kun_variant(kind, record.get("style"), module), "kun"
    show = EvolutionShow(record.get("from", ""), _frames(module_name, record.get("from")),
                         record.get("to", ""), _frames(module_name, record.get("to")),
                         to_stage=record.get("to_stage", 4), kind=kind,
                         music=audio.module_song(module, song_kind) if module is not None else "",
                         module=module_name)
    partner = record.get("partner")
    if partner:
        show.partner_name = partner.get("name", "")
        show.partner_frames = _frames(partner.get("module") or module_name, show.partner_name)
    if record.get("item") and module is not None:
        show.item_name = record["item"]
        try:
            show.item_frames = item_frames(module, show.item_name)
        except Exception as error:
            runtime_globals.game_console.log(f"[EvolutionShow] item {show.item_name}: {error}")
    # The route's cutscene and its song (utils.evolution_shows.route_show):
    # a song neither the module nor the game has keeps the module's.
    show.style = variant if kun else record.get("style") or ""
    song = record.get("music") or ""
    if song and audio.song(song, module):
        show.music = song
    if kind == "release":
        # Where the pet stands in the party (a DigiXros undone)
        show.pet_index = int(record.get("pet", -1))
    if module is not None and show.style == "death":
        # The dying pet, in its lose pose, where it stood in the party.
        show.pose_frames = pose_frames(module, show.from_name, PetFrame.LOSE.value)
        show.pet_index = int(record.get("pet", -1))
    elif module is not None and show.style == "digisoul":
        # The DigiSoul fed (none known: the new form's own), and the new
        # form's own behind.
        own = (module.find_monster(show.to_name) or {}).get("digisoul", "") or ""
        fed = list(record.get("digisoul") or []) or ([own] if own else [])
        show.digisoul = fed
        show.digisoul_frames = [digisoul_frame(name) for name in fed]
        show.digisoul_own, show.digisoul_own_frame = own, digisoul_frame(own) if own else None
    return show
