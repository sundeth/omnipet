"""The G-Cell row of the Status board: each of its 14 cells as "blue",
"yellow", "red" or "empty" (ui.components.status_board.gcell_fill).

The 1.0 GCellBar component that drew the row (and loaded
assets/ui/status/dp_empty.png and gcell_blue/yellow/red.png) was never built
after the Status rework and was removed on 2026-11-24; only this rule remains.
"""
from utils import gcell_rules


def display_cells(pet):
    """Which cells to show for *pet*'s G-Cell level and counts."""
    if not pet:
        return []

    # PENGZ style: 14 cells of the stage's size, Blue to 7, Red from 8.
    try:
        from utils.module_utils import get_module
        styled = gcell_rules.display_cells(get_module(pet.module), pet)
    except Exception:
        styled = None
    if styled is not None:
        return styled

    blue_count = pet.get_blue_gcells()
    yellow_count = pet.get_yellow_gcells()
    red_count = pet.get_red_gcells()
    level = pet.get_gcell_level()

    cells = []

    if level == 1:
        # Level 1: Show 0-14 blue cells
        for i in range(14):
            if i < blue_count:
                cells.append("blue")
            else:
                cells.append("empty")
    elif level == 2:
        # Level 2: Show 4 blue + 0-10 yellow
        for i in range(4):
            cells.append("blue")
        for i in range(10):
            if i < yellow_count:
                cells.append("yellow")
            else:
                cells.append("empty")
    elif level == 3:
        # Level 3: Show 4 yellow + 0-10 red
        for i in range(4):
            cells.append("yellow")
        for i in range(10):
            if i < red_count:
                cells.append("red")
            else:
                cells.append("empty")
    elif level == 4:
        # Level 4: Show 4 red + 0-10 red (continuing red progression)
        for i in range(4):
            cells.append("red")
        # Show the remaining red cells (10-20 range)
        remaining_red = red_count - 10  # red_count can be 10-20 at level 4
        for i in range(10):
            if i < remaining_red:
                cells.append("red")
            else:
                cells.append("empty")

    return cells
