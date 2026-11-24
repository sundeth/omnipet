"""
Xros / Temporary evolution utilities
====================================

Temporary evolutions ("temporary-evolution" in monster.json) are battle-only
transformations (Mode Change / Xros).  The pet transforms when its
requirements are met, keeps the form for the whole battle (including all
sequential rounds) and reverts when the battle ends.

Requirements checked at selection time:
    strength  — [min, max] range on the pet's strength stat (999999 = no cap)
    unlock    — a module unlock name the player must have obtained
    friend    — pet names that must be the module's Friends; a raisable
                Digimon of the module (not availability Friend or
                Unobtainable) also counts once it is in the player's digidex
                for the module, any version (owner, 2026-11-24: DMXW's
                OmniShoutmon, ZeigGreymon and Shoutmon, "considered when they
                register to the digidex")
    friend_count — [min, max] Friends on the module's list (DMXW's Shoutmon X7:
                Superior Mode, "only available when there are 13 or more
                Digimon in the Friend list"; 999999 = no cap)
    battle_area — [min, max] the area the battle is fought in: an adventure
                area of the pet's own module, 0 for any other battle (events,
                special encounters, Versus, DCom). DMXW's Arresterdramon:
                Superior Mode [0, 19] ("not available during World 20"), its
                Brave Snatcher [20, 20] ("only available during World 20")
    xros_cost — DP the form costs (default 0, free): offered only to a pet
                holding that much, and spent when the form is taken
                (DMXW's DigiXros, humulos "Required DP: 1" to "7")
    megahit   — battle-time condition; does NOT gate the pre-battle selection

While transformed the pet uses the target form's sprites and power, plus its
attack / hp when the target defines non-default (non-zero) values.
"""

import os
import pygame

from core import runtime_globals
from utils import ailments
from utils.asset_utils import image_load, resolve_path
from utils.data_compat import availability as read_availability
from utils.module_utils import get_module
from utils.utils_unlocks import is_unlocked


# =====================================================================
# Requirement checks
# =====================================================================

def _strength_ok(evo, pet) -> bool:
    rng = evo.get("strength")
    if not rng:
        return True
    lo = rng[0] if len(rng) > 0 else -1
    hi = rng[1] if len(rng) > 1 else 999999
    value = getattr(pet, "strength", 0) or 0
    if lo not in (-1, None) and value < lo:
        return False
    if hi not in (-1, None) and hi != 999999 and value > hi:
        return False
    return True


def _unlock_ok(evo, pet) -> bool:
    name = evo.get("unlock")
    if not name:
        return True
    try:
        return is_unlocked(pet.module, None, name)
    except Exception:
        return False


def get_module_friends(module_name):
    """The player's Friend list for a module (pets met by battling
    Friend-flagged enemies).  Stored in the save file."""
    from core import game_globals
    friends = getattr(game_globals, "friends", None) or {}
    return friends.get(module_name, [])


def register_friend(module_name, friend_name) -> bool:
    """Record a Friend as met: digidex entry + the module's Friend list.

    Called only when the player WINS the Friend encounter — losing leaves the
    Friend unregistered so it stays in the pool for another attempt.
    Returns True when this was a new Friend.
    """
    from core import game_globals
    if not hasattr(game_globals, "friends") or game_globals.friends is None:
        game_globals.friends = {}
    module_list = game_globals.friends.setdefault(module_name, [])
    if friend_name in module_list:
        return False

    module_list.append(friend_name)
    runtime_globals.game_console.log(f"[Friend] {friend_name} registered ({module_name})")

    # The Friend also belongs in the digidex, under its own roster version
    # (a recruited raisable Digimon is discovered by raising it, as before).
    module = get_module(module_name)
    entry = _find_friend_monster(module, friend_name)
    if entry:
        try:
            from models.game_digidex import register_digidex_entry
            register_digidex_entry(friend_name, module_name, entry.get("version", 1))
        except Exception as exc:
            runtime_globals.game_console.log(f"[Friend] digidex add failed: {exc}")
    try:
        runtime_globals.game_message.add_slide(
            f"{friend_name} became a friend!", (255, 255, 0))
    except Exception:
        pass
    return True


