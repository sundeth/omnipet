"""
Tutorial Inventory Scene
The inventory (scenes.scene_inventory, UI rework 3.0) with its inputs gated
by the tutorial: it allows exiting, using an item (only the one at
``required_index`` when set: 0 the Food, 1 the Vitamin, under the "all"
filter) and moving through the list when the tutorial says so, and tells the
tutorial when the item was used instead of leaving.

Ported to the reworked inventory 2026-11-07, when the old scene was removed;
the tutorial's own rework (its texts and highlights) comes after every scene's
(owner).
"""

from scenes.scene_inventory import SceneInventory
from core import runtime_globals


class TutorialInventory(SceneInventory):
    """The inventory under the tutorial's control."""

    def __init__(self) -> None:
        super().__init__()

        # Tutorial control flags
        self.allow_exit = False
        self.allow_use_item = False
        self.allow_discard = False
        self.allow_navigation = True
        self.on_item_used_callback = None
        self.required_item_index = None  # If set, only this item index can be used

        # The tutorial counts on the Food first and the Vitamin second: the
        # "all" filter, from the top (whatever the last visit remembered).
        if self.item_list:
            self.item_list.set_filter("all", sound=False)
            self.item_list.set_selected_index(0, instant_scroll=True)
            # No USE chip: the tutorial's touch SKIP pill (200, 40) sits on the
            # first row's. A tap on the chosen row uses the item (ItemList
            # without a chip), as A does.
            self.item_list.use_label = None
        runtime_globals.game_console.log("[TutorialInventory] Tutorial inventory scene initialized")

    def set_allow_exit(self, allow: bool, callback=None):
        """Set whether exiting is allowed."""
        self.allow_exit = allow

    def set_allow_use_item(self, allow: bool, callback=None, required_index=None):
        """Set whether using items is allowed and optional callback.

        Args:
            allow: Whether item use is allowed
            callback: Callback when item is used
            required_index: If set, only this item index can be used (0-based)
        """
        self.allow_use_item = allow
        self.on_item_used_callback = callback
        self.required_item_index = required_index
        if required_index is not None and self.item_list:
            self.item_list.set_selected_index(required_index, instant_scroll=True)
            self._on_item_chosen(self.item_list.selected_item(), self.item_list.selected_index)

    def set_allow_discard(self, allow: bool):
        """Kept for the tutorial's calls: the inventory has no discarding."""
        self.allow_discard = allow

    def _check_item_allowed(self, index=None):
        """Whether the item at *index* (the selected one by default) may be
        used now."""
        if self.required_item_index is None:
            return True
        if index is None:
            index = self.item_list.selected_index if self.item_list else -1
        return index == self.required_item_index

    def _refuse(self):
        runtime_globals.game_sound.play("cancel")
        return True

    def handle_event(self, event) -> bool:
        """Only what the tutorial has enabled gets through."""
        if not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, event_data = event

        if event_type == "B":
            if self.allow_exit:
                from utils.scene_utils import change_scene
                change_scene("game")
            return True

        locked = self.required_item_index is not None
        if event_type == "LCLICK" and self.item_list and locked:
            pos = (event_data or {}).get("pos")
            hit = self.item_list._hit(pos) if pos else None
            if hit and hit[0] == "tab":
                return self._refuse()             # the filter stays "all"
            if hit and hit[0] in ("row", "use") and hit[1] != self.required_item_index:
                return self._refuse()
            super().handle_event(event)
            return True

        if event_type in ("A", "ENTER"):
            if not (self.allow_use_item and self._check_item_allowed()):
                return self._refuse()
            super().handle_event(event)
            return True

        if event_type in ("UP", "DOWN", "L", "R"):
            # The selection (and the filter) stay put while an item is required.
            if locked or not self.allow_navigation:
                return True
            super().handle_event(event)
            return True

        if event_type in ("LEFT", "RIGHT", "SELECT"):
            if self.allow_navigation and not (locked and event_type == "LEFT"):
                super().handle_event(event)
            return True

        if event_type in ("MOUSE_MOTION", "LCLICK", "SCROLL"):
            super().handle_event(event)
            return True
        return True

    def on_item_activated(self, item, index=0, use_immediately=False):
        """A or the USE chip: only when the tutorial allows that item."""
        if self.allow_use_item and self._check_item_allowed(index):
            super().on_item_activated(item, index, use_immediately)
        else:
            self._refuse()

    # Where things are, in base 240 coordinates (for highlights).
    def get_item_list_rect(self):
        return self.LIST_RECT

    def get_description_panel_rect(self):
        """The description bar along the bottom."""
        return (0, 227, 240, 13)

    def _row_rect(self, index):
        lst = self.item_list
        x, y = self.LIST_RECT[0], self.LIST_RECT[1]
        if not lst:
            return (x, y, self.LIST_RECT[2], 50)
        row = lst._row_rect(index)
        return (x + row.x, y + row.y, row.width, row.height)

    def get_first_item_rect(self):
        return self._row_rect(0)

    def get_second_item_rect(self):
        return self._row_rect(1)

    def get_use_button_rect(self, index=None):
        """Where a tap uses the item: in the tutorial the chosen row itself
        (row *index*, the selected one by default)."""
        lst = self.item_list
        if not lst or not lst.items:
            return self.get_first_item_rect()
        return self._row_rect(lst.selected_index if index is None else index)

    def _return_to_game(self):
        """The tutorial leads the way: tell it the item was used, stay."""
        if self.on_item_used_callback:
            self.on_item_used_callback()
