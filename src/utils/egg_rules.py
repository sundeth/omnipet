"""
The egg screen's rules (scenes.scene_eggselection, ui.components.egg_board):
which modules and eggs a player may hatch from (Progress Mode: the modules
owned; Unobtainable eggs held back; special eggs by their unlock or a G-Cell
Fragment), the devices with their art, a module's progress figures, a
device's picture over its screen, and the hatch itself (``select_egg``: the
pet with its device's device_version, the Digidex, traited and G-Cell eggs,
the first pet's background, the egg's unlocks and plates, then the main
screen). No screen of its own.

What a device offers is its devices.json `eggs`: stage-0 eggs, or a form it
gives at once (``starting_forms``): a device with no egg names its first
Digimon there (the Mini Xros Wars: its starter is there as soon as the clock
is set; owner, 2026-12-22: "this module is supposed to NOT have eggs, it
should go straight to the first digimon"). Choosing one makes that form,
with no hatch.
"""
import os

import pygame

from core import runtime_globals, game_globals
from models.game_digidex import known_pet_keys, register_digidex_entry
from models.game_pet import GamePet
from utils import care_rules
from utils.asset_utils import image_load
from utils.data_compat import availability as read_availability
from utils.module_utils import get_module
from utils.pet_utils import distribute_pets_evenly
from utils.scene_utils import change_scene
from utils.utils_unlocks import get_unlocked_backgrounds, is_unlocked, unlock_item