def _find_friend_monster(module, name):
    """The monster.json record for a Friend, or None."""
    if not module or not name:
        return None
    for entry in module.get_all_monsters():
        if entry.get("name") == name and read_availability(entry) == "Friend":
            return entry
    return None


def friend_record(module, name):
    """The monster.json record a Friend stands for: an availability
    "Friend" record, or the raisable Digimon a ``friend`` enemy recruits
    (Digimon World's recruits, `GameModule.get_recruit_friends`). None for
    neither."""
    entry = _find_friend_monster(module, name)
    if entry is not None or not module or not name:
        return entry
    recruits = getattr(module, "get_recruit_friends", None)
    if recruits is not None and name in recruits():
        return next((m for m in module.get_all_monsters() if m.get("name") == name), None)
    return None


def friend_monster(module, name):
    """The record that shows a Friend: its Friend record, else any monster
    of that name (a Friend made from an Unobtainable or raisable Digimon)."""
    entry = friend_record(module, name)
    if entry is not None or not module or not name:
        return entry
    return next((m for m in module.get_all_monsters() if m.get("name") == name), None)


def friends_won(module, enemy, rng=None):
    """The Friends beating *enemy* makes, or None when it is no Friend
    encounter at all.

    Its round pet's ``friends`` when it names some; else the enemy itself
    when it is a Friend (availability "Friend"), or friend-marked (a
    Digimon World recruit, or an Unobtainable one such as DMXW's Deadly
    Axemon). A raisable Digimon joins only from its own friend-marked
    encounter. ``friend_chance`` is rolled once for them all: a miss is []
    (the encounter can come again)."""
    import random as _random
    named = [n for n in (getattr(enemy, "friends", None) or []) if n]
    name = getattr(enemy, "name", None)
    marked = bool(getattr(enemy, "friend", False))
    if named:
        names = named
    elif not name:
        return None
    elif friend_record(module, name) is not None:
        if not marked and name in module.get_recruit_friends():
            return None
        names = [name]
    elif marked and any(m.get("name") == name for m in module.get_all_monsters()):
        names = [name]
    else:
        return None
    chance = getattr(enemy, "friend_chance", 100)
    chance = 100 if chance is None else int(chance)
    if chance < 100 and (rng or _random).random() * 100 >= chance:
        runtime_globals.game_console.log(f"[Friend] {name} won, no Friend joined ({chance}%)")
        return []
    return names


def get_pet_friend_names(pet) -> list:
    """Every Friend named across this pet's DigiXros forms, without repeats.

    A pet can only ever unlock the Friends its own forms ask for, which is
    what keeps one pet from opening another's roster.
    """
    names = []
    for evo in (getattr(pet, "temp_evolve", None) or []):
        for name in (evo.get("friend") or []):
            if name not in names:
                names.append(name)
    return names


def pet_has_xros_friends(pet) -> bool:
    """Whether this pet has a DigiXros form that asks for Friends at all."""
    return bool(get_pet_friend_names(pet))


# =====================================================================
# Friend Event Battles
#
# Clearing an adventure area with a pet that has DigiXros forms promises that
# pet an encounter with one of ITS OWN missing Friends, a few minutes later.
# Separate from the hourly XAI events: this one is earned, not rolled.
# =====================================================================

def promise_friend_event(module_name, pets, minutes=None) -> bool:
    """Queue a Friend encounter *minutes* from now (default 1-5). True when
    one was set. A module's events.json asks for it: a Friend-battle event
    with ``delay_minutes`` (DMXW: after every area clear; utils.event_utils).

    Only pets of the module count, and only those with a DigiXros form that
    asks for Friends. One of them is picked at random and owns the promise;
    a later one overrides an earlier one.
    """
    from core import game_globals

    candidates = [p for p in (pets or [])
                  if getattr(p, "module", None) == module_name
                  and pet_has_xros_friends(p)]
    if not candidates:
        return False

    import random as _random
    pet = _random.choice(candidates)
    game_globals.friend_event_pending = {
        "pet": pet.name,
        "module": module_name,
        "minutes": max(1, int(minutes)) if minutes else _random.randint(1, 5),
    }
    runtime_globals.game_console.log(
        f"[Friend] {pet.name} ({module_name}) owes a Friend encounter in "
        f"{game_globals.friend_event_pending['minutes']} min")
    return True


