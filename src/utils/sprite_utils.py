"""
Sprite loading utilities for pets and enemies with advanced format priority support.

Sprite loading follows a priority order based on:
1. module.primary_sprite_format and module.secondary_sprite_format
2. game_globals.configuration.sprite_resolution_preference (0=Default, 1=Color, 2=HD)
3. game_globals.configuration.enable_old_sprites (to use secondary format as fallback)

Sprite formats:
- "Color": Global default colorized sprites in "monsters" folder (also includes color dot sprites)
- "Dot": Black and transparent sprites in "monsters_dot" folder
- "HD": High definition sprites in "monsters_hidef" folder
"""
import os
import zipfile
import pygame
import io
from typing import Dict, List, Optional, Tuple
from core import runtime_globals, game_globals
from utils.asset_utils import image_load, resolve_path


def _frame_key(filename: str):
    """``(frame number, right-facing?)`` for "4.png" / "4R.png", else None.

    A ``<n>R.png`` frame is the device's own right-facing drawing of frame
    n (the Pendulum Color Godzilla Edition and the Digital Monster COLOR
    Godzilla carry them for asymmetric Digimon); without one the left frame
    is mirrored, as before.
    """
    stem = os.path.splitext(filename)[0]
    right = stem[-1:] in ("R", "r")
    if right:
        stem = stem[:-1]
    try:
        return int(stem), right
    except ValueError:
        return None


def _scaled(sprite, size, scale, pixel_perfect):
    if size:
        return (scale_sprite_pixel_perfect(sprite, size)
                if pixel_perfect
                else scale_sprite_proportionally(sprite, size))
    if scale != 1.0:
        base_size = sprite.get_size()
        new_size = (int(base_size[0] * scale), int(base_size[1] * scale))
        return pygame.transform.scale(sprite, new_size)
    return sprite


def pair_right_frames(sprites, right) -> Dict[pygame.Surface, pygame.Surface]:
    """Map each loaded frame to its right-facing frame, by surface.

    Keyed by the left surface rather than the frame number, so a frame that
    is later replaced (the dead sprite, Burpmon) or moved (reverse_atk_frames)
    simply has no pair and is mirrored instead.
    """
    if not right:
        return {}
    if isinstance(sprites, dict):
        items = sprites.items()
    else:
        items = enumerate(sprites)
    return {frame: right[i] for i, frame in items
            if frame is not None and i in right}


def get_right_sprite(entity, index):
    """Frame *index* of a pet or enemy facing right (its ``get_right_sprite``,
    else the frame mirrored); None when the frame is missing."""
    getter = getattr(entity, "get_right_sprite", None)
    if getter is not None:
        return getter(index)
    frame = entity.get_sprite(index)
    if frame is None:
        return None
    from utils.pygame_utils import get_flipped_sprite
    return get_flipped_sprite(frame)


def right_facing(frame, pairs):
    """*frame* facing right: its own right-facing drawing, else mirrored."""
    from utils.pygame_utils import get_flipped_sprite
    if pairs:
        own = pairs.get(frame)
        if own is not None:
            return own
    return get_flipped_sprite(frame)


def get_sprite_name(pet_name: str, name_format: str = "$_dmc") -> str:
    """
    Generate standardized sprite folder/zip name using module name_format.
    Default format is $_dmc where $ is replaced with pet name and : with _.
    
    Args:
        pet_name: Name of the pet (e.g., "Agumon")
        name_format: Format string (e.g., "$_dmc") where $ = pet name, : = _
    
    Returns:
        Formatted sprite name (e.g., "Agumon_dmc")
    """
    # Replace $ with pet name and : with _
    sprite_name = name_format.replace("$", pet_name).replace(":", "_")
    return sprite_name


