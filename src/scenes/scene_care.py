"""
Care scene - the DinoKun's spa (UI rework 3.0, 2026-12-18: the owner's pick
of variant 2 "SPA" of utilities/claude/ui_rework/care_spa_mockups.py, "looks
great"). The poop button opens it while a `_kun` pet (a DinoKun,
utils.kun_format) or one with Discipline (a Tamagotchi, utils.discipline;
2026-12-20) is in the party; without one the button flushes on the main
screen as it always has (scenes.scene_maingame).

    the room     a small bathhouse, all ours (ui.spa_art): a dawn Fuji on the
                 back wall, a wooden tub with its duck and a towel on the rim,
                 a paper lantern on the beam for each Digimon of the party,
                 lit while it needs no care (no poop, not misbehaving; its
                 Happiness full where its module shows it). The tub steams;
                 in a bath the steam thickens and the room fogs in steps
    the tags     CLEAN, then BATH and PET (a DinoKun in the party) and SCOLD
                 (a Digimon with Discipline in it) hang from the beam, one
                 under the other (the theme's plates, the game's focus look:
                 four corners, the focused icon bobbing). UP / DOWN choose, A
                 does it, DOWN past the last goes to the strip
    the guest    one Digimon on the floor acting the care at 3x: the strip's
                 Digimon last focused when the action is for it, else the
                 first it is for
    the strip    the party (ALL / ONLY / SEL, SELECT switches); a poop chip
                 on whoever has poop, a shout on whoever misbehaves; under
                 each, its Happiness while BATH is chosen, its Education
                 grade while PET is, its Discipline while SCOLD is

CLEAN leaves for the main screen, where the game's own flush plays (owner,
2026-12-18: "the cleaning animation I'd still rather move back to the main
game scene as the poops are there not in the bath"); with no poop, or when
the main screen would not flush, it is refused here the same way.

BATH: the device's shower bath (`_kun` frames 26 27 26 28 under its shower,
2 s), then a hop into the tub, a soak in thick steam, out with the towel on
its head: a point of Happiness where the module shows it
(utils.need_meters). PET: the device's petting (20 21 under its hand, 2 s)
with hearts rising: a point of Happiness and an Education step
(utils.education) where the module shows them. Both act on the strip's
choice, the DinoKun only (asleep they are left alone): a Digimon in the
party is shown but takes neither, and the bar says so. The effect lands
when the show reaches it, or when the scene is left before that.

SCOLD (owner, 2026-12-20: "scene care close to petting"): the shout, the pet
cross under its cloud for 2 s (the device's discipline), then its Discipline
up a step (utils.discipline) if it was misbehaving. Where some misbehave the
scolding is theirs alone; where none does it changes nothing, as on the
device, and the bar says so before.

Pi Zero 2W: the room is baked per lantern state and fog step at the
screen's scale and blitted opaque; what moves is a few small blits and
fills a frame (the guest and its prop, up to 14 wisps, 6 clouds, 7 bubbles,
8 drops, 4 hearts, the duck), every picture scaled once and kept.
"""
import math
import random

import pygame

from core import constants, game_globals, runtime_globals
from core import pet_stats
from models.animation import PetFrame
from scenes.base_scene import BaseScene
from scenes.party_strip import PartyStrip, chosen_pets
from ui import lcd_font, pixel_art, press, spa_art
from ui.components.component import UIComponent
from ui.scene_palette import scene_palette
from ui.spa_art import FEET, GUEST_X, TAGS, TUB, TUB_X, WATER_Y, WATER_HI
from ui.ui_constants import TEXT_FONT
from utils import art_overrides, discipline, education, need_meters, pet_formats
from utils.asset_utils import base_font
from utils.kun_format import is_kun_pet
from utils.module_utils import get_module
from utils.pet_utils import scene_strategy

SCENE = "care"
#: Every action, in the tags' order; a party has those of ``party_actions``
ACTIONS = ("clean", "bath", "pet", "scold")
WORDS = {"clean": "CLEAN", "bath": "BATH", "pet": "PET", "scold": "SCOLD"}
#: A pet frame lasts this long (the game's standard)
BEAT = 0.5
#: The bar's line for a Digimon at BATH or PET
KUN_ONLY = {"bath": "Only DinoKun take baths", "pet": "Only DinoKun are petted here"}
MODE_NOTES = {"all": "ALL: every DinoKun takes it",
              "only": "ONLY: those who need it",
              "sel": "SEL: the {many} you pick"}
#: The same without a DinoKun in the party
MODE_NOTES_ALL = dict(MODE_NOTES, all="ALL: the whole party takes it")
#: The bath (s): the guest's poses, its path, when it is in the water, when
#: it comes out (the effect lands) and when the show ends
BATH_POSES = (("bath", 2.0), ("idle", 0.9), ("happy", 2.4), ("idle", 0.9), ("happy", 1.2))
BATH_PATH = ((2.0, "stand", None), (0.6, "hop", (GUEST_X, TUB_X)), (0.3, "sink", None), (2.2, "soak", None),
             (0.3, "rise", None), (0.6, "hop", (TUB_X, GUEST_X)), (1.2, "stand", None))
BATH_SOAK, BATH_OUT, BATH_END = 2.9, 5.25, 7.2
#: The petting (s): poses, the hearts (when, where from the head, their
#: sway), when the effect lands, the show's end
PET_POSES = (("petted", 2.0), ("happy", 1.2))
HEARTS = ((0.3, -24, 0.0), (0.75, 20, 1.6), (1.2, -16, 3.1), (1.65, 26, 4.4))
HEART_LIFE = 1.2
PET_LAND, PET_END = 2.0, 3.2
#: The scolding (s): poses, the shout beside it (when, how long), when the
#: effect lands, the show's end
SCOLD_POSES = (("angry", 2.0), ("idle", 1.2))
SHOUTS = ((0.0, 0.7), (1.0, 0.7))
SCOLD_LAND, SCOLD_END = 2.0, 3.2
#: The steam's strength each phase of a bath (0-1), and the fog's steps
#: (at most one every FOG_STEP s)
HEAT = {"shower": 0.45, "soak": 1.0, "after": 0.6}
IDLE_HEAT = 0.15
FOG_STEP = 0.45
#: A result's or a refusal's line stays on the bar this long (s)
LINE_FOR = 2.5
#: The Education chip's letters slide this long at a step up; it stays lit
GRADE_SLIDE, GRADE_LIT = 0.4, 1.2


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# ---------------------------------------------------------------- the rules
def alive(pet):
    return pet.state != "dead" and pet.stage > 0


def can_care(pet):
    """Whether BATH and PET are for *pet*: a hatched, living DinoKun that is
    awake."""
    return alive(pet) and pet.state != "nap" and is_kun_pet(pet)


def can_scold(pet):
    """Whether SCOLD is for *pet*: hatched, alive, awake, with Discipline."""
    return alive(pet) and pet.state != "nap" and discipline.shown(get_module(pet.module))