def tick_friend_event():
    """Count the promise down one minute; returns a GameEvent when it fires.

    Returns None while the timer is still running, and also when the promise
    can no longer be kept — the pet left the party, died, fell asleep or sick,
    cannot pay the battle cost, or has already met every Friend it needs. In
    those cases the promise is dropped rather than held forever.
    """
    from core import game_globals

    pending = getattr(game_globals, "friend_event_pending", None)
    if not isinstance(pending, dict):
        return None

    pending["minutes"] = pending.get("minutes", 0) - 1
    if pending["minutes"] > 0:
        return None

    game_globals.friend_event_pending = None
    return _build_friend_event(pending.get("module"), pending.get("pet"))


def _build_friend_event(module_name, pet_name):
    """The encounter the promise resolves to, or None if it cannot be kept."""
    from core import game_globals
    from models.game_event import GameEvent, EventType
    import random as _random

    pet = next((p for p in game_globals.pet_list
                if p.name == pet_name and p.module == module_name), None)
    if pet is None:
        runtime_globals.game_console.log(f"[Friend] {pet_name} left the party; promise dropped")
        return None
    if pet.state in ("dead", "nap") or ailments.ailing(pet):
        runtime_globals.game_console.log(f"[Friend] {pet_name} is in no shape to battle; promise dropped")
        return None
    if not pet.can_battle():
        runtime_globals.game_console.log(
            f"[Friend] {pet_name} cannot battle ({pet.battle_block_reason()}); promise dropped")
        return None

    wanted = [n for n in get_pet_friend_names(pet)
              if n not in get_module_friends(module_name)]
    if not wanted:
        runtime_globals.game_console.log(f"[Friend] {pet_name} has met every Friend it needs")
        return None

    module = get_module(module_name)
    # Only a Friend with an encounter to fight can be offered.
    playable = [(n, enc) for n, enc in
                ((n, find_friend_encounter(module, n)) for n in wanted) if enc]
    if not playable:
        runtime_globals.game_console.log(
            f"[Friend] none of {pet_name}'s missing Friends has an encounter")
        return None

    name, enc = _random.choice(playable)
    runtime_globals.game_console.log(
        f"[Friend] {pet_name} meets {name} at area {enc['area']} round {enc['round']}")
    return GameEvent(
        event_id=f"friend:{module_name}:{name}", name=name,
        module=module_name, global_event=False,
        event_type=EventType.ENEMY_BATTLE, chance_percent=100,
        area=enc["area"], round_num=enc["round"], journey=enc.get("journey", ""),
    )


def find_friend_encounter(module, name):
    """The round that awards ``name``, as {name, area, round, journey}."""
    if not module or not name:
        return None
    for enc in module.get_friend_encounters():
        if enc.get("name") == name:
            return enc
    return None


def raised_names(module_name) -> set:
    """The module's raisable Digimon (not availability Friend or
    Unobtainable) in the player's digidex, by name: a DigiXros Friend
    requirement naming one is met by raising it once. Empty for a module
    that is not loaded (get_module raises for it)."""
    try:
        module = get_module(module_name)
    except KeyError:
        return set()
    if module is None:
        return set()
    from models.game_digidex import known_pet_keys
    known = {name for name, mod, _version in known_pet_keys() if mod == module_name}
    return {m.get("name") for m in module.get_all_monsters()
            if m.get("name") in known and read_availability(m) not in ("Friend", "Unobtainable")}


def grantable_friends(module) -> set:
    """Every Friend some battle of *module* can make (`friends_won` on each
    round pet of each journey, a 0% one left out): "obtain every friend"
    (the unlock `every_friend`) counts these."""
    names = set()
    for journey in getattr(module, "journeys", None) or []:
        for area in journey.areas:
            for rnd in area.rounds:
                for rp in rnd.pets:
                    if rp.friend_chance == 0:
                        continue
                    names.update(friends_won(module, rp, _ALWAYS) or [])
    return names