def snap_pet_sprite_size(target: int, allow_up: bool = False) -> int:
    """Snap a desired pet-sprite size to the pixel-perfect ladder: the
    multiples of 16 (owner, 2026-11-11: "we should only allow multiples of
    16").

    Dot and Color art is 16x16 drawn in blocks, so at 16, 32, 48, 64, 80,
    96... every art pixel is an exact k x k block. HD art has no such grid:
    it is drawn at the nearest proportional size instead
    (scale_sprite_pixel_perfect). Any other size smears the blocks, so every
    place that scales a pet/enemy sprite must pick its size through this
    function. (Until then only 16, 32 and the multiples of 48 were allowed.)

    By default returns the largest allowed size <= target so sprites never
    overflow their layout slot (floors at 16). With allow_up=True returns the
    nearest allowed size, rounding ties up.
    """
    target = int(target)
    down = max(16, (target // 16) * 16)
    if not allow_up or down >= target:
        return down
    up = down + 16
    return up if (up - target) <= (target - down) else down


def resize_pet_frame(sprite: pygame.Surface, size: int) -> pygame.Surface:
    """A loaded pet frame as a *size* x *size* picture.

    The party's frames are loaded at the party's size (32 px for five or
    more), and a scene may draw fewer of them bigger (a training with four
    of six). Enlarging a 32 px frame to 48 directly makes uneven blocks, so
    it goes back to its own pixel grid first (16 px for Dot and Color art).
    """
    w, h = sprite.get_size()
    if (w, h) == (size, size):
        return sprite
    if w < size or h < size:
        from ui import pixel_art
        sprite = pixel_art.native_pixels(sprite)
    return pygame.transform.scale(sprite, (size, size))


def pixel_perfect_sprite_size(native_size: tuple, slot: tuple) -> tuple:
    """The size to draw sprite art of ``native_size`` at inside ``slot``.

    Pet art is not all 48x48: the HD library is 54x48, and a module may ship
    something else again. Fitting those into a square slot scaled them by a
    fraction (54 -> 48 is 0.888x), which smears the pixel grid and is what
    made HD pets look mushy next to Color ones.

    So the art is only ever drawn at a whole multiple of itself, chosen by
    HEIGHT — pets are laid out in a row, so height is the shared constraint
    and a wider sprite simply takes the width it needs. Below 1x, where the
    art does not fit the slot at all, the only reductions that keep the pixel
    blocks uniform are the exact 1/n ones, so those are used instead.
    """
    native_w, native_h = native_size
    slot_w, slot_h = slot
    if native_w <= 0 or native_h <= 0 or slot_h <= 0:
        return native_size

    if native_h <= slot_h:
        k = int(slot_h // native_h)  # largest whole multiple that fits
        return (native_w * k, native_h * k)

    # Taller than the slot. Only simple fractions keep the source blocks even
    # (48px art reduces cleanly at 2/3 -> 32 and 1/3 -> 16, which is the ladder
    # snap_pet_sprite_size already uses), so take the largest one that fits
    # rather than jumping straight to a half.
    for num, den in ((3, 4), (2, 3), (1, 2), (1, 3), (1, 4), (1, 6), (1, 8)):
        h = native_h * num // den
        if h <= slot_h:
            return (max(1, native_w * num // den), max(1, h))
    return (max(1, native_w // 8), max(1, native_h // 8))


def scale_sprite_pixel_perfect(sprite: pygame.Surface, slot: tuple) -> pygame.Surface:
    """A pet/enemy sprite at the height of *slot*, its width in proportion.

    A slot on the ladder (a multiple of 16: snap_pet_sprite_size) is filled
    exactly: Dot and Color art from its own 16 px grid, in whole blocks; HD
    art, which has no grid, at the nearest proportional size (54x48 becomes
    72x64 in a 64 px slot), a whole multiple above and smoothly down so no
    pixel comes out wider than its neighbours (pygame_utils.sharp_scale).
    Any other slot keeps the old rule: a whole multiple of the file's size.
    """
    slot_h = int(slot[1])
    if slot_h > 0 and slot_h % 16 == 0:
        if sprite.get_height() == slot_h:
            return sprite
        from utils.pygame_utils import sharp_scale
        return sharp_scale(sprite, slot_h)
    target = pixel_perfect_sprite_size(sprite.get_size(), slot)
    if target == sprite.get_size():
        return sprite
    return pygame.transform.scale(sprite, target)


def scale_sprite_proportionally(sprite: pygame.Surface, target_size: tuple) -> pygame.Surface:
    """
    Scale sprite proportionally to fit within target size while maintaining aspect ratio.
    
    Args:
        sprite: Original pygame Surface
        target_size: Target size tuple (width, height)
        
    Returns:
        Scaled pygame Surface
    """
    original_width, original_height = sprite.get_size()
    target_width, target_height = target_size
    
    # Calculate scale factor to fit within target size while maintaining aspect ratio
    scale_x = target_width / original_width
    scale_y = target_height / original_height
    scale_factor = min(scale_x, scale_y)
    
    # Calculate new size
    new_width = int(original_width * scale_factor)
    new_height = int(original_height * scale_factor)
    
    return pygame.transform.scale(sprite, (new_width, new_height))


def load_sprites_from_directory(sprite_path: str, size: tuple = None, scale: float = 1.0,
                                pixel_perfect: bool = False,
                                right: Optional[Dict[int, pygame.Surface]] = None) -> Dict[int, pygame.Surface]:
    """
    Load all PNG sprites from a directory.

    Args:
        sprite_path: Path to directory containing sprites
        size: Target size tuple (width, height) for scaling
        scale: Scale factor if size is not provided
        right: Receives the right-facing ``<n>R.png`` frames when given

    Returns:
        Dictionary mapping frame number (int) to pygame Surface, returns empty dict if dir not found
    """
    sprites = {}
    # Resolve path for Android compatibility
    resolved_path = resolve_path(sprite_path)
    
    if not os.path.exists(resolved_path) or not os.path.isdir(resolved_path):
        return sprites
    
    try:
        for filename in os.listdir(resolved_path):
            if filename.lower().endswith('.png'):
                # Extract frame number from filename (e.g., "0.png" -> 0,
                # "4R.png" -> right-facing 4); skip other names
                key = _frame_key(filename)
                if key is None or (key[1] and right is None):
                    continue
                frame_num, is_right = key

                file_path = os.path.join(sprite_path, filename)
                try:
                    sprite = image_load(file_path).convert_alpha()
                    sprite = _scaled(sprite, size, scale, pixel_perfect)
                    (right if is_right else sprites)[frame_num] = sprite
                except pygame.error as e:
                    runtime_globals.game_console.log(f"[Sprite] Failed to load sprite {file_path}: {e}")
    except OSError as e:
        runtime_globals.game_console.log(f"[Sprite] Failed to read directory {resolved_path}: {e}")
    
    return sprites


def load_sprites_from_zip(zip_path: str, size: tuple = None, scale: float = 1.0,
                          pixel_perfect: bool = False,
                          right: Optional[Dict[int, pygame.Surface]] = None) -> Dict[int, pygame.Surface]:
    """
    Load sprites from a zip file.

    Args:
        zip_path: Path to zip file
        size: Target size tuple (width, height) for scaling
        scale: Scale factor if size is not provided
        right: Receives the right-facing ``<n>R.png`` frames when given
                
    Returns:
        Dictionary mapping frame number (int) to pygame Surface, returns empty dict if zip not found
    """
    sprites = {}
    resolved_zip_path = resolve_path(zip_path)
    
    if not os.path.exists(resolved_zip_path):
        return sprites
    
    try:
        with zipfile.ZipFile(resolved_zip_path, 'r') as zip_file:
            png_files = [f for f in zip_file.namelist() if f.lower().endswith('.png')]
            
            for zip_entry in png_files:
                try:
                    # Extract frame number from filename
                    filename = os.path.basename(zip_entry)
                    key = _frame_key(filename)
                    if key is None or (key[1] and right is None):
                        continue
                    frame_num, is_right = key
                    
                    # Read the file data
                    with zip_file.open(zip_entry) as sprite_file:
                        sprite_data = sprite_file.read()
                    
                    # Create pygame surface from the data
                    sprite = pygame.image.load(io.BytesIO(sprite_data)).convert_alpha()
                    sprite = _scaled(sprite, size, scale, pixel_perfect)
                    (right if is_right else sprites)[frame_num] = sprite
                    
                except Exception as e:
                    runtime_globals.game_console.log(f"[Sprite] Failed to load sprite {zip_entry} from {zip_path}: {e}")
                    
    except zipfile.BadZipFile as e:
        runtime_globals.game_console.log(f"[Sprite] Invalid zip file {zip_path}: {e}")
    except Exception as e:
        runtime_globals.game_console.log(f"[Sprite] Failed to read zip file {zip_path}: {e}")
    
    return sprites


#: HD art draws a Digimon at its own size in the frame (a Child stands about
#: three quarters of it, a Baby half), where Dot and Color art fill their 16 px
#: grid from the Child up; side by side the HD ones looked too small (owner,
#: 2026-11-24). An HD set is grown so that its standing frames (IDLE1, IDLE2)
#: fill the frame's height, by HD_FIT_MAX at most: over the 665 HD sets that
#: have a Color set too, the Color art stands 1.04x the HD art's height
#: (median), 1.33x for a Child, 1.44-1.5x for a Baby; the fit is within 0.08
#: of the Color art's height on average (0.15 before). The grown art keeps its
#: feet on the frame's bottom and is never cut: no frame of the set (an attack
#: or a jump that rises higher than standing) may pass the frame's top.
HD_FIT_MAX = 1.5
#: Alpha from which a pixel counts as drawn (the art's soft edges are lighter)
_INK_ALPHA = 9


def _hd_growth(frames, native):
    """How much the HD set *frames* (raw, the same *native* size) is grown
    (1.0 when it already fills its frame), and the half-width its drawing
    reaches from the frame's middle."""
    w, h = native
    rects = {k: f.get_bounding_rect(_INK_ALPHA) for k, f in frames.items()}
    drawn = [r for r in rects.values() if r.height]
    standing = [rects[k] for k in (0, 1) if k in rects and rects[k].height]
    if not drawn or not standing:
        return 1.0, w / 2
    stand = max(r.bottom for r in standing) - min(r.top for r in standing)
    top = min(r.top for r in drawn)
    growth = min(HD_FIT_MAX, h / max(1, stand), h / max(1, h - top))
    half = max(max(w / 2 - r.left, r.right - w / 2) for r in drawn)
    return max(1.0, growth), half


def _hd_grown(sprite, factor, out_size):
    """*sprite* (raw HD art) scaled by *factor* and set in a frame of
    *out_size*, its bottom on the frame's bottom and its middle on the
    frame's middle (what is outside is empty canvas). A whole factor by
    nearest neighbour; any other a whole multiple above, then smoothly down."""
    w, h = sprite.get_size()
    size = (max(1, int(round(w * factor))), max(1, int(round(h * factor))))
    if abs(factor - round(factor)) < 1e-9:
        scaled = pygame.transform.scale(sprite, size)
    else:
        art = sprite if sprite.get_bitsize() in (24, 32) else sprite.convert_alpha()
        if factor > 1:
            whole = int(factor) + 1
            art = pygame.transform.scale(art, (w * whole, h * whole))
        scaled = pygame.transform.smoothscale(art, size)
    out = pygame.Surface(out_size, pygame.SRCALPHA)
    out.blit(scaled, ((out_size[0] - size[0]) // 2, out_size[1] - size[1]))
    return out


def _fit_hd_set(sprites, right, size, scale, pixel_perfect):
    """The raw HD frames of one set (*sprites*, and its right-facing *right*)
    scaled as _scaled would, grown by _hd_growth first. Frames of another
    size than IDLE1 (a SPECIAL picture) are scaled as before."""
    first = sprites.get(0) or next(iter(sprites.values()), None)
    if first is None:
        return sprites, right
    native = first.get_size()
    same = {("l", k): f for k, f in sprites.items() if f.get_size() == native}
    same.update({("r", k): f for k, f in (right or {}).items() if f.get_size() == native})
    growth, half = _hd_growth({k[1] if k[0] == "l" else 100 + k[1]: f for k, f in same.items()}, native)

    if growth <= 1.0:
        def fit(frame):
            return _scaled(frame, size, scale, pixel_perfect)
    else:
        w, h = native
        if size:
            base = size[1] / h
        else:
            base = scale
        out_h = max(1, int(round(h * base)))
        out_w = max(int(round(w * base)), int(-(-2 * half * base * growth // 1)))

        def fit(frame):
            if frame.get_size() != native:
                return _scaled(frame, size, scale, pixel_perfect)
            grown = _hd_grown(frame, base * growth, (out_w, out_h))
            if size and not pixel_perfect:
                return scale_sprite_proportionally(grown, size)
            return grown

    fitted = {k: fit(f) for k, f in sprites.items()}
    if right:
        for k in list(right):
            right[k] = fit(right[k])
    return fitted, right


def try_load_sprite_type(sprite_type: str, module_path: str, sprite_name: str, size: tuple, scale: float,
                         pixel_perfect: bool = False,
                         right: Optional[Dict[int, pygame.Surface]] = None) -> Dict[int, pygame.Surface]:
    """
    Try to load sprites of a specific type from module folder first, then global assets.

    Args:
        sprite_type: Type of sprite ("Color", "Dot", or "HD")
        module_path: Path to module folder
        sprite_name: Name of the sprite (formatted name)
        size: Target size tuple for scaling
        scale: Scale factor if size not provided
        right: Receives the right-facing frames of the set that is used

    Returns:
        Dictionary mapping frame number to sprite, or empty dict if not found
    """
    # Map sprite type to folder name
    folder_map = {
        "Color": "monsters",
        "Dot": "monsters_dot",
        "HD": "monsters_hidef"
    }
    
    folder_name = folder_map.get(sprite_type, "monsters")
    # HD sets are loaded as drawn and fitted as a set (_fit_hd_set)
    if sprite_type == "HD":
        sprites = try_load_sprite_type("HD raw", module_path, sprite_name, None, 1.0, False, right)
        if sprites:
            sprites, _ = _fit_hd_set(sprites, right, size, scale, pixel_perfect)
        return sprites
    if sprite_type == "HD raw":
        folder_name, sprite_type = "monsters_hidef", "HD"

    # Try module folder first
    module_sprite_dir = os.path.join(module_path, folder_name, sprite_name)
    sprites = load_sprites_from_directory(module_sprite_dir, size, scale, pixel_perfect, right)
    if not sprites and right:
        right.clear()
    if sprites:
        log_type = f"module {sprite_type}"
        runtime_globals.game_console.log(f"[Sprite] Loaded {len(sprites)} frames from {log_type}")
        return sprites
    
    # Try module zip file
    module_sprite_zip = os.path.join(module_path, folder_name, f"{sprite_name}.zip")
    sprites = load_sprites_from_zip(module_sprite_zip, size, scale, pixel_perfect, right)
    if not sprites and right:
        right.clear()
    if sprites:
        log_type = f"module {sprite_type}"
        runtime_globals.game_console.log(f"[Sprite] Loaded {len(sprites)} frames from {log_type} (zip)")
        return sprites
    
    # Try global assets folder
    assets_sprite_dir = os.path.join("assets", folder_name, sprite_name)
    sprites = load_sprites_from_directory(assets_sprite_dir, size, scale, pixel_perfect, right)
    if not sprites and right:
        right.clear()
    if sprites:
        log_type = f"assets {sprite_type}"
        runtime_globals.game_console.log(f"[Sprite] Loaded {len(sprites)} frames from {log_type}")
        return sprites
    
    # Try global assets zip file
    assets_sprite_zip = os.path.join("assets", folder_name, f"{sprite_name}.zip")
    sprites = load_sprites_from_zip(assets_sprite_zip, size, scale, pixel_perfect, right)
    if not sprites and right:
        right.clear()
    if sprites:
        log_type = f"assets {sprite_type}"
        runtime_globals.game_console.log(f"[Sprite] Loaded {len(sprites)} frames from {log_type} (zip)")
        return sprites
    
    return {}


def load_pet_sprites(
    pet_name: str,
    module_path: str,
    name_format: str = "$_dmc",
    size: tuple = None,
    scale: float = 1.0,
    primary_sprite_format: str = "Color",
    secondary_sprite_format: str = "HD",
    pixel_perfect: bool = False,
    right: Optional[Dict[int, pygame.Surface]] = None
) -> Dict[int, pygame.Surface]:
    """
    Load pet sprites with advanced priority system based on configuration and module settings.
    
    Priority logic:
    - If config.sprite_resolution_preference == 0 (Default):
      - If enable_old_sprites False: Try primary format, then secondary
      - If enable_old_sprites True: Try primary, then secondary, then remaining format
    - If config.sprite_resolution_preference == 1 (Color):
      - If enable_old_sprites False: Try Color, then HD
      - If enable_old_sprites True: Try Dot, Color, HD (in order)
    - If config.sprite_resolution_preference == 2 (HD):
      - If enable_old_sprites False: Try HD, then Color
      - If enable_old_sprites True: Try HD, Color, Dot (in order, HD has priority)
    
    Args:
        pet_name: Name of the pet
        module_path: Path to the module folder
        name_format: Format string for sprite naming (default: "$_dmc")
        size: Target size tuple (width, height) for scaling
        scale: Scale factor if size is not provided
        primary_sprite_format: Module's primary format ("Dot", "Color", or "HD")
        secondary_sprite_format: Module's secondary format ("Dot", "Color", or "HD")
        
    Returns:
        Dictionary mapping frame number (int) to pygame Surface
    """
    sprites, _ = load_pet_sprites_resolved(
        pet_name, module_path, name_format, size, scale,
        primary_sprite_format, secondary_sprite_format, pixel_perfect, right
    )
    return sprites


def _compute_sprite_load_order(primary_sprite_format: str, secondary_sprite_format: str) -> List[str]:
    """Return the ordered list of sprite formats to try, per the current config.

    Mirrors the priority table documented on load_pet_sprites().
    """
    preference = getattr(game_globals.configuration, 'sprite_resolution_preference', 0)
    enable_old = getattr(game_globals.configuration, 'enable_old_sprites', False)

    all_types = ["Color", "Dot", "HD"]

    if preference == 1:  # Color preference
        return ["Dot", "Color", "HD"] if enable_old else ["Color", "HD"]
    if preference == 2:  # HD preference
        return ["HD", "Color", "Dot"] if enable_old else ["HD", "Color"]

    # preference == 0: Default - use module's declared preferences
    if enable_old:
        load_order = [primary_sprite_format, secondary_sprite_format]
        for sprite_type in all_types:
            if sprite_type not in load_order:
                load_order.append(sprite_type)
        return load_order
    # Old sprites disabled: primary then secondary, excluding Dot
    load_order = [f for f in [primary_sprite_format, secondary_sprite_format] if f != "Dot"]
    return load_order or ["Color", "HD"]


def load_pet_sprites_resolved(
    pet_name: str,
    module_path: str,
    name_format: str = "$_dmc",
    size: tuple = None,
    scale: float = 1.0,
    primary_sprite_format: str = "Color",
    secondary_sprite_format: str = "HD",
    pixel_perfect: bool = False,
    right: Optional[Dict[int, pygame.Surface]] = None
) -> Tuple[Dict[int, pygame.Surface], Optional[str]]:
    """Like load_pet_sprites() but also reports which format was actually used.

    Returns (sprites, format) where format is "Color" / "Dot" / "HD", or
    (empty dict, None) when nothing was found.  The resolved format lets
    callers pick matching overlays (e.g. HD pets get the *_hd overlay icons).
    """
    sprite_name = get_sprite_name(pet_name, name_format)

    preference = getattr(game_globals.configuration, 'sprite_resolution_preference', 0)
    enable_old = getattr(game_globals.configuration, 'enable_old_sprites', False)
    runtime_globals.game_console.log(
        f"[Sprite] Loading {pet_name} - preference={preference}, enable_old={enable_old}, "
        f"primary={primary_sprite_format}, secondary={secondary_sprite_format}"
    )

    all_types = ["Color", "Dot", "HD"]
    load_order = _compute_sprite_load_order(primary_sprite_format, secondary_sprite_format)

    for sprite_type in load_order:
        if sprite_type in all_types:  # Safety check
            sprites = try_load_sprite_type(sprite_type, module_path, sprite_name, size, scale,
                                           pixel_perfect, right)
            if sprites:
                return sprites, sprite_type

    runtime_globals.game_console.log(
        f"[Sprite] No sprites found for {pet_name} ({sprite_name}) - "
        f"tried types: {load_order}"
    )
    return {}, None


def load_enemy_sprites(
    enemy_name: str,
    module_path: str,
    name_format: str = "$_dmc",
    size: tuple = None,
    scale: float = 1.0,
    primary_sprite_format: str = "Color",
    secondary_sprite_format: str = "HD",
    pixel_perfect: bool = False,
    right: Optional[Dict[int, pygame.Surface]] = None
) -> Dict[int, pygame.Surface]:
    """
    Load enemy sprites using the same system as pets.
    
    Args:
        enemy_name: Name of the enemy
        module_path: Path to the module folder
        name_format: Format string for sprite naming (default: "$_dmc")
        size: Target size tuple (width, height) for scaling
        scale: Scale factor if size is not provided
        primary_sprite_format: Module's primary format ("Dot", "Color", or "HD")
        secondary_sprite_format: Module's secondary format ("Dot", "Color", or "HD")
        
    Returns:
        Dictionary mapping frame number (int) to pygame Surface
    """
    # Enemies use the same loading system as pets
    return load_pet_sprites(enemy_name, module_path, name_format, size, scale,
                           primary_sprite_format, secondary_sprite_format, pixel_perfect, right)


def convert_sprites_to_list(sprites_dict: Dict[int, pygame.Surface], max_frames: int = 20) -> List[Optional[pygame.Surface]]:
    """
    Convert sprite dictionary to ordered list maintaining frame order.
    
    Missing frames are kept as None (not filled with white squares).
    If dictionary is empty, creates a list of None values.
    
    Args:
        sprites_dict: Dictionary mapping frame number (int) to pygame Surface
        max_frames: Maximum number of frames to include (0-15 is standard, default 20 for safety)
        
    Returns:
        List of sprite surfaces or None for missing frames
    """
    sprite_list = [None] * max_frames
    
    for frame_num, sprite in sprites_dict.items():
        if isinstance(frame_num, int) and 0 <= frame_num < max_frames:
            sprite_list[frame_num] = sprite
    
    return sprite_list