def party_actions(party):
    """The tags of *party*: CLEAN always, BATH and PET for the DinoKun, SCOLD
    for those with Discipline."""
    kun = any(is_kun_pet(p) for p in party)
    scolded = any(discipline.shown(get_module(p.module)) for p in party)
    return tuple(a for a in ACTIONS if a == "clean" or (scolded if a == "scold" else kun or not scolded))


def poops(pet):
    """The poops *pet* left since the last flush, while there is poop."""
    if not game_globals.poop_list:
        return 0
    try:
        return max(0, int(getattr(pet, "unflushed_poops", 0) or 0))
    except (TypeError, ValueError):
        return 0


def happiness_low(pet):
    module = get_module(pet.module)
    return need_meters.shown(module, "happiness") and not need_meters.full(pet, module, "happiness")


def education_low(pet):
    module = get_module(pet.module)
    return education.shown(module) and education.value(pet, module) < education.top(module)


def needs(pet, action):
    """ONLY: whether *pet* needs *action* (its Happiness, for PET also its
    grade, below the top; for SCOLD it misbehaves)."""
    if action == "scold":
        return discipline.misbehaving(pet)
    if action == "bath":
        return happiness_low(pet)
    if action == "pet":
        return happiness_low(pet) or education_low(pet)
    return poops(pet) > 0


def lit(pet):
    """A lantern lit: the Digimon needs no care here (no poop, not
    misbehaving, its Happiness full where its module shows it). An egg's is
    lit, a dead one's dark."""
    if pet.state == "dead":
        return False
    if pet.stage <= 0:
        return True
    return poops(pet) == 0 and not happiness_low(pet) and not discipline.misbehaving(pet)


def can_flush():
    from scenes.scene_maingame import SceneMainGame
    return SceneMainGame._can_flush()


def names(pets, noun="DinoKun"):
    n = [p.name for p in pets]
    if len(n) == 1:
        return n[0]
    if len(n) == 2:
        return f"{n[0]} and {n[1]}"
    return f"{len(n)} {noun}"


def verb(pets, one, many):
    return one if len(pets) == 1 else many


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


# ---------------------------------------------------------------- the pets' frames
def pose_frames(pet, pose):
    """The pictures *pet* plays for *pose* (its whole size), in order: its
    device's own (utils.pet_formats), else the Digimon's idle (HAPPY with
    IDLE1 for "happy")."""
    frames = pet_formats.pose(pet, pose)
    if frames:
        return frames
    order = {"happy": (PetFrame.HAPPY, PetFrame.IDLE1),
             "angry": (PetFrame.IDLE1, PetFrame.ANGRY)}.get(pose, (PetFrame.IDLE1, PetFrame.IDLE2))
    out = []
    for frame in order:
        try:
            surface = pet.get_sprite(frame.value)
        except (IndexError, TypeError, AttributeError, KeyError):
            surface = None
        if surface is None and out:
            surface = out[0]
        if surface is not None:
            out.append(surface)
    return out