class _Always:
    """A roll that always hits."""
    @staticmethod
    def random():
        return 0.0


_ALWAYS = _Always()


def _friends_ok(evo, pet) -> bool:
    friends = evo.get("friend") or []
    count = evo.get("friend_count")
    if not friends and not count:
        return True
    module_friends = get_module_friends(pet.module)
    if count:
        lo, hi = _range(count)
        if not lo <= len(module_friends) <= hi:
            return False
    missing = [f for f in friends if f not in module_friends]
    return not missing or set(missing) <= raised_names(pet.module)


def _range(rng, low=0):
    """(lo, hi) of a [min, max] criterion; -1 or None is open on that side."""
    lo = rng[0] if len(rng) > 0 and rng[0] not in (-1, None) else low
    hi = rng[1] if len(rng) > 1 and rng[1] not in (-1, None) else 999999
    return lo, hi


def _area_ok(evo, area) -> bool:
    """The battle is fought in the form's `battle_area`. ``area`` is the
    adventure area of the pet's own module, 0 for any other battle."""
    rng = evo.get("battle_area")
    if not rng:
        return True
    lo, hi = _range(rng)
    return lo <= (area or 0) <= hi


def xros_cost(evo) -> int:
    """DP the form costs to take (`xros_cost`; 0 = free)."""
    try:
        return max(0, int(evo.get("xros_cost") or 0))
    except (TypeError, ValueError):
        return 0


def _cost_ok(evo, pet) -> bool:
    """The pet holds the form's DP (humulos, DMXW: "Required DP")."""
    cost = xros_cost(evo)
    return cost <= 0 or (getattr(pet, "dp", 0) or 0) >= cost


def pay_xros_cost(pet, evo) -> int:
    """Spend the form's DP on the pet itself; returns what was spent.

    DMXW's DP "is required for using a DigiXros" and comes back by sleeping
    four hours or with Protein (humulos manual), so taking the form uses it.
    """
    cost = xros_cost(evo)
    if cost <= 0:
        return 0
    real = getattr(pet, "pet", pet)       # never an XrosPet's own copy
    real.dp = max(0, (getattr(real, "dp", 0) or 0) - cost)
    runtime_globals.game_console.log(
        f"[Xros] {real.name} spent {cost} DP on {evo.get('to')} ({real.dp} left)")
    return cost


def get_available_temp_evolutions(pet, area=0):
    """Return the pet's temporary evolutions whose requirements are met now.

    ``area`` is the battle's adventure area in the pet's own module, 0 for
    any other battle (a connection, an event): see `battle_area`.
    """
    result = []
    for evo in (getattr(pet, "temp_evolve", None) or []):
        if not evo.get("to"):
            continue
        if _strength_ok(evo, pet) and _unlock_ok(evo, pet) and _friends_ok(evo, pet) \
                and _area_ok(evo, area) and _cost_ok(evo, pet):
            result.append(evo)
    return result


# =====================================================================
# The battle-only evolved form
# =====================================================================

