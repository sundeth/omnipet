"""
Battle tabs (UI rework 3.0, 2026-11-14) - SceneBattle's first level, in
place of the 2026-11-12 menu (battle_views/menu_view.py, removed 2026-11-21).

The owner approved the design from mockups on 2026-11-13/14
(utilities/claude/ui_rework/battle_tabs_mockups.py; the plan is
utilities/claude/docs/battle-scene-plan.md): every battle in this scene, its
first level three tabs, each already its first screen.

    ADVENTURE  a header (a dusk sky in the scene's reds, a low sun, three hill
               layers drifting at their own speeds, the flag, only its cloth
               waving) over the modules to fight in, two columns of cards:
               the module's BattleIcon whole at 48x48, its name, where it
               continues ("Area 3-2", utils.journey_progress) and a bar of
               the areas behind. A card opens what the old module choice's GO
               opened (its journeys, or its areas). More than four modules:
               the cards scroll by rows under the header.
    ARENA      the season's header (the stadium at night, pennants waving,
               fireworks in turn, stars), the gold BATTLE button and TEAM,
               RANKS, HISTORY, RULES, each opening its screen
               (arena_screens).
    LINK       LOCAL (versus), D-COM, WIFICOM, WIFI, DISCORD (their screens:
               link_device_views, link_net_views, over the connect_views'
               flows as cores, link_core), EVENT (the party's Event
               Communication); all in this scene.

ARMOR is shown nowhere (owner, 2026-11-14) until it has a new home. JOGRESS is
in the Status scene; the Specials hub's doors are in the Library, Shop, LINK
and Training.

Built on the training's MinigameGrid (its opt-ins: a free layout, on_turn,
slide, decor, a scroll area): the tiles arrive in turn, the cursor's corners
slide, the focused tile lifts and bobs, a press flashes and swells it, the
description bar describes it. Left/right past the pane's edge, L/R and a
sideways swipe turn the tab, the pane sliding in from that side; a tap on a
tab opens it. The tab and each tab's tile last used are remembered for the
session. Everything at 1x, scaled whole.
"""
import math

import pygame

from core import constants, game_globals, runtime_globals
from ui import pixel_art, scene_backdrop
from ui import press
from ui.components.component import UIComponent
from ui.components.minigame_grid import Card, MinigameGrid
from ui.minigame_icons import BATTLE_FOLDER, load_icon
from ui.scene_palette import dim, scene_palette
from ui.ui_constants import TEXT_FONT, TITLE_FONT
from utils.asset_utils import base_font, image_load
from utils.scene_utils import change_scene

GOLD = (255, 214, 92)
WHITE = (255, 255, 255)
SHADOW = (20, 10, 16)
KEY = (255, 0, 255)

#: The tabs: (key, label)
TABS = (("adventure", "ADVENTURE"), ("arena", "ARENA"), ("link", "LINK"))
#: The tab strip (1x): the plates 20 high, the open one 3 taller, a line under
TABS_RECT = (4, 26, 232, 24)
TAB_H = 20
#: The pane the tabs show (1x)
PANE = (4, 53, 232, 171)

#: ADVENTURE: the header, the module cards (two columns), where they scroll
ADV_HEADER = (0, 0, 232, 40)
ADV_CARD = (115, 62)
ADV_TOP, ADV_STEP_X, ADV_STEP_Y = 44, 117, 65
ADV_AREA = (0, 44, 232, 127)
#: ARENA: the header, BATTLE, the small tiles (key, label, width)
ARENA_HEADER = (0, 0, 232, 82)
ARENA_BATTLE = (0, 86, 232, 42)
ARENA_SMALL_Y, ARENA_SMALL_H = 132, 38
ARENA_SMALL = (("team", "TEAM", 64), ("ranks", "RANKS", 54), ("history", "HISTORY", 54),
               ("rules", "RULES", 54))
ARENA_TEXT = {
    "battle": "Find an opponent for your team",
    "team": "Build the team you send",
    "ranks": "The season's table",
    "history": "Your team's battles this season",
    "rules": "Dates, prizes and restrictions",
}
#: LINK: (key, label, Connect sprite or None, description); tiles 115x53
LINKS = (
    ("local", "LOCAL", "Connect_LocalBattle", "Two of your Digimon battle"),
    ("dcom", "D-COM", "Connect_DCom", "A real device on the adapter"),
    ("wificom", "WIFICOM", "Connect_WifiCom", "A real device over WiFiCom"),
    ("wifi", "WIFI", "Connect_LocalWifi", "Another Omnipet nearby"),
    ("discord", "DISCORD", None, "A battle over Discord"),
    ("event", "EVENT", None, "Event Communication"),
)
LINK_CARD = (115, 53)
LINK_STEP_X, LINK_STEP_Y = 117, 56


# ---------------------------------------------------------------- helpers
def _fonts():
    return base_font(TITLE_FONT, 16), base_font(TEXT_FONT, 16)


def _text(string, color, big=False):
    font = _fonts()[0 if big else 1]
    return font.render(string, False, color)


def _title(surface, word, pos, color, big=True):
    """A word with its dark drop shadow, as the mockup's titles."""
    surface.blit(_text(word, SHADOW, big), (pos[0] + 1, pos[1] + 1))
    surface.blit(_text(word, color, big), pos)


def _mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a[:3], b[:3]))


