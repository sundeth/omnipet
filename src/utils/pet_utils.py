from core import game_globals, runtime_globals
from core import constants

def get_selected_pets():
    """
    Returns the list of currently selected pets, or all alive pets if none are selected.

    Note: eggs (stage 0) are excluded via ``stage > 0``.  Stomach is NOT used as
    an eligibility gate here — a pet with stomach 0 can still train/battle and
    use non-food items; only food (hunger/strength) is blocked, handled at the
    point of use (SceneInventory).
    """
    # A selection can outlive the party it was made in: a pet frozen or
    # released, or every pet after a save reload (a game-mode switch), is no
    # longer a target. Feeding one crashed looking it up in the party.
    party = game_globals.pet_list
    selected = [pet for pet in runtime_globals.selected_pets if any(pet is p for p in party)]
    if len(selected) != len(runtime_globals.selected_pets):
        runtime_globals.selected_pets = selected
    source = selected if selected else party
    return [pet for pet in source if pet.state != "dead" and pet.stage > 0]

def _visible_stats(pet):
    from core import pet_stats
    module = runtime_globals.game_modules.get(getattr(pet, "module", None))
    return pet_stats.parse_visible_stats(getattr(module, "visible_stats", []) if module else [])


def stat_hearts(pet, stat, layered=False):
    """The hearts the status screen shows for *stat* ("hunger", "strength",
    "effort") of *pet* (["full", "half", "empty", ...]), or None when it has
    none: an egg, a dead pet, a module that shows no such meter. *layered*:
    a hunger that passes its hearts on a module showing its stomach (the
    iC) fills them again in new colours ("full+1"...: pet_stats.
    layered_heart_fill; drawn by ui.hearts)."""
    from core import pet_stats
    if not stat or getattr(pet, "stage", 0) <= 0 or getattr(pet, "state", "") == "dead":
        return None
    module = runtime_globals.game_modules.get(getattr(pet, "module", None))
    meter = pet_stats.heart_meter(
        stat, getattr(pet, stat, 0), getattr(pet, "stomach", 4), _visible_stats(pet),
        getattr(module, "care_fixed_4_hearts", True) if module else True,
        getattr(module, "strength_max", 0) if module else 0)
    if not meter or not meter[1]:
        return None
    if layered and stat == "hunger" and pet_stats.shows_stomach(_visible_stats(pet)):
        return pet_stats.layered_heart_fill(*meter)
    return pet_stats.heart_fill(*meter)


def training_stat(pet):
    """What training raises that *pet*'s module shows (owner, 2026-11-07):
    "strength" (its hearts), else "reliability" (the iC's and Digimon World's
    trust, 0..RELIABILITY_MAX), else None."""
    from core import pet_stats
    shown = _visible_stats(pet)
    if pet_stats.shows_stat(shown, "Strength"):
        return "strength"
    if pet_stats.shows_stat(shown, "Reliability"):
        return "reliability"
    return None


def needs_training(pet):
    """Whether *pet* still needs training, for the NEED / ONLY selection
    (owner, 2026-11-07): a Strength heart not full, or Reliability below its
    maximum; Effort below full on a module that shows neither."""
    stat = training_stat(pet)
    if stat == "strength":
        hearts = stat_hearts(pet, "strength")
        return bool(hearts) and any(h != "full" for h in hearts)
    if stat == "reliability":
        return (getattr(pet, "reliability", 0) or 0) < constants.RELIABILITY_MAX
    return (getattr(pet, "effort", 0) or 0) < 16


def battle_cost_short(pet):
    """The resource *pet* lacks to battle (its module's `battle_cost_type`):
    "Hunger" or "DP"; None when it can pay."""
    if pet._has_battle_resources():
        return None
    module = runtime_globals.game_modules.get(getattr(pet, "module", None))
    cost = getattr(module, "battle_cost_type", "DP")
    return cost if cost in ("Hunger", "DP") else None


