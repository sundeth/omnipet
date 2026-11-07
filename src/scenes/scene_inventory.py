"""
Scene Inventory (UI rework 3.0) - the inventory rebuilt on scenes.base_scene.

The game's inventory (scene "feeding"), reworked 2026-11-07; the tutorial's
TutorialInventory (tutorial_scenes) is this scene with its inputs gated.

The layout (the owner's mockups in utilities/UIRework3.0/): the frame (title,
EXIT, the description bar); the item list (ItemList: filter tabs on its left,
every item's art at 48 px, a USE chip on the chosen row); the Digimon strip
along the bottom (PetSelector at 2x with the chosen item's hearts, leaving
Digimon out by hand, and its last cell the selection mode: ALL, ONLY those in
need, SEL by hand). Discarding is gone (owner, 2026-11-07).

Using an item: A on its row or its USE chip. The Digimon it goes to are the
ones the strip lights (the mode's and the hand selection's takers,
`_takers`): a plain food feeds them all; an item with a special effect goes
to one, asking which when several could take it (`_start_pick`). Rows nobody
can take now are dimmed and their USE too; an item with no use here (a battle
item) has no USE.
The filter and the item are remembered for the next visit (`_memory`).
"""

import pygame
import os

from scenes.base_scene import BaseScene
from ui.components.item_list import ItemList
from ui.components.pet_selector import PetSelector
from core import runtime_globals, game_globals
from core import pet_stats
from utils import ailments
from utils.module_utils import get_module
from utils.pet_utils import get_selected_pets
from utils.inventory_utils import get_inventory_value, remove_from_inventory, add_to_inventory, item_fits_pet
from utils import item_effects
from utils.asset_utils import image_load

