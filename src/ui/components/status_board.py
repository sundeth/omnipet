"""
Status Board - the Status scene's content (UI rework 3.0, the mockup the owner
approved on 2026-11-21: utilities/claude/ui_rework/status_mockups.py, round 8).

    top plate   the Digimon at 3x, its name (scrolling to and fro when long),
                Stage, Attribute, module and version; its flags in a column
                (rolling when there are more than two); Age and Weight on a
                plate of the theme's colours
    body        columns of one width (three of 75, or two of 113 with nothing
                for the third): 1 the main stats, big cards with three fields
                or fewer, else plain rows; 2 the battle numbers, DP and
                Connect Points; 3 Trophies, Vital Values and the record. A
                field keeps its row from one Digimon to the next (MAIN_SLOT,
                FIGHT_SLOT); a column with more than fits rolls by itself
    jogress     the pair, what comes out and JOGRESS, in the body's place
                (the scene's JogressFlow is what it shows)

Keys: LEFT/RIGHT (and L/R, from anywhere) the Digimon, or the partner in the
jogress; UP/DOWN walk the groups (the plate, each column), the bar reads the
whole group and A gives its longer text; UP from the plate goes to the frame's
buttons. Pointer: hovering a group reads it, a click or tap on it too (again:
the longer text), the wheel and a sideways drag or swipe change the Digimon.

Speed: the picture is drawn at 1x and scaled whole, and only when something
changed (``_state``): a Digimon's two idle frames, the cursor's breath, a roll
while it moves. Icons, bars, text and the pets' art are cached.

JogressButton is the distinct button in the frame's BACK slot.
"""
import math

import pygame

from core import constants, game_globals, runtime_globals
from models.animation import PetFrame
from ui import library_kit as kit
from ui import hearts, lcd_font, pixel_art, press, scene_backdrop, status_fields as fields
from ui.components.component import UIComponent
from ui.scene_palette import scene_palette, theme_colors
from utils.asset_utils import asset_snake, image_load

#: The owner's device icons: 8x8 art drawn at 2x (the bar is 32x8)
ICON_FOLDER = "assets/ui/status_icons"
ICON_SCALE = 2
#: A field's icon (assets/ui/status_icons/<name>.png)
ICONS = {"age": "Age", "weight": "Weight", "hunger": "Hunger", "strength": "Vitamin", "effort": "Effort",
         "thirst": "Thirst", "happiness": "Happiness",          # the need meters, 2026-12-18
         "education": "Education", "discipline": "Discipline", "temperature": "Temperature",
         "cond": "Condition", "rel": "Reliability", "cp": "Connect Points", "gcells": "GCell", "trophies": "Trophies",
         "vital": "Vital Values", "injuries": "Injuries", "sick": "Sicknesses",
         # 2026-11-24, from the game's own art (utilities/claude/ui_rework/build_status_icons.py)
         "disturb": "Sleep Disturbances", "overfeed": "Overfeed", "virus": "Virus", "evo": "Evolution Timer",
         "sleeps": "Sleeps", "wakes": "Wakes", "poop": "Poop Time", "feed": "Feed Time", "level": "Level"}
#: The game's own art that is already 8x8 (at 3x in its file): a field -> Status_<name>
GAME_ICONS = {"mistakes": "Mistakes"}
#: Fields with no 8x8 icon yet keep a text tag: an entry in ICONS takes its place
TAGS = {"evo": "EVO", "virus": "VIR", "disturb": "SLP", "overfeed": "OVF", "sleeps": "BED",
        "wakes": "UP", "poop": "POO", "feed": "EAT", "level": "LV", "exp": "EXP"}

#: The component on the 240 canvas; what follows is in its own coordinates
RECT = (0, 23, 240, 159)
HEADER = (4, 3, 232, 54)
BODY = (4, 61, 232, 96)
#: The body's columns: one width in a layout, the line between them, the room text keeps from it
COL3, COL2, COL_GAP, PAD = 75, 113, 1, 2
#: The battle column's words: full where they fit beside their values
WORDS = {"power": "POWER", "battles": "BATTLES", "winrate": "W. RATE", "total": "TOTAL"}
SHORT_WORDS = {"power": "POW", "battles": "BTL", "winrate": "RATE", "total": "ALL"}
#: A care row's word where its label and value do not fit side by side
#: (otherwise the label's first three letters: TEMPERATURE read "TEM")
SHORT_LABELS = {"temperature": "TEMP"}
#: Fixed rows: an empty row stays empty, a taller field pushes the ones under it
SLOT_H, CARD_H, CARD_PITCH = 18, 28, 30
MAIN_SLOT = {"hunger": 0, "stomach": 1, "strength": 1, "rel": 1, "effort": 2, "gcells": 2, "cond": 3, "level": 3,
             "soul": 3, "exp": 4}
FIGHT_SLOT = {"power": 0, "battles": 1, "winrate": 2, "total": 3, "dp": 4, "cp": 4}
#: The original bar's G-Cells (pure colours); DP's segments are the theme's
GCELL_COLORS = {"blue": (0, 0, 255), "yellow": (255, 255, 0), "red": (255, 0, 0)}
STAR = (255, 214, 92)
#: A jogress pair in the strip and its slots (the old JogressView's themes)
PAIR_THEMES = ("GREEN", "BLUE")
PAIR_FG = ((0, 205, 69), (0, 165, 207))
#: Seconds the pair takes to merge before the cutscene
MERGE = 0.8
#: A drag sideways this far (1x) is one Digimon
DRAG_STEP = 40

HELIX = ("x.....o", ".x...o.", "..x.o..", "...+...", "..o.x..", ".o...x.", "o.....x", ".o...x.", "..o.x..",
         "...+...", "..x.o..", ".x...o.", "x.....o")

_art = {}


def _cached(key, make):
    if key not in _art:
        if len(_art) > 1500:
            _art.clear()
        _art[key] = make()
    return _art[key]


def x2(surface, k=ICON_SCALE):
    return pygame.transform.scale(surface, (surface.get_width() * k, surface.get_height() * k))


def palette(manager):
    """The scene's colours, and the two the board adds."""
    def make():
        P = dict(scene_palette(manager.theme, manager.get_theme_colors()))
        P["dim"] = (122, 118, 124)
        P["soft"] = kit.mix(P["text"], (235, 225, 230), 0.5)      # values: the theme colour toward white
        return P
    return _cached(("palette", manager.theme), make)


# ---------------------------------------------------------------- art
def raw_icon(name):
    return image_load(f"{ICON_FOLDER}/{asset_snake(name)}.png").convert_alpha()


def icon(key):
    """A field's icon at 2x; None for one with no icon yet. Reliability's
    greys are lifted so they read on the plate (the shape untouched)."""
    if key in GAME_ICONS:
        return _cached(("icon", key), lambda: x2(pixel_art.native_pixels(
            pixel_art.base_sprite(f"Status_{GAME_ICONS[key]}"))))
    if key not in ICONS:
        return None

    def make():
        art = raw_icon(ICONS[key])
        if key == "rel":
            art = art.copy()
            for y in range(art.get_height()):
                for x in range(art.get_width()):
                    c = art.get_at((x, y))
                    if c.a:
                        v = min(255, int(c.r * 1.45 + 40))
                        art.set_at((x, y), (v, v, min(255, v + 8), c.a))
        return x2(art)
    return _cached(("icon", key), make)