def training_cost_short(pet):
    """The resource *pet* lacks to train, on a module that charges training as
    a battle (`training_uses_battle_cost`: the iC, DMM, XWM): "Hunger" or
    "DP"; None when it can pay or training costs nothing."""
    module = runtime_globals.game_modules.get(getattr(pet, "module", None))
    if not getattr(module, "training_uses_battle_cost", False):
        return None
    return battle_cost_short(pet)


def scene_strategy(scene):
    """*scene*'s strategy ("training", "inventory"): 0 ALL, 1 NEED. Each
    scene keeps its own (owner, 2026-11-08: "make it scene based not
    global"), for the session."""
    return runtime_globals.strategy_by_scene.get(scene, 0)


def set_scene_strategy(scene, value):
    runtime_globals.strategy_by_scene[scene] = 1 if value else 0


def training_targets(pets):
    """Who of *pets* trains now, by the training's strategy: every one that
    can train, or with NEED (strategy 1) only those that need it."""
    if scene_strategy("training") == 0:
        return [pet for pet in pets if pet.can_train()]
    return [pet for pet in pets if pet.can_train() and needs_training(pet)]


def over_field_limit(pets):
    """Whether *pets* are more than train or battle at once
    (constants.FIELD_LIMIT): the player has to choose who takes part."""
    return len(pets) > constants.FIELD_LIMIT


def field_limit_note(verb):
    """What the player is told when too many Digimon would *verb*."""
    return f"Choose up to {constants.FIELD_LIMIT} Digimon to {verb}"


def _fielded(pets):
    """*pets* cut to the field limit. The menus stop the player before this
    (over_field_limit); it is the net under a fight nobody chose, as an
    event's encounter with a party of eight."""
    return pets[:constants.FIELD_LIMIT]


def get_training_targets():
    """
    Returns pets eligible for training based on the current strategy.
    """
    return _fielded(training_targets(get_selected_pets()))

def pay_training_cost(pet):
    """Charge one training on a module whose training costs what a battle
    does (`training_uses_battle_cost`, the iC): the battle's Hunger or DP,
    without the battle's weight loss (a training has its own). Any pet-like
    object with `module`, `hunger` and `dp` will do. True if paid."""
    module = runtime_globals.game_modules.get(getattr(pet, "module", None))
    if not getattr(module, "training_uses_battle_cost", False):
        return False
    cost_type = getattr(module, "battle_cost_type", "DP")
    amount = getattr(module, "battle_cost_amount", 1.0)
    if float(amount).is_integer():
        amount = int(amount)
    if cost_type == "Hunger":
        pet.hunger = max(0, (getattr(pet, "hunger", 0) or 0) - amount)
    elif cost_type == "DP":
        pet.dp = max(0, (getattr(pet, "dp", 0) or 0) - amount)
    else:
        return False
    return True


def get_battle_targets():
    """
    Returns pets eligible to start a battle.
    """
    return _fielded([pet for pet in get_selected_pets() if pet.can_battle()])

def get_battle_continue_targets():
    """Pets that may fight the next round of an area already in progress.

    Looser than get_battle_targets(): a pet that fell sick or hit its bedtime
    partway through a run stays in it, and is only dropped once it runs out
    of the battle cost.
    """
    return _fielded([pet for pet in get_selected_pets() if pet.can_continue_battle()])

def can_battle_wificom(pet):
    """Whether *pet* can be put on the wire as a WiFiCom.

    The same as a DCom battle: the player chooses the line on the WiFiCom
    screen, a pet native to it goes out with its own index and version, and
    any other pet as the line's outsider (a compatibility battle,
    `pet_to_digimon`). It used to require a module declaring a
    ``battle_protocol`` and a roster index, from when the pet's own module
    decided the line -- which kept every pet of a protocol-less module (VB)
    off the WiFiCom and left no line to choose.
    """
    return pet.can_battle_pvp()

def pets_need_care():
    """
    Returns True if any pet needs care (callsign is active).
    """
    for pet in game_globals.pet_list:
        if pet.call_sign():
            return True
    return False

def all_pets_hatched():
    """
    Returns True if all pets are hatched (stage > 0).
    """
    return all(pet.stage > 0 for pet in game_globals.pet_list)