class XrosPet:
    """A battle-only stand-in for a pet in a temporary evolution.

    The party pet is NEVER modified. This object carries only the stats the
    evolved form changes and forwards everything else — care values, state,
    position, and every method that records a battle result — straight to the
    real pet. So the outcome of the fight lands on the pet as usual, while the
    form itself lives and dies with this object.

    That is the whole point: the previous version swapped the fields on the
    pet itself and kept a backup to undo later. Pets are pickled whole, so
    closing the game mid-battle saved the evolved stats — and the pet was
    stuck in that form for good. Nothing here can outlive the battle, because
    nothing here is ever written to the pet.
    """

    #: What the evolved form owns. Everything else belongs to the real pet.
    _OWN = frozenset((
        "pet", "evo", "name", "power", "attack", "hp",
        "atk_main", "atk_alt", "atk_alt_2", "sprite_format",
    ))

    def __init__(self, pet, evo, data):
        set_ = object.__setattr__
        set_(self, "pet", pet)
        set_(self, "evo", dict(evo))
        set_(self, "name", data.get("name") or pet.name)
        set_(self, "sprite_format", getattr(pet, "sprite_format", None))
        # A zero in the target's record means "unchanged", the same rule the
        # in-place version used.
        for field in ("power", "attack", "hp"):
            set_(self, field, data.get(field) or getattr(pet, field, 0))
        if data.get("atk_main"):
            set_(self, "atk_main", data["atk_main"])
            set_(self, "atk_alt", data.get("atk_alt") or data["atk_main"])
            set_(self, "atk_alt_2", data.get("atk_alt_2", 0))
        else:
            for field in ("atk_main", "atk_alt", "atk_alt_2"):
                set_(self, field, getattr(pet, field, 0))
        self.load_sprite()

    # -- delegation ----------------------------------------------------

    def __getattr__(self, item):
        # Only reached for attributes this object does not own.
        try:
            pet = object.__getattribute__(self, "pet")
        except AttributeError:
            raise AttributeError(item) from None
        return getattr(pet, item)

    def __setattr__(self, key, value):
        if key in self._OWN:
            object.__setattr__(self, key, value)
        else:
            # Battle results (win counts, DP, sickness, state...) belong to the
            # pet and are written straight through to it.
            setattr(self.pet, key, value)

    def __repr__(self):
        return f"<XrosPet {self.name} over {self.pet.name}>"

    # -- the few things that must see the EVOLVED stats ----------------

    def get_power(self, bonus=0):
        # GamePet's own rules, run against this object: `self.power` resolves
        # here while stage / traited / strength come from the real pet.
        from models.game_pet import GamePet
        return GamePet.get_power(self, bonus)

    def get_hp(self):
        from models.game_pet import GamePet
        return GamePet.get_hp(self)

    def get_sprite(self, index):
        return runtime_globals.pet_sprites[self][index]

    def draw(self, surface):
        from models.game_pet import GamePet
        return GamePet.draw(self, surface)

    def load_sprite(self):
        """Load the evolved form's sprites under THIS object's key.

        Deliberately not GamePet.load_sprite: that one also restores a
        Burpmon sprite and stamps sprite_format, and both would land on the
        real pet through the delegation.
        """
        from utils.sprite_utils import (convert_sprites_to_list,
                                        load_pet_sprites_resolved)
        module_obj = get_module(self.pet.module)
        if not module_obj:
            return
        sprites, resolved = load_pet_sprites_resolved(
            self.name,
            module_obj.folder_path,
            getattr(module_obj, "name_format", "$_dmc"),
            size=(runtime_globals.PET_WIDTH, runtime_globals.PET_HEIGHT),
            primary_sprite_format=getattr(module_obj, "primary_sprite_format", "Color"),
            secondary_sprite_format=getattr(module_obj, "secondary_sprite_format", "HD"),
            pixel_perfect=True,
        )
        if resolved:
            object.__setattr__(self, "sprite_format", resolved)
        sprite_list = convert_sprites_to_list(sprites)
        if not sprite_list or all(s is None for s in sprite_list):
            # Fall back to the pet's own sprites rather than drawing nothing.
            sprite_list = runtime_globals.pet_sprites.get(self.pet) or []
        runtime_globals.pet_sprites[self] = list(sprite_list)

    def release(self):
        """Drop this form's sprites; the pet was never touched."""
        runtime_globals.pet_sprites.pop(self, None)


def make_xros_pet(pet, evo):
    """Build the battle-only evolved form for *pet*, or None if unavailable.

    Taking the form spends its DP (`xros_cost`) and records it (record_form).
    """
    module = get_module(pet.module)
    data = module.get_monster(evo.get("to"), pet.version) if module else None
    if not data:
        runtime_globals.game_console.log(
            f"[Xros] Target '{evo.get('to')}' not found in {pet.module}")
        return None
    form = XrosPet(pet, evo, data)
    runtime_globals.game_console.log(
        f"[Xros] {pet.name} fights as {form.name} ({evo.get('type')})")
    pay_xros_cost(pet, evo)
    record_form(module, form.name, pet.version)
    return form


