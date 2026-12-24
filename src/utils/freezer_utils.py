"""
The freezer's boxes on disk (save/<mode>/freezer.pkl): ten GameFreezer pages.
Read and written by the Library's FREEZER tab (scenes.library_views.freezer);
the rules are the old freezer scene's (scene_freezerbox.load_freezer_data):
a box of another game mode shows empty, a legacy box counts as Free Mode.
"""
import os
import pickle

from core import game_globals, runtime_globals
from models.game_freezer import GameFreezer

BOXES = 10


def tidy(pets):
    """A box's places as they are kept: a Digimon or None each, no empty
    places at the end, no more than a box holds. The places are the
    player's own order (owner, 2026-11-20): taking one out leaves its place
    empty, nothing moves up."""
    pets = list(pets or [])
    while pets and pets[-1] is None:
        pets.pop()
    return pets


def count(pets):
    return sum(1 for p in pets or [] if p is not None)


def first_free(pets, capacity):
    """The first empty place of a box, or None when it is full."""
    for index in range(capacity):
        if index >= len(pets) or pets[index] is None:
            return index
    return None


def put(pets, index, pet):
    """*pet* (or None) at place *index*, in place; the list tidied."""
    while len(pets) <= index:
        pets.append(None)
    pets[index] = pet
    while pets and pets[-1] is None:
        pets.pop()


def _path():
    return os.path.join(game_globals.get_save_dir(), "freezer.pkl")


def save_freezer(pages):
    for page in pages:
        if not hasattr(page, "game_mode") or page.game_mode == -1:
            page.game_mode = game_globals.game_mode
    os.makedirs(game_globals.get_save_dir(), exist_ok=True)
    # Written beside it first: a game closed halfway leaves the old file whole.
    temporary = _path() + ".saving"
    with open(temporary, "wb") as f:
        pickle.dump(pages, f)
    os.replace(temporary, _path())


def _set_aside(path):
    """Keep a freezer file that cannot be read, under a name of its own,
    instead of saving empty boxes over it. Its new path."""
    number = 1
    while os.path.exists(f"{path}.unreadable{number}"):
        number += 1
    kept = f"{path}.unreadable{number}"
    os.replace(path, kept)
    return kept


def load_freezer():
    path = _path()
    if os.path.exists(path):
        try:
            with open(path, "rb") as f:
                pages = pickle.load(f)
            mode = game_globals.game_mode
            for page in pages:
                if not hasattr(page, "game_mode"):
                    page.game_mode = -1
                legacy_in_progress = page.game_mode == -1 and mode == game_globals.GAME_MODE_PROGRESS
                other_mode = page.game_mode not in (-1, mode)
                if (legacy_in_progress or other_mode) and any(p is not None for p in (page.pets or [])):
                    runtime_globals.game_console.log(
                        f"[Freezer] Box {page.page} belongs to game mode {page.game_mode}: shown empty.")
                    page.pets = []
                page.pets = tidy(page.pets)
                page.rebuild()
            return pages
        except Exception as exc:                      # a damaged file: kept aside, empty boxes
            kept = _set_aside(path)
            runtime_globals.game_console.log(
                f"[Freezer] Failed to load freezer data: {exc}. Kept as {os.path.basename(kept)}")
    pages = [GameFreezer([], i, "default_bg", "default_module", game_mode=game_globals.game_mode)
             for i in range(BOXES)]
    save_freezer(pages)
    return pages