#=====================================================================
# SceneInventory
#=====================================================================
class SceneInventory(BaseScene):
    """The inventory on the reworked frame."""

    THEME = "BLUE"
    TITLE = "INVENTORY"
    #: No BACK: the inventory has no inner menus (owner, 2026-11-07). B and
    #: EXIT leave; B also backs out of choosing a Digimon (handle_event).
    HAS_BACK = False

    #: The filter and the item shown when the inventory last closed (this
    #: session): {"filter": key, "item": item id}
    _memory = {"filter": None, "item": None}
    # Defaults for a scene built without its UI (tests use the item logic
    # alone through SceneInventory.__new__).
    item_list = None
    pet_selector = None
    current_item = None
    picking_item = None

    def __init__(self) -> None:
        self.item_list = None
        self.pet_selector = None
        self.current_item = None
        # An item of one module waiting for the player to choose which of
        # that module's Digimon takes it (`_start_pick`).
        self.picking_item = None

        super().__init__()

        runtime_globals.game_console.log("[SceneInventory] Inventory (UI rework) initialized.")

    def load_inventory_items(self):
        """Load items from inventory, similar to the old inventory menu."""
        items = []
        
        # Create item object class
        class InventoryItem:
            def __init__(self, item_id, game_item, icon, quantity=-1, anim_path=None):
                self.id = item_id
                self.game_item = game_item
                self.icon = icon
                self.quantity = quantity
                self.anim_path = anim_path
        
        # Add default items (Protein and Vitamin) as the first options, without amount
        default_sprite_folder = os.path.join("assets", "items")
        for default_item in runtime_globals.default_items.values():
            sprite_path = os.path.join(default_sprite_folder, default_item.sprite_name)
            anim_path = os.path.join(default_sprite_folder, f"{default_item.sprite_name.split('.')[0]}_anim.png")
            if os.path.exists(sprite_path):
                icon = image_load(sprite_path).convert_alpha()
            else:
                icon = pygame.Surface((48, 48), pygame.SRCALPHA)
                    
            # Add description for default items
            items.append(InventoryItem(default_item.id, default_item, icon, -1, anim_path))

        # Track items by ID to avoid duplicates across modules
        items_by_id = {}
        
        # Add items from inventory (from all modules)
        for module in runtime_globals.game_modules.values():
            if hasattr(module, "items"):
                for item in module.items:
                    if getattr(item, "effect", "") == "digimental":
                        continue
                    # The module's own stock: an Omninet purchase of the same
                    # id (the Vital Bracelets' clocks are sold there too) is
                    # the shop's cross-module item, added below. Counted
                    # here, it showed once per module that defines the id
                    # (x3 with VB, VBE and VH) and only that module's
                    # Digimon could take it.
                    amount = game_globals.inventory.get(item.id, 0)
                    if amount > 0:
                        # One stock per id, however many modules define it
                        if item.id in items_by_id:
                            continue
                        else:
                            # Create new item entry
                            sprite_name = item.sprite_name
                            if not sprite_name.lower().endswith(".png"):
                                sprite_name += ".png"
                            sprite_path = os.path.join(module.folder_path, "items", sprite_name)
                            anim_path = os.path.join(module.folder_path, "items", f"{sprite_name.split('.')[0]}_anim.png")
                            if os.path.exists(sprite_path):
                                icon = image_load(sprite_path).convert_alpha()
                            else:
                                icon = pygame.Surface((48, 48), pygame.SRCALPHA)
                            
                            items_by_id[item.id] = InventoryItem(item.id, item, icon, amount, anim_path)
        
        # Add all unique items to the list
        items.extend(items_by_id.values())

        # Shop-purchased items (cross-module): pulled from purchases.items
        # (quantity per id) + metadata from game_globals.shop_items_data
        # (cached when the shop items view loaded).  An id a module also
        # holds stock of joins that module's entry.
        try:
            purchases = getattr(game_globals, 'purchases', None)
            shop_meta = getattr(game_globals, 'shop_items_data', {}) or {}
            if purchases and getattr(purchases, 'items', None):
                from utils.inventory_utils import get_item_by_id
                from utils.module_utils import shop_item_effect_known
                for shop_id, qty in purchases.items.items():
                    if qty <= 0:
                        continue
                    if shop_id in items_by_id:
                        # Some held as the module's own item too: one entry,
                        # used up module stock first (remove_from_inventory)
                        items_by_id[shop_id].quantity += qty
                        continue
                    meta = dict(shop_meta.get(shop_id) or {})
                    same = get_item_by_id(shop_id) if not shop_item_effect_known(meta) else None
                    if same is not None:
                        # Sold under a module item's id: that item, when the
                        # shop's own data could not be fetched (Omninet's
                        # item download fails once an item was bought twice)
                        for key in ('name', 'description', 'sprite_name'):
                            if not meta.get(key):
                                meta[key] = getattr(same, key, meta.get(key))
                        for key in ('effect', 'status', 'amount', 'boost_time', 'protocol_value',
                                    'attack_sprite'):
                            if hasattr(same, key):
                                meta[key] = getattr(same, key)
                        meta['module_items_dir'] = os.path.join(
                            getattr(get_module(same.module), 'folder_path', ''), 'items')
                    if not meta:
                        continue
                    sprite_name = meta.get('sprite_name') or ''
                    icon = self._shop_item_icon(shop_id, meta)
                    # Build a lightweight game_item proxy holding the
                    # fields the inventory consumer expects.  cross_module
                    # is True so the apply-effect path bypasses the usual
                    # per-module pet filter.
                    class _ShopGameItem:
                        pass
                    proxy = _ShopGameItem()
                    proxy.id = shop_id
                    proxy.name = meta.get('name', 'Item')
                    proxy.description = meta.get('description', '')
                    proxy.sprite_name = sprite_name
                    proxy.module = 'shop'
                    proxy.effect = meta.get('effect', '')
                    proxy.status = meta.get('status', '')
                    proxy.amount = meta.get('amount', 1)
                    proxy.boost_time = meta.get('boost_time', 0)
                    proxy.protocol_value = meta.get('protocol_value', 0)
                    proxy.attack_sprite = meta.get('attack_sprite', 0)
                    proxy.component_item = ''
                    proxy.cross_module = True
                    items.append(InventoryItem(shop_id, proxy, icon, qty, None))
        except Exception as exc:
            runtime_globals.game_console.log(
                f"[SceneInventory] Shop items load error: {exc}")

        return items

    @staticmethod
    def _shop_item_icon(shop_id, meta):
        """A shop item's icon: the one kept in the save at purchase
        (`module_utils.ensure_shop_item_icon`), a copy shipped in
        assets/items or in the module whose item it is, or the one the shop's
        Items page fetched this session; an empty square only when none is
        there."""
        from utils.module_utils import shop_item_icon_path
        from services.shop_image_cache import shop_image_cache
        sprite_name = meta.get('sprite_name') or ''
        candidates = [shop_item_icon_path(meta)]
        for folder in (os.path.join("assets", "items"), meta.get('module_items_dir')):
            if sprite_name and folder:
                candidates.append(os.path.join(folder, sprite_name))
                if not sprite_name.lower().endswith(".png"):
                    candidates.append(os.path.join(folder, sprite_name + ".png"))
        from utils.asset_utils import resolve_path
        for path in candidates:
            if path and os.path.isfile(resolve_path(path)):
                try:
                    return image_load(path).convert_alpha()
                except Exception:
                    pass
        cached = shop_image_cache.get(shop_id, 'icon', kind='item')
        if cached is not None:
            return cached
        return pygame.Surface((48, 48), pygame.SRCALPHA)

    #: The item list: x, y, width, height at 1x. The filter tabs take its
    #: left 26 px, the scrollbar its right 3; three 50 px rows fill the rest.
    LIST_RECT = (4, 24, 232, 156)
    #: The list's filters: key, tab icon, what the description bar says.
    FILTERS = (
        ("all", "Icon_Filter_All", "All items"),
        ("food", "Icon_Filter_Food", "Food: fills hunger and strength"),
        ("care", "Icon_Filter_Care", "Care: medicine, stats and training"),
        ("battle", "Icon_Filter_Battle", "Battle: used before a battle, tickets"),
        ("evolve", "Icon_Filter_Evolve", "Evolution: evolving items, DigiSoul, data"),
        ("other", "Icon_Filter_Other", "Other: accessories, sets, currency"),
    )
    #: The Digimon strip along the bottom: x, y, width, height at 1x. Pets at
    #: 2x (32x32) in hexagons of radius 20, with their hearts right under
    #: them; then the selection-mode cell. Five pets and the mode cell fit;
    #: more scroll.
    SELECTOR_RECT = (4, 182, 232, 42)
    #: Frames between the cells' reactions when the selection mode changes
    MODE_STAGGER = 3
    #: What the description bar says of each selection mode
    MODE_NOTES = {
        "all": "ALL: every Digimon takes the item",
        "only": "ONLY: the Digimon that need the item take it",
        "sel": "SEL: the Digimon you chose take the item",
        "pick": "Choose a Digimon",
    }

    def setup_content(self):
        """The inventory's content (BaseScene), inside content_rect(): the
        item list with its filters and USE, then the Digimon strip with its
        selection mode. The list comes first, so it has the focus."""
        self.item_list = ItemList(*self.LIST_RECT, on_item_activated=self.on_item_activated)
        self.item_list.use_label = "USE"
        self.item_list.item_has_use = self._has_use
        self.item_list.item_dimmed = lambda item: self._has_use(item) and not self._can_use(item)
        self.item_list.item_usable = self._can_use
        self.item_list.on_selection_changed_callback = self._on_item_chosen
        self.item_list.filter_callback = self._on_filter
        self.item_list.empty_text = "No items here"
        self.item_list.set_items(self.load_inventory_items())
        memory = type(self)._memory
        self.item_list.set_filters(self.FILTERS, self._in_filter, key=memory.get("filter"))
        if self.item_list.filter_count(self.item_list.filter_key) <= 0:
            self.item_list.set_filter("all", sound=False)
        if memory.get("item") is not None:
            self.item_list.select_item(lambda it: it.id == memory["item"])
        self.ui_manager.add_component(self.item_list)
        self.current_item = self.item_list.selected_item()
        self.set_description(self._item_text(self.current_item))

        # The Digimon: A or a tap leaves one out or takes it back (SEL); the
        # last cell switches between ALL and ONLY.
        self.pet_selector = PetSelector(*self.SELECTOR_RECT)
        self.pet_selector.pet_scale = 2
        self.pet_selector.mode_cell = True
        self.pet_selector.show_hearts_row = True
        self.pet_selector.animate = True
        self.pet_selector.mode_callback = self.on_selection_button
        self.pet_selector.set_pets(game_globals.pet_list)
        self._strip_toggles()
        self.ui_manager.add_component(self.pet_selector)

        # A selection made elsewhere (the main screen) is the SEL mode, which
        # gives the item to the chosen Digimon without the NEED filter.
        if self._mode() == "sel":
            runtime_globals.strategy_index = 0
        self._refresh_pets()
        self.pet_selector.settle()

    # ------------------------------------------------------------ item list
    @staticmethod
    def item_category(game_item):
        """The filter an item belongs to besides "all": "food" fills hunger
        or strength, "care" heals or changes another stat, "battle" is used
        before a battle (or starts one), "evolve" evolves or feeds evolution,
        "other" is the rest (accessories, switches, sets, currency)."""
        effect = getattr(game_item, "effect", "") or ""
        status = getattr(game_item, "status", "") or ""
        if effect in ("status_boost", "encounter"):
            return "battle"
        if effect in ("evolve", "random_evolve", "devolve", "dna", "component", "digimental"):
            return "evolve"
        if effect in ("cure", "bedding", "multiplier", "training_limit"):
            return "care"
        if effect in ("", "status_change") and status in ("hunger", "strength"):
            return "food"
        if effect == "status_change" and status:
            return "care"
        return "other"

    def _in_filter(self, item, key):
        return key == "all" or self.item_category(item.game_item) == key

    @staticmethod
    def _item_text(item):
        """What the description bar says of an item."""
        if item is None:
            return "No items"
        return item.game_item.description or item.game_item.name

    @staticmethod
    def _has_use(item):
        """Whether *item* can be used from the inventory at all: a battle item
        is chosen before a battle, and an item whose effect is not built has
        no use yet. Such rows show no USE (owner, 2026-11-07)."""
        gi = item.game_item
        if gi.effect == "status_boost":
            return False
        return not (gi.effect in item_effects.NOT_IMPLEMENTED_EFFECTS or (not gi.effect and not gi.status))

    def _can_use(self, item):
        """Whether using *item* now would give it to someone (or, for an item
        that acts once, whether it can act): a row that cannot is dimmed and
        its USE too."""
        return self._has_use(item) and bool(self._takers(item, self._chosen()))

    def _on_item_chosen(self, item, index):
        """The list's selection moved: the hearts, who takes it, the bar."""
        self.current_item = item
        self.set_description(self._item_text(item))
        self._refresh_pets()

    def _on_filter(self, key):
        type(self)._memory["filter"] = key

    # ------------------------------------------------------------ Digimon strip
    def _strip_toggles(self):
        """The strip's taps and A leave a Digimon out or take it back."""
        self.pet_selector.set_interactive(True)
        self.pet_selector.max_selection = None
        self.pet_selector.activation_callback = self._on_pet_activated
        self.pet_selector.disabled_callback = self._toggle_pet

    @staticmethod
    def _chosen():
        """The Digimon the items go to: the selection (all when none)."""
        return get_selected_pets()

    def _takers(self, item, chosen):
        """Who of *chosen* takes *item* now."""
        if item is None or item.game_item.effect == "status_boost":
            return []
        if self._item_module(item) is not None:
            chosen = [pet for pet in self._module_pool(item) if any(pet is c for c in chosen)]
        return self._eligible_pets(item, chosen)

    def _item_stat(self, item):
        """The heart meter an item fills ("hunger", "strength", "effort"), or
        None for an item that fills none."""
        if item is None:
            return None
        gi = item.game_item
        if (gi.effect in ("component", "status_boost", "dna", "currency", "devolve", "bundle")
                or gi.effect in item_effects.PET_EFFECTS
                or gi.effect in item_effects.NOT_IMPLEMENTED_EFFECTS):
            return None
        status = getattr(gi, "status", "")
        return status if status in ("hunger", "strength", "effort") else None

    @staticmethod
    def _hearts_for(pet, stat):
        """The hearts the status screen shows for *stat* of *pet*."""
        if not stat or getattr(pet, "stage", 0) <= 0 or pet.state == "dead":
            return None
        module = get_module(pet.module)
        meter = pet_stats.heart_meter(
            stat, getattr(pet, stat, 0), getattr(pet, "stomach", 4),
            pet_stats.parse_visible_stats(getattr(module, "visible_stats", []) if module else []),
            getattr(module, "care_fixed_4_hearts", True) if module else True,
            getattr(module, "strength_max", 0) if module else 0)
        if not meter or not meter[1]:
            return None
        return pet_stats.heart_fill(*meter)

    def _refresh_pets(self, stagger=0, from_right=False):
        """Show the selection mode, who is left out, who takes the current
        item and the hearts of the stat it fills."""
        if not self.pet_selector or self.picking_item is not None:
            return
        party = game_globals.pet_list
        chosen = self._chosen()
        takers = self._takers(self.current_item, chosen)
        stat = self._item_stat(self.current_item)
        self.pet_selector.set_mode(self._mode())
        self.pet_selector.set_excluded_pets(
            [i for i, pet in enumerate(party) if not any(pet is c for c in chosen)],
            stagger=stagger, from_right=from_right)
        self.pet_selector.set_enabled_pets(
            [i for i, pet in enumerate(party) if any(pet is t for t in takers)],
            stagger=stagger, from_right=from_right)
        item = self.current_item
        self.pet_selector.set_hearts({i: self._hearts_for(pet, stat) if item and self._fits(item, pet) else None
                                      for i, pet in enumerate(party)})
        self.pet_selector.set_cell_themes({i: self._cell_theme(item, pet) for i, pet in enumerate(party)})
        if self.item_list:
            self.item_list.refresh()            # who can use what changed too

    def _on_pet_activated(self):
        """A or a tap on a Digimon that takes the item."""
        self._toggle_pet(self.pet_selector.get_activation_cell())
        return True

    @staticmethod
    def _living():
        return [p for p in game_globals.pet_list if p.state != "dead" and p.stage > 0]

    def _mode(self):
        """The selection mode: "sel" while Digimon are chosen by hand (the
        game's selection, shared with the main screen), else "only" with the
        NEED setting, else "all". A single Digimon is always "all"."""
        if len(self._living()) <= 1:
            return "all"
        get_selected_pets()                  # drops a stale selection
        if runtime_globals.selected_pets:
            return "sel"
        return "only" if runtime_globals.strategy_index != 0 else "all"

    def _toggle_pet(self, cell):
        """Leave the Digimon out, or take it back: the mode becomes SEL,
        starting from the Digimon that were lit (everyone in ALL, those that
        take the item in ONLY). At least one stays in; a lone Digimon stays."""
        party = game_globals.pet_list
        if not 0 <= cell < len(party):
            return
        pet = party[cell]
        if pet.stage <= 0 or pet.state == "dead" or len(self._living()) <= 1:
            runtime_globals.game_sound.play("cancel")
            self.pet_selector.react(cell, "nope")
            return
        mode = self._mode()
        if mode == "sel":
            chosen = self._chosen()
        elif mode == "only":
            chosen = self._takers(self.current_item, self._living())
        else:
            chosen = self._living()
        if any(pet is c for c in chosen):
            chosen = [c for c in chosen if c is not pet]
            if not chosen:
                runtime_globals.game_sound.play("cancel")
                self.pet_selector.react(cell, "nope")
                return
        else:
            chosen = chosen + [pet]
        runtime_globals.selected_pets = [p for p in party if any(p is c for c in chosen)]
        runtime_globals.strategy_index = 0
        runtime_globals.game_sound.play("menu")
        self._refresh_pets()

    def _pet_note(self, pet):
        """What the description bar says of the focused Digimon."""
        name = pet.name
        if pet.state == "dead":
            return f"{name} cannot take items"
        if pet.stage <= 0:
            return f"{name} is still an egg"
        chosen = self._chosen()
        if not any(pet is c for c in chosen):
            return f"{name} is left out"
        item = self.current_item
        if item is None:
            return name
        gi = item.game_item
        if any(pet is t for t in self._takers(item, chosen)):
            return f"{name} takes the {gi.name}"
        if gi.effect == "status_boost":
            return "Battle items are used before a battle"
        module = self._item_module(item)
        food = self._is_food_item(item)
        if module is not None and not self._in_pool(item, pet) and not item_effects.plain_food(gi):
            return f"The {gi.name} is for {module} Digimon"
        if food and not item_effects.shows_stat(pet, gi.status):
            return f"{name} has no {gi.status.capitalize()} to fill"
        if pet._is_blocked_by_sleep():
            return f"{name} is asleep"
        if self._is_food_item(item) and pet.stomach <= 0:
            return f"{name} cannot eat"
        if not item_fits_pet(gi, pet):
            return f"{name} cannot use the {gi.name}"
        if runtime_globals.strategy_index != 0:
            return f"{name} does not need it"
        return f"{name} cannot take it now"

    def update(self):
        selector = self.pet_selector
        if selector and selector.pets:
            if selector.focused_cell == selector.mode_index:
                selector.description = self.MODE_NOTES.get(selector.mode, "")
            elif 0 <= selector.focused_cell < len(selector.pets):
                selector.description = self._pet_note(selector.pets[selector.focused_cell])
        super().update()

    def handle_event(self, event) -> bool:
        event_type, _ = event
        if self.picking_item is not None and event_type == "B":
            # Back out of choosing a Digimon before the selector takes the B.
            self.on_back()
            return True
        if event_type == "SELECT":
            self.on_selection_button()
            return True
        if event_type in ("L", "R") and self.picking_item is None and self.item_list:
            # The shoulder buttons step through the filters from anywhere.
            if not self.item_list.step_filter(-1 if event_type == "L" else 1):
                runtime_globals.game_sound.play("cancel")
            return True
        return super().handle_event(event)

    def on_back(self):
        """BACK and B: out of choosing a Digimon (the item is kept), else
        leave the inventory."""
        if self.picking_item is not None:
            runtime_globals.game_sound.play("cancel")
            self._end_pick()
            return
        super().on_back()

    def on_leave(self):
        """Remember the filter and the item for the next visit."""
        item = self.item_list.selected_item() if self.item_list else None
        type(self)._memory["item"] = item.id if item is not None else None
        if self.item_list:
            type(self)._memory["filter"] = self.item_list.filter_key

    def on_item_activated(self, item, index, use_immediately=False):
        """The list's A or USE: use the item."""
        if not item or not self.item_list or not 0 <= index < len(self.item_list.items):
            return
        if self.picking_item is not None:
            runtime_globals.game_sound.play("cancel")
            return
        if use_immediately:
            runtime_globals.game_console.log(f"[SceneInventory] Using {item.game_item.name}")
            self._use_item(item, index)

    def _is_food_item(self, item):
        """True if using the item feeds hunger/strength (capped by the pet's
        stomach).  A pet with stomach 0 cannot accept these, so they are
        greyed out for such pets."""
        gi = item.game_item
        if (gi.effect in ("component", "status_boost", "dna", "currency", "devolve", "bundle")
                or gi.effect in item_effects.PET_EFFECTS
                or gi.effect in item_effects.NOT_IMPLEMENTED_EFFECTS):
            return False
        if gi.effect == "status_change" and gi.status not in ("hunger", "strength"):
            return False
        return gi.status in ("hunger", "strength")

    #: Effects that act once for the item, not on a Digimon: no one is
    #: chosen for them.
    ITEM_WIDE_EFFECTS = ("component", "bundle", "currency", "encounter")

    @staticmethod
    def _item_module(item):
        """The module an item belongs to, or None for the core foods and a
        shop's cross-module items, which any Digimon can take."""
        gi = item.game_item
        if getattr(gi, "cross_module", False):
            return None
        name = getattr(gi, "module", None)
        return name if name in runtime_globals.game_modules else None

    def _in_pool(self, item, pet):
        """Whether *pet* is among those *item* is for: any Digimon for the
        core foods and the shop's items; a module's item, that module's
        Digimon, and for a plain food (item_effects.plain_food: it only
        fills Hunger or Strength) also any other Digimon whose module shows
        that stat (owner, 2026-11-07)."""
        module_name = self._item_module(item)
        if module_name is None or getattr(pet, "module", None) == module_name:
            return True
        gi = item.game_item
        return item_effects.plain_food(gi) and item_effects.shows_stat(pet, gi.status)

    def _module_pool(self, item):
        """The party's Digimon the item is for (`_in_pool`)."""
        return [pet for pet in game_globals.pet_list if pet is not None and self._in_pool(item, pet)]

    def _fits(self, item, pet):
        """Whether *pet* could take *item* at all, whoever is chosen and
        whether awake or not: hatched and alive, among those it is for, its
        module showing the stat a food fills, of the family a family item
        names. The strip shows hearts only for these."""
        if pet is None or getattr(pet, "stage", 0) <= 0 or pet.state == "dead":
            return False
        if not self._in_pool(item, pet):
            return False
        gi = item.game_item
        if self._is_food_item(item) and (pet.stomach <= 0 or not item_effects.shows_stat(pet, gi.status)):
            return False
        return item_fits_pet(gi, pet)

    def _cell_theme(self, item, pet):
        """The colour of *pet*'s cell for *item*: a module's item shows
        another module's Digimon YELLOW when it can eat it (a plain food),
        RED when it cannot; the item's own module's, and every Digimon for
        the core foods and the shop's items, keep the scene's."""
        module_name = self._item_module(item) if item is not None else None
        if (module_name is None or pet is None or getattr(pet, "module", None) == module_name
                or getattr(pet, "stage", 0) <= 0 or pet.state == "dead"):
            return None
        return "YELLOW" if self._fits(item, pet) else "RED"

    def _eligible_pets(self, item, pool):
        """Who in *pool* can take the item now: awake, with room to eat a
        food and a module that shows the stat it fills, of the family a
        family item names and, in NEED mode, needing it."""
        targets = [pet for pet in pool if not pet._is_blocked_by_sleep()]
        # Food items (hunger/strength) can't be eaten by a pet with stomach
        # 0, nor by one whose module has no such stat.
        if self._is_food_item(item):
            status = item.game_item.status
            targets = [pet for pet in targets
                       if pet.stomach > 0 and item_effects.shows_stat(pet, status)]
        # A boost item that names a DigiSoul family is that family's only.
        targets = [pet for pet in targets
                   if item_fits_pet(item.game_item, pet)]
        if runtime_globals.strategy_index != 0:
            # NEED mode: only pets that actually need this item
            item_status = item.game_item.status
            filtered = []
            for pet in targets:
                if item.game_item.effect in item_effects.PET_EFFECTS:
                    if self._pet_needs_effect(item.game_item, pet):
                        filtered.append(pet)
                elif item_status == "hunger":
                    if pet.hunger < 4:
                        filtered.append(pet)
                elif item_status == "strength":
                    if pet.strength < 4:
                        filtered.append(pet)
                else:
                    if pet.can_battle():
                        filtered.append(pet)
            targets = filtered
        return targets

    def _use_item(self, item, index):
        """Use an item on the Digimon the strip lights for it (`_takers`). A
        plain food (item_effects.plain_food: only Hunger or Strength, its
        weight aside) feeds all of them at once, one item used, as the
        default Food does; an item with any other effect goes to one, asking
        which when more than one could take it (owner, 2026-11-07). An item
        that acts once (sets, currency, crafting, tickets) needs no Digimon
        chosen. A battle item is chosen before a battle instead
        (`utils.battle_items`)."""
        gi = item.game_item
        if gi.effect == "status_boost":
            runtime_globals.game_sound.play("cancel")
            self._show_notes(["Use it before a battle"])
            return
        module_name = self._item_module(item)
        targets = self._takers(item, self._chosen())
        if not targets:
            runtime_globals.game_sound.play("cancel")
            if self.pet_selector:
                for i in range(len(self.pet_selector.pets)):
                    self.pet_selector.react(i, "nope", delay=i)
            runtime_globals.game_console.log(
                f"[SceneInventory] No Digimon can take {gi.name}"
                + (f" ({module_name}'s item)" if module_name else ""))
            return
        one_target = not item_effects.plain_food(gi) and gi.effect not in self.ITEM_WIDE_EFFECTS
        if one_target and len(targets) > 1:
            self._start_pick(item, targets)
            return
        self._dispatch_item(item, targets)

    def _start_pick(self, item, targets):
        """Let the player choose which Digimon takes an item with a special
        effect (the pick mode, one to choose)."""
        self.picking_item = item
        all_pets = game_globals.pet_list
        self.pet_selector.set_enabled_pets([i for i, pet in enumerate(all_pets) if pet in targets])
        self.pet_selector.set_interactive(True)
        self.pet_selector.max_selection = 1
        self.pet_selector.activation_callback = self._on_pick
        self.pet_selector.disabled_callback = None
        self.pet_selector.set_mode("pick", pick_count=1)
        self.pet_selector.focused_cell = next(i for i, pet in enumerate(all_pets) if pet in targets)
        self.ui_manager.set_focused_component(self.pet_selector)
        self.set_description(f"Choose a Digimon for the {item.game_item.name}")
        runtime_globals.game_sound.play("menu")

    def _on_pick(self):
        cell = self.pet_selector.get_activation_cell()
        item = self.picking_item
        if item is None or cell not in self.pet_selector.enabled_pets \
                or not 0 <= cell < len(game_globals.pet_list):
            runtime_globals.game_sound.play("cancel")
            return True
        pet = game_globals.pet_list[cell]
        self._end_pick()
        self._dispatch_item(item, [pet])
        return True

    def _end_pick(self):
        self.picking_item = None
        self._strip_toggles()
        self.pet_selector.selected_pets = []
        if self.item_list:
            self.ui_manager.set_focused_component(self.item_list)
        self.set_description(self._item_text(self.current_item))
        self._refresh_pets()

    def _dispatch_item(self, item, targets):
        """Hand the item to the handler for its effect."""
        # Dispatch to appropriate handler based on item effect
        effect = item.game_item.effect
        status = item.game_item.status
        if effect == "component":
            self._use_component_item(item)
        elif effect == "status_boost":
            self._use_status_boost_item(item, targets)
        elif effect == "dna":
            self._use_dna_item(item, targets)
        elif effect == "currency":
            self._use_currency_item(item, targets)
        elif effect == "devolve":
            self._use_devolve_item(item, targets)
        elif effect in item_effects.PET_EFFECTS:
            self._use_pet_effect_item(item, targets)
        elif effect == "bundle":
            self._use_bundle_item(item)
        elif effect == "status_change" and status not in ["hunger", "strength"]:
            self._use_status_change_item(item, targets)
        elif effect in item_effects.NOT_IMPLEMENTED_EFFECTS or (not effect and not status):
            # Catalogued items whose authentic behavior is not implemented
            # remain visible/grantable, but cannot be accidentally consumed
            # as a generic food item.
            runtime_globals.game_sound.play("cancel")
            runtime_globals.game_console.log(
                f"[SceneInventory] {item.game_item.name} has no implemented effect")
            return
        else:
            self._use_feeding_item(item, targets)
    
    def _use_component_item(self, item):
        """Handle component crafting items"""
        current_amount = get_inventory_value(item.id)
        required_amount = item.game_item.amount
        
        if current_amount < required_amount:
            runtime_globals.game_sound.play("cancel")
            runtime_globals.game_console.log(f"[SceneInventory] Not enough {item.game_item.name} (have {current_amount}, need {required_amount})")
            return
        
        # BaseList already played the activation sound
        remove_from_inventory(item.id, required_amount)
        
        # Find the component item in the same module
        component_item = None
        for module in runtime_globals.game_modules.values():
            if hasattr(module, "items"):
                for it in module.items:
                    if it.name == item.game_item.component_item:
                        component_item = it
                        break
                if component_item:
                    break
        
        if component_item:
            add_to_inventory(component_item.id, 1)
            runtime_globals.game_message.add_slide(f"{component_item.name} obtained!", (255, 255, 0), 56 * runtime_globals.UI_SCALE, runtime_globals.FONT_SIZE_SMALL)
            runtime_globals.game_console.log(f"[SceneInventory] Crafted {component_item.name} from {item.game_item.name}")
        else:
            runtime_globals.game_console.log(f"[SceneInventory] Component item '{item.game_item.component_item}' not found in module")
        
        runtime_globals.game_sound.play("happy2")
        self._return_to_game()
    
    def _use_status_boost_item(self, item, targets):
        """Handle status boost items (battle effects): stored once a pet
        takes the item."""
        gi = item.game_item
        self._use_feeding_item(item, targets, before_finish=lambda: item_effects.add_battle_boost(
            gi, gi.status, gi.amount, gi.boost_time))

    def _show_notes(self, notes):
        for note in notes:
            runtime_globals.game_message.add_slide(
                note, (255, 255, 0), 56 * runtime_globals.UI_SCALE, runtime_globals.FONT_SIZE_SMALL)

    def _consume(self, item):
        """Use up one of a non-default item; a reusable one is kept."""
        if getattr(item.game_item, "reusable", False):
            return
        if item.id not in [ditem.id for ditem in runtime_globals.default_items.values()]:
            remove_from_inventory(item.id)

    def _use_bundle_item(self, item):
        """A set of items (effect `bundle`): every `item` row handed over."""
        gi = item.game_item
        notes = [item_effects.give_item(gi, row.get("item", ""), int(row.get("amount", 1) or 1))
                 for row in getattr(gi, "extra_effects", None) or [] if row.get("effect") == "item"]
        notes = [n for n in notes if n]
        if not notes:
            runtime_globals.game_sound.play("cancel")
            return
        self._show_notes(notes)
        runtime_globals.game_sound.play("happy2")
        self._consume(item)
        self._return_to_game()

    @staticmethod
    def _pet_needs_effect(game_item, pet):
        """For the NEED selection: a medicine is for a pet with its ailment,
        Digi Bedding for one that is sick, injured or has a care mistake;
        every other pet effect for any pet it fits."""
        if game_item.effect == "cure":
            return item_effects.has_ailment(pet, game_item.status)
        if game_item.effect == "bedding":
            return ailments.ailing(pet) or getattr(pet, "mistakes", 0) > 0
        if game_item.effect == "multiplier":
            # A BE item whose targets have no stat here, or Vital Values
            # for a pet without them.
            return item_effects.fits(game_item, pet)
        return True

    def _use_pet_effect_item(self, item, targets):
        """The Digivice iC's items that act on the pet rather than feed it
        (`item_effects.PET_EFFECTS`). A ticket starts its battle and a C'mon
        Switch shows the first selected pet up close; an evolving item takes
        the first pet that can use it, one evolution an item; the rest act
        on every selected pet."""
        gi = item.game_item
        if gi.effect == "encounter":
            if item_effects.start_encounter(gi):
                self._consume(item)
                runtime_globals.game_console.log(f"[SceneInventory] {gi.name}: battle started")
            else:
                runtime_globals.game_sound.play("cancel")
            return
        if gi.effect == "closeup":
            from utils import accessory_utils
            accessory_utils.start_closeup(targets[0])
            runtime_globals.game_sound.play("happy")
            self._consume(item)
            self._return_to_game()
            return
        if gi.effect in ("evolve", "random_evolve"):
            targets = targets[:1]
        affected = [pet for pet in targets if item_effects.apply_pet_effect(gi, pet)]
        if not affected:
            runtime_globals.game_sound.play("cancel")
            runtime_globals.game_console.log(f"[SceneInventory] {gi.name}: no selected pet took it")
            return
        self._show_notes(item_effects.finish_use(gi, affected))
        if gi.effect not in ("evolve", "random_evolve"):
            # An evolution plays its cutscene (_return_to_game).
            runtime_globals.game_sound.play("happy2")
            self._setup_use_animation(item, affected, "effect")
        self._consume(item)
        runtime_globals.game_console.log(
            f"[SceneInventory] {gi.name} ({gi.effect}): {', '.join(pet.name for pet in affected)}")
        self._return_to_game()

    def _use_currency_item(self, item, targets):
        """Handle currency items: `amount` of the item's `currency`, paid
        once however many pets are selected."""
        gi = item.game_item
        note = item_effects.pay_currency(gi, gi.currency, gi.amount)
        if not note:
            runtime_globals.game_sound.play("cancel")
            return
        self._show_notes([note] + item_effects.finish_use(gi, targets))
        runtime_globals.game_sound.play("happy2")
        self._consume(item)
        runtime_globals.game_console.log(f"[SceneInventory] {gi.name}: {note}")
        self._return_to_game()

    def _use_devolve_item(self, item, targets):
        """Handle devolve items: each pet goes back a stage, to a random
        form of it no item is needed for (`GamePet.devolve`); a pet with no
        earlier stage is left alone."""
        gi = item.game_item
        devolved, old_frames = [], {}
        for pet in targets:
            # The form it is, for the devolution's animation (ui.item_use_anim)
            sprites = runtime_globals.pet_sprites.get(pet) or []
            frame = sprites[0].copy() if sprites and sprites[0] is not None else None
            if pet.devolve():
                devolved.append(pet)
                old_frames[id(pet)] = {"old_frame": frame}
        if not devolved:
            runtime_globals.game_sound.play("cancel")
            runtime_globals.game_console.log(
                f"[SceneInventory] {gi.name}: no selected pet has an earlier form")
            return
        self._show_notes(item_effects.finish_use(gi, devolved))
        self._setup_use_animation(item, devolved, "devolve", old_frames)
        runtime_globals.game_sound.play("evolution")
        self._consume(item)
        runtime_globals.game_console.log(
            f"[SceneInventory] {gi.name}: {', '.join(pet.name for pet in devolved)} devolved")
        self._return_to_game()
    
    def _use_dna_item(self, item, targets):
        """Handle DNA items: `amount` of the item's `digisoul` to each pet."""
        family = getattr(item.game_item, "digisoul", "") or ""
        amount = item.game_item.amount
        affected_pets = [pet for pet in targets
                         if hasattr(pet, "add_dna") and pet.add_dna(family, amount)]
        if not affected_pets:
            runtime_globals.game_sound.play("cancel")
            runtime_globals.game_console.log(
                f"[SceneInventory] No pets took {family or 'no'} DNA from {item.game_item.name}")
            return

        for pet in affected_pets:
            pet.check_disturbed_sleep()
        self._show_notes(item_effects.finish_use(item.game_item, affected_pets))
        # Not a meal: the DigiSoul drops into the Digimon (ui.item_use_anim).
        self._setup_use_animation(item, affected_pets, "effect")

        self._consume(item)

        runtime_globals.game_console.log(
            f"[SceneInventory] {item.game_item.name}: +{amount} {family} DNA to {len(affected_pets)} pets")
        self._return_to_game()

    def _use_status_change_item(self, item, targets):
        """Handle status change items (direct stat modifications), each
        stat within its own limits (`item_effects.apply_status`)."""
        status_to_change = item.game_item.status
        amount = item.game_item.amount
        affected_pets = [pet for pet in targets
                         if item_effects.apply_status(pet, status_to_change, amount)]

        if len(affected_pets) == 0:
            runtime_globals.game_sound.play("cancel")
            runtime_globals.game_console.log(f"[SceneInventory] No pets affected by {item.game_item.name}")
            return

        for pet in affected_pets:
            pet.check_disturbed_sleep()
        self._show_notes(item_effects.finish_use(item.game_item, affected_pets))

        # Not a meal: the item drops into the Digimon (ui.item_use_anim).
        self._setup_use_animation(item, affected_pets, "effect")
        
        self._consume(item)
        
        runtime_globals.game_console.log(f"[SceneInventory] Applied {item.game_item.name} to {len(affected_pets)} pets")
        self._return_to_game()
    
    def _use_feeding_item(self, item, targets, before_finish=None):
        """Handle regular feeding items (hunger/strength), and the feeding
        step of a battle boost. Only a pet that takes the item gets its
        weight and extra effects, and an item nobody took is kept."""

        food_status = item.game_item.status
        food_amount = item.game_item.amount
        accepted_pets = []
        
        for pet in targets:
            pet.check_disturbed_sleep()
            accepted = pet.set_eating(
                food_status, food_amount,
                getattr(item.game_item, 'weight_gain', None))
            if accepted:
                pet.animation_counter = 0
                accepted_pets.append(pet)

        if not accepted_pets:
            runtime_globals.game_sound.play("cancel")       # nobody ate: nothing happened
            runtime_globals.game_console.log(f"[SceneInventory] No pet took {item.game_item.name}")
            self._return_to_game()
            return

        runtime_globals.game_sound.play("menu")             # the item was used
        if before_finish:
            before_finish()
        self._show_notes(item_effects.finish_use(item.game_item, accepted_pets))
        
        # The meal, eaten bite by bite on the main screen
        self._setup_use_animation(item, accepted_pets, "food")
        
        self._consume(item)
        
        runtime_globals.game_console.log(f"[SceneInventory] Fed {len(accepted_pets)} pets with {item.game_item.name}")
        self._return_to_game()
    
    def _setup_use_animation(self, item, pets, kind, extras=None):
        """What the main screen plays over each Digimon that took *item*
        (ui.item_use_anim): "food", the item eaten bite by bite (its own
        ``_anim`` sheet when it has one); "effect", the item dropping into
        the Digimon and sparkling; "devolve", the item, then the forms
        trading places backwards (*extras*: {id(pet): {"old_frame": the form
        it was}})."""
        sheet = None
        if kind == "food" and getattr(item, "anim_path", None) and os.path.exists(item.anim_path):
            try:
                sheet = image_load(item.anim_path).convert_alpha()
            except Exception:
                sheet = None
        runtime_globals.game_pet_eating = {}
        for pet in pets:
            if pet in game_globals.pet_list and getattr(item, "icon", None) is not None:
                entry = {"item": item, "icon": item.icon, "anim_sheet": sheet, "kind": kind}
                entry.update((extras or {}).get(id(pet), {}))
                runtime_globals.game_pet_eating[game_globals.pet_list.index(pet)] = entry

    def _return_to_game(self):
        """Save selection and return to game scene, through the cutscene of
        an item that evolved a pet (utils.evolution_shows)."""
        self.on_leave()
        from utils import evolution_shows
        evolution_shows.leave()
        
    def on_selection_button(self):
        """The mode cell (or SELECT): ALL and ONLY switch; from SEL the hand
        selection is dropped for ALL. The Digimon that start or stop taking
        the item react one after another, from the mode cell's end."""
        if self.picking_item is not None or len(self._living()) <= 1:
            runtime_globals.game_sound.play("cancel")
            return
        runtime_globals.game_sound.play("menu")
        mode = self._mode()
        runtime_globals.selected_pets = []
        runtime_globals.strategy_index = 1 if mode == "all" else 0
        runtime_globals.game_console.log(f"[SceneInventory] Selection mode: {self._mode()}")
        self._refresh_pets(stagger=self.MODE_STAGGER, from_right=True)