def dot_scale(art):
    """The guest's scale: 3x for the 16-dot art (48 px tall on the 240
    canvas, as the main screen); larger art less."""
    w, h = art.get_size()
    return max(1, 48 // max(16, h, w * 16 // 19))


# ---------------------------------------------------------------- components
class SpaRoom(UIComponent):
    """The whole screen under the frame: the baked room, then what moves
    (the scene draws it: SceneCare.paint)."""

    #: Baked rooms kept at the screen's scale: a lantern state's fog steps
    KEEP = 5

    def __init__(self, scene):
        super().__init__(0, 0, 240, 240)
        self.scene = scene
        self.is_dynamic = True
        self._baked = {}

    def backdrop(self, lights, fog):
        scale = self.manager.ui_scale if self.manager else 1
        key = (lights, fog, scale)
        picture = self._baked.get(key)
        if picture is None:
            while len(self._baked) >= self.KEEP:
                self._baked.pop(next(iter(self._baked)))
            picture = pixel_art.upscale(spa_art.backdrop(lights, fog), scale)
            try:
                picture = picture.convert()
            except pygame.error:
                pass
            self._baked[key] = picture
        return picture

    def render(self):
        return pygame.Surface((1, 1), pygame.SRCALPHA)

    def draw(self, surface, ui_local=False):
        if self.manager is None:
            return
        self.scene.paint(surface, self.rect.x, self.rect.y, self.manager.ui_scale)


class CareTags(UIComponent):
    """The tags hanging from the beam: the flush, the shower, the hand, the
    shout over their words. One focusable control: UP / DOWN choose (DOWN
    past the last, or UP past CLEAN, leaves it), A does the chosen action;
    the mouse chooses by hovering and acts with a click, a tap acts at once."""

    #: The control round the tags (1x), with room for the cursor's corners;
    #: as tall as its tags need
    RECT = (1, 25, 62)

    def __init__(self, scene):
        last = TAGS[len(scene.actions) - 1]
        super().__init__(*self.RECT, last[1] + last[3] + 4 - self.RECT[1])
        self.scene = scene
        self.focusable = True
        self.is_dynamic = True
        self.description = ""
        self._tick = 0
        self._cursor = None
        self._key = None
        self._font = base_font(TEXT_FONT, 16)
        self._plates = {}

    # ------------------------------------------------------------ places
    def tag_rect(self, n):
        """Tag *n* in the control's own 1x picture."""
        x, y, w, h = TAGS[n]
        return pygame.Rect(x - self.RECT[0], y - self.RECT[1], w, h)

    def screen_rect(self, n):
        scale = self.manager.ui_scale if self.manager else 1
        r = self.tag_rect(n)
        return pygame.Rect(self.rect.x + r.x * scale, self.rect.y + r.y * scale, r.w * scale, r.h * scale)

    def _tag_at(self, local):
        for n in range(len(self.scene.actions)):
            if self.tag_rect(n).collidepoint(local):
                return n
        return None

    def _local(self, pos):
        scale = self.manager.ui_scale if self.manager else 1
        return (pos[0] - self.rect.x) / scale, (pos[1] - self.rect.y) / scale

    def _seconds(self):
        return self._tick / max(1, constants.FRAME_RATE)

    def _bob(self):
        return int(math.sin(self._seconds() * 4) * 1.5)

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        if not self.visible or not isinstance(event, tuple) or len(event) != 2:
            return False
        kind, data = event
        if kind == "LCLICK":
            if data and "pos" in data and self.rect.collidepoint(data["pos"]):
                n = self._tag_at(self._local(data["pos"]))
                if n is not None:
                    self.scene.choose(n, quiet=True)
                    self.scene.act()
                return True
            return False
        if not self.focused:
            return False
        if kind in ("UP", "DOWN"):
            n = self.scene.index + (1 if kind == "DOWN" else -1)
            if not 0 <= n < len(self.scene.actions):
                return False                # on to the strip, or up to the frame
            if not self.scene.busy():
                self.scene.choose(n)
            return True
        if kind == "RIGHT" and self.manager is not None:
            # The strip, the chosen action kept (its Happiness or grades
            # under the Digimon); DOWN reaches it only from the last tag
            self.manager.set_focused_component(self.scene.strip.selector)
            runtime_globals.game_sound.play("menu")
            return True
        if kind in ("A", "ENTER"):
            self.scene.act()
            return True
        return False

    def press_rect(self, pos=None):
        """ui.press: the tag pressed (a refusal shakes it); nothing while a
        show plays."""
        if not self.manager or self.scene.busy():
            return None
        n = self.scene.index
        if pos is not None:
            n = self._tag_at(self._local(pos))
        return self.screen_rect(n) if n is not None else None

    def get_mouse_sub_rect(self, mouse_pos):
        """Hovering a tag chooses it (UI coordinates, 1x)."""
        base = self.base_rect or self.rect
        if not base.collidepoint(mouse_pos):
            return None
        n = self._tag_at((mouse_pos[0] - base.x, mouse_pos[1] - base.y))
        if n is None:
            return None
        if runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE and not self.scene.busy():
            self.scene.choose(n)
        return self.tag_rect(n).move(base.x, base.y)

    # ------------------------------------------------------------ each frame
    def update(self):
        UIComponent.update(self)
        self._tick += 1
        goal = [float(v) for v in self.tag_rect(self.scene.index)]
        if self._cursor is None:
            self._cursor = goal
        else:
            k = min(1.0, 0.45 * 30 / max(1, constants.FRAME_RATE))
            moved = [c + (g - c) * k for c, g in zip(self._cursor, goal)]
            self._cursor = goal if all(abs(m - g) < 0.5 for m, g in zip(moved, goal)) else moved
        lit = self.focus_visible()
        key = (self.scene.index, lit, tuple(int(v) for v in self._cursor),
               self._bob() if lit else 0, lit and math.sin(self._seconds() * math.pi * 2) > 0,
               self.manager.theme if self.manager else None)
        if key != self._key:
            self._key = key
            self.needs_redraw = True

    # ------------------------------------------------------------ drawing
    def render(self):
        scale = self.manager.ui_scale if self.manager else 1
        base = self.base_rect or self.rect
        canvas = pygame.Surface(base.size, pygame.SRCALPHA)
        if not self.manager:
            return canvas
        P = scene_palette(self.manager.theme, self.manager.get_theme_colors())
        lit = self.focus_visible()
        for n, action in enumerate(self.scene.actions):
            r = self.tag_rect(n)
            chosen = n == self.scene.index
            canvas.blit(self._plate(r.size, P, chosen and lit), r.topleft)
            icon = self.scene.icon(action)
            if icon is not None:
                bob = self._bob() if chosen and lit else 0
                canvas.blit(icon, (r.centerx - icon.get_width() // 2,
                                   r.y + 3 + (16 - icon.get_height()) // 2 + bob))
            word = self._font.render(WORDS[action], False, P["highlight"] if chosen else P["text"])
            ink = pixel_art.ink_rect(word)
            canvas.blit(word, (r.centerx - ink.width // 2 - ink.x, r.bottom - 10 - ink.y))
        if lit and self._cursor is not None:
            self._corners(canvas, P)
        return pixel_art.upscale(canvas, scale)

    def _plate(self, size, P, focused):
        """A tag: a cut-corner plate in the panel's shades, its rim the
        highlight while focused."""
        key = (size, focused, P["panel"], P["line"], P["highlight"])
        if key not in self._plates:
            w, h = size
            cut = 4
            s = pygame.Surface((w, h), pygame.SRCALPHA)
            pts = [(cut, 0), (w - 1 - cut, 0), (w - 1, cut), (w - 1, h - 1 - cut), (w - 1 - cut, h - 1),
                   (cut, h - 1), (0, h - 1 - cut), (0, cut)]
            pygame.draw.polygon(s, P["panel"], pts)
            s.fill(P["panel_light"], (cut, 1, w - 2 * cut, 1))
            s.fill(P["panel_shadow"], (cut, h - 2, w - 2 * cut, 1))
            pygame.draw.polygon(s, P["highlight"] if focused else P["line"], pts, 1)
            self._plates[key] = s
        return self._plates[key]

    def _corners(self, canvas, P):
        """The cursor: four corners in the highlight colour, breathing."""
        x, y, w, h = (int(round(v)) for v in self._cursor)
        grow = 2 + (1 if math.sin(self._seconds() * math.pi * 2) > 0 else 0)
        x, y, w, h = x - grow, y - grow, w + 2 * grow, h + 2 * grow
        color, arm = P["highlight"], 4
        for cx, cy, sx, sy in ((x, y, 1, 1), (x + w - 1, y, -1, 1), (x, y + h - 1, 1, -1),
                               (x + w - 1, y + h - 1, -1, -1)):
            canvas.fill(color, (min(cx, cx + sx * (arm - 1)), cy, arm, 1))
            canvas.fill(color, (cx, min(cy, cy + sy * (arm - 1)), 1, arm))


# ---------------------------------------------------------------- the scene
class SceneCare(BaseScene):
    THEME = "LILAC"
    TITLE = "CARE"
    MOTIF = None

    def __init__(self) -> None:
        self.t = 0.0
        #: The tags this party has, and the one chosen
        self.actions = party_actions(game_globals.pet_list)
        self.index = 0
        self.tags = None
        self.strip = None
        self.room = None
        #: The show playing: {"action", "start", "poses", "pets", "guest", "until"}
        self.show = None
        #: The guest's path in a bath: (start, BATH_PATH)
        self.motion = None
        self.soak_feet = WATER_Y + 24
        #: (when, what) still to happen in the show
        self.after = []
        #: (action, pets) whose effect has not landed yet
        self.pending = None
        #: (text, until): a result's or a refusal's line on the bar
        self.line = None
        self.leaving = False
        self.pick = None
        self.guest = None
        self.guest_t = -9.0
        self.towel_on = None
        self.hearts = []                # (born, x, y, sway)
        self.grade_steps = {}           # id(pet) -> (when, pet, old label, new label)
        self.shouts = []                # (born, how long): a scolding's bursts
        self.steam = []                 # (born, x, life, rise, sway)
        self.clouds = []                # (born, x, y, life, size)
        self.bubbles = []               # (born, x, life)
        self.drops = []                 # (born, x, y, vx, vy)
        self.heat = IDLE_HEAT
        self.fog = 0
        self.fog_t = 0.0
        self.rng = random.Random(3)
        self._icons = {}
        self._chips = {}
        self._strip_chips = []
        self._palette_key = None
        self._palette = None
        super().__init__()
        for k in range(5):              # the tub already steams
            self._spawn_steam(age=k * 0.7)
        self.update_guest()
        self.ui_manager.set_focused_component(self.tags)
        runtime_globals.game_console.log("[SceneCare] the spa opened")

    # ------------------------------------------------------------ setup
    def setup_content(self):
        # The room goes under the frame's layer (as the Sleep scene's sky):
        # added for its manager and scaled rect, then drawn by the scene.
        self.ui_manager.remove_component(self.background)
        self.room = SpaRoom(self)
        self.ui_manager.add_component(self.room)
        self.ui_manager.components.remove(self.room)
        self.tags = CareTags(self)
        self.ui_manager.add_component(self.tags)
        self.strip = PartyStrip(takers=self._takers, meter=self._meter, note=self._note,
                                mode_notes=MODE_NOTES if "bath" in self.actions else MODE_NOTES_ALL,
                                verb="be cared for", scene=SCENE)
        selector = self.strip.selector
        selector.decorate = self._decorate
        selector.show_hearts_row = True
        self.ui_manager.add_component(selector)
        self.strip.start()

    # ------------------------------------------------------------ who
    def action(self):
        return self.actions[self.index]

    def busy(self):
        return self.show is not None and self.t < self.show["until"]

    def _takers(self, chosen, action=None):
        action = action or self.action()
        if action == "clean":
            # The flush is everyone's: whoever has poop
            return [p for p in game_globals.pet_list if alive(p) and poops(p)]
        if action == "scold":
            # Whoever misbehaves; where nobody does, the scolding is for
            # nothing (the device lets it)
            pets = [p for p in chosen if can_scold(p)]
            pets = [p for p in pets if discipline.misbehaving(p)] or pets
        else:
            pets = [p for p in chosen if can_care(p)]
        if scene_strategy(SCENE) == 1 and not runtime_globals.selected_pets:
            pets = [p for p in pets if needs(p, action)]
        return pets

    def takers(self, action=None):
        return self._takers(chosen_pets(), action)

    def default_guest(self):
        action = self.action()
        takers = self.takers()
        if self.pick is not None and any(self.pick is p for p in takers):
            return self.pick
        if takers:
            return takers[0]
        party = [p for p in game_globals.pet_list if alive(p)]
        if action != "clean":
            theirs = [p for p in party if (discipline.shown(get_module(p.module)) if action == "scold"
                                           else is_kun_pet(p))]
            if theirs:
                return theirs[0]
        return party[0] if party else None

    def update_guest(self):
        if self.busy():
            return
        guest = self.default_guest()
        if guest is not self.guest:
            self.guest = guest
            self.guest_t = self.t
            if self.towel_on is not guest:
                self.towel_on = None

    # ------------------------------------------------------------ choosing
    def choose(self, n, quiet=False):
        if n == self.index or self.busy() or not 0 <= n < len(self.actions):
            return
        self.index = n
        self.pick = None
        self.line = None
        if not quiet:
            runtime_globals.game_sound.play("menu")
        self.strip.refresh()
        self.update_guest()

    def act(self):
        """A on a tag (or a click): the chosen action, or its refusal (the
        "cancel" sound, ui.press shakes the tag, the bar says why)."""
        if self.busy() or self.leaving:
            return
        action = self.action()
        if action == "clean":
            self._clean()
            return
        pets = self.takers()
        if not pets:
            self.refuse(self.why_not(action))
            return
        guest = self.guest if any(self.guest is p for p in pets) else pets[0]
        if guest is not self.guest:
            self.guest = guest
            self.guest_t = -9.0
        runtime_globals.game_sound.play("menu")
        {"bath": self._bath, "pet": self._pet, "scold": self._scold}[action](guest, pets)

    def refuse(self, text):
        runtime_globals.game_sound.play("cancel")
        self.say(text)

    def say(self, text, until=None):
        self.line = (text, self.t + LINE_FOR if until is None else until)

    def why_not(self, action):
        """The bar's line when nobody takes *action*."""
        party = [p for p in game_globals.pet_list if alive(p)]
        if action == "scold":
            theirs = [p for p in chosen_pets() if alive(p) and discipline.shown(get_module(p.module))]
            if theirs and all(p.state == "nap" for p in theirs):
                return f"{names(theirs, pet_formats.noun(theirs))} {verb(theirs, 'is', 'are')} asleep"
            return "Nobody is misbehaving"
        kun = [p for p in party if is_kun_pet(p)]
        if not kun or not any(is_kun_pet(p) for p in chosen_pets() if alive(p)):
            return KUN_ONLY[action]
        awake = [p for p in kun if p.state != "nap"]
        if not awake:
            return f"{names(kun)} {verb(kun, 'is', 'are')} asleep"
        return "Nobody needs a bath" if action == "bath" else "Nobody needs petting"

    # ------------------------------------------------------------ CLEAN
    def _clean(self):
        """The main screen's flush (owner, 2026-12-18: the poops are there,
        not in the bath), refused as the main screen refuses it."""
        if not game_globals.poop_list:
            self.refuse("No poop to clean")
            return
        if not can_flush():
            self.refuse("No flushing while they sleep")
            return
        self.leaving = True
        runtime_globals.game_sound.play("menu")
        press.play(self.ui_manager, self.tags.screen_rect(0), callback=self._to_flush)

    def _to_flush(self):
        runtime_globals.care_flush = True
        runtime_globals.game_console.log("[SceneCare] CLEAN: back to the main screen's flush")
        self.leave("game")

    # ------------------------------------------------------------ BATH
    def _bath(self, guest, pets):
        """The device's shower bath, then the sento's soak (care_spa_mockups
        Spa.bath)."""
        # A point of Happiness and nothing else (owner, 2026-12-19: "I don't
        # think it has any other use"; the game has no dirty state)
        t0 = self.t
        self.show = {"action": "bath", "start": t0, "poses": BATH_POSES, "pets": list(pets), "guest": guest,
                     "until": t0 + BATH_END}
        self.motion = (t0, BATH_PATH)
        self.pending = ("bath", list(pets))
        self.towel_on = None
        # In the water to the chin: the smile's top ten rows over it
        smile = self._native(pose_frames(guest, "happy"), 1)
        if smile is not None:
            box = smile.get_bounding_rect(min_alpha=1)
            self.soak_feet = WATER_Y + 1 + (smile.get_height() - box.y - 10) * dot_scale(smile)
        who = names(pets)
        self.say(f"{who} {verb(pets, 'takes', 'take')} a shower", until=t0 + BATH_SOAK)

        def soak():
            self.say(f"{who} {verb(pets, 'soaks', 'soak')} in the hot tub", until=t0 + BATH_OUT)
            for k in range(8):
                self.drops.append((self.t, TUB_X + (-20, -12, -6, 4, 10, 18, -16, 14)[k], WATER_Y,
                                   (-30, -18, -8, 6, 14, 28, -24, 22)[k], (-60, -74, -80, -82, -76, -62, -52, -56)[k]))

        def out():
            self.towel_on = guest
            changed = self.land()
            runtime_globals.game_sound.play("happy")
            if changed:
                self.say(f"Happiness up: {names(changed)}", until=t0 + BATH_END + 1.0)
            else:
                self.say(f"{who} enjoyed the bath", until=t0 + BATH_END + 1.0)
        self.after = [(t0 + BATH_SOAK, soak), (t0 + BATH_OUT, out)]
        runtime_globals.game_console.log(f"[SceneCare] BATH: {who}")

    # ------------------------------------------------------------ PET
    def _pet(self, guest, pets):
        """The device's petting under its hand, hearts rising."""
        # Happiness and an Education step, nothing else (owner, 2026-12-19:
        # no other use; the game has no angry/selfish state to calm)
        t0 = self.t
        self.show = {"action": "pet", "start": t0, "poses": PET_POSES, "pets": list(pets), "guest": guest,
                     "until": t0 + PET_END}
        self.motion = None
        self.pending = ("pet", list(pets))
        who = names(pets)
        self.say(f"Patting {who}", until=t0 + PET_LAND)
        hx, top = self.head_xy()
        self.after = []
        for when, dx, sway in HEARTS:
            self.after.append((t0 + when, lambda dx=dx, sway=sway: self.hearts.append(
                (self.t, hx + dx, top + 10, sway))))

        def land():
            olds = {id(p): education.label(p, get_module(p.module)) for p in pets}
            self.land()
            runtime_globals.game_sound.play("happy")
            # Each grade that rose steps up on its chip (the strip's, the guest's)
            risen = []
            for p in pets:
                module = get_module(p.module)
                if education.shown(module) and education.label(p, module) != olds[id(p)]:
                    self.grade_steps[id(p)] = (self.t, p, olds[id(p)], education.label(p, module))
                    risen.append(p)
            until = t0 + PET_END + 1.0
            if len(pets) == 1 and education.shown(get_module(guest.module)):
                self.say(f"{guest.name} is happy: Education {education.label(guest, get_module(guest.module))}",
                         until=until)
            elif risen:
                self.say(f"Education up: {names(risen)}", until=until)
            else:
                self.say(f"{who} {verb(pets, 'is', 'are')} happy", until=until)
        self.after.append((t0 + PET_LAND, land))
        runtime_globals.game_console.log(f"[SceneCare] PET: {who}")

    # ------------------------------------------------------------ SCOLD
    def _scold(self, guest, pets):
        """The device's discipline: the shout, the pet cross under its cloud,
        and its Discipline up a step if it was misbehaving."""
        t0 = self.t
        for_nothing = not any(discipline.misbehaving(p) for p in pets)
        self.show = {"action": "scold", "start": t0, "poses": SCOLD_POSES, "pets": list(pets), "guest": guest,
                     "until": t0 + SCOLD_END}
        self.motion = None
        self.pending = ("scold", list(pets))
        who = names(pets, pet_formats.noun(pets))
        self.say(f"Scolding {who}", until=t0 + SCOLD_LAND)
        self.shouts = [(t0 + when, length) for when, length in SHOUTS]
        # The original Tamagotchi's scolding (owner, 2026-12-21: only
        # Tamagotchis are scolded, so theirs is the sound)
        runtime_globals.game_sound.play("chi_scold")

        def land():
            olds = {id(p): discipline.label(p) for p in pets}
            changed = self.land()
            for p in changed:
                if discipline.label(p) != olds[id(p)]:
                    self.grade_steps[id(p)] = (self.t, p, olds[id(p)], discipline.label(p))
            until = t0 + SCOLD_END + 1.0
            if for_nothing:
                self.say(f"{who} had done nothing wrong", until=until)
                return
            runtime_globals.game_sound.play("happy")
            if len(changed) == 1:
                self.say(f"{changed[0].name}: Discipline {discipline.label(changed[0])}", until=until)
            else:
                self.say(f"{who} behave: Discipline up", until=until)
        self.after = [(t0 + SCOLD_LAND, land)]
        runtime_globals.game_console.log(f"[SceneCare] SCOLD: {who}")

    # ------------------------------------------------------------ the effect
    def land(self):
        """The care's effect on its Digimon (once): BATH a point of
        Happiness, PET a point of Happiness and an Education step, SCOLD a
        step of Discipline for who misbehaved, where each module shows them.
        The Digimon it changed."""
        if not self.pending:
            return []
        action, pets = self.pending
        self.pending = None
        changed = []
        for pet in pets:
            if action == "scold":
                if pet.scold():
                    changed.append(pet)
                continue
            module = get_module(pet.module)
            up = need_meters.fill(pet, module, "happiness", 1)
            if action == "pet":
                up = education.raise_grade(pet, module, 1) or up
            if up:
                changed.append(pet)
        party = game_globals.pet_list
        for i, pet in enumerate(party):
            if action != "scold" and any(pet is p for p in pets):
                self.strip.selector.react(i, "happy")
        self.strip.refresh()
        runtime_globals.game_console.log(
            f"[SceneCare] {action} landed: " + (", ".join(p.name for p in changed) or "nothing to raise"))
        return changed

    def on_leave(self):
        # Left during a show: what it gives is given all the same
        self.land()

    # ------------------------------------------------------------ the bar
    def describe(self):
        """The tags' line: what the chosen action would do now."""
        action = self.action()
        if action == "clean":
            owners = [p for p in game_globals.pet_list if alive(p) and poops(p)]
            if not game_globals.poop_list:
                return "No poop to clean"
            if not can_flush():
                return "No flushing while they sleep"
            n = len(game_globals.poop_list)
            text = f"Clean {plural(n, 'poop')}"
            return text + (f": {names(owners, pet_formats.noun(owners))}" if owners and len(owners) <= 2 else "")
        pets = self.takers()
        if not pets:
            return self.why_not(action)
        if action == "scold":
            if any(discipline.misbehaving(p) for p in pets):
                return f"Scold {names(pets, pet_formats.noun(pets))}: misbehaving"
            return f"{names(pets, pet_formats.noun(pets))} {verb(pets, 'behaves', 'behave')}: no need to scold"
        if action == "bath":
            return f"A bath for {names(pets)}"
        if len(pets) == 1:
            module = get_module(pets[0].module)
            if education.shown(module):
                grade = education.label(pets[0], module)
                if education.value(pets[0], module) >= education.top(module):
                    return f"Pet {pets[0].name}: Education {grade}, the top"
                return f"Pet {pets[0].name}: Education {grade} up"
        return f"Pet {names(pets)}: Education up"

    def _note(self, pet):
        """The strip's line for a focused Digimon (hatched, alive, chosen)."""
        action = self.action()
        name = pet.name
        if action == "clean":
            n = poops(pet)
            return f"{name}: {plural(n, 'poop')}" if n else f"{name}: no poop"
        if action == "scold":
            if not discipline.shown(get_module(pet.module)):
                return f"{name} needs no scolding"
            if pet.state == "nap":
                return f"{name} is asleep"
            return f"{name}: Discipline {discipline.label(pet)}" + (
                ", misbehaving" if discipline.misbehaving(pet) else "")
        if not is_kun_pet(pet):
            return KUN_ONLY[action]
        if pet.state == "nap":
            return f"{name} is asleep"
        module = get_module(pet.module)
        if action == "bath":
            if need_meters.shown(module, "happiness"):
                return (f"{name}: Happiness {need_meters.value(pet, 'happiness')}"
                        f"/{need_meters.cap(module, 'happiness')}")
            return f"{name} enjoys a bath"
        if education.shown(module):
            return f"{name}: Education {education.label(pet, module)}"
        return f"{name} likes a pat"

    # ------------------------------------------------------------ the strip
    def _meter(self, pet):
        """Under a Digimon while BATH is chosen: its Happiness."""
        if self.action() != "bath" or not alive(pet):
            return None
        module = get_module(pet.module)
        if not need_meters.shown(module, "happiness"):
            return None
        top = need_meters.cap(module, "happiness")
        hearts = max(1, min(4, top))
        return ("hearts", pet_stats.heart_fill(need_meters.value(pet, "happiness"), hearts, top / hearts))

    def palette(self):
        manager = self.ui_manager
        key = (manager.theme, tuple(sorted(manager.get_theme_colors().items())))
        if key != self._palette_key:
            self._palette_key = key
            self._palette = scene_palette(manager.theme, manager.get_theme_colors())
        return self._palette

    def _decorate(self, canvas, index, cx, top, box, phase):
        """Under a Digimon its Happiness (BATH), its Education grade (PET) or
        its Discipline (SCOLD); on it, a shout while it misbehaves and a poop
        chip while it has poop, the count with it. A chip
        reaches past its cell's right side: it is drawn once the next cell
        is (the mockup's order), the last one's at once."""
        party = game_globals.pet_list
        if not 0 <= index < len(party):
            return
        pending = [] if index == 0 else self._strip_chips
        self._strip_chips = []
        pet = party[index]
        cx = int(cx)
        if alive(pet):
            action = self.action()
            under = top + box // 2
            if action == "bath":
                self.strip.selector._draw_meter(canvas, index, cx, under, self.palette())
            elif self.has_grade(pet):
                chip = self.grade_chip(*self.grade_now(pet, get_module(pet.module)))
                canvas.blit(chip, (cx - chip.get_width() // 2, under))
            if discipline.misbehaving(pet):
                canvas.blit(spa_art.shout(), (cx - 22, top - 2 + phase))
            n = poops(pet)
            chip = spa_art.poop_chip(pet, phase) if n else None
            if chip is not None:
                pending.append((chip, cx + 1, top + 5, n))
        positions = getattr(self.strip.selector, "cell_positions", None) or []
        later = any(i < len(positions) and positions[i] is not None for i in range(index + 1, len(party)))
        if later:
            self._strip_chips = [c for c in pending if c[1] > cx]       # this cell's own, for the next
            pending = [c for c in pending if c[1] <= cx]
        for chip, x, y, n in pending:
            canvas.blit(chip, (x, y))
            if n > 1:
                digits = lcd_font.lcd_text(str(n), dot=1, ink=(255, 255, 255))
                nx, ny = x + chip.get_width() - digits.get_width() - 1, y - 3
                canvas.fill((24, 22, 30), (nx - 1, ny - 1, digits.get_width() + 2, digits.get_height() + 2))
                canvas.blit(digits, (nx, ny))

    def has_grade(self, pet):
        """Whether the chosen action shows a chip for *pet*: PET its
        Education grade, SCOLD its Discipline."""
        action = self.action()
        module = get_module(pet.module)
        return (action == "pet" and is_kun_pet(pet) and education.shown(module)
                or action == "scold" and discipline.shown(module))

    def grade_now(self, pet, module):
        """(old, new, slide 0-1, fresh) of *pet*'s chip now (``has_grade``)."""
        step = self.grade_steps.get(id(pet))
        if step and step[1] is pet and self.t - step[0] < GRADE_LIT:
            return step[2], step[3], min(1.0, (self.t - step[0]) / GRADE_SLIDE), True
        grade = discipline.label(pet) if self.action() == "scold" else education.label(pet, module)
        return grade, grade, 1.0, False

    def grade_chip(self, old, new, k, fresh):
        """The chip at 1x: the Status scene's Education (PET) or Discipline
        (SCOLD) icon and the grade on a plate of the theme's shades; at a
        step up the old
        grade leaves upward and the new comes in from below (*k*), the rim
        and the letters lit while *fresh*."""
        P = self.palette()
        h = 10
        shift = int(ease(k) * (h - 2))
        name = "discipline" if self.action() == "scold" else "education"
        key = (name, old, new, shift, fresh, P["panel_shadow"], P["line"], P["highlight"])
        chip = self._chips.get(key)
        if chip is None:
            if len(self._chips) > 64:
                self._chips.clear()
            ink = (236, 236, 242)
            icon = spa_art.status_icon(name)
            text_new = self._grade_text(new, P["highlight"] if fresh else ink)
            text_old = self._grade_text(old, ink)
            tw = max(text_new.get_width(), text_old.get_width())
            iw = icon.get_width() if icon is not None else 0
            w = 2 + iw + (2 if iw else 0) + tw + 2
            chip = pygame.Surface((w, h), pygame.SRCALPHA)
            chip.fill(P["panel_shadow"])
            pygame.draw.rect(chip, P["highlight"] if fresh else P["line"], chip.get_rect(), 1)
            if icon is not None:
                chip.blit(icon, (2, 1))
            lx = 2 + iw + (2 if iw else 0)
            box = pygame.Rect(lx, 1, tw, h - 2)
            chip.set_clip(box)
            if shift < h - 2:
                chip.blit(text_old, (lx, 2 - shift))
            chip.blit(text_new, (lx, 2 + (h - 2) - shift))
            chip.set_clip(None)
            self._chips[key] = chip
        return chip

    def _grade_text(self, grade, colour):
        key = ("grade", grade, colour)
        if key not in self._icons:
            word = base_font(TEXT_FONT, 16).render(grade, False, colour)
            ink = pixel_art.ink_rect(word)
            self._icons[key] = word.subsurface(ink).copy() if ink.w and ink.h else word
        return self._icons[key]

    def icon(self, action):
        """A tag's icon at 1x: the game's wave for CLEAN, the device's shower
        (whole) and hand (at 2x) in their colours, our shout for SCOLD."""
        folder = None
        for pet in game_globals.pet_list:
            if is_kun_pet(pet):
                module = get_module(pet.module)
                folder = getattr(module, "folder_path", None)
                if folder:
                    break
        key = (action, folder)
        if key not in self._icons:
            if action == "clean":
                pic = spa_art.flush_icon()
            elif action == "scold":
                pic = spa_art.shout()
            elif action == "bath":
                pic = spa_art.prop_icon(folder, "shower") if folder else None
            else:
                pic = spa_art.prop_icon(folder, "hand") if folder else None
                if pic is not None:
                    pic = pixel_art.upscale(pic, 2)
            self._icons[key] = pic
        return self._icons[key]

    # ------------------------------------------------------------ the show
    def pose_of(self, pet):
        """(pose, seconds into it) *pet* shows now."""
        show = self.show
        if show is not None and any(pet is p for p in show["pets"]):
            el = self.t - show["start"]
            for pose, length in show["poses"]:
                if el < length:
                    return pose, el
                el -= length
        return "idle", self.t

    def _native(self, frames, k):
        if not frames:
            return None
        return spa_art.native(frames[k % len(frames)])

    def guest_frame(self):
        """(the guest's picture at its own pixels, its prop or None): the
        prop (picture, (dx, dy) dots from the frame) under the shower or the
        hand, the device's."""
        pet = self.guest
        if pet is None:
            return None, None
        pose, el = self.pose_of(pet)
        frames = pose_frames(pet, pose)
        k = int(el / BEAT)
        art = self._native(frames, k)
        prop = None
        if pose in ("bath", "petted") and frames:
            props = spa_art.props_for(pet).get(pose)
            if props:
                pictures, places = props
                j = k % len(frames)
                if j < len(pictures) and j < len(places):
                    prop = (pictures[j], places[j])
        return art, prop

    def guest_place(self):
        """(x, feet, the water's clip or None, lift) of the guest on its path."""
        if not self.motion:
            return GUEST_X, FEET, None, 0
        start, path = self.motion
        el = self.t - start
        for length, kind, data in path:
            if el < length:
                k = el / length
                if kind == "hop":
                    a, b = data
                    return int(lerp(a, b, k)), FEET, None, int(abs(math.sin(k * math.pi * 2)) * 12)
                if kind == "sink":
                    return TUB_X, int(lerp(FEET, self.soak_feet, ease(k))), WATER_Y + 1, 0
                if kind == "soak":
                    bob = 1 if int(el / 0.5) % 2 else 0
                    return TUB_X, self.soak_feet + bob, WATER_Y + 1, 0
                if kind == "rise":
                    return TUB_X, int(lerp(self.soak_feet, FEET, ease(k))), None, 0
                return GUEST_X, FEET, None, 0
            el -= length
        self.motion = None
        return GUEST_X, FEET, None, 0

    def guest_rect(self, art, x, feet, lift):
        """Where the guest's frame stands (1x): bottom-centred on (x, feet),
        walking on in two hops when it has just come."""
        k = ease((self.t - self.guest_t) / 0.4)
        if k < 1:
            x -= int((1 - k) * 46)
            lift += int(abs(math.sin(k * math.pi * 2)) * 6)
        f = dot_scale(art)
        w, h = art.get_size()
        return pygame.Rect(x - w * f // 2, feet - lift - h * f, w * f, h * f), f

    def head_xy(self):
        """The guest's head (centre x, top) on the 240 canvas."""
        art, _prop = self.guest_frame()
        if art is None:
            return GUEST_X, FEET - 48
        x, feet, _clip, lift = self.guest_place()
        r, f = self.guest_rect(art, x, feet, lift)
        hx, top = spa_art.head_of(art)
        return int(r.x + hx * f), r.y + top * f

    def phase(self):
        """The bath's phase, for the steam: shower, soak, after or None."""
        if not self.motion:
            return None
        el = self.t - self.motion[0]
        if el < 2.0:
            return "shower"
        if 2.6 <= el < 5.4:
            return "soak"
        return "after"

    # ------------------------------------------------------------ the steam
    def _spawn_steam(self, age=0.0):
        r = self.rng
        x = r.uniform(TUB[0] + 6, TUB[0] + TUB[2] - 10)
        self.steam.append((self.t - age, x, 1.2 + 1.4 * self.heat + r.uniform(0, 0.4),
                           14 + 12 * self.heat + r.uniform(0, 4), r.uniform(0, 6.28)))

    def _spawn_cloud(self):
        r = self.rng
        self.clouds.append((self.t, r.uniform(TUB[0], TUB[0] + TUB[2] - 20), r.uniform(30, 58),
                            r.uniform(3.5, 5.0), r.randrange(3)))

    def _step_steam(self, dt):
        phase = self.phase()
        want = HEAT.get(phase, IDLE_HEAT)
        self.heat += (want - self.heat) * min(1.0, dt * (1.4 if want > self.heat else 0.5))
        # wisps: 3 while the tub idles, up to 14 in the soak; clouds under
        # the beam only while the bath is hot (up to 6)
        self.steam = [s for s in self.steam if self.t - s[0] < s[2]]
        if len(self.steam) < int(3 + 11 * self.heat) and self.rng.random() < dt * (2 + 8 * self.heat):
            self._spawn_steam()
        self.clouds = [c for c in self.clouds if self.t - c[0] < c[3]]
        if len(self.clouds) < int(max(0.0, self.heat - 0.35) * 9.5) and self.rng.random() < dt * 3:
            self._spawn_cloud()
        # the room's fog: a step at most every FOG_STEP s
        fog = 0 if self.heat < 0.45 else 1 if self.heat < 0.62 else 2 if self.heat < 0.8 else 3
        if fog != self.fog and self.t - self.fog_t >= FOG_STEP:
            self.fog += 1 if fog > self.fog else -1
            self.fog_t = self.t
        if phase == "soak" and self.rng.random() < dt * 5 and len(self.bubbles) < 7:
            self.bubbles.append((self.t, TUB_X + self.rng.randint(-24, 24), self.rng.uniform(0.6, 1.0)))
        self.bubbles = [b for b in self.bubbles if self.t - b[0] < b[2]]
        self.drops = [d for d in self.drops if self.t - d[0] < 0.6]
        self.hearts = [h for h in self.hearts if self.t - h[0] < HEART_LIFE]

    # ------------------------------------------------------------ loop
    def lights(self):
        return tuple(lit(p) for p in game_globals.pet_list) or (True,)

    def update(self):
        dt = 1.0 / max(1, constants.FRAME_RATE)
        self.t += dt
        due = [a for a in self.after if a[0] <= self.t]
        self.after = [a for a in self.after if a[0] > self.t]
        for _when, fn in due:
            fn()
        if self.show is not None and not self.busy():
            self.show = None
            self.strip.refresh()
        self._step_steam(dt)
        self._follow_strip()
        self.update_guest()
        self._dress_strip()
        if self.line is not None and self.t >= self.line[1]:
            self.line = None
        line = self.line[0] if self.line else self.describe()
        self.tags.description = line
        self.description = line
        if self.strip:
            self.strip.update()
            if self.line is not None:
                self.strip.selector.description = self.line[0]
        super().update()

    def _follow_strip(self):
        """The strip's focused Digimon is the guest when the action is for it."""
        selector = self.strip.selector
        if self.busy() or self._focused() is not selector or not selector.focus_visible():
            return
        party = game_globals.pet_list
        cell = selector.focused_cell
        if 0 <= cell < len(party) and any(party[cell] is p for p in self.takers()):
            self.pick = party[cell]

    def _dress_strip(self):
        """During a show, the Digimon taking it play its pose in their cells."""
        pictures = {}
        show = self.show
        if show is not None:
            for i, pet in enumerate(game_globals.pet_list):
                if any(pet is p for p in show["pets"]):
                    pose, el = self.pose_of(pet)
                    frames = pose_frames(pet, pose)
                    if frames:
                        pictures[i] = frames[int(el / BEAT) % len(frames)]
        self.strip.selector.set_pictures(pictures)

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((0, 0, 0))
        self.window_background.draw(surface)
        self.room.draw(surface)
        self.ui_manager.draw(surface)

    def handle_event(self, event) -> bool:
        if self.leaving:
            return True
        if event[0] == "SELECT" and self.strip:
            self.strip.switch_mode()
            return True
        if event[0] == "UP" and self.strip and self._focused() is self.strip.selector:
            # Back up to the tags (the frame's EXIT is the nearest above)
            self.ui_manager.set_focused_component(self.tags)
            runtime_globals.game_sound.play("menu")
            return True
        return super().handle_event(event)

    def _focused(self):
        manager = self.ui_manager
        if 0 <= manager.focused_index < len(manager.focusable_components):
            return manager.focusable_components[manager.focused_index]
        return None

    # ------------------------------------------------------------ painting
    def paint(self, surface, ox, oy, s):
        """The room at the screen's scale *s* from (ox, oy): the baked room,
        then the towel, the guest and its prop, the tub's front, the duck,
        bubbles, drops, steam, hearts and the Education chip."""
        surface.blit(self.room.backdrop(self.lights(), self.fog), (ox, oy))
        old_clip = surface.get_clip()
        area = pygame.Rect(ox, oy, 240 * s, 240 * s)
        surface.set_clip(area.clip(old_clip) if old_clip else area)

        def put(pic, x, y, factor=1):
            if pic is not None:
                surface.blit(spa_art.scaled(pic, factor * s), (ox + int(x) * s, oy + int(y) * s))

        line = self.palette()["line"]
        if self.towel_on is None:
            put(spa_art.towel_rim(line), TUB[0] + 5, TUB[1] + 5, 3)
        x, feet, water, lift = self.guest_place()
        in_tub = water is not None
        shout = next((n for n, (born, length) in enumerate(self.shouts) if 0 <= self.t - born < length), None)
        if shout is not None:
            x += 3                      # it flinches from the shout
        art, prop = self.guest_frame()
        r = None
        if art is not None:
            r, f = self.guest_rect(art, x, feet, lift)
            if in_tub:
                surface.set_clip(pygame.Rect(ox, oy, 240 * s, water * s).clip(surface.get_clip()))
            put(art, r.x, r.y, f)
            if prop is not None:
                pic, (dx, dy) = prop
                put(pic, r.x + dx * f, r.y + dy * f, f)
            surface.set_clip(area.clip(old_clip) if old_clip else area)
            if shout is not None:
                burst = spa_art.shout()
                put(burst, r.x - burst.get_width() * 2 + 2, r.y - (4 if shout % 2 else 0), 2)
            cloud = self.cloud()
            if cloud is not None:
                hx, top = spa_art.head_of(art)
                put(cloud, min(r.right - 4, 240 - cloud.get_width() * f), r.y + top * f - cloud.get_height() * f // 2,
                    f)
            if self.towel_on is self.guest:
                towel = spa_art.towel(line)
                hx, top = spa_art.head_of(art)
                put(towel, r.x + int(hx * f) - towel.get_width() * 3 // 2, r.y + top * f - 6, 3)
        if in_tub:
            put(spa_art.tub_front(), TUB[0] - 4, WATER_Y)
        bob = int(self.t / 0.5) % 2
        duck_x = TUB[0] + TUB[2] - (18 if in_tub else 22)
        surface.set_clip(pygame.Rect(ox, oy, 240 * s, (WATER_Y + 3) * s).clip(surface.get_clip()))
        put(spa_art.duck(), duck_x, WATER_Y - 8 + bob, 2)
        surface.set_clip(area.clip(old_clip) if old_clip else area)
        for born, bx, life in self.bubbles:
            a = (self.t - born) / life
            pygame.draw.circle(surface, WATER_HI, (ox + bx * s, oy + int(WATER_Y - 1 - a * 9) * s),
                               (2 if a < 0.6 else 3) * s, max(1, s))
        for born, dx0, dy0, vx, vy in self.drops:
            a = self.t - born
            surface.fill(WATER_HI, (ox + int(dx0 + vx * a) * s, oy + int(dy0 + vy * a + 160 * a * a) * s, 2 * s, 2 * s))
        self._paint_steam(put)
        heart = spa_art.heart()
        for born, hx, hy, sway in self.hearts:
            a = self.t - born
            put(heart, hx + int(math.sin(a * 4 + sway) * 3) - 8, hy - int(a * 22) - 8, 2)
        if r is not None and not in_tub and self.guest is not None and self.has_grade(self.guest):
            hx, top = spa_art.head_of(art)
            chip = self.grade_chip(*self.grade_now(self.guest, get_module(self.guest.module)))
            put(chip, r.x + int(hx * f) - chip.get_width(), r.y + top * f - chip.get_height() * 2 - 6, 2)
        surface.set_clip(old_clip)

    def cloud(self):
        """The cross guest's cloud at its own pixels (its module's "mad"
        mark), while the scolding holds it; None otherwise."""
        if self.guest is None or self.show is None or self.show["action"] != "scold":
            return None
        pose, el = self.pose_of(self.guest)
        if pose != "angry":
            return None
        art = art_overrides.pet_frame("mad", self.guest, int(el / BEAT) % 2)
        return spa_art.native(art) if art is not None else None

    def _paint_steam(self, put):
        """Wisps rise off the water and curl (four phases, one every 0.25 s),
        their last third faint; clouds drift left under the beam."""
        wisps, clouds = spa_art.wisps(), spa_art.clouds()
        for born, x, life, rise, sway in self.steam:
            el = self.t - born
            if el < 0:
                continue
            kind = "full" if el / life < 0.66 else "faint"
            pic = wisps[kind][(int(el / 0.25) + int(sway)) % 4]
            put(pic, x + math.sin(el * 1.5 + sway) * 2, WATER_Y - 14 - el * rise)
        for born, x, y, life, size in self.clouds:
            el = self.t - born
            kind = "full" if 0.12 < el / life < 0.75 else "faint"
            put(clouds[kind][size], x - el * 9, y - el * 1.5)