def _version(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def starting_forms(module):
    """What *module* may start a pet as: its eggs (stage 0), then the
    hatched forms its devices.json names among a device's `eggs` (a device
    with no egg gives that form at once). Each record carries its `module`,
    as ``get_monsters_by_stage`` gives them."""
    forms = list(module.get_monsters_by_stage(0))
    named = {(r.get("name"), _version(r.get("version")))
             for d in getattr(module, "devices", None) or [] if isinstance(d, dict)
             for r in d.get("eggs") or [] if isinstance(r, dict) and r.get("name")}
    seen = {(m.get("name"), _version(m.get("version"))) for m in forms}
    every = getattr(module, "get_all_monsters", None)
    if named - seen and callable(every):
        for record in every():
            key = (record.get("name"), _version(record.get("version")))
            if record.get("stage") and key in named and key not in seen:
                seen.add(key)
                forms.append(dict(record, module=module.name))
    return forms


def is_egg(record) -> bool:
    """Whether a starting form (``starting_forms``) is an egg that hatches,
    not a form given at once."""
    return not (record or {}).get("stage")


class EggRules:
    """The egg screen's rules: the module lists, the eggs a player may
    hatch, the devices, the progress figures and the hatch (select_egg)."""

    def __init__(self):
        self.selected_device = None
        self.available_modules = []
        self.module_stats_cache = {}  # Cache for calculated percentages
        self.is_first_pet = len(game_globals.pet_list) == 0

    def _has_modules_for_category(self, category: str, exclude_tutorial: bool = False) -> bool:
        """Check if there are any modules with eggs available for the given category.

        ``exclude_tutorial`` ignores the bundled tutorial module — used for the
        "Recommended" flag, which should reflect a real module the player owns
        (Progress Mode) or has installed (Free Mode), not the tutorial.
        """
        for module_name, module in runtime_globals.game_modules.items():
            module_category = getattr(module, 'category', 'Custom')

            if exclude_tutorial and module_name.lower() == 'tutorial':
                continue

            # In Progress Mode, skip modules the player doesn't own
            if game_globals.is_progress_mode():
                if module_name.lower() != 'tutorial' and not game_globals.purchases.owns_module_name(module_name):
                    continue
            
            # Flexible category matching - case insensitive and handle plurals
            if (module_category.lower() == category.lower() or 
                (category.lower() == 'classic' and module_category.lower() in ['classic', 'classics']) or
                (category.lower() == 'modern' and module_category.lower() in ['modern', 'moderns']) or
                (category.lower() == 'conversions' and module_category.lower() in ['conversion', 'conversions']) or
                (category.lower() == 'custom' and module_category.lower() in ['custom', 'customs', 'other', ''])):
                
                # Check if module has anything to start from (eggs, or a
                # device's first Digimon)
                eggs = starting_forms(module)
                if eggs:
                    return True
        return False

    def _has_any_modules_with_eggs(self) -> bool:
        """Check if there are any installed modules that have selectable eggs.

        This is purely a scene-usability check (does the scene have anything
        to show at all?).  Ownership filtering for Progress Mode is handled
        separately in ``load_available_modules`` and in the ``__init__``
        routing logic (which shows a shop-redirect error when no owned modules
        are installed).
        """
        for module_name, module in runtime_globals.game_modules.items():
            # Skip the Tutorial module — it is not a real playable module
            if module_name.lower() == "tutorial":
                continue
            eggs = starting_forms(module)
            if eggs:
                return True
        return False

    def load_available_modules(self, category):
        """Load available modules based on the selected category."""
        self.available_modules = []
        
        # Get all modules from runtime globals
        for module_name, module in runtime_globals.game_modules.items():
            # In Progress Mode, skip modules the player doesn't own (Tutorial always allowed)
            if game_globals.is_progress_mode():
                if module_name.lower() != 'tutorial' and not game_globals.purchases.owns_module_name(module_name):
                    continue
            
            # Filter modules by category
            module_category = getattr(module, 'category', 'Custom')  # Default to Custom if no category
            
            # Flexible category matching - case insensitive and handle plurals
            if (module_category.lower() == category.lower() or 
                (category.lower() == 'classic' and module_category.lower() in ['classic', 'classics']) or
                (category.lower() == 'modern' and module_category.lower() in ['modern', 'moderns']) or
                (category.lower() == 'conversions' and module_category.lower() in ['conversion', 'conversions']) or
                (category.lower() == 'custom' and module_category.lower() in ['custom', 'customs', 'other', ''])):
                
                eggs = starting_forms(module)
                if eggs:  # Only include modules that have eggs
                    self.available_modules.append(module_name)
        
        # Clear stats cache when loading new modules for a category
        self.module_stats_cache = {}
        
        # Calculate stats for all modules in this category
        for module_name in self.available_modules:
            self.module_stats_cache[module_name] = self.calculate_module_stats(module_name)
        
        # If no modules found in category, show all modules as fallback --
        # the ones the player may use: in Progress Mode only those owned (it
        # listed every installed module, the Tutorial included).
        if not self.available_modules:
            runtime_globals.game_console.log(f"[SceneEggSelection] No modules found for category '{category}', showing all modules as fallback")
            for module_name, module in runtime_globals.game_modules.items():
                if module_name.lower() == 'tutorial':
                    continue
                if game_globals.is_progress_mode() and not game_globals.purchases.owns_module_name(module_name):
                    continue
                eggs = starting_forms(module)
                if eggs:  # Only include modules that have eggs
                    self.available_modules.append(module_name)
                    self.module_stats_cache[module_name] = self.calculate_module_stats(module_name)

        runtime_globals.game_console.log(f"[SceneEggSelection] Loaded {len(self.available_modules)} modules for category '{category}'")

    def calculate_module_stats(self, module_name):
        """Calculate statistics for a module (with caching)."""
        module = get_module(module_name)
        stats = {}
        
        # Calculate Digidex percentage
        all_monsters = module.get_all_monsters()
        total_monsters = len(all_monsters)
        known_keys = known_pet_keys()          # one read, not one per monster
        known_monsters = sum(1 for m in all_monsters
                             if (m["name"], module.name, m["version"]) in known_keys)
        
        stats['digidex_percentage'] = (known_monsters / total_monsters * 100) if total_monsters > 0 else 0
        
        # Calculate Backgrounds percentage
        module_backgrounds = getattr(module, 'backgrounds', [])
        total_backgrounds = len(module_backgrounds)
        unlocked_backgrounds = get_unlocked_backgrounds(module.name, module_backgrounds)
        unlocked_background_count = len(unlocked_backgrounds)
        
        stats['backgrounds_percentage'] = (unlocked_background_count / total_backgrounds * 100) if total_backgrounds > 0 else 0
        
        # Calculate Secrets percentage
        module_unlocks = getattr(module, 'unlocks', [])
        secret_unlocks = [u for u in module_unlocks if u.get('type') not in ['adventure', 'egg', 'evolution', 'digidex']]
        total_secrets = len(secret_unlocks)
        unlocked_secrets = 0
        
        # Check unlocked secrets in game_globals
        module_unlocks_data = game_globals.unlocks.get(module.name, [])
        for secret in secret_unlocks:
            secret_name = secret.get('name', '')
            if any(u.get('name') == secret_name and u.get('type') != 'background' for u in module_unlocks_data):
                unlocked_secrets += 1
        
        stats['secrets_percentage'] = (unlocked_secrets / total_secrets * 100) if total_secrets > 0 else 0
        
        # Calculate Adventure Mode percentage
        journeys = module.adventure_journeys() if hasattr(module, 'adventure_journeys') else []
        if journeys:
            # The areas cleared over every adventure journey's areas (the
            # current area's place in its journey; rounds are ignored)
            try:
                from utils import journey_progress
                completed_areas = total_areas = 0
                for journey in journeys:
                    numbers = journey.area_numbers()
                    current_area = journey_progress.position(journey)[0]
                    completed_areas += numbers.index(current_area) if current_area in numbers else 0
                    total_areas += len(numbers)
                adventure_percentage = (min(completed_areas / total_areas * 100, 100.0)
                                        if total_areas > 0 else 0.0)

            except Exception as e:
                runtime_globals.game_console.log(f"[SceneEggSelection] Error calculating adventure progress for {module_name}: {e}")
                adventure_percentage = 0.0
        else:
            adventure_percentage = None        # no adventure: the page shows no figure
        
        stats['adventure_percentage'] = adventure_percentage
        
        runtime_globals.game_console.log(f"[SceneEggSelection] Stats for {module_name}: Digidex={stats['digidex_percentage']:.1f}%, Backgrounds={stats['backgrounds_percentage']:.1f}%, Secrets={stats['secrets_percentage']:.1f}%, Adventure={'none' if adventure_percentage is None else f'{adventure_percentage:.1f}%'}")
        return stats

    def _get_available_eggs(self, module):
        """Return the eggs (and a device's first Digimon, ``starting_forms``)
        the player may currently start a pet from in ``module``."""
        available_eggs = []
        for egg in starting_forms(module):
            # An Unobtainable egg is held back: DMM Ver.3, its data
            # incomplete (owner, 2026-10-15).
            if read_availability(egg) == "Unobtainable":
                continue
            if egg.get("special", False):
                special_key = egg.get("special_key", "")
                module_name = egg.get("module", module.name)
                # Offered once, for the next hatch: a G-Cell Fragment's egg,
                # and the one an Event leaves (the Twin's Azulongmon).
                if special_key in care_rules.ONE_TIME_EGG_KEYS:
                    fragment_key = f"{module_name}@{egg.get('version', 1)}"
                    if hasattr(game_globals, "gcell_fragments") and fragment_key in game_globals.gcell_fragments:
                        available_eggs.append(egg)
                    continue
                if special_key and not is_unlocked(module_name, None, special_key):
                    continue
            available_eggs.append(egg)
        return available_eggs

    def _get_device_eggs(self, module, device, available_eggs=None):
        """Return this device's configured eggs that are currently available."""
        if not isinstance(device, dict):
            return []
        references = device.get("eggs", [])
        if not isinstance(references, list):
            return []
        available_eggs = available_eggs if available_eggs is not None else self._get_available_eggs(module)
        matched = []
        for egg in available_eggs:
            for reference in references:
                if not isinstance(reference, dict):
                    continue
                if reference.get("name") != egg.get("name"):
                    continue
                try:
                    same_version = int(reference.get("version")) == int(egg.get("version"))
                except (TypeError, ValueError):
                    same_version = False
                if same_version:
                    matched.append(egg)
                    break
        return matched

    def _device_has_art(self, module, device):
        """A device is finished once it has a screen background, or a sprite
        meant to stand alone: VB, VBE and VH show the DIM card itself."""
        if str(device.get("background", "") or "").strip():
            return True
        sprite_name = str(device.get("sprite", "") or "").strip()
        if not sprite_name:
            return False
        if not sprite_name.lower().endswith(".png"):
            sprite_name += ".png"
        return os.path.exists(os.path.join(module.folder_path, "devices", sprite_name))

    def _get_selectable_devices(self, module):
        """Return devices that are complete and currently usable for hatching.

        A device with neither a screen background nor a sprite of its own is
        unfinished artwork, so it remains editor-only.  Egg matching is
        performed against the already filtered egg list, which also hides a
        device whose only eggs are special eggs that have not been unlocked yet.
        """
        available_eggs = self._get_available_eggs(module)
        return [
            device for device in getattr(module, "devices", [])
            if isinstance(device, dict)
            and self._device_has_art(module, device)
            and self._get_device_eggs(module, device, available_eggs)
        ]

    def _compose_device_sprite(self, module, device):
        """Build the low-resolution background + physical-device composition."""
        sprite_name = str(device.get("sprite", "") or "").strip()
        if not sprite_name:
            return None
        if not sprite_name.lower().endswith(".png"):
            sprite_name += ".png"
        sprite_path = os.path.join(module.folder_path, "devices", sprite_name)
        if not os.path.exists(sprite_path):
            return None
        try:
            device_sprite = image_load(sprite_path).convert_alpha()
            composed = pygame.Surface(device_sprite.get_size(), pygame.SRCALPHA)
            background_name = str(device.get("background", "") or "").strip()
            if background_name:
                background_data = next(
                    (background for background in getattr(module, "backgrounds", [])
                     if background.get("name") == background_name),
                    None)
                background_file = (
                    f"bg_{background_name}_day.png"
                    if background_data and background_data.get("day_night")
                    else f"bg_{background_name}.png"
                )
                background_path = os.path.join(module.folder_path, "backgrounds", background_file)
                if os.path.exists(background_path):
                    background = image_load(background_path).convert_alpha()
                    try:
                        scale = max(1, min(100, int(device.get("background_scale", 100))))
                    except (TypeError, ValueError):
                        scale = 100
                    if scale != 100:
                        size = (
                            max(1, background.get_width() * scale // 100),
                            max(1, background.get_height() * scale // 100),
                        )
                        background = pygame.transform.scale(background, size)
                    try:
                        background_x = int(device.get("background_x", 0))
                        background_y = int(device.get("background_y", 0))
                    except (TypeError, ValueError):
                        background_x = background_y = 0
                    composed.blit(background, (background_x, background_y))
            composed.blit(device_sprite, (0, 0))
            return composed
        except Exception as exc:
            runtime_globals.game_console.log(
                f"[SceneEggSelection] Failed to compose device {device.get('name', '')}: {exc}")
            return None

    def _first_background(self, module, egg):
        """The background a first pet starts on: its device's, else one its
        egg unlocks, else ver<version> (the older modules' naming; IC, PENGZ,
        DMXW and DW1 have no such background)."""
        names = [bg.get("name") for bg in getattr(module, "backgrounds", []) or []]
        device_bg = (self.selected_device or {}).get("background")
        if device_bg and device_bg in names:
            return device_bg
        unlocks = getattr(module, "unlocks", [])
        for unlock in unlocks if isinstance(unlocks, list) else []:
            if unlock.get("type") == "egg" and unlock.get("name") in names:
                required = unlock.get("version")
                if required is None or required == egg["version"]:
                    return unlock["name"]
        return f"ver{egg['version']}"

    def select_egg(self, selected_egg):
        """Create a new pet from the selected egg and add it to the game."""
        runtime_globals.game_console.log(f"[SceneEggSelection] Selected egg: {selected_egg['name']}")
        
        # Copy the monster data so the module cache remains untouched. The
        # gameplay version identifies evolutions/unlocks; device_version is a
        # separate hardware value selected by the physical device.
        pet_data = dict(selected_egg)
        if self.selected_device is not None:
            try:
                pet_data["device_version"] = int(self.selected_device.get("device_version"))
            except (TypeError, ValueError):
                pet_data["device_version"] = int(selected_egg.get("version", 0))

        # Create new pet from egg data
        pet = GamePet(pet_data)
        
        # Register in digidex
        register_digidex_entry(pet.name, pet.module, pet.version)
        
        # Handle traited eggs if applicable
        egg_key = f"{selected_egg['module']}@{selected_egg['version']}"
        if egg_key in game_globals.traited:
            pet.traited = True
            game_globals.traited.remove(egg_key)
            # An inherited Digitama (the iC) hatches its generation.
            generation = (getattr(game_globals, "generations", None) or {}).pop(egg_key, None)
            if generation:
                pet.set_generation(generation)
            
        # Handle G-Cell fragment eggs if applicable
        if selected_egg.get("special", False) and selected_egg.get("special_key") in care_rules.ONE_TIME_EGG_KEYS:
            fragment_key = f"{selected_egg['module']}@{selected_egg['version']}"
            if hasattr(game_globals, 'gcell_fragments') and fragment_key in game_globals.gcell_fragments:
                pet.gcell_fragment = selected_egg.get("special_key") == "gcell_fragment"
                game_globals.gcell_fragments.remove(fragment_key)
                runtime_globals.game_console.log(f"[SceneEggSelection] Used one-time egg {fragment_key} to hatch {pet.name}")
        
        # Add pet to the game
        game_globals.pet_list.append(pet)

        # Pet size depends on how many are in the party, so the whole row is
        # resized when one joins.
        from utils.pet_utils import refresh_pet_sizes
        refresh_pet_sizes()


        module = get_module(selected_egg["module"])

        # Set background if this is the first pet
        if not game_globals.game_background:
            game_globals.game_background = self._first_background(module, selected_egg)
            game_globals.background_module_name = selected_egg["module"]
        
        # Unlock egg-related items
        module_unlockables = getattr(module, 'unlocks', [])
        unlocks = module_unlockables if isinstance(module_unlockables, list) else []
        for unlock in unlocks:
            if unlock.get("type") == "egg":
                # No version, or an explicitly null one, means the unlock is
                # not tied to a particular egg - that is how a module marks
                # something as available from the start on every version.
                required = unlock.get("version")
                if required is None or required == selected_egg["version"]:
                    unlock_item(selected_egg["module"], "egg", unlock["name"])

        # The egg starts with its device's DigiSoul Plate charged into it
        # (an egg unlock whose card is a Soul Plate), every egg, not only
        # the first: the Baby I it hatches into always has a route.
        from utils.utils_unlocks import charge_egg_plates
        charge_egg_plates(selected_egg["module"], pet)
        
        # (Coin rewards for egg-related unlocks are granted by unlock_item
        # above when a new item is actually unlocked.)

        # Go to game scene
        change_scene("game")
        distribute_pets_evenly()