def _plate_colors(palette, lit=False, line=None, fill=None):
    """The reworked menus' plate colours (MinigameGrid's tiles)."""
    line = line or (palette["highlight"] if lit else palette["line"])
    fill = fill or (dim(palette["panel"], 0.3, palette["panel_shadow"]) if lit else palette["panel_shadow"])
    return (line, palette["panel_light"] if lit else palette["panel"], fill,
            dim(palette["panel_shadow"], 0.45, (0, 0, 0)))


def _picture(size, paint):
    out = pygame.Surface(size, pygame.SRCALPHA)
    paint(out)
    return out


def _sprite_crop(name, crop=None):
    sprite = pixel_art.base_sprite(name)
    if sprite is None:
        return None
    if crop:
        sprite = sprite.subsurface(pygame.Rect(crop).clip(sprite.get_rect())).copy()
    bounds = sprite.get_bounding_rect()
    return sprite.subsurface(bounds).copy() if bounds.w and bounds.h else sprite


# ---------------------------------------------------------------- the tab strip
class TabStrip(UIComponent):
    """The three tabs under the title bar: a plate each, the open one 3 px
    taller and lit, a line under them. Not focusable: the arrows past the
    pane's edge and L/R turn the tabs; a tap or a click opens one."""

    def __init__(self, labels, on_pick):
        super().__init__(*TABS_RECT)
        self.labels = list(labels)
        self.on_pick = on_pick
        self.index = 0
        self.focusable = False
        self.is_dynamic = True
        #: ui.press: the tab that opens is pressed here, by key or by tap
        self.own_press = True

    def set_index(self, index):
        if index != self.index:
            self.index = index
            self.needs_redraw = True
            if self.manager:
                press.play(self.manager, self.screen_rect(index))

    def _tab_rect(self, i):
        n = len(self.labels)
        w = (TABS_RECT[2] - 2 * (n - 1)) // n
        return pygame.Rect(i * (w + 2), 0, w, TAB_H + (3 if i == self.index else 0))

    def handle_mouse_click(self, pos, button="LCLICK"):
        if button != "LCLICK" or not self.visible:
            return False
        scale = self.manager.ui_scale if self.manager else 1
        lx, ly = (pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale
        for i in range(len(self.labels)):
            if self._tab_rect(i).inflate(0, 4).collidepoint(lx, ly):
                if i != self.index and self.on_pick:
                    self.on_pick(i)
                return True
        return False

    def handle_event(self, event):
        return False

    def screen_rect(self, i):
        """Tab *i* on screen."""
        scale = self.manager.ui_scale if self.manager else 1
        local = self._tab_rect(i)
        return pygame.Rect(self.rect.x + local.x * scale, self.rect.y + local.y * scale,
                           local.w * scale, local.h * scale)

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        w, h = TABS_RECT[2], TABS_RECT[3]
        canvas = pygame.Surface((w, h))
        palette = scene_palette(self.manager.theme, self.manager.get_theme_colors()) if self.manager else None
        ground = scene_backdrop.area(self) if self.manager else None
        canvas.fill(KEY if ground is not None else (palette or {}).get("background", (0, 0, 0)))
        if palette:
            for i, label in enumerate(self.labels):
                rect = self._tab_rect(i)
                on = i == self.index
                canvas.blit(pixel_art.bevel_shape(rect.w, rect.h, _plate_colors(palette, on),
                                                  left="point", right="point", cut=4), rect.topleft)
                text = _text(label, palette["highlight"] if on else palette["line"])
                canvas.blit(text, (rect.centerx - text.get_width() // 2, rect.y + 11 - text.get_height() // 2))
            canvas.fill(palette["line"], (0, h - 1, w, 1))
        self.needs_redraw = False
        scaled = pixel_art.upscale(canvas, scale)
        if ground is not None and ground.get_size() == scaled.get_size():
            scaled.set_colorkey(KEY)
            ground.blit(scaled, (0, 0))
            return ground
        return scaled


# ---------------------------------------------------------------- the headers
class AdventureHeader:
    """The ADVENTURE header (232x40 on its plate): a banded dusk sky in the
    scene's reds, a low sun, three hill layers drifting at their own speeds
    (pre-rendered, each a strip that repeats), the flag at the right with
    only its cloth waving, ADVENTURE in the title font. Owner, 2026-11-13: not
    natural colours, they took the eye off the module icons."""

    SKY = ((46, 24, 40), (74, 30, 44), (112, 40, 48), (160, 58, 52))
    #: (colour, base as a part of the height, amplitude, two periods, px/s);
    #: the periods divide REPEAT, so each strip repeats
    HILLS = (((96, 36, 52), 0.58, 6, 92, 69, 3.5), ((64, 26, 42), 0.74, 5, 69, 92, 8.0),
             ((38, 18, 30), 0.90, 3, 46, 69, 12.5))
    REPEAT = 276

    def __init__(self, palette):
        self.rect = pygame.Rect(ADV_HEADER)
        self.inner = self.rect.inflate(-6, -6)
        w, h = self.inner.size
        self.plate = pixel_art.bevel_shape(self.rect.w, self.rect.h, _plate_colors(palette),
                                           left="point", right="point", cut=5)
        self.sky = pygame.Surface((w, h))
        band = h * 0.62 / len(self.SKY)
        for i, color in enumerate(self.SKY):
            self.sky.fill(color, (0, int(i * band), w, h))
        sun = (w - 82, int(h * 0.55))
        pygame.draw.circle(self.sky, (255, 190, 90), sun, 9)
        pygame.draw.circle(self.sky, (255, 226, 150), sun, 6)
        self.hills = []
        for color, base, amp, p1, p2, speed in self.HILLS:
            strip = pygame.Surface((self.REPEAT + w, h))
            strip.fill(KEY)
            for x in range(strip.get_width()):
                y = int(h * base + amp * math.sin(2 * math.pi * x / p1) + amp * 0.5 * math.sin(2 * math.pi * x / p2))
                strip.fill(color, (x, y, 1, h - y))
            strip.set_colorkey(KEY, pygame.RLEACCEL)
            self.hills.append((strip, speed))
        pole = load_icon("flag_pole", BATTLE_FOLDER)
        cloth = load_icon("flag_cloth", BATTLE_FOLDER)
        self.pole = pole[0] if pole else None
        self.cloth = (cloth[2] or [cloth[0]], cloth[3]) if cloth else None
        fw, fh = self.pole.get_size() if self.pole else (0, 0)
        self.flag_at = (w - 40 - fw // 2, h - fh - 3)
        self.land = pygame.Surface((w, h))
        self.title = pygame.Surface((120, 20), pygame.SRCALPHA)
        _title(self.title, "ADVENTURE", (0, 0), palette["text"])
        self.mark = palette["highlight"]

    def key(self, ms):
        return ms // 50

    def draw(self, canvas, x, ms, marks=(False, False)):
        land = self.land
        land.blit(self.sky, (0, 0))
        w, h = land.get_size()
        for strip, speed in self.hills:
            land.blit(strip, (0, 0), (int(ms * speed / 1000) % self.REPEAT, 0, w, h))
        if self.pole is not None:
            land.blit(self.pole, self.flag_at)
        if self.cloth is not None:
            frames, frame_ms = self.cloth
            land.blit(frames[(ms // max(1, frame_ms)) % len(frames)], self.flag_at)
        canvas.blit(self.plate, (x + self.rect.x, self.rect.y))
        canvas.blit(land, (x + self.inner.x, self.inner.y))
        canvas.blit(self.title, (x + self.rect.x + 10, self.rect.y + 12))
        # More modules above or below the two rows shown: a small arrow
        right = x + self.rect.right - 12
        for shown, top, step in ((marks[0], self.rect.y + 8, 1), (marks[1], self.rect.bottom - 11, -1)):
            if shown:
                for i in range(3):
                    width = 1 + 2 * i
                    row = top + i if step > 0 else top + 2 - i
                    canvas.fill(self.mark, (right + 2 - i, row, width, 1))


class ArenaHeader:
    """The ARENA header (232x82 on its plate): a night sky, stars twinkling
    slowly, fireworks going off in turn (single pixels: the flash rule), the
    stadium of Connect_Arena with four pennants waving on its rim (cloth
    only), no ground bar; the text at the left. *live* False: grey, the
    flags down, no fireworks."""

    SKY = ((18, 16, 48), (30, 22, 70), (50, 30, 92), (78, 40, 104))
    SKY_GREY = ((16, 16, 22), (22, 22, 30), (28, 28, 38), (34, 34, 46))
    #: (start in the 6 s cycle, x, y in the header, colour)
    FIREWORKS = ((0.2, 150, 16, (255, 214, 92)), (1.9, 206, 12, (120, 220, 255)),
                 (3.4, 176, 9, (255, 130, 150)), (4.6, 128, 12, (150, 255, 170)))
    PENNANTS = ((255, 80, 80), GOLD, (110, 200, 255), (255, 80, 80))

    def __init__(self, palette, lines, live=True):
        self.rect = pygame.Rect(ARENA_HEADER)
        self.inner = self.rect.inflate(-6, -6)
        w, h = self.inner.size
        self.live = live
        self.plate = pixel_art.bevel_shape(self.rect.w, self.rect.h, _plate_colors(palette),
                                           left="point", right="point", cut=5)
        sky = self.SKY if live else self.SKY_GREY
        self.sky_colors = sky
        self.sky = pygame.Surface((w, h))
        band = h / len(sky)
        for i, color in enumerate(sky):
            self.sky.fill(color, (0, int(i * band), w, h))
        stadium = _sprite_crop("Connect_Arena", (12, 11, 66, 36))
        if stadium is not None and not live:
            stadium = pixel_art.tint(stadium, (90, 90, 100))
        self.stadium = stadium
        sw, sh = stadium.get_size() if stadium else (66, 30)
        self.stadium_at = (168 - sw // 2, h - sh - 4)
        ax = self.stadium_at[0]
        self.poles = [(ax + 5, 0), (ax + 22, 1), (ax + sw - 25, 2), (ax + sw - 8, 3)]
        self.stars = [((i * 53 + 17) % w, (i * 29 + 5) % (h - 24)) for i in range(14)]
        self.land = pygame.Surface((w, h))
        self.text = pygame.Surface((110, h), pygame.SRCALPHA)
        _title(self.text, "ARENA", (0, 0), GOLD if live else (150, 150, 160))
        for i, (line, color) in enumerate(lines):
            _title(self.text, line, (0, 17 + i * 12), color, big=False)

    def key(self, ms):
        return ms // 50

    def draw(self, canvas, x, ms):
        t = ms / 1000
        land = self.land
        land.blit(self.sky, (0, 0))
        w, h = land.get_size()
        live = self.live
        for i, (sx, sy) in enumerate(self.stars):
            if live and int(t / 0.6 + i * 0.37) % 3:
                land.set_at((sx, sy), (220, 220, 255))
        if live:
            for start, fx, fy, color in self.FIREWORKS:
                age = (t - start) % 6.0
                if age < 0.4:                                   # the rocket climbs
                    k = age / 0.4
                    land.fill(_mix(color, WHITE, 0.5), (fx, int(h - 20 - (h - 20 - fy) * k), 1, 3))
                elif age < 1.7:
                    k = (age - 0.4) / 1.3
                    reach = 15 * (1 - math.exp(-3.5 * k))
                    shade = _mix(color, self.sky_colors[1], max(0.0, k * 1.4 - 0.4))
                    for n in range(14):
                        angle = n * math.tau / 14 + start
                        for r in (reach, reach * 0.55):
                            px, py = int(fx + r * math.cos(angle)), int(fy + r * math.sin(angle) + 7 * k * k)
                            if 0 <= px < w and 0 <= py < h:
                                land.set_at((px, py), shade)
        ay = self.stadium_at[1]
        for px, i in self.poles:
            top = ay - 9 + (2 if i in (0, 3) else 0)
            land.fill((200, 200, 210) if live else (80, 80, 90), (px, top, 1, 14))
            color = self.PENNANTS[i] if live else (90, 90, 100)
            for cx in range(7):
                if live:
                    dy = round(min(1.0, cx / 2) * math.sin(t * 6 + i - cx / 2))
                    tall = max(1, 5 - cx * 4 // 6)
                    land.fill(color, (px + 1 + cx, top + dy + (5 - tall) // 2, 1, tall))
                else:                                           # down the pole
                    tall = max(1, 5 - cx * 4 // 6)
                    land.fill(color, (px + 1 + cx // 3, top + cx // 2 + (5 - tall) // 2, 1, tall))
        if self.stadium is not None:
            land.blit(self.stadium, self.stadium_at)
        land.blit(self.text, (8, 5))
        canvas.blit(self.plate, (x + self.rect.x, self.rect.y))
        canvas.blit(land, (x + self.inner.x, self.inner.y))


# ---------------------------------------------------------------- the view
class BattleTabsView:
    """The Battle scene's first level: ADVENTURE | ARENA | LINK."""

    TITLE = "BATTLE"
    #: The first level: B and EXIT leave, no BACK
    HAS_BACK = False
    #: The tab open last, and each tab's tile last used (this session)
    _tab = "adventure"
    _focus = {}

    def __init__(self, scene, change_view_callback, tab=None, initial_submenu=None, **_ignored):
        self.scene = scene
        self.ui_manager = scene.ui_manager
        self.change_view = change_view_callback
        self._pending = None
        self._actions = {}
        self._header = None
        self._headers = {}
        self._arena_data = None
        self._arena_state = None
        self._arena_version = None
        self._arena_rebuilding = False
        self.palette = scene_palette(self.ui_manager.theme, self.ui_manager.get_theme_colors())
        if tab is None and initial_submenu == "local_battle":
            tab = "link"                    # an old link view going back
        if tab in dict(TABS):
            type(self)._tab = tab

        self.tabs = TabStrip([label for _key, label in TABS], self._pick_tab)
        self.grid = MinigameGrid(*PANE)
        self.grid.on_change = self._on_card
        self.grid.on_start = self._on_start
        self.grid.on_turn = self._turn
        self.grid.decor = self._draw_header
        self.grid.decor_key = self._header_key
        self.ui_manager.add_component(self.tabs)
        self.ui_manager.add_component(self.grid)
        self._show(type(self)._tab)
        self.ui_manager.set_focused_component(self.grid)

    # ------------------------------------------------------------ tabs
    @property
    def tab(self):
        return type(self)._tab

    def _show(self, tab, direction=0):
        """Open *tab*: its header and cards, the cursor on the tile last used
        there; *direction* slides it in from that side."""
        if direction:
            self.grid.slide(direction)
        type(self)._tab = tab
        self._actions = {}
        cards, rects, area, header = getattr(self, f"_build_{tab}")()
        self._header = header
        self.grid.set_layout(rects, area)
        keys = [card.key for card in cards]
        remembered = type(self)._focus.get(tab)
        if remembered in keys:
            index = keys.index(remembered)
        else:
            index = next((i for i, card in enumerate(cards) if not card.disabled), 0)
        self.grid.set_cards(cards, index)
        self.grid.scroll_to_cursor()
        if direction:
            self.grid.skip_pop()
        self.tabs.set_index([key for key, _l in TABS].index(tab))
        self.scene.set_description(self.grid.description)

    def _turn(self, step):
        keys = [key for key, _l in TABS]
        tab = keys[(keys.index(self.tab) + step) % len(keys)]
        runtime_globals.game_sound.play("menu")
        self._show(tab, 1 if step > 0 else -1)
        return True

    def _pick_tab(self, index):
        keys = [key for key, _l in TABS]
        here = keys.index(self.tab)
        if index != here and self.grid._launch < 0:
            runtime_globals.game_sound.play("menu")
            self._show(keys[index], 1 if index > here else -1)

    def turn_to(self, tab):
        """Open *tab* at once (tests, the scene)."""
        if tab != self.tab:
            self._show(tab)

    # ------------------------------------------------------------ the header
    def _draw_header(self, canvas, x, ms):
        header = self._header
        if header is None:
            return
        if isinstance(header, AdventureHeader):
            header.draw(canvas, x, ms, self.grid.scroll_marks())
        else:
            header.draw(canvas, x, ms)

    def _header_key(self, ms):
        return self._header.key(ms) if self._header is not None else None

    # ------------------------------------------------------------ ADVENTURE
    def _adventure_modules(self):
        """The modules with an adventure journey the player can enter: the
        party's modules first, then the others alphabetically (the old module
        choice's order)."""
        modules = [m for m in runtime_globals.game_modules.values() if m.available_adventure_journeys()]
        party = {getattr(pet, "module", None) for pet in game_globals.pet_list if pet}
        own = [m for m in modules if m.name in party]
        others = sorted((m for m in modules if m.name not in party), key=lambda m: m.name.lower())
        return own + others

    def _build_adventure(self):
        from utils import journey_progress
        from utils.pet_utils import get_battle_targets
        party = get_battle_targets()
        cards, rects = [], []
        for i, module in enumerate(self._adventure_modules()):
            journey = journey_progress.preferred(module, party)
            cards.append(self._module_card(module, journey))
            rects.append(pygame.Rect(i % 2 * ADV_STEP_X, ADV_TOP + i // 2 * ADV_STEP_Y, *ADV_CARD))
            self._actions[cards[-1].key] = lambda m=module: self._open_module(m)
        if not cards:
            art = _picture((232, 62), lambda s: s.blit(_text("No adventure installed", self.palette["text"]), (10, 24)))
            cards.append(Card("adv:none", "NONE", art, art, "", disabled="No module has an adventure to fight"))
            rects.append(pygame.Rect(0, ADV_TOP, 232, 62))
        if "adventure" not in self._headers:
            self._headers["adventure"] = AdventureHeader(self.palette)
        return cards, rects, ADV_AREA, self._headers["adventure"]

    @staticmethod
    def where(journey):
        """Where *journey* stands, on its module's card: "Area 2-3"; "Area
        2" when an area's rounds are fought in a row (one stop, owner
        2026-11-18); "Random"."""
        from utils import journey_progress
        if journey is not None and journey.style == "Random":
            return "Random"
        area, rnd = journey_progress.position(journey) if journey else (1, 1)
        if journey is not None and journey.sequential_rounds:
            return f"Area {area}"
        return f"Area {area}-{rnd}"

    def _module_card(self, module, journey):
        from utils import journey_progress
        icon = None
        try:
            icon = image_load(module.folder_path + "/BattleIcon.png").convert_alpha()
            if icon.get_size() != (48, 48):
                icon = pygame.transform.scale(icon, (48, 48))
        except Exception as e:
            runtime_globals.game_console.log(f"[BattleTabsView] No BattleIcon for {module.name}: {e}")
        name = module.name
        journeys = module.available_adventure_journeys()
        random_style = journey is not None and journey.style == "Random"
        area, rnd = journey_progress.position(journey) if journey else (1, 1)
        where = self.where(journey)
        if random_style:
            part = None
        else:
            numbers = journey.area_numbers() if journey else []
            part = (numbers.index(area) / len(numbers)) if area in numbers and numbers else 0.0
        started = journey is not None and journey.key in game_globals.battle_area
        if len(journeys) > 1:
            description = f"{name}: choose one of its {len(journeys)} adventures"
        elif random_style:
            description = f"{name}: a battle somewhere at random"
        elif started:
            description = f"Continue {name}, {where}"
        else:
            description = f"Start {name}'s adventure"
        big, small = _fonts()
        room = ADV_CARD[0] - 58 - 4

        def label(color):
            if big.size(name)[0] <= room:
                return big.render(name, False, color)
            text = name
            while small.size(text)[0] > room and len(text) > 1:
                text = text[:-1]
            return small.render(text, False, color)

        def paint(lit):
            def draw(s):
                if icon is not None:
                    s.blit(icon, (5, 7))
                s.blit(label(self.palette["highlight"] if lit else self.palette["text"]), (58, 10))
                s.blit(_text(where, self.palette["text"]), (58, 28))
                if part is not None:
                    s.fill(dim(self.palette["panel_shadow"], 0.45, (0, 0, 0)), (58, 46, 50, 4))
                    s.fill(GOLD, (58, 46, max(2, int(50 * part)), 4))
            return _picture(ADV_CARD, draw)
        return Card(f"adv:{name}", name, paint(False), paint(True), description, art_box=True)

    def _open_module(self, module):
        """The module's adventure screen (adventure_trail_view: its journeys,
        areas and items on one screen); a module whose one journey is Random
        fights at once, as the old module choice's GO did."""
        journeys = module.available_adventure_journeys()
        if len(journeys) == 1 and journeys[0].style == "Random":
            from scenes.battle_views.adventure_trail_view import start_journey
            start_journey(module, journeys[0], self.change_view)
        elif journeys:
            self.change_view("adventure", module=module)
        else:
            runtime_globals.game_sound.play("cancel")

    # ------------------------------------------------------------ ARENA
    def _build_arena(self):
        """The arena hub as a tab (the plan's step 3): its header, BATTLE and
        the four small tiles follow the season and the team (arena_data,
        ArenaView's worker); every tile opens its screen (arena_screens)."""
        progress = game_globals.is_progress_mode()
        self._arena_data = None
        if not progress:
            lines = [("NO ARENA", (255, 150, 90)), ("Only in", self.palette["text"]),
                     ("Progress Mode", self.palette["text"])]
            state, live = "free", False
        else:
            from services.omninet_service import omninet_service
            if not omninet_service.is_logged_in():
                state, live = "signin", False
                lines = [("SIGN IN", (255, 150, 90)), ("to Omninet", self.palette["text"]),
                         ("to battle", self.palette["text"])]
            else:
                from scenes.battle_views.arena_data import ArenaData
                data = ArenaData.get(refresh=not self._arena_rebuilding)
                self._arena_data = data
                self._arena_version = data.version
                state = data.state()
                lines, live = self._arena_lines(data, state)
        self._arena_state = state
        header = ArenaHeader(self.palette, lines, live=live)
        self._headers["arena"] = header
        cards = [self._arena_battle_card(state)]
        rects = [pygame.Rect(ARENA_BATTLE)]
        x = 0
        for key, label, width in ARENA_SMALL:
            cards.append(self._small_card(key, label, (width, ARENA_SMALL_H), self._arena_tile_off(key, state)))
            rects.append(pygame.Rect(x, ARENA_SMALL_Y, width, ARENA_SMALL_H))
            x += width + 2
        for card in cards:
            self._actions[card.key] = lambda key=card.key: self._open_arena(key)
        return cards, rects, None, header

    def _arena_lines(self, data, state):
        """The header's lines (and whether it is live) for *state*."""
        from scenes.battle_views import arena_data as ad
        from scenes.battle_views.arena_screens import season_name
        text = self.palette["text"]
        soft = (230, 220, 240)
        if state == ad.LOADING:
            return [("CHECKING...", soft)], True
        if state == ad.OFFLINE:
            return [("OFFLINE", (255, 150, 90)), ("Cannot reach", text), ("Omninet", text)], False
        if state == ad.NO_SEASON:
            return [("NO SEASON", (255, 150, 90)), ("None running", text), ("right now", text)], False
        if state == ad.CLOSING:
            return [("SEASON OVER", soft), ("Results in", soft), ("a moment", soft)], True
        if state == ad.PENDING:
            team = data.pending or {}
            return [((team.get("season_name") or "LAST SEASON").upper()[:14], soft), ("HAS ENDED", GOLD),
                    ("RANK " + data.rank(team), soft)], True
        name = season_name(data.season).upper()[:14]
        left = data.time_left()
        if state == ad.NO_TEAM:
            return [(name, soft), ("NO TEAM YET", GOLD), ((left + " LEFT") if left else "", soft)], True
        team = data.team or {}
        return [(name, soft), ("RANK " + data.rank(), GOLD), (str(team.get("score", 0)) + " PTS", soft),
                ((left + " LEFT") if left else "", soft)], True

    def _arena_tile_off(self, key, state):
        """Why small tile *key* is off in *state*, or None."""
        from scenes.battle_views import arena_data as ad
        if state == "free":
            return "The Arena needs Progress Mode"
        if state == "signin":
            return "Sign in to Omninet first (BATTLE)"
        if state == ad.LOADING:
            return "Checking the season..."
        if state == ad.OFFLINE:
            return "Cannot reach Omninet"
        if state == ad.PENDING:
            return None if key == "history" else "See your last season's results first"
        if state in (ad.NO_SEASON, ad.CLOSING):
            if key == "history":
                return None if (self._arena_data and self._arena_data.team) else "No team this season"
            return "No season running"
        if key == "history" and state == ad.NO_TEAM:
            return "No team this season"
        return None

    def _arena_battle_card(self, state):
        """BATTLE in each of the hub's states (the plan's table): the gold
        plate, the swords, the attacks of the day as pips."""
        from scenes.battle_views import arena_data as ad
        data = self._arena_data
        word, sub, off, pips = "BATTLE", "", None, None
        text = ARENA_TEXT["battle"]
        if state == "free":
            off = "The Arena needs Progress Mode"
            sub = "ENTER THE ARENA"
        elif state == "signin":
            word, sub, text = "SIGN IN", "TO OMNINET", "Sign in to Omninet to battle in the Arena"
        elif state == ad.LOADING:
            sub, off = "CHECKING...", "Checking the season..."
        elif state == ad.OFFLINE:
            word, sub, text = "RETRY", "OMNINET OFFLINE", "Cannot reach Omninet: try again"
        elif state == ad.NO_SEASON:
            sub, off = "NO SEASON RUNNING", "No season is running"
        elif state == ad.CLOSING:
            sub, off = "RESULTS IN A MOMENT", "The season is over: its results are coming"
        elif state == ad.PENDING:
            word, sub, text = "RESULTS", "YOUR SEASON ENDED", "See how your team finished and claim its coins"
        elif state == ad.NO_TEAM:
            word, sub, text = "CREATE TEAM", "TO BATTLE", "Register a team to battle this season"
        else:
            left, per_day = data.attacks()
            try:
                pips = (int(left or 0), int(per_day or left or 0))
            except (TypeError, ValueError):
                pips = None
            if state == ad.SPENT:
                wait = data.next_attacks()
                sub = ("IN " + wait) if wait else "NONE LEFT TODAY"
                off = ("No attacks left: new ones in " + wait) if wait else "No attacks left today"
            else:
                sub = (str(left) + " LEFT") if left is not None else "FIND AN OPPONENT"
        message = data.message() if data is not None else ""
        if message and not off:
            text = message
        swords = _sprite_crop("Battle_Versus", (13, 5, 31, 30))
        size = ARENA_BATTLE[2:]

        def paint(lit, arrow=-1):
            def draw(s):
                if swords is not None:
                    art = pixel_art.tint(swords, (110, 110, 110)) if off else swords
                    s.blit(art, (28 - art.get_width() // 2, size[1] // 2 - art.get_height() // 2))
                ink = (130, 120, 125) if off else (GOLD if lit else self.palette["text"])
                _title(s, word, (54, 4), ink)
                x = 54
                if pips is not None and pips[1] > 0:
                    for k in range(min(pips[1], 12)):
                        on = k < pips[0]
                        s.fill(GOLD if on else _mix(self.palette["line"], self.palette["panel_shadow"], 0.5),
                               (x + k * 6, 26, 4, 4))
                    x += min(pips[1], 12) * 6 + 4
                s.blit(_text(sub, self.palette["text"]), (x, 23))
                if not off:
                    for i in range(3):                              # the way in
                        ax = size[0] - 34 + i * 8
                        pygame.draw.lines(s, WHITE if i == arrow else (GOLD if lit else self.palette["line"]), False,
                                          [(ax, 8), (ax + 4, 13), (ax, 18)], 2)
            return _picture(size, draw)
        frames = [] if off else [paint(True, k % 4 if k % 4 < 3 else -1) for k in range(4)]
        return Card("arena:battle", word, paint(False), paint(True), text, disabled=off,
                    plate=self._gold_plate(off is not None), art_box=True, frames=frames, frame_ms=110)

    def _gold_plate(self, disabled):
        cache = {}
        palette = self.palette

        def plate(w, h, lit, pressed):
            key = (w, h, lit, pressed)
            if key not in cache:
                if disabled:
                    colors = _plate_colors(palette, False, line=dim(palette["line"], 0.5, palette["panel"]),
                                           fill=_mix(palette["panel_shadow"], (0, 0, 0), 0.4))
                else:
                    amount = 0.22 if lit or pressed else 0.1
                    colors = _plate_colors(palette, lit, line=GOLD if lit else None,
                                           fill=_mix(palette["panel_shadow"], GOLD, amount))
                cache[key] = pixel_art.bevel_shape(w, h, colors, left="point", right="point", cut=8)
            return cache[key]
        return plate

    def _small_icon(self, key, color):
        out = pygame.Surface((16, 16), pygame.SRCALPHA)
        if key == "team":                                       # three of them
            for x, y in ((1, 5), (6, 3), (11, 5)):
                out.fill(color, (x + 1, y, 3, 3))
                out.fill(color, (x, y + 4, 5, 16 - y - 4))
        elif key == "ranks":                                    # a podium
            for x, y, w in ((5, 4, 6), (0, 8, 5), (11, 10, 5)):
                out.fill(color, (x, y, w, 16 - y))
            out.fill(GOLD, (7, 1, 2, 2))
        elif key == "history":                                  # a clock
            pygame.draw.circle(out, color, (8, 8), 7, 2)
            out.fill(color, (7, 4, 2, 5))
            out.fill(color, (8, 8, 4, 2))
        else:                                                   # the rules: a page
            out.fill(color, (2, 1, 12, 14))
            for y in (4, 7, 10):
                out.fill((0, 0, 0, 0), (4, y, 8 if y < 10 else 5, 1))
        return out

    def _small_card(self, key, label, size, off):
        def paint(lit):
            color = self.palette["highlight"] if lit else self.palette["text"]

            def draw(s):
                s.blit(self._small_icon(key, color), (size[0] // 2 - 8, 4))
                text = _text(label, color)
                s.blit(text, (size[0] // 2 - text.get_width() // 2, size[1] - 9 - text.get_height() // 2))
            return _picture(size, draw)
        return Card(f"arena:{key}", label, paint(False), paint(True), ARENA_TEXT[key], disabled=off, art_box=True)

    def _open_arena(self, key="arena:battle"):
        """A tile of the ARENA tab: its screen (arena_screens), the sign-in
        when nobody is signed in, RETRY when Omninet could not be reached."""
        from scenes.battle_views import arena_data as ad
        state = self._arena_state
        if state == "free":
            runtime_globals.game_sound.play("cancel")
            return
        if state == "signin":
            change_scene("login")
            return
        data = self._arena_data
        tile = key.split(":")[1]
        if tile == "battle":
            if state == ad.OFFLINE:
                runtime_globals.game_sound.play("menu")
                from scenes.battle_views.arena_data import ArenaData
                ArenaData.get(refresh=True)
                self._show_arena_again()
                return
            target = {ad.PENDING: "arena_results", ad.NO_TEAM: "arena_team"}.get(state, "arena_match")
            self.change_view(target)
            return
        if tile == "history":
            team = (data.pending or data.team) if data else None
            team = team or {}
            self.change_view("arena_history", team_id=team.get("id"),
                             team_name=team.get("name") or team.get("season_name"))
            return
        self.change_view({"team": "arena_team", "ranks": "arena_ranks", "rules": "arena_rules"}[tile])

    def _show_arena_again(self):
        """The ARENA tab again where it stands (new data arrived)."""
        current = self.grid.current()
        if current is not None:
            type(self)._focus["arena"] = current.key
        self._arena_rebuilding = True
        try:
            self._show("arena")
        finally:
            self._arena_rebuilding = False
        self.grid.skip_pop()

    # ------------------------------------------------------------ LINK
    def _event_special(self):
        """The party's Event Communication (the first that can link, else the
        first), or None (utils.specials_utils)."""
        from utils.specials_utils import party_specials
        events = [s for _module, specials in party_specials() for s in specials if s.kind == "event"]
        return next((s for s in events if s.enabled), events[0] if events else None)

    def _link_icon(self, key, sprite):
        if key == "wificom":
            # Its device and waves only: the "wificom.dev" sign and the
            # outer arcs would touch the label
            return _sprite_crop(sprite, (21, 28, 50, 22))
        if sprite:
            return _sprite_crop(sprite, (14, 0, 64, 52))
        if key == "discord":
            return self._bubbles()
        return self._star()

    @staticmethod
    def _bubbles():
        """DISCORD's placeholder (no art yet): two speech bubbles."""
        out = pygame.Surface((30, 26), pygame.SRCALPHA)
        for rect, color in (((0, 0, 20, 14), (130, 150, 255)), ((10, 10, 20, 14), WHITE)):
            pygame.draw.rect(out, color, rect, border_radius=3)
            pygame.draw.polygon(out, color, [(rect[0] + 4, rect[1] + 13), (rect[0] + 9, rect[1] + 13),
                                             (rect[0] + 3, rect[1] + 18)])
        for i in range(3):
            out.fill((90, 100, 190), (15 + i * 4, 16, 2, 2))
        return out

    @staticmethod
    def _star():
        """EVENT's placeholder (no art yet): a gold star, twice its size."""
        rows = ("......##......", "......##......", ".....####.....", ".....####.....", "##############",
                ".############.", "..##########..", "...########...", "...########...", "..####..####..",
                "..###....###..", ".###......###.", ".##........##.")
        out = pygame.Surface((14, 13), pygame.SRCALPHA)
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch == "#":
                    out.set_at((x, y), GOLD if y < 7 else (232, 170, 40))
        return pygame.transform.scale(out, (28, 26))

    def _build_link(self):
        event = self._event_special()
        wificom_open = constants.WIFICOM_BATTLES_RELEASED or getattr(
            game_globals.configuration, "debug_mode", False)
        cards, rects = [], []
        for i, (key, label, sprite, description) in enumerate(LINKS):
            off = None
            if key == "event":
                if event is None:
                    off = "No Digimon in the party has Event Communication"
                elif not event.enabled:
                    off = event.description
                else:
                    description = event.description
            elif key == "wificom" and not wificom_open:
                off = "WiFiCom battles are not open yet"
            cards.append(self._link_card(key, label, self._link_icon(key, sprite), description, off))
            rects.append(pygame.Rect(i % 2 * LINK_STEP_X, i // 2 * LINK_STEP_Y, *LINK_CARD))
        self._actions = {
            "link:local": lambda: self.change_view("local"),
            "link:dcom": lambda: self.change_view("dcom"),
            "link:wificom": lambda: self.change_view("wificom"),
            "link:wifi": lambda: self.change_view("wifi"),
            "link:discord": lambda: self.change_view("discord"),
            "link:event": lambda: self._open_event(event),
        }
        return cards, rects, None, None

    def _link_card(self, key, label, icon, description, off):
        def paint(lit):
            def draw(s):
                if icon is not None:
                    s.blit(icon, (33 - icon.get_width() // 2, LINK_CARD[1] // 2 - icon.get_height() // 2))
                text = _text(label, self.palette["highlight"] if lit else self.palette["text"])
                s.blit(text, (LINK_CARD[0] - 5 - text.get_width(), LINK_CARD[1] // 2 - 5))
            return _picture(LINK_CARD, draw)
        return Card(f"link:{key}", label, paint(False), paint(True), description, disabled=off, art_box=True)

    def _open_event(self, special):
        """The EVENT screen (link_event_view): the group, or the Digimon that
        links with a real Twin, and START."""
        if special is None or not special.enabled:
            runtime_globals.game_sound.play("cancel")
            return
        self.change_view("event", module_name=special.module.name)

    # ------------------------------------------------------------ the tiles
    def _on_card(self, card):
        type(self)._focus[self.tab] = card.key
        self.scene.set_description(self.grid.description)

    def _on_start(self, card):
        # Called from the grid's update, inside the UI manager's loop: the
        # view changes after it (update below).
        type(self)._focus[self.tab] = card.key
        self._pending = self._actions.get(card.key)

    def _index(self, key):
        return next((i for i, c in enumerate(self.grid.cards) if c.key == key), None)

    def card_rect(self, key):
        """Tile *key* of the open tab on screen (tests tap it), or None when
        it is not there or scrolled out of sight. Keys: "adv:<module>",
        "arena:battle", "arena:team"..., "link:local"..."""
        index = self._index(key)
        return None if index is None else self.grid.card_rect(index)

    def tab_rect(self, tab):
        """Tab *tab* ("adventure", "arena", "link") on screen (tests tap it)."""
        return self.tabs.screen_rect([key for key, _l in TABS].index(tab))

    def show_card(self, key):
        """Put the cursor on tile *key* of the open tab, scrolled into sight;
        whether it is there."""
        index = self._index(key)
        if index is None:
            return False
        self.grid.go_to(index)
        self.grid.scroll_to_cursor()
        return True

    # ------------------------------------------------------------ loop
    def on_back(self):
        """The first level: B leaves the scene."""
        return False

    def cleanup(self):
        for component in (self.grid, self.tabs):
            if component is not None:
                self.ui_manager.remove_component(component)

    def update(self):
        if self._pending:
            action, self._pending = self._pending, None
            action()
        data = self._arena_data
        if (self.tab == "arena" and data is not None and data.version != self._arena_version
                and self.grid._launch < 0):
            self._show_arena_again()

    def draw(self, surface):
        pass

    def handle_event(self, event):
        return False