def refresh_pet_evolutions(pets=None) -> int:
    """Re-read every pet's evolution routes from its module.

    A pet copies its ``evolve`` and ``temporary-evolution`` lists out of the
    module when it is created, so a pet already in a save keeps whatever those
    lists said at the time — a module that later fixes a broken route cannot
    reach it. Running this at boot lets a player repair such a pet by updating
    the module and restarting.

    Deliberately narrow: ONLY the two evolution lists are replaced. Stats, care
    values and progress are the player's and are never touched from here.

    Returns how many pets were updated.
    """
    from core import runtime_globals
    from utils.module_utils import get_module

    if pets is None:
        pets = list(game_globals.pet_list)
    updated = 0
    for pet in pets:
        try:
            module = get_module(pet.module)
        except Exception:
            continue  # module no longer installed — leave the pet as it is
        if module is None:
            continue
        try:
            data = module.get_monster(pet.name, pet.version)
        except Exception:
            data = None
        if not data:
            runtime_globals.game_console.log(
                f"[Pets] {pet.name} v{pet.version} not found in {pet.module}; evolutions left alone")
            continue

        from utils.jogress_utils import normalize_evolutions
        new_evolve = normalize_evolutions(data.get("evolve") or [])
        new_temp = data.get("temporary-evolution") or []
        if new_evolve != getattr(pet, "evolve", None) or new_temp != getattr(pet, "temp_evolve", None):
            pet.evolve = new_evolve
            pet.temp_evolve = new_temp
            updated += 1
            runtime_globals.game_console.log(
                f"[Pets] Refreshed evolutions for {pet.name} v{pet.version} ({pet.module})")
    return updated


def refresh_pet_sizes():
    """Resize the pets after the party has changed.

    PET_WIDTH/PET_HEIGHT are derived from how many pets are in the party, so
    hatching, losing or freezing one changes the size every pet should be
    drawn at. Recompute the constants, drop the sprite cache so the art is
    reloaded at the new size, and re-space the row.

    Safe to call when nothing actually changed: the reload is skipped unless
    the slot size really moved.
    """
    from core import runtime_globals as rg

    previous = rg.PET_WIDTH, rg.PET_HEIGHT
    # Recompute the DERIVED sizes only — pass the resolution already in force
    # rather than letting it fall back to the saved configuration. Android
    # renders at half the device resolution, decided in main_android before
    # the save is read, so a no-argument call here would replace that with the
    # config's value and shrink the whole game into a corner of the screen.
    rg.update_resolution_constants(rg.SCREEN_WIDTH, rg.SCREEN_HEIGHT)
    if (rg.PET_WIDTH, rg.PET_HEIGHT) == previous and not _sprites_off_size():
        return

    rg.pet_sprites = {}
    for pet in game_globals.pet_list:
        try:
            pet.load_sprite()
            if pet.state == "dead":
                # The grave it was showing (GamePet.set_dead), at the new size
                from utils.pygame_utils import sprite_load
                grave = sprite_load(constants.DEAD_FRAME_PATH, size=(rg.PET_WIDTH, rg.PET_HEIGHT))
                rg.pet_sprites[pet][0] = rg.pet_sprites[pet][1] = grave
        except Exception as exc:
            rg.game_console.log(f"[Pets] sprite reload failed for {pet.name}: {exc}")
        # Where it stands follows its height (GamePet.begin_position)
        if hasattr(pet, "begin_position"):
            pet.begin_position()
    distribute_pets_evenly()


def _sprites_off_size():
    """Whether a living pet's art was loaded at another height than the
    slot's: the size constants were recomputed elsewhere (a display change
    calls update_resolution_constants directly), so the slot moved without
    the art. Its pets stood at the new size's height with the old size's art
    (2026-11-24: 32 px Digimon placed for 48 px stood 16 px high)."""
    from core import runtime_globals as rg
    for pet in game_globals.pet_list:
        if getattr(pet, "state", None) == "dead":
            continue
        frames = rg.pet_sprites.get(pet)
        first = frames[0] if frames else None
        if first is not None and first.get_height() != rg.PET_HEIGHT:
            return True
    return False


