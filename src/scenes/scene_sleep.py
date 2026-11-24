"""
Sleep scene - the lights (UI rework 3.0; utilities/claude/docs/sleep-lights-plan.md,
owner 2026-11-19/20). The old scene put Digimon to sleep and woke them; on
the devices a Digimon sleeps by its own clock and the player switches its
LIGHT, which does what that device does (utils.sleep_rules): at bedtime it
answers the call, and out of it the DM20 naps, the DMX freezes, the iC stays
up in the dark; lights on wake a DM20, disturb a PENC, and leave a DMC
asleep. Each Digimon has its own light (each is its own device's screen).

    the sky        the old scene's art, by the clock: night while anyone's
                   bedtime is on or outside 06:00-18:00, the sunrise when the
                   morning's last sleeper wakes; the theme BLUE at night,
                   YELLOW by day. The city's windows are the party's lights
                   (each Digimon a band of them, going out one by one), with
                   a two-step glow in solid tones; the towers' lattice stays
                   dark, their decks lit, a red beacon on each (1 s on, 1 s
                   off)
    the clock      large LCD digits on their own plate, with the next
                   bedtime or wake time under them
    the switch     one switch on a wall plate (owner, 2026-11-20: two "looks
                   complicated"), for the strip's choice (ALL / ONLY / SEL,
                   its label; ONLY = those whose bedtime is on with their
                   lights still on, and the scene opens in it when anyone
                   calls). It shows ON while any Digimon it acts on has its
                   light on; a press switches them all. With the Settings
                   bedtime (Settings > Wake / Sleep) it works for everyone,
                   marked SETTINGS.
    the strip      a cell dark while its Digimon's light is off; Zz only
                   asleep (amber while tired, awake in the light); a fridge
                   for the frozen; under each, what the next press does to it
                   (moon, nap, fridge, dark, sun, !) and its next time

The scene stays open after a press; EXIT or B leaves.
"""
import os
import random
import time
from datetime import datetime

import pygame

from core import constants, game_globals, runtime_globals
from models.animation import PetFrame
from models.game_pet import global_sleep_times
from scenes.base_scene import BaseScene
from scenes.party_strip import PartyStrip, chosen_pets
from ui import lcd_font, pixel_art, sleep_art
from ui.components.component import UIComponent
from ui.scene_palette import dim, scene_palette
from utils import sleep_rules
from utils.asset_utils import image_load, ui_sprite_path
from utils.module_utils import get_module
from utils.pet_utils import scene_strategy, set_scene_strategy

SCENE = "sleep"
#: The day's hours on the sky (the old scene's art: night at the top, the
#: sunrise 223 px lower)
DAY_FROM, DAY_TO = 6 * 60, 18 * 60
SKY_SLIDE = 223
#: Windows go out (or light) one after another, this far apart (s)
WINDOW_STEP = 0.035
LIT, GLOW1, GLOW2 = (255, 204, 92), (96, 80, 52), (52, 48, 44)
DECK, BEACON = (255, 214, 120), (255, 70, 56)
#: The skyline's towers, (x from, x to, below y): their lattice is not windows
TOWERS = ((40, 72, 44), (146, 170, 84))
DECKS = ([(x, 67) for x in range(38, 66, 3)] + [(x, 41) for x in range(46, 58, 3)]
         + [(x, 24) for x in range(47, 57, 3)] + [(x, 16) for x in (154, 156, 158)]
         + [(x, 31) for x in range(153, 161, 2)] + [(x, 52) for x in range(152, 163, 3)])
BEACONS = ((156, 0), (51, 22))

CLOCK_RECT = (4, 24, 70, 38)
#: The wall plate: one switch (owner, 2026-11-20: two "looks complicated")
PLATE_RECT = (97, 100, 46, 70)
MODE_NOTES = {"all": "ALL: the switch works on everyone",
              "only": "ONLY: those whose bedtime is on, lights still on",
              "sel": "SEL: the Digimon you pick"}
SHORT_NAMES = {"Renamon (X Antibody)": "Renamon X"}


# ---------------------------------------------------------------- the rules
def has_lights(pet):
    return sleep_rules.has_lights(get_module(pet.module))


def alive(pet):
    return pet.state not in ("dead",) and pet.stage > 0


def in_window(pet):
    try:
        return bool(pet.should_sleep())
    except Exception:
        return False


