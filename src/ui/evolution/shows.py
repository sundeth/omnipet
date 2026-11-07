"""
Shows for real evolutions: a record queued by `utils.evolution_shows` becomes
an `EvolutionShow` with the forms' sprites, read from their modules when it
plays. The demo playlist reads its sprites the same way.
"""
import os

from core import runtime_globals
from models.animation import PetFrame, frame_or_fallback
from ui.evolution import audio
from ui.evolution.cutscene import EvolutionShow
from utils.asset_utils import image_load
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


def build(record):
    """The `EvolutionShow` of a queued record (utils.evolution_shows)."""
    kind, module_name = record.get("kind", "evolution"), record.get("module", "")
    module = runtime_globals.game_modules.get(module_name)
    show = EvolutionShow(record.get("from", ""), _frames(module_name, record.get("from")),
                         record.get("to", ""), _frames(module_name, record.get("to")),
                         to_stage=record.get("to_stage", 4), kind=kind,
                         music=audio.module_song(module, kind) if module is not None else "",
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
    show.style = record.get("style") or ""
    song = record.get("music") or ""
    if song and audio.song(song, module):
        show.music = song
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
