"""
Scene Evolution
===============

Plays the evolutions queued in ``runtime_globals.evolution_shows`` with the
evolution cutscene (ui.evolution), one after another, then goes back to the
game; reached with none, it goes straight back. A, B, START or a tap skip to
the name card, and from the card leave.

Timer evolutions, item evolutions and jogress queue theirs as records
(utils.evolution_shows; ui.evolution.shows builds each as it comes up). The
main screen's debug shortcut (F11 in debug mode) queues an entry of the demo
playlist, which holds on its card, where A plays it again; B leaves,
LEFT/RIGHT go through the playlist and UP/DOWN through the song library (the
entry starts again with the song) at any time.

A death evolution opens on the main screen (`MainScreen`), going on as
usual behind the cutscene's prelude, with no input.
"""
import pygame

from core import game_globals, runtime_globals
from ui.evolution import EvolutionCutscene, EvolutionShow, audio, demo_show
from ui.evolution import demo as evolution_demo
from ui.evolution.demo import PLAYLIST
from ui.evolution.shows import build as build_show
from utils.pet_utils import _ground_baseline_y
from utils.pygame_utils import get_font
from utils.scene_utils import change_scene

SKIP_INPUTS = ("A", "B", "START", "LCLICK", "RCLICK")


class SceneEvolution:
    """The evolution cutscene."""

    def __init__(self):
        self._leaving = False
        self._hints = {}
        # The frame the game left on, which the first cutscene breaks up
        # (and every demo entry, so each one starts from the game).
        surface = getattr(runtime_globals, "render_surface", None)
        self._snapshot = surface.copy() if surface is not None else None
        self.cutscene = self._next()

    def _next(self):
        shows = runtime_globals.evolution_shows
        if not shows:
            return None
        show = shows.pop(0)
        if not isinstance(show, EvolutionShow):
            show = build_show(show)
        snapshot = self._snapshot
        if not show.demo:
            self._snapshot = None
        return _with_world(EvolutionCutscene(show, snapshot))

    def show_demo(self, index):
        """Play demo playlist entry *index* (wrapping)."""
        if self.cutscene is not None:
            self.cutscene.stop()
        self.cutscene = _with_world(EvolutionCutscene(demo_show(index), self._snapshot))

    def update(self):
        if self.cutscene is not None:
            self.cutscene.update()
            if not self.cutscene.finished:
                return
            self.cutscene = self._next()
            if self.cutscene is not None:
                return
        if not self._leaving:
            self._leaving = True
            change_scene("game")

    def draw(self, surface):
        if self.cutscene is None:
            surface.fill((0, 0, 0))
            return
        self.cutscene.draw(surface)
        if self.cutscene.show.demo:
            self._draw_hint(surface)

    def _draw_hint(self, surface):
        """The demo entry, its song and the keys, top left."""
        show, song = self.cutscene.show, self.cutscene.song
        key = (show.demo_index, self.cutscene.tier, surface.get_size(), evolution_demo.song, song)
        lines = self._hints.get(key)
        if lines is None:
            font = get_font(int(13 * min(surface.get_size()) / 240))
            choices = evolution_demo.song_choices()
            which = ("auto" if evolution_demo.song is None
                     else f"{choices.index(evolution_demo.song)}/{len(choices) - 1}"
                     if evolution_demo.song in choices else "?")
            title = (audio.song(song, show.module) or {}).get("title", song) if song else "none"
            width = surface.get_width() - 4
            lines = self._hints[key] = [
                font.render(_fit(font, text, width), False, (255, 255, 255)) for text in (
                    f"{show.demo_index + 1}/{len(PLAYLIST)} {show.title}",
                    f"SONG {which}: {title}",
                    "LEFT/RIGHT UP/DOWN  A SKIP  B EXIT")]
        # under the clock's band while a death's prelude shows the main screen
        y = 2
        cutscene = self.cutscene
        if game_globals.showClock and cutscene.world is not None and cutscene.t < cutscene.prelude_end:
            y += int(20 * runtime_globals.UI_SCALE)
        for line in lines:
            surface.blit(line, (2, y))
            y += line.get_height()

    def handle_event(self, event):
        if not isinstance(event, tuple) or not event or self.cutscene is None:
            return
        action, cutscene = event[0], self.cutscene
        if cutscene.show.demo:
            if action in ("LEFT", "RIGHT"):
                runtime_globals.game_sound.play("menu")
                self.show_demo(cutscene.show.demo_index + (1 if action == "RIGHT" else -1))
                return
            if action in ("UP", "DOWN"):
                # The next song of the library (auto: the module's or the
                # kind's default), on this entry from the start.
                choices = evolution_demo.song_choices()
                at = choices.index(evolution_demo.song) if evolution_demo.song in choices else 0
                evolution_demo.song = choices[(at + (1 if action == "DOWN" else -1)) % len(choices)]
                runtime_globals.game_sound.play("menu")
                self.show_demo(cutscene.show.demo_index)
                return
            if action in ("B", "RCLICK"):
                cutscene.stop()
                return
            if cutscene.holding and action in SKIP_INPUTS:
                cutscene.restart()
                return
        if action in SKIP_INPUTS:
            cutscene.skip()

    def plays_own_input_sounds(self):
        return True