def heart(kind):
    return _cached(("heart", kind), lambda: x2(raw_icon("Heart_Full" if kind == "full" else "Heart_Empty")))


def meter_picture(art, kind):
    """A point of a meter with pictures of its own (*art*: utils.
    art_overrides.meter_art, {"full", "half", "empty"}), at 2x."""
    frame = art[kind]
    return _cached(("meter", id(frame)), lambda: x2(pixel_art.native_pixels(frame)))


def draw_hearts(canvas, x, y, meter, pitch=16, layered=False, art=None):
    """The owner's hearts at 2x, *pitch* apart; a half heart is the filled
    one's left half over the empty one. *layered*: a stomach shown as a
    number (the iC) fills them again past the last, a round a colour
    (ui.hearts). *art*: the meter's own pictures instead (the DinoKun's
    bowls and glasses)."""
    value, count, factor = meter
    if art:
        for k, kind in enumerate(fields.pet_stats.heart_fill(value, count, factor)):
            canvas.blit(meter_picture(art, kind), (x + k * pitch, y))
        return
    stats = fields.pet_stats
    fill = stats.layered_heart_fill(value, count, factor) if layered else stats.heart_fill(value, count, factor)
    for k, kind in enumerate(fill):
        hx = x + k * pitch
        if kind == "half":
            canvas.blit(heart("empty"), (hx, y))
            canvas.blit(heart("full"), (hx, y), (0, 0, 8, 16))
        else:
            base, layer = hearts.split(kind)
            canvas.blit(hearts.layered(heart(base), layer), (hx, y))


def device_bar(fill, frame):
    """The original bar (Status_Bar, 32x8: a frame, ticks at both ends and the
    middle). Inside it, fourteen segments 1 px wide and 2 high, a pixel
    between and round them; *fill* gives each one's colour (None: not lit),
    *frame* the frame's."""
    def make():
        s = raw_icon("Bar").copy()
        for y in range(s.get_height()):
            for x in range(s.get_width()):
                if s.get_at((x, y)).a:
                    s.set_at((x, y), frame)
        for n, color in enumerate(fill[:14]):
            if color:
                s.fill(color, (3 + 2 * n, 4, 1, 2))
        return x2(s)
    return _cached(("bar", tuple(fill), tuple(frame)), make)


def dp_fill(pet, color):
    cap = max(1, int(getattr(pet, "energy", 0) or 0))
    lit = int(round(max(0, min(int(pet.dp or 0), cap)) / cap * 14))
    return [color if n < lit else None for n in range(14)]


def percent_fill(value, color):
    """The bar's segments for a percentage (Discipline, the device's bar)."""
    lit = int(round(max(0, min(100, int(value))) / 100 * 14))
    return [color if n < lit else None for n in range(14)]