def record_form(module, name, version):
    """A temporary evolution reached counts as reaching the form (owner,
    2026-10-21: "any temporary evolution should unlock itself in the
    library"): the Library (Digidex) records it, and the module's evolution
    unlocks that name it are earned, as an evolution into it earns them
    (GamePet._apply_evolution). The Xros Wars Color's Album entries are
    these: Shoutmon X5B opens OmniShoutmon, MetalGreymon (2010) ZeigGreymon,
    Shoutmon X7 the King Version and Gumdramon."""
    from models.game_digidex import register_digidex_entry
    from utils.utils_unlocks import check_digidex_unlocks, unlock_item
    register_digidex_entry(name, module.name, version)
    for unlock in getattr(module, "unlocks", None) or []:
        if unlock.get("type") == "evolution" and name in (unlock.get("to") or []):
            unlock_item(module.name, "evolution", unlock["name"])
    check_digidex_unlocks(module.name)


# =====================================================================
# Asset loading for the xros animation
# =====================================================================

def _scale_to_fit(surface, max_w, max_h):
    w, h = surface.get_size()
    if w <= 0 or h <= 0:
        return surface
    scale = min(max_w / w, max_h / h)
    if scale == 1:
        return surface
    return pygame.transform.scale(surface, (max(1, int(w * scale)), max(1, int(h * scale))))


def load_xros_background(module, bg_name, cell_size):
    """Background image from the module's backgrounds folder, scaled to the cell."""
    if not module or not bg_name:
        return None
    for ext in (".png", ".jpg", ".jpeg", ".bmp"):
        path = os.path.join(module.folder_path, "backgrounds", bg_name + ext)
        try:
            if os.path.exists(resolve_path(path)):
                img = image_load(path).convert()
                return pygame.transform.scale(img, cell_size)
        except Exception as exc:
            runtime_globals.game_console.log(f"[Xros] bg load failed {path}: {exc}")
    return None


def load_xros_animation_frames(module, anim_name, sprite_size, fit_width=None):
    """The 5 animation frames ("name_1".."name_5").

    With ``fit_width`` the frames are scaled to exactly that width, keeping
    their aspect ratio — the X sweep is meant to span the screen, and is
    allowed to fall short of the top and bottom. Otherwise they are fitted
    inside a sprite_size box as before.
    """
    frames = []
    if not module or not anim_name:
        return frames
    for i in range(1, 6):
        path = os.path.join(module.folder_path, "animations", f"{anim_name}_{i}.png")
        try:
            if os.path.exists(resolve_path(path)):
                img = image_load(path).convert_alpha()
                if fit_width:
                    w, h = img.get_size()
                    if w > 0:
                        img = pygame.transform.scale(
                            img, (int(fit_width), max(1, int(h * fit_width / w))))
                    frames.append(img)
                else:
                    frames.append(_scale_to_fit(img, sprite_size, sprite_size))
        except Exception as exc:
            runtime_globals.game_console.log(f"[Xros] anim load failed {path}: {exc}")
    return frames


def load_form_sprite(module, pet_name, frame_id, sprite_size):
    """One frame of a monster's sprite set, scaled to sprite_size (or None)."""
    if not module or not pet_name:
        return None
    try:
        from utils.sprite_utils import load_pet_sprites
        sprites = load_pet_sprites(
            pet_name,
            module.folder_path,
            getattr(module, 'name_format', '$_dmc'),
            size=(sprite_size, sprite_size),
            primary_sprite_format=getattr(module, 'primary_sprite_format', 'Color'),
            secondary_sprite_format=getattr(module, 'secondary_sprite_format', 'HD'),
        )
        if sprites:
            return sprites.get(frame_id) or next(iter(sprites.values()), None)
    except Exception as exc:
        runtime_globals.game_console.log(f"[Xros] sprite load failed {pet_name}: {exc}")
    return None