def set_field_scene(scene):
    """Size the Digimon for the scene about to open: in the battle scene for
    the Digimon that fight (a party of seven fighting with three is drawn at
    48 px, not the party's 32), anywhere else for the party."""
    from core import runtime_globals as rg
    count = None
    if scene == "battle":
        count = len(get_battle_targets()) or None
    if count == rg.field_count:
        return
    rg.field_count = count
    refresh_pet_sizes()


def distribute_pets_evenly():
    """
    Evenly distributes pets horizontally around the screen center.

    The layout was designed for a square canvas; spreading over the full
    width of a wide (e.g. phone landscape) render pushes pets out to the
    corners.  Distribute over a centered square-equivalent span instead:
    the full width on square screens (unchanged behavior), the central
    SCREEN_HEIGHT-wide region on wide ones — widened as needed so many
    pets still get at least 1.5x their sprite width per section.

    Every pet stays on the screen with its outline (EDGE): a party of eight
    at 32 px has sections narrower than a pet, and the first stood at x -1
    with its outline at -3 (bounds audit 2026-11-24); a frame wider than the
    slot (HD art) keeps its right edge on the screen too.
    """
    pet_list = [pet for pet in game_globals.pet_list if pet.state != "dead"]
    for pet, x in zip(pet_list, row_positions(pet_list)):
        pet.x = x
        pet.subpixel_x = float(pet.x)


def row_positions(pet_list):
    """The x of each of *pet_list* side by side (distribute_pets_evenly)."""
    count = len(pet_list)
    if count == 0:
        return []
    if count == 1:
        return [(runtime_globals.SCREEN_WIDTH - runtime_globals.PET_WIDTH) // 2]
    span = min(runtime_globals.SCREEN_WIDTH,
               max(runtime_globals.SCREEN_HEIGHT,
                   count * runtime_globals.PET_WIDTH * 1.5))
    left = (runtime_globals.SCREEN_WIDTH - span) / 2
    section_width = span / count
    center_positions = [(left + section_width * i + section_width / 2) for i in range(count)]
    xs = [int(center - runtime_globals.PET_WIDTH / 2) for center in center_positions]
    edge = EDGE * max(1, int(runtime_globals.UI_SCALE))
    lo = edge
    hi = runtime_globals.SCREEN_WIDTH - edge - _frame_width(pet_list[-1])
    if hi > lo and (xs[0] < lo or xs[-1] > hi):
        # Too tight for the even sections: the row from edge to edge
        step = (hi - lo) / (count - 1)
        xs = [int(round(lo + step * i)) for i in range(count)]
    return xs


#: Pixels (1x) kept between a pet's frame and the screen's edge: the outline
#: (draw_pet_outline) reaches 2 px past the frame
EDGE = 2


def _frame_width(pet):
    """The width *pet* is drawn at: its art's, which an HD frame makes wider
    than the slot (PET_WIDTH)."""
    frames = runtime_globals.pet_sprites.get(pet)
    first = frames[0] if frames else None
    width = first.get_width() if first is not None else 0
    return max(runtime_globals.PET_WIDTH, width)


def reposition_for_resolution(old_w=None, old_h=None):
    """Refresh pet and poop on-screen positions after a render/window
    resolution change.

    Pet coordinates — the vertical resting position especially — are derived
    from ``SCREEN_HEIGHT`` / ``UI_SCALE`` when the pet spawns (see
    ``GamePet.begin_position``), and poops store absolute pixel positions.
    Both go stale when the resolution changes, so we recompute the pets from
    the new scale (then re-spread them) and re-seat the poops on the pets'
    ground plane, scaling their horizontal position from the old width.

    Args:
        old_w, old_h: the SCREEN_WIDTH/HEIGHT *before* the change, used to
            scale poops' horizontal position.  Omit to leave X as-is.
    """
    for pet in (getattr(game_globals, 'pet_list', None) or []):
        if hasattr(pet, 'begin_position'):
            pet.begin_position()
        if hasattr(pet, 'dirty'):
            pet.dirty = True
    # begin_position centres every pet; spread them back out evenly.
    distribute_pets_evenly()

    align_poops_to_ground(old_w)


def _ground_baseline_y():
    """Y of the line the pets stand on (bottom of the pet sprites), matching
    GamePet.begin_position — pet.y + PET_HEIGHT."""
    scale = runtime_globals.UI_SCALE
    if constants.MAX_PETS > 2:
        return int(174 * scale)
    return int(190 * scale - 5)


def _poop_sprite_size(poop):
    """(width, height) of a poop's current sprite, scaled to the active res."""
    key = "JumboPoop1" if getattr(poop, 'jumbo', False) else "Poop1"
    sprites = getattr(runtime_globals, 'misc_sprites', None) or {}
    sprite = sprites.get(key)
    if sprite:
        return sprite.get_width(), sprite.get_height()
    est = int(24 * runtime_globals.UI_SCALE)
    return est, est


def align_poops_to_ground(old_w=None):
    """Seat every poop on the pets' ground plane for the current resolution.

    A poop's bottom edge is placed on the same line as the pets' feet so they
    share a plane (``pet.y + pet_height == poop.y + poop_height``).  The
    horizontal position is scaled from ``old_w`` (when given) and clamped to
    the visible area; the vertical position is recomputed, not scaled, so it
    is always correct regardless of the resolution the poop was created at.
    """
    poops = getattr(game_globals, 'poop_list', None) or []
    if not poops:
        return
    sw = runtime_globals.SCREEN_WIDTH
    ground = _ground_baseline_y()
    ratio = (sw / old_w) if (old_w and old_w != sw) else 1.0
    for poop in poops:
        pw, ph = _poop_sprite_size(poop)
        # Bottom of the poop aligns with the bottom of the pets.
        poop.y = int(ground - ph)
        if ratio != 1.0:
            poop.x = int(poop.x * ratio)
        poop.x = max(0, min(int(poop.x), max(0, sw - pw)))
        if hasattr(poop, 'dirty'):
            poop.dirty = True


def fix_positions_for_current_resolution():
    """Re-place pets and poops so they're consistent with the current render
    resolution after loading a save.

    Pets are recomputed from scratch (their resting Y depends on the current
    scale); poops store absolute pixels, so they're scaled from the resolution
    the save was written at (``runtime_globals.save_render_resolution``) to the
    current one.  Works on every platform — call it once the display is
    finalized (e.g. from the boot scene before entering the game).
    """
    old = getattr(runtime_globals, 'save_render_resolution', None)
    if not old:
        old = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT)
    reposition_for_resolution(old[0], old[1])