def dark(pet):
    """The pet's screen is dark: its light off, frozen, or a Vital Bracelet
    asleep."""
    if sleep_rules.lights_off(pet) or sleep_rules.frozen(pet):
        return True
    return not has_lights(pet) and pet.state == "nap"


def wants_dark(pet):
    """ONLY: its bedtime is on and its light still on."""
    return (alive(pet) and has_lights(pet) and in_window(pet)
            and not sleep_rules.lights_off(pet) and not sleep_rules.frozen(pet))


def outcome(pet, off):
    if not alive(pet):
        return sleep_rules.NONE
    return sleep_rules.outcome(pet, get_module(pet.module), off, in_window(pet))


def short(pet):
    return SHORT_NAMES.get(pet.name, pet.name)


def minutes(hm):
    try:
        h, m = str(hm).strip().split(":")
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return None


def _hm(value):
    if value is None:
        return None
    if hasattr(value, "strftime"):
        return value.strftime("%H:%M")
    return str(value).strip()


def bedtime(pet):
    glob_sleep, _ = global_sleep_times()
    return _hm(glob_sleep) if glob_sleep is not None else _hm(getattr(pet, "sleeps", None))


def waketime(pet):
    _, glob_wake = global_sleep_times()
    return _hm(glob_wake) if glob_wake is not None else _hm(sleep_rules.wakes(pet))


def next_time(pet):
    """The time shown under a Digimon: when its nap ends, when it wakes,
    or its bedtime."""
    if sleep_rules.frozen(pet) or not alive(pet):
        return None
    until = getattr(pet, "nap_until", None)
    if pet.state == "nap" and until is not None:
        return until.strftime("%H:%M")
    if pet.state in ("nap", "tired") or in_window(pet):
        return waketime(pet)
    return bedtime(pet)


def is_day(now=None):
    """Night outside 06:00-18:00, and while anyone's bedtime is on."""
    now = now or datetime.now()
    clock = now.hour * 60 + now.minute
    if not DAY_FROM <= clock < DAY_TO:
        return False
    return not any(alive(p) and in_window(p) for p in game_globals.pet_list)


def names(pets):
    pets = [short(p) for p in pets]
    if len(pets) == 1:
        return pets[0]
    if len(pets) == 2:
        return f"{pets[0]} and {pets[1]}"
    return f"{len(pets)} Digimon"


# ---------------------------------------------------------------- art
_art = {}


def _ui(name):
    if name not in _art:
        try:
            _art[name] = image_load(ui_sprite_path(name)).convert_alpha()
        except (pygame.error, FileNotFoundError):
            _art[name] = None
    return _art[name]


def _stars():
    if "stars" not in _art:
        sky = _ui("Sleep_Background")
        out = []
        if sky is not None:
            w, h = sky.get_size()
            for y in range(2, min(180, h - 1)):
                for x in range(2, w - 2):
                    c = sky.get_at((x, y))
                    if c.r + c.g + c.b > 520 and all(sky.get_at((x + dx, y)).r < 200 for dx in (-2, 2)):
                        out.append((x, y))
        random.Random(7).shuffle(out)
        _art["stars"] = out
    return _art["stars"]


def _city():
    """The skyline's windows (the holes inside its buildings, the towers'
    lattice left out), each with its two-ring glow over the walls, left to
    right."""
    if "city" in _art:
        return _art["city"]
    sky = _ui("Sleep_Skyline")
    wins = []
    if sky is not None:
        w, h = sky.get_size()
        solid = pygame.mask.from_surface(sky, 10)
        outside = pygame.mask.Mask((w, h))
        stack = [(x, 0) for x in range(w) if not solid.get_at((x, 0))]
        while stack:
            x, y = stack.pop()
            if outside.get_at((x, y)) or solid.get_at((x, y)):
                continue
            outside.set_at((x, y))
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < w and 0 <= ny < h and not outside.get_at((nx, ny)):
                    stack.append((nx, ny))
        holes = pygame.mask.Mask((w, h), fill=True)
        holes.erase(solid, (0, 0))
        holes.erase(outside, (0, 0))
        for comp in holes.connected_components():
            r = comp.get_bounding_rects()[0]
            if comp.count() > 12:
                continue
            if any(a <= r.centerx <= b and r.centery >= below for a, b, below in TOWERS):
                continue
            grown = pygame.mask.Mask((w, h))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                grown.draw(comp, (dx, dy))
            grown2 = pygame.mask.Mask((w, h))
            for dx in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1, 2):
                    if abs(dx) + abs(dy) <= 2:
                        grown2.draw(comp, (dx, dy))
            ring1 = grown.copy()
            ring1.erase(comp, (0, 0))
            ring1 = ring1.overlap_mask(solid, (0, 0))
            ring2 = grown2.copy()
            ring2.erase(grown, (0, 0))
            ring2.erase(comp, (0, 0))
            ring2 = ring2.overlap_mask(solid, (0, 0))
            box = r.inflate(6, 6).clip(pygame.Rect(0, 0, w, h))
            glow = pygame.Surface((w, h), pygame.SRCALPHA)
            glow.blit(ring2.to_surface(setcolor=GLOW2 + (255,), unsetcolor=(0, 0, 0, 0)), (0, 0))
            glow.blit(ring1.to_surface(setcolor=GLOW1 + (255,), unsetcolor=(0, 0, 0, 0)), (0, 0))
            hole = comp.to_surface(setcolor=LIT + (255,), unsetcolor=(0, 0, 0, 0))
            wins.append({"x": r.centerx, "glow": (glow.subsurface(box).copy(), box.topleft),
                         "hole": (hole.subsurface(r).copy(), r.topleft)})
        wins.sort(key=lambda d: d["x"])
    _art["city"] = wins
    return wins


