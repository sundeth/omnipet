"""
Grid Component - a grid of items in pages, with a cursor on the current page.
The minigame menu's grid (ui.components.minigame_grid, the only grid built on
it) does its own input, layout and drawing.
"""
import math
from ui.components.component import UIComponent


class GridItem:
    """Represents an item in the grid"""
    def __init__(self, data=None):
        self.data = data  # Any additional data associated with this item


class Grid(UIComponent):
    """A grid component that holds items in pages, with a cursor on the page"""

    def __init__(self, x, y, width, height, rows=2, columns=2):
        super().__init__(x, y, width, height)
        self.rows = rows
        self.columns = columns
        self.items = []  # List of GridItem objects
        self.current_page = 0
        self.cursor_row = 0  # Currently focused item (for navigation)
        self.cursor_col = 0
        self.items_per_page = rows * columns
        self.focusable = True

    def set_items(self, items):
        """Set the items to display in the grid"""
        # Only mark redraw if items actually changed
        items_changed = (self.items != items)

        self.items = items
        self.current_page = 0
        self.cursor_row = 0
        self.cursor_col = 0

        if items_changed:
            self.needs_redraw = True

    def get_total_pages(self):
        """Get the total number of pages"""
        if not self.items:
            return 0
        return math.ceil(len(self.items) / self.items_per_page)

    def get_current_page_items(self):
        """Get the items for the current page"""
        start_idx = self.current_page * self.items_per_page
        end_idx = start_idx + self.items_per_page
        return self.items[start_idx:end_idx]

    def get_selected_item(self):
        """Get the currently selected item"""
        current_items = self.get_current_page_items()
        item_index = self.cursor_row * self.columns + self.cursor_col

        if 0 <= item_index < len(current_items):
            return current_items[item_index]
        return None

    def on_manager_set(self):
        """Called when the UI manager is set"""
        if self.manager:
            self.needs_redraw = True