#: Outline pictures per sprite frame and colour: tracing a mask every frame
#: cost the Pi Zero 2W a few ms, and so did drawing its lines (a thick polyline
#: of every edge pixel). The frame itself is kept with its picture, so an id is
#: never reused for another surface while cached.
_OUTLINE_CACHE = {}
_OUTLINE_CACHE_SIZE = 64
#: How far the 2 px line reaches outside the frame
_OUTLINE_MARGIN = 2


def draw_pet_outline(surface, frame, x, y, color=(255, 255, 0)):
    """
    Draws an outline around a pet sprite frame.
    """
    import pygame
    from utils.pygame_utils import rle_accelerate
    key = (id(frame), frame.get_size(), tuple(color))
    cached = _OUTLINE_CACHE.get(key)
    if cached is None or cached[0] is not frame:
        if len(_OUTLINE_CACHE) >= _OUTLINE_CACHE_SIZE:
            _OUTLINE_CACHE.pop(next(iter(_OUTLINE_CACHE)))
        points = pygame.mask.from_surface(frame).outline()
        picture = None
        if len(points) >= 2:
            margin = _OUTLINE_MARGIN
            picture = pygame.Surface((frame.get_width() + 2 * margin, frame.get_height() + 2 * margin),
                                     pygame.SRCALPHA)
            pygame.draw.lines(picture, color, True, [(px + margin, py + margin) for px, py in points], 2)
            rle_accelerate(picture)
        cached = (frame, picture)
        _OUTLINE_CACHE[key] = cached
    if cached[1] is not None:
        surface.blit(cached[1], (x - _OUTLINE_MARGIN, y - _OUTLINE_MARGIN))