def lcd(text, dot=1, ink=(230, 230, 230)):
    return lcd_font.lcd_text(text, dot=dot, ink=ink)


def cut_polygon(rect, cut):
    x, y, w, h = rect
    return [(x + cut, y), (x + w - 1 - cut, y), (x + w - 1, y + cut), (x + w - 1, y + h - 1 - cut),
            (x + w - 1 - cut, y + h - 1), (x + cut, y + h - 1), (x, y + h - 1 - cut), (x, y + cut)]


def _palette(manager):
    return scene_palette(manager.theme, manager.get_theme_colors())


# ---------------------------------------------------------------- components
class SleepSky(UIComponent):
    """The whole screen behind the frame: sky, stars, the city's lights."""

    def __init__(self, scene):
        super().__init__(0, 0, 240, 240)
        self.scene = scene
        self.is_dynamic = True
        self.day = 1.0 if scene.day else 0.0
        self.day_to = self.day
        self.windows = {}          # window index -> (was lit, is lit, from when)
        self._key = None

    def slide_to(self, day):
        self.day_to = 1.0 if day else 0.0

    def update(self):
        dt = 1.0 / max(1, constants.FRAME_RATE)
        if self.day != self.day_to:
            self.day = min(self.day_to, self.day + dt) if self.day_to > self.day else max(self.day_to, self.day - dt)
        now = time.monotonic()
        lit = self._owners_lit()
        wins = _city()
        for k, win in enumerate(wins):
            want = lit[win["owner"]] if win["owner"] < len(lit) else True
            state = self.windows.get(k)
            if state is None:
                state = self.windows[k] = (want, want, 0.0)
            if state[1] != want:
                state = self.windows[k] = (state[1], want, now + (k % 23) * WINDOW_STEP)
        night = self.day < 0.5
        stars = _stars()
        star = int(now / 0.9) % len(stars) if stars and self.day < 0.4 else None
        glint = star is not None and (now % 0.9) / 0.9 < 0.55
        key = (round(self.day, 3), tuple(self._lit_now(k, now) for k in range(len(wins))) if night else (),
               int(now) % 2 if night else 0, star if glint else None)
        if key != self._key:
            self._key = key
            self.needs_redraw = True

    def _owners_lit(self):
        party = game_globals.pet_list
        n = max(1, len(party))
        for k, win in enumerate(_city()):
            win["owner"] = min(n - 1, k * n // max(1, len(_city())))
        return [alive(p) and not dark(p) or (p.stage <= 0 and p.state != "dead") for p in party] or [True]

    def _lit_now(self, k, now):
        state = self.windows.get(k)
        if state is None:
            return True
        return state[1] if now >= state[2] else state[0]

    def render(self):
        canvas = pygame.Surface((240, 240))
        sky = _ui("Sleep_Background")
        if sky is not None:
            canvas.blit(sky, (0, int(-SKY_SLIDE * self.day)))
        now = time.monotonic()
        stars = _stars()
        if stars and self.day < 0.4 and (now % 0.9) / 0.9 < 0.55:
            x, y = stars[int(now / 0.9) % len(stars)]
            y -= int(SKY_SLIDE * self.day)
            canvas.fill((255, 255, 230), (x - 1, y, 3, 1))
            canvas.fill((255, 255, 230), (x, y - 1, 1, 3))
        night = self.day < 0.5
        wins = _city()
        shown = [w for k, w in enumerate(wins) if night and self._lit_now(k, now)]
        for win in shown:
            canvas.blit(*win["hole"])
        skyline = _ui("Sleep_Skyline")
        if skyline is not None:
            canvas.blit(skyline, (0, 0))
        if night:
            for win in shown:
                canvas.blit(*win["glow"])
            for x, y in DECKS:
                canvas.fill(DECK, (x, y, 1, 1))
            if int(now) % 2 == 0:
                for x, y in BEACONS:
                    canvas.fill(BEACON, (x, y, 2, 2))
        scale = self.manager.ui_scale if self.manager else 1
        return pixel_art.upscale(canvas, scale)


class ClockPlate(UIComponent):
    """The time in large LCD digits on its own dark plate, and the next
    bedtime or wake time ahead in the party."""

    def __init__(self):
        super().__init__(*CLOCK_RECT)
        self.is_dynamic = True
        self._key = None

    def update(self):
        now = datetime.now()
        key = (now.hour, now.minute, self._next(now), self.manager.theme if self.manager else None)
        if key != self._key:
            self._key = key
            self.needs_redraw = True

    @staticmethod
    def _next(now):
        clock = now.hour * 60 + now.minute
        events = []
        for pet in game_globals.pet_list:
            if not alive(pet):
                continue
            for kind, hm in (("moon", bedtime(pet)), ("sun", waketime(pet))):
                m = minutes(hm)
                if m is not None:
                    events.append(((m - clock) % 1440 or 1440, kind, hm))
        if not events:
            return None
        events.sort()
        return events[0][1:]

    def render(self):
        w, h = CLOCK_RECT[2], CLOCK_RECT[3]
        canvas = pygame.Surface((w, h), pygame.SRCALPHA)
        palette = _palette(self.manager) if self.manager else None
        plate = (16, 18, 26)
        pts = cut_polygon((0, 0, w, h), 3)
        pygame.draw.polygon(canvas, plate, pts)
        rim = dim(palette["line"], 0.35, plate) if palette else (60, 70, 96)
        pygame.draw.polygon(canvas, rim, pts, 1)
        now = datetime.now()
        text = f"{now.hour:02d}:{now.minute:02d}"
        digits = lcd(text, dot=3, ink=(236, 242, 255))
        shadow = lcd(text, dot=3, ink=(60, 70, 96))
        dx = (w - digits.get_width()) // 2
        canvas.blit(shadow, (dx + 1, 4))
        canvas.blit(digits, (dx, 3))
        upcoming = self._next(now)
        if upcoming:
            kind, hm = upcoming
            icon = sleep_art.icon(kind)
            label = lcd(hm, ink=(170, 180, 200))
            tx = (w - (label.get_width() + icon.get_width() + 3)) // 2
            canvas.blit(icon, (tx, h - 11))
            canvas.blit(label, (tx + icon.get_width() + 3, h - 12))
        scale = self.manager.ui_scale if self.manager else 1
        return pixel_art.upscale(canvas, scale)


class SwitchPlate(UIComponent):
    """The wall plate behind the rockers."""

    def __init__(self, scene):
        super().__init__(*PLATE_RECT)
        self.scene = scene

    def render(self):
        x, y, w, h = PLATE_RECT
        canvas = pygame.Surface((w, h), pygame.SRCALPHA)
        P = _palette(self.manager)
        pts = cut_polygon((0, 0, w, h), 5)
        pygame.draw.polygon(canvas, P["panel"], pts)
        canvas.fill(P["panel_light"], (5, 1, w - 10, 1))
        canvas.fill(P["panel_shadow"], (5, h - 2, w - 10, 1))
        pygame.draw.polygon(canvas, P["line"], pts, 1)
        canvas.fill(P["panel_shadow"], (w // 2 - 1, 4, 1, 1))          # the screws
        canvas.fill(P["panel_shadow"], (w // 2 - 1, h - 5, 1, 1))
        if self.scene.override():
            note = lcd("SETTINGS", ink=dim(P["icon"], 0.4, P["background"]))
            canvas.blit(note, (w // 2 - note.get_width() // 2, h - 10))
        scale = self.manager.ui_scale if self.manager else 1
        return pixel_art.upscale(canvas, scale)


class Rocker(UIComponent):
    """One rocker of the plate: its label above, ON up while any Digimon it
    acts on has its light on. A or a tap switches them."""
    WIDTH, HEIGHT = 26, 51

    def __init__(self, scene, index, x, y):
        super().__init__(x, y - 11, self.WIDTH, self.HEIGHT)
        self.scene = scene
        self.index = index
        self.focusable = True
        self.description = ""
        self.flipped_at = -9.0
        self._key = None

    def update(self):
        super().update()
        key = (self.scene.rocker_up(self.index), self.scene.rocker_label(self.index), self.focus_visible(),
               time.monotonic() - self.flipped_at < 0.15, self.manager.theme if self.manager else None)
        if key != self._key:
            self._key = key
            self.needs_redraw = True

    def handle_event(self, event):
        if not self.visible:
            return False
        if event[0] == "A":
            self.scene.press(self.index)
            return True
        return False

    def handle_mouse_click(self, pos, button):
        if not self.visible:
            return False
        self.scene.press(self.index)
        return True

    def press_rect(self, pos=None):
        """ui.press: the rocker itself (the two halves inside its frame), not
        its label above nor the plate's border beside it."""
        scale = self.manager.ui_scale if self.manager else 1
        return pygame.Rect(self.rect.x + 2 * scale, self.rect.y + 13 * scale,
                           (self.WIDTH - 4) * scale, 36 * scale)

    def render(self):
        w, h = self.WIDTH, self.HEIGHT
        canvas = pygame.Surface((w, h), pygame.SRCALPHA)
        P = _palette(self.manager)
        up = self.scene.rocker_up(self.index)
        if time.monotonic() - self.flipped_at < 0.15:
            up = not up
        focus = self.focus_visible()
        label = lcd(self.scene.rocker_label(self.index), ink=P["highlight"] if focus else P["icon"])
        canvas.blit(label, (w // 2 - label.get_width() // 2, 0))
        r = pygame.Rect(0, 11, w, 40)
        canvas.fill(P["panel_shadow"], r)
        if focus:
            pygame.draw.rect(canvas, P["highlight"], r, 1)
        hi, lo = P["icon"], dim(P["icon"], 0.55, P["background"])
        half = r.h // 2
        top = pygame.Rect(r.x + 2, r.y + 2, r.w - 4, half - 2)
        bottom = pygame.Rect(r.x + 2, r.y + half, r.w - 4, half - 2)
        canvas.fill(hi if up else lo, top)
        canvas.fill(lo if up else hi, bottom)
        canvas.fill((255, 255, 255), (top.x + 2, top.y + 1, top.w - 4, 1) if up else
                    (bottom.x + 2, bottom.bottom - 2, bottom.w - 4, 1))
        faint = dim(P["icon"], 0.5, P["background"])
        on = lcd("ON", ink=(255, 220, 120) if up else faint)
        off = lcd("OFF", ink=(150, 200, 255) if not up else faint)
        canvas.blit(on, (r.centerx - on.get_width() // 2, r.y + 4))
        canvas.blit(off, (r.centerx - off.get_width() // 2, r.bottom - 12))
        scale = self.manager.ui_scale if self.manager else 1
        return pixel_art.upscale(canvas, scale)


# ---------------------------------------------------------------- the scene
class SceneSleep(BaseScene):
    TITLE = "SLEEP"
    MOTIF = None

    def __init__(self) -> None:
        self.day = is_day()
        self.THEME = "YELLOW" if self.day else "BLUE"
        self.rockers = []
        self.strip = None
        super().__init__()
        # Opens on the switch
        self.ui_manager.set_focused_component(self.rockers[0])
        runtime_globals.game_console.log("[SceneSleep] lights scene opened")

    # ------------------------------------------------------------ setup
    def setup_content(self):
        # The mode it opens in: ONLY while anyone wants the lights off (not
        # over a hand selection made elsewhere)
        if not runtime_globals.selected_pets:
            set_scene_strategy(SCENE, 1 if any(wants_dark(p) for p in game_globals.pet_list) else 0)
        # The sky goes under the frame's layer (UIManager draws its static
        # layer first and the per-frame components over it): added for its
        # manager and scaled rect, then drawn by the scene itself.
        self.ui_manager.remove_component(self.background)
        self.sky = SleepSky(self)
        self.ui_manager.add_component(self.sky)
        self.ui_manager.components.remove(self.sky)
        self.clock = ClockPlate()
        self.ui_manager.add_component(self.clock)
        self.plate = SwitchPlate(self)
        self.ui_manager.add_component(self.plate)
        # One switch: the strip's choice (1), or everyone with the Settings
        # bedtime (0)
        x, y, w, _ = PLATE_RECT
        self.rockers = [Rocker(self, 0 if self.override() else 1, x + w // 2 - 13, y + 14)]
        for rocker in self.rockers:
            self.ui_manager.add_component(rocker)
        self.strip = PartyStrip(takers=self._takers, meter=lambda pet: None, pose=self._pose,
                                note=self._note, mode_notes=MODE_NOTES, verb="sleep", scene=SCENE)
        selector = self.strip.selector
        selector.decorate = self._decorate
        selector.show_hearts_row = True
        self.ui_manager.add_component(selector)
        self.strip.on_refresh = self._dress_strip
        self.strip.start()

    @staticmethod
    def override():
        glob_sleep, glob_wake = global_sleep_times()
        return glob_sleep is not None and glob_wake is not None

    # ------------------------------------------------------------ who
    def _takers(self, chosen):
        pets = [p for p in chosen if alive(p) and has_lights(p)]
        if scene_strategy(SCENE) == 1 and not runtime_globals.selected_pets:
            pets = [p for p in pets if wants_dark(p)]
        return pets

    def targets(self, index):
        """The Digimon the switch acts on: 0 everyone with a light (the
        Settings bedtime), 1 the strip's choice."""
        if index == 0 or self.override():
            return [p for p in game_globals.pet_list if alive(p) and has_lights(p)]
        return self._takers(chosen_pets())

    def rocker_up(self, index):
        return any(outcome(p, True) != sleep_rules.NONE for p in self.targets(index))

    def rocker_label(self, index):
        if index == 0:
            return "ALL"
        return {"all": "ALL", "only": "ONLY", "sel": "SEL"}.get(self.strip.mode() if self.strip else "all", "ALL")

    def active_rocker(self):
        """The switch whose press the strip previews."""
        return self.rockers[0].index

    # ------------------------------------------------------------ pressing
    def press(self, index):
        pets = self.targets(index)
        off = self.rocker_up(index)
        done = []
        for pet in pets:
            result = pet.switch_lights(off)
            if result != sleep_rules.NONE:
                done.append((pet, result))
        if not done:
            runtime_globals.game_sound.play("cancel")
            return
        runtime_globals.game_sound.play("menu")
        for rocker in self.rockers:
            if rocker.index == index or self.override():
                rocker.flipped_at = time.monotonic()
        # ONLY with nobody left wanting the lights off: back to ALL
        if scene_strategy(SCENE) == 1 and not any(wants_dark(p) for p in game_globals.pet_list):
            set_scene_strategy(SCENE, 0)
        self.strip.refresh()
        runtime_globals.game_console.log(
            "[SceneSleep] lights %s: %s" % ("off" if off else "on", ", ".join(f"{p.name} {r}" for p, r in done)))

    def summary(self, index):
        """The bar's line for a rocker: what its press would do."""
        off = self.rocker_up(index)
        groups = {}
        for pet in self.targets(index):
            result = outcome(pet, off)
            if result != sleep_rules.NONE:
                groups.setdefault(result, []).append(pet)
        if not groups:
            return "Nobody's light to switch" if not self.targets(index) else "Nothing to switch"
        parts = []
        for result, pets in groups.items():
            _, one, many = sleep_art.OUTCOMES[result]
            verb = one if len(pets) == 1 else many
            if result == sleep_rules.NAPS:
                hours = sleep_rules.nap_minutes(get_module(pets[0].module)) / 60.0
                verb += " %g h" % hours
            parts.append(f"{names(pets)} {verb}")
        text = ("Off: " if off else "On: ") + ", ".join(parts)
        if self.override():
            text = "Settings bedtime. " + text
        return text

    # ------------------------------------------------------------ the strip
    def _note(self, pet):
        name = short(pet)
        if not has_lights(pet):
            return f"{name} sleeps by itself ({bedtime(pet)}-{waketime(pet)})"
        if sleep_rules.frozen(pet):
            return f"{name} is frozen: lights on thaws it"
        if pet.state == "nap":
            until = getattr(pet, "nap_until", None)
            end = until.strftime("%H:%M") if until is not None else waketime(pet)
            return f"{name} sleeps until {end}" + ("" if dark(pet) else " (lights on)")
        if pet.state == "tired" or wants_dark(pet):
            return f"{name} wants the lights off"
        if dark(pet):
            return f"{name} is awake in the dark"
        return f"{name} goes to bed at {bedtime(pet)}"

    def _pose(self, pet):
        """A tired Digimon: its device's tired look (nap and idle in turn
        where it is awake, "Lights Off"; nap frames where it has fallen
        asleep in the light)."""
        if pet.state != "tired":
            return None
        if sleep_rules.rule(get_module(pet.module)) == sleep_rules.LIGHTS_OFF:
            return [PetFrame.NAP1, PetFrame.IDLE1]
        return [PetFrame.NAP1, PetFrame.NAP2]

    def _dress_strip(self):
        """Dark cells, fridges."""
        selector = self.strip.selector
        party = game_globals.pet_list
        selector.set_dark_cells([i for i, p in enumerate(party) if alive(p) and dark(p)])
        now = time.monotonic()
        pictures = {}
        for i, pet in enumerate(party):
            if sleep_rules.frozen(pet):
                art = sleep_art.fridge_for(pet, 16, now)
                if art is not None:
                    pictures[i] = art
        selector.set_pictures(pictures)
        selector.needs_redraw = True

    def _decorate(self, canvas, index, cx, top, box, phase):
        """Over a Digimon its Zz; under it the next press's outcome and its
        next time."""
        party = game_globals.pet_list
        if not 0 <= index < len(party):
            return
        pet = party[index]
        if not alive(pet):
            return
        if pet.state == "nap" and not sleep_rules.frozen(pet):
            sleep_art.zz(canvas, int(cx) + box // 2 - 6, top - box // 2 + 6, phase)
        elif pet.state == "tired":
            sleep_art.zz(canvas, int(cx) + box // 2 - 6, top - box // 2 + 6, phase, color=sleep_art.TIRED_COLOR)
        parts = []
        rocker = self.active_rocker()
        if any(pet is p for p in self.targets(rocker)):
            result = outcome(pet, self.rocker_up(rocker))
            if result != sleep_rules.NONE:
                name = sleep_art.OUTCOMES[result][0]
                if name == "nap":
                    hours = sleep_rules.nap_minutes(get_module(pet.module)) // 60
                    parts.append(lcd(f"{hours}h", ink=(255, 220, 120)))
                else:
                    parts.append(sleep_art.icon(name))
        hm = next_time(pet)
        if hm:
            parts.append(lcd(hm, ink=(214, 214, 220)))
        parts = [p for p in parts if p is not None]
        if not parts:
            return
        width = sum(s.get_width() for s in parts) + 2 * (len(parts) - 1)
        x = int(cx) - width // 2
        y = top + box // 2 + 1
        for s in parts:
            canvas.blit(s, (x, y + (8 - s.get_height()) // 2 if s.get_height() < 8 else y))
            x += s.get_width() + 2

    # ------------------------------------------------------------ loop
    def update(self):
        # The sky: the sunrise when the night is over, the dusk when it comes
        day = is_day()
        if day != self.day:
            self.day = day
            self.sky.slide_to(day)
            self.ui_manager.start_color_animation("YELLOW" if day else "BLUE")
        for rocker in self.rockers:
            rocker.description = self.summary(rocker.index)
        if self.strip:
            self.strip.update()
            self._dress_strip_if_changed()
        self.sky.update()
        super().update()

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((0, 0, 0))
        self.window_background.draw(surface)
        self.sky.draw(surface)
        self.ui_manager.draw(surface)

    def _dress_strip_if_changed(self):
        party = game_globals.pet_list
        now = time.monotonic()
        key = (tuple((id(p), p.state, dark(p), sleep_rules.frozen(p),
                      now - getattr(p, "_rt_frozen_at", -99.0) < sleep_art.FRIDGE_OPEN) for p in party),
               self.active_rocker(), tuple(self.rocker_up(r.index) for r in self.rockers),
               datetime.now().minute)
        if key != getattr(self, "_strip_key", None):
            self._strip_key = key
            self._dress_strip()

    def handle_event(self, event) -> bool:
        if event[0] == "SELECT" and self.strip and not self.override():
            self.strip.switch_mode()
            return True
        return super().handle_event(event)