class MainScreen:
    """The main screen as it goes on behind a death evolution's prelude
    (the cutscene's omen, haunt and fade): the background, the menus and
    the clock, the party but the dying pet, and their poop, moving as
    usual; it takes no input and runs none of the pets' care. ``spot`` is
    where the cutscene draws the dying pet: in the middle of the screen
    (owner, 2026-11-03), on the ground it stood on."""

    def __init__(self, hidden=-1):
        from ui.windows.window_background import WindowBackground
        from ui.windows.window_clock import WindowClock
        from ui.windows.window_mainmenu import WindowMenu
        self.background = WindowBackground()
        self.menu = WindowMenu()
        self.clock = WindowClock()
        pets = list(game_globals.pet_list)
        dying = pets[hidden] if 0 <= hidden < len(pets) else None
        self.pets = [pet for pet in pets if pet is not dying]
        w, h = runtime_globals.PET_WIDTH, runtime_globals.PET_HEIGHT
        bottom = dying.y + h if dying is not None else _ground_baseline_y()
        self.spot = pygame.Rect((runtime_globals.SCREEN_WIDTH - w) // 2, bottom - h, w, h)
        #: Pixels kept clear beside the spot, (left, right): what the
        #: cutscene draws past it (a Tamagotchi's skull, ui.evolution.
        #: chi_farewell)
        self.room = (0, 0)

    def update(self):
        """The pets' animation and walking, as the main screen's frames run
        them (GamePet.update without its clock-driven care)."""
        for pet in self.pets:
            pet.update_animation()
            if pet.state in ("moving", "idle"):
                pet.update_idle_movement()
        for poop in game_globals.poop_list:
            poop.update()
        self.background.update()

    def draw(self, surface):
        self.background.draw(surface)
        self.menu.draw(surface)
        if game_globals.showClock:
            self.clock.draw(surface)
        for pet in self.pets:
            x = pet.x
            pet.x = self._aside(x)
            try:
                pet.draw(surface)
            finally:
                pet.x = x
        for poop in game_globals.poop_list:
            poop.draw(surface)

    def _aside(self, x):
        """Where a pet at *x* is drawn: its walk squeezed into the room left
        of the dying pet, or right of it, so none stands on it (drawn only:
        the pet keeps its place)."""
        width, half = runtime_globals.SCREEN_WIDTH, runtime_globals.PET_WIDTH / 2
        centre = x + half
        if centre < width / 2:
            low, high, f = half, self.spot.left - self.room[0] - half, centre / (width / 2)
        else:
            low, high, f = self.spot.right + self.room[1] + half, width - half, (centre - width / 2) / (width / 2)
        f = min(1.0, max(0.0, f))
        # No room left on that side (what the cutscene keeps clear fills it):
        # at the screen's edge
        return int(low + (high - low) * f - half) if high > low else int(low - half)


def _with_world(cutscene):
    """*cutscene*, given the live main screen when it opens on it (a death's
    prelude)."""
    if cutscene.prelude_end > 0:
        try:
            cutscene.world = MainScreen(cutscene.show.pet_index)
        except Exception as error:
            # The game's last frame stands in.
            runtime_globals.game_console.log(f"[Evolution] main screen: {error}")
    return cutscene


def _fit(font, text, width):
    """*text*, cut short with ".." to fit *width* pixels."""
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "..")[0] > width:
        text = text[:-1]
    return text + ".."