def bp_meter(value, cap, w, P):
    """Burst Points as the Digivice Burst shows them (its Status page: ten
    segments, one lit for each tenth held, beside the reading): the ten in
    the theme's colour on the DP bar's dark frame, *w* wide."""
    lit = max(0, min(10, int(value) * 10 // max(1, int(cap))))

    def make():
        h = 8
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        dark = tuple(P["background"])
        s.fill(dark, (1, 0, w - 2, h))
        s.fill(dark, (0, 1, w, h - 2))
        pitch = max(2, (w - 3) // 10)
        left = (w - pitch * 10 + 1) // 2
        unlit = kit.mix(P["panel"], P["background"], 0.55)
        for n in range(10):
            s.fill(P["title"] if n < lit else unlit, (left + n * pitch, 2, pitch - 1, h - 4))
        return s
    return _cached(("bp", lit, w, tuple(P["title"]), tuple(P["background"])), make)


def gcell_fill(pet):
    from ui.components.gcell_bar import display_cells
    cells = display_cells(pet)
    return [GCELL_COLORS.get(c) for c in (list(cells) + ["empty"] * 14)[:14]]


def exp_bar(done, w, P):
    """Experience, filling the width it is given: the DP bar's dark frame,
    its progress in the theme's colour."""
    def make():
        h = 12
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        dark = tuple(P["background"])
        s.fill(dark, (1, 0, w - 2, h))
        s.fill(dark, (0, 1, w, h - 2))
        s.fill(kit.mix(P["panel"], P["background"], 0.55), (2, 2, w - 4, h - 4))
        lit = int(round(done * (w - 4)))
        if lit:
            s.fill(tuple(P["title"]), (2, 2, lit, h - 4))
            s.fill(kit.mix(P["title"], (255, 255, 255), 0.35), (2, 2, lit, 2))
        return s
    return _cached(("exp", w, int(done * 100)), make)


#: The iC's Reliability / Connect Points face (utilities/IC/ui/screens/
#: status_reliability.png, status_connect_points.png): 32 dots, a ruler over
#: and under a bar that fills from the left. Rows of the face at 1x, inside
#: its frame: the outer ruler row (a tick every 8 dots), the inner (every 2),
#: the line, a gap, the bar (2 rows), a gap, the line, inner, outer.
GAUGE_DOTS = 32
GAUGE_ROWS = ("outer", "inner", "line", "", "bar", "bar", "", "line", "inner", "outer")


def real_gauge(manager, r):
    """The Reliability / Connect Points meter: the iC's own face (two rulers
    and the bar between them, GAUGE_ROWS) in the old meter's panel and ink,
    framed with cut corners, drawn at 1x and doubled: 68x24, the old
    meter's height. It replaced the old ReliabilityMeter's band and marker
    cut to 62 px, whose 1 px teeth stood packed four pixels apart (owner,
    2026-11-29: "Crowmon's reliability meter is compacted")."""
    def make():
        colors = manager.get_theme_colors()
        panel, ink = tuple(colors["bg"])[:3], tuple(colors["black"])[:3]
        w, h = GAUGE_DOTS + 2, len(GAUGE_ROWS) + 2
        face = pygame.Surface((w, h), pygame.SRCALPHA)
        face.fill(ink, (1, 0, w - 2, h))
        face.fill(ink, (0, 1, w, h - 2))
        face.fill(panel, (1, 1, w - 2, h - 2))
        lo, hi = r["lo"], max(r["lo"] + 1, r["hi"])
        value = max(lo, min(hi, r["value"]))
        filled = int(round((value - lo) * GAUGE_DOTS / float(hi - lo)))
        if value > lo:
            filled = max(1, filled)
        for row, part in enumerate(GAUGE_ROWS):
            y = 1 + row
            if part == "line":
                face.fill(ink, (1, y, GAUGE_DOTS, 1))
            elif part == "bar" and filled:
                face.fill(ink, (1, y, filled, 1))
            elif part in ("inner", "outer"):
                step = 2 if part == "inner" else 8
                for i in range(step - 1, GAUGE_DOTS, step):
                    face.fill(ink, (1 + i, y, 1, 1))
        return pygame.transform.scale(face, (w * 2, h * 2))
    return _cached(("gauge", r["key"], r["value"], r["lo"], r["hi"]), make)


def soul_art(name):
    from ui.components.digisoul_icon import load_digisoul_sprite
    return load_digisoul_sprite(name, 28)


def flag_art(name):
    return pixel_art.base_sprite(f"Status_{name}")


def art_ink(art):
    """The colour a picture is drawn in: its commonest clearly coloured pixel
    (saturated and not dark; outlines and greys skipped), or None. A value
    written beside its icon takes it (owner, 2026-11-24: "The Free text color
    is different than the free icon")."""
    def make():
        counts = {}
        for y in range(art.get_height()):
            for x in range(art.get_width()):
                c = art.get_at((x, y))
                if c.a < 128:
                    continue
                _h, sat, val, _a = c.hsva
                if sat >= 20 and val >= 45:
                    key = (c.r, c.g, c.b)
                    counts[key] = counts.get(key, 0) + 1
        return max(counts, key=counts.get) if counts else None
    return _cached(("ink", id(art)), make)


def attr_ink(s):
    """The Attribute's word in its badge's colour (Status_Va, _Da, _Vi,
    _Free), the sheet's colour when the badge is missing."""
    badge = flag_art(s["attr"] if s["attr"] in ("Va", "Da", "Vi") else "Free")
    return (art_ink(badge) if badge is not None else None) or s["attr_color"]


def text_pic(text, ink):
    """*text* in the UI's font, its capitals' top on row 1."""
    text = str(text)

    def make():
        out = pygame.Surface((max(1, kit.twidth(text)), 12), pygame.SRCALPHA)
        if text:
            kit.T(out, text, 0, 1, ink)
        return out
    return _cached(("text", text, tuple(ink)), make)


def F(canvas, text, x, y, ink, align="l", maxw=None):
    text = str(text)
    if maxw:
        while len(text) > 2 and kit.twidth(text) > maxw:
            text = text[:-3] + ".."
    pic = text_pic(text, ink)
    if align == "r":
        x -= pic.get_width()
    elif align == "c":
        x -= pic.get_width() // 2
    canvas.blit(pic, (x, y))
    return pic.get_width()


def updown(canvas, cx, y, color):
    """A small triangle pointing down: the column goes on."""
    for k in range(3):
        w = 5 - 2 * k
        canvas.fill(color, (cx - w // 2, y + k, w, 1))


def star_icon(canvas, x, y, color):
    for dx, dy, w in ((2, 0, 1), (2, 1, 1), (0, 2, 5), (1, 3, 3), (1, 4, 1), (3, 4, 1)):
        canvas.fill(color, (x + dx, y + dy, w, 1))


def cut_plate(canvas, rect, fill, c=2):
    r = pygame.Rect(rect)
    pygame.draw.polygon(canvas, fill, [
        (r.x + c, r.y), (r.right - 1 - c, r.y), (r.right - 1, r.y + c), (r.right - 1, r.bottom - 1 - c),
        (r.right - 1 - c, r.bottom - 1), (r.x + c, r.bottom - 1), (r.x, r.bottom - 1 - c), (r.x, r.y + c)])


def place(rows, heights, pitch, limit, slots=None):
    """Each row's top in its column and the column's bottom."""
    ys, bottom = [], 0
    for i, (r, h) in enumerate(zip(rows, heights)):
        at = min((slots or {}).get(r["key"], i) * pitch, max(0, limit - h))
        y = max(at, bottom + 1) if ys else at
        ys.append(y)
        bottom = y + h
    return ys, bottom


def _pet_key(pet):
    cfg = getattr(game_globals, "configuration", None)
    return (pet.module, pet.name, getattr(cfg, "sprite_resolution_preference", 0),
            getattr(cfg, "enable_old_sprites", False))


def pet_frame(pet, frame):
    """*pet*'s *frame* at its own pixels (Dot and Color come back 16x16, HD
    stays 54x48), read from its files once; a dead Digimon's grave or a
    Burpmon is what the game holds for it."""
    if getattr(pet, "state", "") == "dead" or getattr(pet, "burpmon_active", False):
        try:
            art = pet.get_sprite(frame.value)
        except (IndexError, KeyError, TypeError):
            art = None
        return _cached(("grave", id(art)), lambda: pixel_art.native_pixels(art)) if art is not None else None

    def make():
        from utils.module_utils import get_module
        from utils.sprite_utils import load_pet_sprites
        out = {}
        module = get_module(pet.module)
        if module:
            try:
                out = load_pet_sprites(pet.name, module.folder_path, getattr(module, "name_format", "$_dmc"),
                                       primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
                                       secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"))
            except Exception as exc:
                runtime_globals.game_console.log(f"[StatusBoard] sprites of {pet.name}: {exc}")
        return out or {}
    frames = _cached(("frames", _pet_key(pet)), make)
    art = frames.get(frame.value) or frames.get(PetFrame.IDLE1.value)
    if art is None:
        try:
            art = pet.get_sprite(frame.value)
        except (IndexError, KeyError, TypeError):
            return None
    if art is None:
        return None
    return _cached(("native", _pet_key(pet), frame.value), lambda: pixel_art.native_pixels(art.convert_alpha()))


def pet_pic(pet, scale, t, seed=0):
    """*pet* at a whole *scale* of its 16 px art (HD art at its own size from
    3x up, halved below, as the strip does); its idle or nap frames. Dot
    art wider than 16 (the `_kun` forms, up to 19 dots) takes the same
    scale and may reach a little past its well (owner, 2026-12-19: "allow
    them to go a little bigger than the boundaries so they scale like the
    other pets")."""
    alternate = int(t * 2 + seed * 0.37) % 2 == 1
    if getattr(pet, "state", "") == "nap":
        frame = PetFrame.NAP1 if alternate else PetFrame.NAP2
    else:
        frame = PetFrame.IDLE2 if alternate else PetFrame.IDLE1
    art = pet_frame(pet, frame)
    if art is None:
        return None

    def make():
        w, h = art.get_size()
        if w <= 20 and h <= 16:
            return x2(art, scale) if scale > 1 else art
        if scale >= 3:
            return art if h <= 48 else pixel_art.fit_whole(art, 48)
        return pygame.transform.scale(art, (w // 2, h // 2))
    return _cached(("pic", id(art), scale), make)


# ---------------------------------------------------------------- the board
class StatusBoard(UIComponent):
    def __init__(self, scene):
        super().__init__(*RECT)
        self.scene = scene
        self.focusable = True
        self.is_dynamic = True
        self.own_press = True           # it presses what was pressed (groups, the jogress' parts)
        self.description = ""
        self.t = 0.0
        self.pets = []
        self.index = 0
        self.sheet = None
        self.shadow = None
        self.version = 0
        self.dir = 1
        self.swap_t = 0.0
        self.focus = None               # a group's index, or None
        self.line = None
        self.jog = None                 # the scene's JogressFlow, while the jogress is open
        self.cursor = kit.Cursor()
        self.groups = []                # [(rect, rows, its line)], from the last picture
        self.hits = []                  # [(rect, what a click does, waits for its press; None: it presses itself)]
        self.go_rect = None
        self._key = None
        self._busy_until = 0.7
        self._rolling = False
        self._name_span = None          # (text width, room) while the name scrolls
        self._drag = None

    # ------------------------------------------------------------ the Digimon
    @property
    def pet(self):
        return self.pets[self.index] if 0 <= self.index < len(self.pets) else None

    def set_party(self, pets, index=0):
        self.pets = list(pets)
        self.index = max(0, min(index, len(self.pets) - 1)) if self.pets else 0
        self._read(new=True)

    def _read(self, new=False):
        pet = self.pet
        if pet is None:
            self.sheet, self.shadow = None, None
            self.version += 1
            return
        if new:
            self.shadow = fields.silhouette(pet)
        sheet = fields.sheet(pet, self.shadow)
        if not new and self.sheet is not None and fields.signature(sheet) != fields.signature(self.sheet):
            # something the evolution reads moved: the coming form may have too
            self.shadow = fields.silhouette(pet)
            sheet = fields.sheet(pet, self.shadow)
        if new or self.sheet is None or fields.signature(sheet) != fields.signature(self.sheet):
            self.version += 1
        self.sheet = sheet

    def refresh(self):
        """Read the Digimon shown again (its timers run while the scene is open)."""
        self._read()

    def show(self, index, direction=None):
        """Show the Digimon at *index*; the header and columns arrive."""
        if not self.pets or index == self.index:
            return False
        count = len(self.pets)
        self.dir = direction or (1 if (index - self.index) % count <= count // 2 else -1)
        self.index = index
        self.swap_t = self.t
        self.line = None
        self._read(new=True)
        self.busy()
        self.scene.on_shown()
        return True

    def step_pet(self, d):
        if len(self.pets) < 2:
            return False
        self.show((self.index + d) % len(self.pets), d)
        runtime_globals.game_sound.play("menu")
        return True

    def busy(self, seconds=0.55):
        self._busy_until = max(self._busy_until, self.t + seconds)
        self.needs_redraw = True

    def open_jogress(self, flow):
        self.jog = flow
        self.swap_t = self.t
        self.focus, self.line = None, None
        self.cursor.rect = None
        self.busy()

    def close_jogress(self):
        self.jog = None
        self.swap_t = self.t
        self.focus, self.line = None, None
        self.cursor.rect = None
        self.busy()

    # ------------------------------------------------------------ the bar
    def describe(self):
        if self.line:
            return self.line
        if self.jog:
            return self.jog.describe()
        s = self.sheet
        if s is None:
            return "No Digimon in the party"
        if self.focus is not None and self.focus < len(self.groups):
            return self.groups[self.focus][2]
        return f"{s['module']} {s['name']}: {s['stage']}, {s['attr_word']}"

    def _lit(self):
        return self.focus_visible() or (runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE and self.focused)

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        if not self.visible or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if event_type == "LCLICK":
            if data and "pos" in data:
                return self.handle_mouse_click(data["pos"], event_type)
            return False
        if event_type == "SCROLL":
            return self.handle_scroll(event)
        if event_type in ("DRAG_START", "DRAG_MOTION", "DRAG_END"):
            return self.handle_drag(event)
        if not self.focused:
            return False
        if event_type in ("LEFT", "RIGHT"):
            d = 1 if event_type == "RIGHT" else -1
            if self.jog:
                self.jog.step(d)
                self.line = None
                self.busy()
            else:
                self.step_pet(d)
            return True
        if event_type == "UP":
            if self.jog or self.focus == 0:
                return False                     # the frame's buttons
            self._walk(0 if self.focus is None else self.focus - 1)
            return True
        if event_type == "DOWN":
            if self.jog:
                return True
            self._walk(0 if self.focus is None else min(len(self.groups) - 1, self.focus + 1))
            return True
        if event_type in ("A", "ENTER"):
            self.activate()
            return True
        return False

    def _walk(self, n):
        if n != self.focus and self.groups:
            self.focus, self.line = n, None
            runtime_globals.game_sound.play("menu")
            self.needs_redraw = True

    def activate(self):
        """A: JOGRESS in the jogress; else the group's longer text."""
        if self.jog:
            self.jog.go(self.go_rect)
            self.busy()
            return
        if self.focus is None:
            self._walk(0)
            return
        self._read_more(self.focus)

    def _read_more(self, n):
        if n < len(self.groups):
            rect, rows, _ = self.groups[n]
            press.then(self, rect, lambda: None, wait=False)
            runtime_globals.game_sound.play("menu")
            self.line = "; ".join(r["more"] for r in rows if r) or self.groups[n][2]
            self.needs_redraw = True

    def handle_mouse_click(self, mouse_pos, action="LCLICK"):
        if action != "LCLICK" or not self.visible or not self.rect.collidepoint(mouse_pos):
            return False
        x, y = self._local(mouse_pos)
        for rect, fn, wait in reversed(self.hits):
            if rect.collidepoint(x, y):
                if wait is None:                 # it shows its own press (JOGRESS)
                    fn()
                else:
                    press.then(self, rect, fn, wait=wait)
                self.busy()
                return True
        if self.jog:
            return True
        for n, (rect, _rows, _line) in enumerate(self.groups):
            if rect.collidepoint(x, y):
                if self.focus == n and not self.line:
                    self._read_more(n)
                else:
                    self.focus, self.line = n, None
                    press.then(self, rect, lambda: None, wait=False)
                    runtime_globals.game_sound.play("menu")
                self.needs_redraw = True
                return True
        return True

    def handle_scroll(self, event):
        _type, data = event
        if not self.visible or not data or self.jog:
            return False
        if not self.rect.collidepoint(runtime_globals.game_input.get_mouse_position()):
            return False
        self.step_pet(-1 if data.get("direction") == "UP" else 1)
        return True

    def handle_drag(self, event):
        """A drag or swipe sideways changes the Digimon (the partner in the
        jogress), a step every DRAG_STEP px."""
        event_type, data = event
        pos = (data or {}).get("pos")
        if event_type == "DRAG_START":
            self._drag = None
            if not self.visible or not pos or not self.rect.collidepoint(pos):
                return False
            self._drag = self._local(pos)[0]
            return True
        if self._drag is None:
            return False
        if event_type == "DRAG_MOTION" and pos:
            x = self._local(pos)[0]
            steps = int((x - self._drag) / DRAG_STEP)
            if steps:
                self._drag += steps * DRAG_STEP
                d = -1 if steps > 0 else 1              # the content follows the pointer
                if self.jog:
                    self.jog.step(d)
                    self.busy()
                else:
                    self.step_pet(d)
        elif event_type == "DRAG_END":
            self._drag = None
        return True

    def _local(self, pos):
        scale = self.manager.ui_scale if self.manager else 1
        return (pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale

    def get_mouse_sub_rect(self, mouse_pos):
        """Hovering a group reads it (UI coordinates, 1x)."""
        base = self.base_rect or self.rect
        if not base.collidepoint(mouse_pos):
            return None
        if runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE and not self.jog and self._drag is None:
            x, y = mouse_pos[0] - base.x, mouse_pos[1] - base.y
            for n, (rect, _rows, _line) in enumerate(self.groups):
                if rect.collidepoint(x, y) and n != self.focus:
                    self.focus, self.line = n, None
                    self.needs_redraw = True
                    break
        return pygame.Rect(base)

    def get_focused_sub_rect(self):
        """Where the manager's UP starts from: the board's top."""
        return None

    # ------------------------------------------------------------ each frame
    def update(self):
        UIComponent.update(self)
        self.t += 1.0 / max(1, constants.FRAME_RATE)
        if self.jog:
            self.jog.update()
        key = self._state()
        if key != self._key or self.t < self._busy_until or self.cursor.moving or (self.jog and self.jog.moving()):
            self._key = key
            self.needs_redraw = True

    def _state(self):
        roll = None
        if self._rolling:
            whole, frac = self.rolled()
            roll = (whole, round(frac, 2))
        name = None
        if self._name_span:
            name = int(self._marquee_offset(*self._name_span))
        jog = self.jog.state() if self.jog else None
        lit = self._lit()
        breath = lit and (self.focus is not None or self.jog is not None) and math.sin(self.t * math.pi * 2) > 0
        return (self.index, self.version, self.focus, lit, self.line, int(self.t * 2), breath, roll, name, jog)

    def rolled(self, period=2.0, move=0.25):
        """(steps so far, how far into the next one): still for most of a
        period, the move at its end."""
        step = (self.t - self.swap_t) / period
        whole = int(step)
        return whole, kit.ease(((step - whole) - (1 - move / period)) / (move / period))

    def _marquee_offset(self, width, room):
        span, hold, speed = width - room, 1.0, 16.0
        run = span / speed
        t = (self.t - self.swap_t) % (2 * (hold + run))
        if t < hold:
            return 0
        if t < hold + run:
            return (t - hold) * speed
        if t < 2 * hold + run:
            return span
        return span - (t - 2 * hold - run) * speed

    def arrive(self, k, step=0.06, length=0.18):
        return kit.ease((self.t - self.swap_t - 0.05 - k * step) / length)

    def col_arrive(self, k):
        return kit.ease((self.t - self.swap_t - 0.08 - k * 0.07) / 0.18)

    # ------------------------------------------------------------ drawing
    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager:
            return pixel_art.upscale(canvas, scale)
        P = palette(self.manager)
        dt = 1.0 / max(1, constants.FRAME_RATE)
        self.hits = []
        self.groups = []
        self._rolling = False
        self._name_span = None
        if self.sheet is None:
            top = kit.plate(canvas, HEADER, P, dim=True)
            F(canvas, "NO DIGIMON", top.centerx, top.centery - 6, P["dim"], "c")
            kit.plate(canvas, BODY, P, dim=True)
        else:
            self._draw_header(canvas, P)
            k = self.arrive(1)
            body = kit.plate(canvas, pygame.Rect(BODY).move(0, int((1 - k) * 2)), P)   # 2: it stays above the strip
            if self.jog:
                self._draw_jogress(canvas, body, P)
                if self.go_rect is not None and self.jog.can_go() and self._lit():
                    self.cursor.draw(canvas, self.go_rect, P, self.t, dt)
            else:
                self._draw_body(canvas, body, P)
                if self.focus is not None:
                    self.focus = min(self.focus, len(self.groups) - 1)
                    if self._lit():
                        self.cursor.draw(canvas, self.groups[self.focus][0], P, self.t, dt)
                    else:
                        self.cursor.rect, self.cursor.moving = None, False
                else:
                    self.cursor.rect, self.cursor.moving = None, False
        picture = pixel_art.upscale(canvas, scale)
        ground = scene_backdrop.area(self)
        if ground is not None and ground.get_size() == picture.get_size():
            ground.blit(picture, (0, 0))
            return ground
        return picture

    def _draw_header(self, canvas, P):
        """The Digimon; its name, Stage, Attribute, module; the flags in a
        column (rolling when there are more than fit); Age and Weight on a
        plate of the scene's own colours."""
        s, pet = self.sheet, self.pet
        k = self.arrive(0)
        top = pygame.Rect(HEADER).move(int((1 - k) * 16 * self.dir), 0)
        r = kit.plate(canvas, top, P)
        well = kit.well(canvas, (r.x + 4, r.y + 3, 52, r.h - 6), P)
        pic = pet_pic(pet, 3, self.t)
        if pic is not None:
            canvas.blit(pic, (well.centerx - pic.get_width() // 2, well.bottom - pic.get_height() - 1))
        care = {row["key"]: row for row in s["care"]}
        rows = [(icon(key), care[key]["text"]) for key in ("age", "weight") if key in care]
        right = r.right - 4
        if rows:
            panel = pygame.Rect(r.right - 54, r.y + 4, 50, r.h - 8)
            cut_plate(canvas, panel, P["panel_light"])
            for n, (art, text) in enumerate(rows):
                yy = panel.y + 4 + n * 21
                canvas.blit(art, (panel.x + 3, yy))
                F(canvas, text, panel.right - 4, yy + 3, P["background"], "r", maxw=panel.w - 23)
            right = panel.x - 3
        badges = [flag_art(s["attr"] if s["attr"] in ("Va", "Da", "Vi") else "Free")]
        badges += [flag_art(name) for name, _line in s["flags"]]
        badges = [b for b in badges if b is not None]
        colw = max([b.get_width() for b in badges] or [0])
        bx = right - colw
        if len(badges) <= 2:
            by = r.y + (r.h - 20) // 2 if len(badges) == 1 else r.y + 5
            for b in badges:
                canvas.blit(b, (bx + (colw - b.get_width()) // 2, by))
                by += b.get_height()
        else:
            # more flags than room: they roll, one every 2 s
            self._rolling = True
            view = pygame.Rect(bx, r.y + 5, colw, 42)
            clip = canvas.get_clip()
            canvas.set_clip(view.clip(clip))
            whole, frac = self.rolled()
            off = ((whole + frac) * 21) % (21 * len(badges))
            for n, b in enumerate(badges + badges[:3]):
                canvas.blit(b, (bx + (colw - b.get_width()) // 2, int(view.y + n * 21 - off)))
            canvas.set_clip(clip)
        x = well.right + 4
        room = bx - 3 - x
        self._draw_name(canvas, s["name"], x, r.y + 5, P["title"], room)
        F(canvas, s["stage"], x, r.y + 17, P["soft"], maxw=room)
        F(canvas, s["attr_word"], x, r.y + 29, attr_ink(s), maxw=room)
        F(canvas, f"{s['module']} Ver.{s['version']}", x, r.y + 41, P["dim"], maxw=room)
        line = "; ".join([f"{s['name']}: its Evolution Stage, Attribute and device"] +
                         [care[key]["desc"] for key in ("age", "weight") if key in care])
        extra = [t for _name, t in s["flags"]]
        rows_ = [care[key] for key in ("age", "weight") if key in care]
        self.groups.append((pygame.Rect(HEADER), rows_ + [{"more": t} for t in extra], line))

    def _draw_name(self, canvas, text, x, y, ink, room):
        width = kit.twidth(text)
        if width <= room:
            F(canvas, text, x, y, ink)
            return
        self._name_span = (width, room)
        off = self._marquee_offset(width, room)
        clip = canvas.get_clip()
        canvas.set_clip(pygame.Rect(x, y, room, 12).clip(clip))
        canvas.blit(text_pic(text, ink), (x - int(off), y))
        canvas.set_clip(clip)

    # ---- one field
    def _bar_of(self, r, P, w=64):
        dark = tuple(P["background"])
        if r["kind"] == "dp":
            return device_bar(dp_fill(self.pet, tuple(P["title"])), dark)
        if r["kind"] == "gcells":
            return device_bar(gcell_fill(self.pet), dark)
        if r["kind"] == "percent":
            return device_bar(percent_fill(r["value"], tuple(P["title"])), dark)
        if r["kind"] == "gauge":
            return real_gauge(self.manager, r)
        return exp_bar(r.get("progress", 0.0), w, P)

    @staticmethod
    def _cell_h(r, big_next=False):
        kind = r["kind"]
        if kind == "gauge":
            return 24
        if kind == "family":
            return 28
        if kind == "shadow":
            return 34 if big_next else 16
        if kind == "stomach":
            return 10
        if kind == "bp":
            return 22
        if r["key"] in WORDS:
            return 11
        return 16

    def _draw_cell(self, canvas, r, x, y, w, h, P, words=None, big_next=False, icon_dx=0):
        """One field, plain: hearts beside their icon; a bar alone when it
        and its icon do not fit; an icon or tag and its value. *icon_dx*: the
        first column's icons sit against the plate's rim."""
        end = x + w - PAD
        kind = r["kind"]
        if kind in ("hearts", "cond"):
            art = icon(r["key"])
            if art is not None:
                canvas.blit(art, (x + icon_dx, y))
            meter = r["meter"] if kind == "hearts" else (r["value"], r["hi"], 1)
            if w < 80:
                draw_hearts(canvas, x + 16, y, meter, 15, r.get("layered", False), r.get("art"))
            else:
                draw_hearts(canvas, x + 18, y, meter, 16, r.get("layered", False), r.get("art"))
        elif kind == "stomach":
            F(canvas, "FOOD", x, y, P["text"])
            F(canvas, r["text"], end, y, P["soft"], "r")
        elif kind == "bp":
            F(canvas, "BP", x, y + 1, P["text"])
            F(canvas, r["text"], end, y + 1, P["soft"], "r")
            canvas.blit(bp_meter(r["value"], r["hi"], end - x, P), (x, y + 13))
        elif kind in ("gauge", "gcells", "dp", "percent", "exp"):
            bar = self._bar_of(r, P, w - PAD)
            top = y + (h - bar.get_height()) // 2
            if w >= 18 + bar.get_width() + PAD:
                art = icon(r["key"]) if kind != "dp" else None
                if art is not None:
                    canvas.blit(art, (x + icon_dx, y + (h - 16) // 2))
                else:
                    F(canvas, "DP" if kind == "dp" else TAGS.get(r["key"], ""), x, y + 3, P["text"])
                canvas.blit(bar, (end - bar.get_width(), top))
            else:
                canvas.blit(bar, (x + (w - bar.get_width()) // 2, top))
        elif kind == "family":
            art = soul_art(r["family"])
            lead = 0
            if art is not None:
                canvas.blit(art, (x + icon_dx, y))
                lead = art.get_width()
            F(canvas, r["text"], end, y + 10, (art_ink(art) if art is not None else None) or P["soft"], "r",
              maxw=w - lead - 4)
        elif kind == "shadow":
            shadow = r.get("shadow")
            if big_next:
                if shadow is not None:
                    fits = shadow.get_width() * 2 <= w and shadow.get_height() * 2 <= h
                    pic = _cached(("shadow2", id(shadow)), lambda: x2(shadow)) if fits else shadow
                    canvas.blit(pic, (x + (w - pic.get_width()) // 2, y + (h - pic.get_height()) // 2))
                else:
                    F(canvas, "?", x + w // 2, y + 12, P["soft"], "c")
            else:
                F(canvas, "NEXT", x, y + 3, P["text"])
                if shadow is not None:
                    canvas.blit(shadow, (end - shadow.get_width(), y + (h - shadow.get_height()) // 2))
                else:
                    F(canvas, "?", end, y + 3, P["soft"], "r")
        elif r["key"] in WORDS:
            F(canvas, (words or WORDS)[r["key"]], x, y + 3, P["text"])
            ink = r.get("color") if r["key"] == "power" else P["soft"]
            width = F(canvas, r.get("text", ""), end, y + 3, ink, "r")
            if r.get("star"):
                star_icon(canvas, end - width - 7, y + 5, STAR)
        else:
            art = icon(r["key"])
            if art is not None:
                canvas.blit(art, (x + icon_dx, y))
                lead = 18
            else:
                lead = F(canvas, TAGS.get(r["key"], r["label"][:3].upper()), x, y + 3, P["text"]) + 3
            F(canvas, r.get("text", ""), end, y + 3, P["soft"], "r", maxw=w - PAD - lead)

    def _draw_card(self, canvas, r, x, y, w, h, P):
        """A field of the first column when it has three or fewer: a recessed
        card, its name over its hearts or bar. In three columns no icon (one
        beside four hearts would touch them). A number only where the module
        has one (the iC's stomach)."""
        rect = pygame.Rect(x, y, w - PAD, h)
        cut_plate(canvas, rect, kit.mix(P["panel"], P["background"], 0.42))
        canvas.fill(P["panel_light"], (rect.x + 2, rect.bottom - 1, rect.w - 4, 1))
        kind = r["kind"]
        narrow = rect.w < 100
        art = None if narrow else icon(r["key"])
        tall = h >= CARD_H
        lx = rect.x + 3
        if art is not None:
            canvas.blit(art, (lx, rect.y + (h - art.get_height()) // 2))
            lx += art.get_width() + 3
        end = rect.right - 4
        label = r["label"].upper()
        if kind in ("hearts", "cond", "gcells", "dp", "percent"):
            value = r.get("text") if kind == "hearts" else None
            ay = rect.y + (h - 16) // 2
            if tall:
                room = end - lx - (kit.twidth(value) + 3 if value else 0)
                # a wide value (the iC's 10/15) keeps its label's first letters whole, as a row does
                F(canvas, label if kit.twidth(label) <= room else label[:3], lx, rect.y, P["text"], maxw=room)
                if value:
                    F(canvas, value, end, rect.y, P["soft"], "r")
                ay = rect.y + 9                  # close under the label, clear of the card's lower edge
            if kind in ("hearts", "cond"):
                meter = r["meter"] if kind == "hearts" else (r["value"], r["hi"], 1)
                draw_hearts(canvas, lx, ay, meter, 16, r.get("layered", False), r.get("art"))
            else:
                canvas.blit(self._bar_of(r, P), (lx, ay))
        elif kind == "exp":
            word = F(canvas, "EXP", lx, rect.y + (h - 9) // 2, P["text"]) + 3
            bar = self._bar_of(r, P, end - lx - word)
            canvas.blit(bar, (lx + word, rect.y + (h - bar.get_height()) // 2))
        elif kind == "gauge":
            pic = self._bar_of(r, P)
            px = rect.x + (rect.w - pic.get_width()) // 2 if narrow else end - pic.get_width()
            canvas.blit(pic, (px, rect.y + (h - pic.get_height()) // 2))
        else:
            value = r.get("text", "")
            word = label if kit.twidth(label) + kit.twidth(value) + 4 <= end - lx \
                else SHORT_LABELS.get(r["key"], label[:3])
            F(canvas, word, lx, rect.y + (h - 9) // 2, P["text"])
            F(canvas, value, end, rect.y + (h - 9) // 2, P["soft"], "r")

    def _draw_column(self, canvas, view, rows, heights, ys, bottom, draw, arrive, P):
        """*rows* at their fixed tops *ys*; when they run past the column it
        rolls by itself, one field every 2 s, only whole rows at rest."""
        if not rows:
            return
        clip = canvas.get_clip()
        canvas.set_clip(view.clip(clip))
        lift = (1 - arrive) * 6
        if bottom <= view.h:
            for r, h, top in zip(rows, heights, ys):
                draw(r, view.x, int(view.y + top + lift), view.w, h)
        else:
            self._rolling = True
            whole, frac = self.rolled()
            n, span = len(rows), bottom + 2
            i = whole % n
            cur, nxt = ys[i], ys[i + 1] if i + 1 < n else span
            off = cur + (nxt - cur) * frac
            for again in (0, span):
                for r, h, top in zip(rows, heights, ys):
                    y = view.y + top + again - off + lift
                    whole_row = view.y <= y and y + h <= view.bottom
                    if (whole_row if frac == 0 else view.y - h <= y <= view.bottom):
                        draw(r, view.x, int(y), view.w, h)
            canvas.set_clip(clip)
            updown(canvas, view.right - 3, view.bottom - 3, P["dim"])
        canvas.set_clip(clip)

    def _draw_body(self, canvas, body, P):
        main, fight, rest = fields.columns(self.sheet)
        inner = body.inflate(-4, -6)
        # columns of one width: three of 75, or two of 113
        w = COL3 if rest else COL2
        c1 = pygame.Rect(inner.x, inner.y, w, inner.h)
        c2 = pygame.Rect(c1.right + COL_GAP, inner.y, w, inner.h)
        c3 = pygame.Rect(c2.right + COL_GAP, inner.y, w, inner.h)

        # ---- 1 the main stats: cards with three or fewer, else plain rows
        told = list(main)
        roomy = len(main) <= 3

        def card(r, x, y, cw, h):
            # the DigiSoul's art is as tall as a card: it stands on its own
            if r["kind"] == "family":
                self._draw_cell(canvas, r, x, y, cw - PAD, h, P)
            else:
                self._draw_card(canvas, r, x, y, cw, h, P)

        if roomy or not rest:
            heights = [CARD_H if roomy else 17] * len(main)      # 17: hearts clear of the lower edge
            ys, bottom = place(main, heights, CARD_PITCH if roomy else SLOT_H, inner.h, MAIN_SLOT)
            self._draw_column(canvas, c1, main, heights, ys, bottom, card, self.col_arrive(0), P)
        else:
            # plain rows; a stomach's number (the iC) gets its own row under the hearts
            for n, r in enumerate(main):
                if r["key"] == "hunger" and r.get("text"):
                    main = main[:n + 1] + [dict(r, key="stomach", kind="stomach")] + main[n + 1:]
                    break
            heights = [self._cell_h(r) for r in main]
            ys, bottom = place(main, heights, SLOT_H, inner.h, MAIN_SLOT)
            self._draw_column(canvas, c1, main, heights, ys, bottom,
                              lambda r, x, y, cw, h: self._draw_cell(canvas, r, x, y, cw, h, P, icon_dx=-1),
                              self.col_arrive(0), P)
        self.groups.append((c1.inflate(2, 2), told, "; ".join(r["desc"] for r in told)))
        canvas.fill(P["panel_shadow"], (c1.right, inner.y + 1, COL_GAP, inner.h - 2))

        # ---- 2 battle: one text size, the words in full where they fit
        view = pygame.Rect(c2.x + PAD, c2.y, c2.w - PAD, c2.h)
        texts = [r for r in fight if r["key"] in WORDS]
        room = view.w - PAD
        fits = all(kit.twidth(WORDS[r["key"]]) + kit.twidth(r.get("text", "")) + 3 + (7 if r.get("star") else 0)
                   <= room for r in texts)
        words = WORDS if fits else SHORT_WORDS
        heights = [self._cell_h(r) for r in fight]
        ys, bottom = place(fight, heights, SLOT_H, inner.h, FIGHT_SLOT)
        self._draw_column(canvas, view, fight, heights, ys, bottom,
                          lambda r, x, y, cw, h: self._draw_cell(canvas, r, x, y, cw, h, P, words=words),
                          self.col_arrive(1), P)
        self.groups.append((c2.inflate(2, 2), fight, "; ".join(r["desc"] for r in fight)))

        # ---- 3 everything else; Next Evolution large when there is room
        if rest:
            canvas.fill(P["panel_shadow"], (c2.right, inner.y + 1, COL_GAP, inner.h - 2))
            view = pygame.Rect(c3.x + PAD, c3.y, c3.w - PAD, c3.h)
            big = place(rest, [self._cell_h(r, True) for r in rest], SLOT_H, view.h)[1] <= view.h
            heights = [self._cell_h(r, big) for r in rest]
            ys, bottom = place(rest, heights, SLOT_H, view.h)
            self._draw_column(canvas, view, rest, heights, ys, bottom,
                              lambda r, x, y, cw, h: self._draw_cell(canvas, r, x, y, cw, h, P, big_next=big),
                              self.col_arrive(2), P)
            self.groups.append((c3.inflate(2, 2), rest, "; ".join(r["desc"] for r in rest)))

    # ---- the jogress
    @staticmethod
    def _hexagon(canvas, cx, cy, radius, P, theme):
        """A strip-like hexagon: the scene's (*theme* "line"), a jogress
        slot's own (GREEN, BLUE), lit ("title") or dim."""
        def make():
            w, h = pixel_art.hexagon_size(radius)
            if theme == "dim":
                colors = (kit.mix(P["line"], P["panel"], 0.5), P["panel"], kit.mix(P["panel"], P["background"], 0.4),
                          P["panel_shadow"])
            elif theme == "line":
                colors = (P["line"], P["panel_light"], P["panel"], P["panel_shadow"])
            elif theme == "title":
                fill = P["title"]
                colors = (P["highlight"], kit.mix(fill, (255, 255, 255), 0.3), fill, kit.mix(fill, (0, 0, 0), 0.45))
            else:
                tones = theme_colors(theme)
                fill = tones["fg"]
                colors = (tones["highlight"], kit.mix(fill, (255, 255, 255), 0.3), fill, kit.mix(fill, (0, 0, 0), 0.45))
            return pixel_art.hexagon_shape(w, h, colors)
        pic = _cached(("hex", radius, theme), make)
        canvas.blit(pic, (cx - pic.get_width() // 2, cy - pic.get_height() // 2))

    @staticmethod
    def _tick(canvas, x, y, ok):
        color = (120, 220, 140) if ok else (226, 84, 84)
        if ok:
            for dx, dy in ((0, 3), (1, 4), (2, 5), (3, 4), (4, 3), (5, 2), (6, 1)):
                canvas.fill(color, (x + dx, y + dy - 1, 1, 2))
        else:
            for k in range(6):
                canvas.fill(color, (x + k, y + k, 1, 1))
                canvas.fill(color, (x + 5 - k, y + k, 1, 1))

    def _draw_jogress(self, canvas, r, P):
        """The pair, what comes out, what it costs and JOGRESS."""
        flow = self.jog
        radius = 20
        hw, hh = pixel_art.hexagon_size(radius)
        cy = r.y + 8 + hh // 2
        run = flow.merged()
        cx_a, cx_b, cx_r = r.centerx - 68, r.centerx - 8, r.centerx + 62
        lit = flow.ready() or run > 0 or flow.exchanging()
        self._hexagon(canvas, cx_r, cy, radius, P, "title" if run >= 1 else ("line" if lit else "dim"))
        unknown = _cached("jog_unknown", lambda: pixel_art.fit_whole(
            pixel_art.native_pixels(pixel_art.base_sprite("Battle_JogressUnknown")), 32))
        pic = kit.darkened(unknown, 90) if not lit else unknown
        bob = int(math.sin(self.t * 4) * 1.5) if run >= 1 else 0
        canvas.blit(pic, (cx_r - pic.get_width() // 2, cy - pic.get_height() // 2 + bob))
        ax = cx_r - hw // 2 - 12
        ink = P["title"] if lit else P["dim"]
        kit.arrow(canvas, ax + 6, cy, 1, ink, 4)
        canvas.fill(ink, (ax - 2, cy, 6, 1))
        partner = flow.partner()
        if run < 1:
            for cx, who, theme in ((cx_a, flow.pet, PAIR_THEMES[0]), (cx_b, partner, PAIR_THEMES[1])):
                x = int(kit.lerp(cx, cx_r, run))
                self._hexagon(canvas, x, cy, radius, P, theme if who is not None else "dim")
                if who == "device":
                    art = _cached("jog_serial", lambda: pixel_art.fit_whole(pixel_art.native_pixels(
                        image_load(constants.SERIAL_PATH).convert_alpha()), 32))
                    if not flow.device_ready():
                        art = kit.darkened(art, 120)
                    canvas.blit(art, (x - art.get_width() // 2, cy - art.get_height() // 2))
                elif who is not None:
                    art = pet_pic(who, 2, self.t, seed=3)
                    if art is not None:
                        canvas.blit(art, (x - art.get_width() // 2, cy - art.get_height() // 2 - 1))
                else:
                    F(canvas, "?", x, cy - 6, P["dim"], "c")
            plus = (cx_a + hw // 2 + cx_b - hw // 2 - 12) // 2
            canvas.fill(P["text"], (plus - 2, cy, 5, 1))
            canvas.fill(P["text"], (plus, cy - 2, 1, 5))
        ny = cy + hh // 2 + 3
        if run < 1 and partner == "device":
            F(canvas, "DEVICE", cx_b, ny - 1, P["dim"], "c")
        if run < 1 and len(flow.choices) > 1 and not flow.exchanging():
            for rect, d in (((cx_b - hw // 2 - 12, cy - 6, 10, 13), -1), ((cx_b + hw // 2 + 2, cy - 6, 10, 13), 1)):
                button = kit.arrow_button(canvas, P, rect, d)
                self.hits.append((button, (lambda d=d: flow.step(d)), False))
        ly = ny + 1
        if run < 1 and partner != "device":
            info = flow.info()
            if info is not None:
                if flow.cost and flow.cost != "Nothing":
                    width = F(canvas, f"{flow.cost} FULL", r.x + 8, ly - 1, P["text"])
                    for k in range(2):
                        self._tick(canvas, r.x + 12 + width + k * 9, ly, flow.paid(k))
                F(canvas, "BOTH EVOLVE" if info.get("is_dual") else "ONE DIGIMON", r.right - 8, ly - 1, P["text"], "r")
        go = pygame.Rect(r.centerx - 32, r.bottom - 23, 64, 21)
        self.go_rect = None
        if flow.exchanging():
            F(canvas, f"WAITING {flow.seconds_left()}s", r.centerx, go.y + 5, P["soft"], "c")
        elif run <= 0:
            kit.chip(canvas, P, go.x, go.y, "JOGRESS", lit=self._lit(), width=64, enabled=flow.ready())
            self.go_rect = go
            self.hits.append((go, (lambda: flow.go(go)), None))


# ---------------------------------------------------------------- the button in the frame
class JogressButton(UIComponent):
    """JOGRESS in the frame's BACK slot: a plate with pointed ends in the
    pair's two colours (green and blue, as the strip shows a pair), a helix
    and the word in the devices' small capitals. Lit with a slow glow while a
    partner is ready (two steps a second), grey with none; the scene hides it
    for a Digimon with no jogress."""
    #: The plate (58x21) inside the component, which leaves room for the
    #: cursor's corners and the glow
    RECT = (122, 0, 66, 25)
    PLATE = (4, 0, 58, 21)

    def __init__(self, callback):
        super().__init__(*self.RECT)
        self.callback = callback
        self.focusable = True
        self.is_dynamic = True
        self.own_press = True
        self.state = "dim"
        self.description = ""
        self.t = 0.0
        self.cursor = kit.Cursor()
        self._key = None

    def set_state(self, state, description):
        if state != self.state or description != self.description:
            self.state, self.description = state, description
            self.needs_redraw = True

    # ------------------------------------------------------------ input
    def activate(self):
        press.then(self, self.PLATE, self.callback)
        return True

    def handle_event(self, event):
        if not self.visible or not isinstance(event, tuple) or len(event) != 2:
            return False
        event_type, data = event
        if event_type == "LCLICK":
            if data and "pos" in data:
                return self.handle_mouse_click(data["pos"], event_type)
            return False
        if self.focused and event_type in ("A", "ENTER"):
            return self.activate()
        return False

    def handle_mouse_click(self, mouse_pos, action="LCLICK"):
        if action != "LCLICK" or not self.visible or not self.rect.collidepoint(mouse_pos):
            return False
        return self.activate()

    def update(self):
        UIComponent.update(self)
        self.t += 1.0 / max(1, constants.FRAME_RATE)
        key = (self.state, self.focus_visible(), int(self.t * 2), math.sin(self.t * math.pi * 2) > 0)
        if key != self._key or self.cursor.moving:
            self._key = key
            self.needs_redraw = True

    # ------------------------------------------------------------ drawing
    def _plate(self, P, lit, rim):
        def make():
            w, h = self.PLATE[2:]
            cols = PAIR_FG if lit else ((88, 104, 92), (84, 98, 108))
            s = pygame.Surface((w, h), pygame.SRCALPHA)
            cut = 6
            for yy in range(h):
                inset = int(round(abs(yy - (h - 1) / 2) / ((h - 1) / 2) * cut))
                for xx in range(inset, w - inset):
                    c = kit.mix(cols[0], cols[1], kit.ease(xx / (w - 1)))
                    if yy < h // 2 - 3:
                        c = kit.mix(c, (255, 255, 255), 0.18)
                    elif yy > h // 2 + 4:
                        c = kit.mix(c, (0, 0, 0), 0.25)
                    s.set_at((xx, yy), c)
                if inset < w - inset:
                    s.set_at((inset, yy), rim)
                    s.set_at((w - 1 - inset, yy), rim)
            s.fill(rim, (cut, 0, w - 2 * cut, 1))
            s.fill(rim, (cut, h - 1, w - 2 * cut, 1))
            ink = (255, 255, 255) if lit else (176, 176, 180)
            soft = kit.mix(ink, cols[1], 0.4)
            middle = P["highlight"] if lit else ink
            for j, row in enumerate(HELIX):
                for i, ch in enumerate(row):
                    if ch != ".":
                        s.set_at((8 + i, 4 + j), {"x": ink, "o": soft, "+": middle}[ch])
            lx = 18
            for ch in "JOGRESS":
                rows = lcd_font._SMALL_CAPS[ch]
                for j, row in enumerate(rows):
                    for i, c in enumerate(row):
                        if c == "#":
                            s.set_at((lx + i, 8 + j), ink)
                lx += len(rows[0]) + 1
            return s
        return _cached(("jog_plate", lit, tuple(rim)), make)

    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager:
            return pixel_art.upscale(canvas, scale)
        P = palette(self.manager)
        lit = self.state == "ready"
        glow = lit and int(self.t * 2) % 2 == 0
        focus = self.focus_visible()
        if lit:
            rim = P["highlight"] if glow or focus else kit.mix(PAIR_FG[0], PAIR_FG[1], 0.5)
        else:
            rim = P["highlight"] if focus else (120, 120, 126)
        x, y, w, h = self.PLATE
        canvas.blit(self._plate(P, lit, tuple(rim)), (x, y))
        if glow:
            canvas.fill(kit.mix(P["highlight"], P["background"], 0.4), (x + 6, y + h, w - 12, 1))
        if focus:
            self.cursor.draw(canvas, self.PLATE, P, self.t, 1.0 / max(1, constants.FRAME_RATE))
        else:
            self.cursor.rect, self.cursor.moving = None, False
        return pixel_art.upscale(canvas, scale)
