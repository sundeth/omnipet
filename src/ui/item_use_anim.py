"""
Item use animations on the main screen (UI rework 3.0, 2026-11-07).

The inventory leaves, for each Digimon that took an item,
``runtime_globals.game_pet_eating[pet index] = {"item", "icon", "anim_sheet",
"kind"}`` and returns to the main screen, which plays them
(scenes.scene_maingame: ItemUseAnimations.load / update / draw):

food (``kind`` "food": a meal, Hunger or Strength)
    the item in front of the Digimon's mouth, bitten away a chunk at a time
    on its chewing frame (the second eating frame) from the side facing the
    mouth, crumbs of it falling at each bite; four bites, gone at the last.
    An item with frames of its own plays them instead, a frame a bite, the
    last kept once eaten: always four, a missing one empty (the Vitamin's
    fourth). The default Food and Vitamin are each Digimon's own: its
    module's override, else the default in its sprite format (the entry's
    ``item_frames``, utils.art_overrides); a module item's
    ``<sprite>_anim.png`` (square frames side by side: TWIN's Apple) is the
    entry's ``anim_sheet``.
effect (``kind`` "effect": medicine, stats, DigiSoul, accessories...)
    the item drops in above the Digimon, hovers blinking faster and faster,
    sinks into it and sparkles burst out as it turns happy.
scene (``kind`` "scene": an item with a device scene, ui.item_scenes; the
    entry's ``scene`` is its art)
    the Twin's Bomb and Banana play their scene as in an Event, the main
    screen standing for the device's screen: the Bomb chases the Digimon
    off its edges and back and explodes on it, the flat shape left; the
    Digimon comes in from the right, the Banana from the left, and it slips.
    The scene draws the Digimon, which stays put until it is over.
devolve (``kind`` "devolve": Level Reverse; the entry's ``old_frame`` is the
    form it was, taken before the change)
    the item drops in and sinks into the Digimon, quicker; then the Digimon
    is hidden and its two forms' silhouettes trade places, fast at first and
    slower and slower (an evolution's morph run backwards), the old one pale
    blue, the new one white, while data drains down out of it; the new form
    blinks in.

A Digimon becoming Burpmon or leaving it (GamePet leaves the form it leaves
in ``runtime_globals.burpmon_changes``, whatever changed its weight) plays
the Twin's change once the Digimon has no other show (after the meal that
did it): the old form shakes a dot left and right, the module's smoke
covers its place, then the new form is drawn (ui.item_scenes: BURPMON_*;
owner's video of 2026-12-06).

Sizes: the item's frame (pixel_art.icon_plan, as in the inventory) on a
square two thirds of the pet, down to a multiple of 16 px (32 at 240x240):
16 px art whole, other art scaled smoothly. Every picture is made when the
screen opens; a frame then costs a blit or two and a few fills (the Pi Zero
2W's 30 fps).

An entry written the old way ({"sprite", "anim_frames"}: the tutorial's old
inventory) plays its frames as before, a frame a bite.
"""
import math
import random

import pygame

from core import runtime_globals
from core import constants
from models.animation import PetFrame, frame_or_fallback
from ui import item_scenes
from ui import pixel_art
from utils.pygame_utils import blit_with_cache
from utils.sprite_utils import slot_pos

def _speed():
    """Timeline units a game frame lasts: the timelines below are written for
    30 fps, and the game may run at 60."""
    return 30 / max(1, constants.FRAME_RATE)


#: Bites a meal takes (the eating state's four seconds hold four chews)
BITES = 4
#: Crumbs at a bite, and how long one falls (30 fps frames)
CRUMBS, CRUMB_LIFE = 3, 14
#: The effect's timeline (30 fps frames): dropped in by *drop*, blinking from
#: *blink*, faster from *fast*, sinking into the Digimon from *sink* (for 9),
#: sparkles until *end*
EFFECT = {"drop": 9, "blink": 18, "fast": 27, "sink": 33, "end": 62}
#: A devolution's item: quicker, no sparkles (the morph follows)
DEVOLVE_ITEM = {"drop": 9, "blink": 12, "fast": 15, "sink": 18, "end": 27}
#: A devolution after its item: the forms trade places from MORPH_FROM to
#: MORPH_TO (REVERSE_SWITCHES times, slower and slower), the new form blinks
#: in until SETTLE; the old form's silhouette pale blue
MORPH_FROM, MORPH_TO, SETTLE = 27, 72, 81
REVERSE_SWITCHES = 9
COLD = (170, 215, 255)
#: Sparkles bursting out at the end of an effect
SPARKLES = 6
SPARKLE_COLORS = ((255, 255, 255), (255, 236, 120))


def item_box():
    """The item's square on the main screen: two thirds of the pet, down to
    a multiple of 16 px (at least 16)."""
    return max(16, (runtime_globals.PET_HEIGHT * 2 // 3) // 16 * 16)


def _ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) * (1 - t)


def _sheet_frames(sheet):
    """The frames of an ``_anim`` sheet (square frames side by side), four,
    a missing one None (utils.art_overrides.split)."""
    from utils import art_overrides
    return art_overrides.split(sheet, BITES)


def sheet_frame(k):
    """The frame shown after *k* bites: frame k + 1, the fourth kept once
    eaten (owner, 2026-11-25: always four frames, a missing one empty)."""
    return max(0, min(k, BITES - 1))


class _Crumb:
    __slots__ = ("x", "y", "vx", "vy", "size", "color", "life")

    def __init__(self, x, y, vx, vy, size, color):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.size, self.color, self.life = size, color, CRUMB_LIFE

    def step(self, speed):
        self.x += self.vx * speed
        self.y += self.vy * speed
        self.vy += self.size * 0.3 * speed
        self.life -= speed
        return self.life > 0


class _Meal:
    """A food item being eaten."""

    def __init__(self, info):
        self.box = item_box()
        self.plan = None
        self.sheet = None                 # an _anim sheet's frames at their grid
        self.legacy = None
        self.frames = {}                  # side -> [picture after k bites]
        self.bites = 0
        self.last_frame = None
        self.crumbs = []
        self.seed = hash(getattr(info.get("item"), "id", "")) & 0xFFFF
        icon = info.get("icon")
        if icon is None:
            # The old inventory's entry: frames already scaled.
            frames = info.get("anim_frames") or ([info["sprite"]] * 4 if info.get("sprite") else [])
            self.legacy = [f for f in frames if f is not None]
            return
        frames = list(info.get("item_frames") or [])
        if not frames and info.get("anim_sheet") is not None:
            frames = _sheet_frames(info["anim_sheet"])
        frames = (frames + [None] * BITES)[:BITES] if any(f is not None for f in frames) else []
        first = next((f for f in frames if f is not None), None)
        plan = pixel_art.icon_plan(first, self.box) if first is not None else None
        if plan:
            # Every frame on the first one's pixel grid; an empty one None
            block = max(1, first.get_width() // plan[0].get_width())
            self.sheet = [None if f is None else
                          pygame.transform.scale(f, (f.get_width() // block, f.get_height() // block))
                          for f in frames]
            self.plan = plan
            return
        self.plan = pixel_art.icon_plan(icon, self.box)

    def alive(self):
        return bool(self.legacy or self.plan)

    # -------------------------------------------------------------- bites
    def _cut(self, k, side):
        """Column where the art ends after *k* bites (left side kept for a
        Digimon facing left, which bites the food's right side)."""
        bounds = self.plan[1]
        kept = math.ceil(bounds.width * (BITES - k) / BITES)
        return bounds.left + kept if side == "left" else bounds.right - kept

    def _native(self, k, side):
        """The art after *k* bites at its own grid, or None once eaten: the
        item's own sheet, a frame a bite (its last frame kept); else the art
        with the eaten side cut away and a round bite out of the new edge,
        higher and lower in turn."""
        if self.sheet:
            return self.sheet[sheet_frame(k)]
        if k >= BITES:
            return None
        art, bounds = self.plan[0], self.plan[1]
        out = art.copy()
        if k <= 0:
            return out
        cut = self._cut(k, side)
        clear = (0, 0, 0, 0)
        if side == "left":
            out.fill(clear, (cut, 0, art.get_width() - cut, art.get_height()))
        else:
            out.fill(clear, (0, 0, cut, art.get_height()))
        radius = max(1, bounds.height // 5)
        y = bounds.top + int(bounds.height * (0.3 if k % 2 else 0.7))
        pygame.draw.circle(out, clear, (cut, y), radius)
        return out

    def _pictures(self, side):
        key = "sheet" if self.sheet else side
        if key not in self.frames:
            pictures = []
            for k in range(BITES + 1):
                native = self._native(k, side)
                pictures.append(pixel_art.draw_icon(native, self.plan) if native is not None else None)
            self.frames[key] = pictures
        return self.frames[key]

    def _crumbs_for(self, k, side, origin):
        """Crumbs of what bite *k* took, in its colours."""
        bounds, factor, x0, y0 = self.plan[1], self.plan[2], self.plan[3], self.plan[4]
        before, after = self._native(k - 1, side), self._native(k, side)
        if before is None:
            return
        pixels = []
        # Every pixel of pixel art; a sample of larger (HD) art, so a bite
        # never stalls a frame on the Pi.
        stride = max(1, max(bounds.width, bounds.height) // 32)
        for x in range(bounds.left, bounds.right, stride):
            for y in range(bounds.top, bounds.bottom, stride):
                color = before.get_at((x, y))
                if color.a and (after is None or not after.get_at((x, y)).a):
                    pixels.append((x, y, color))
        if not pixels:
            return
        rng = random.Random(self.seed * 31 + k)
        size = max(1, int(round(factor)))
        away = 1 if side == "left" else -1          # crumbs fly off the eaten side
        for x, y, color in rng.sample(pixels, min(CRUMBS, len(pixels))):
            sx = origin[0] + x0 + (x - bounds.left) * factor
            sy = origin[1] + y0 + (y - bounds.top) * factor
            self.crumbs.append(_Crumb(sx, sy, away * rng.uniform(0.2, 1.0) * size,
                                      -rng.uniform(0.5, 1.2) * size, size, tuple(color)[:3]))

    # -------------------------------------------------------------- play
    def update(self, pet):
        speed = _speed()
        self.crumbs = [c for c in self.crumbs if c.step(speed)]
        if pet.state != "eat":
            return False
        frame = getattr(pet, "frame_index", 0)
        if frame != self.last_frame:
            if frame == 1 and self.last_frame is not None and self.bites < BITES:
                self.bites += 1
                if self.plan:
                    self._crumbs_for(self.bites, self._side(pet), self._origin(pet))
            self.last_frame = frame
        return True

    @staticmethod
    def _side(pet):
        return "right" if getattr(pet, "direction", -1) == 1 else "left"

    def _origin(self, pet, y_min=0):
        """The box's top-left: in front of the mouth, a quarter of it over
        the Digimon, level with the upper third of the Digimon."""
        box = self.box
        if self._side(pet) == "left":
            x = pet.x - box // 4
        else:
            x = pet.x + runtime_globals.PET_WIDTH - box * 3 // 4
        y = max(y_min, pet.y + runtime_globals.PET_HEIGHT // 3 - box // 2)
        return x, y

    def draw(self, surface, pet, y_min):
        if self.legacy:
            sprite = self.legacy[min(self.bites, len(self.legacy) - 1)]
            surface.blit(sprite, (pet.x, max(y_min, pet.y - sprite.get_height() // 2)))
            return
        x, y = self._origin(pet, y_min)
        picture = self._pictures(self._side(pet))[self.bites]
        if picture is not None:
            surface.blit(picture, (x, y))
        for crumb in self.crumbs:
            surface.fill(crumb.color, (int(crumb.x), int(crumb.y), crumb.size, crumb.size))


class _Effect:
    """An item that is not a meal working on the Digimon."""

    def __init__(self, info, timeline=None, cheer=True):
        self.box = item_box()
        self.tick = 0
        self.timeline = timeline or EFFECT
        self.pictures = None
        plan = pixel_art.icon_plan(info["icon"], self.box) if info.get("icon") is not None else None
        if plan:
            whole = pixel_art.draw_icon(plan[0], plan)
            self.pictures = [whole] + [pygame.transform.smoothscale(whole, (self.box * n // 3,) * 2)
                                       for n in (2, 1)]
        self.unit = max(1, runtime_globals.PET_HEIGHT // 24)
        self.cheered = not cheer

    def alive(self):
        return self.pictures is not None

    def update(self, pet):
        self.tick += _speed()
        if not self.cheered and self.tick >= self.timeline["sink"] + 9:
            self.cheered = True
            if pet.state in ("idle", "moving"):
                pet.set_state("happy")
        return self.tick < self.timeline["end"]

    def _visible(self):
        t = int(self.tick)
        if t < self.timeline["blink"]:
            return True
        if t < self.timeline["fast"]:
            return (t // 3) % 2 == 0
        return t % 2 == 0

    def draw(self, surface, pet, y_min):
        t = self.tick
        box = self.box
        drop, sink, end = self.timeline["drop"], self.timeline["sink"], self.timeline["end"]
        hover_x = pet.x + (runtime_globals.PET_WIDTH - box) // 2
        hover_y = max(y_min, pet.y - box // 2)
        center = (pet.x + runtime_globals.PET_WIDTH // 2, pet.y + runtime_globals.PET_HEIGHT // 2)
        if t < sink + 9:
            if t < drop:
                y = hover_y - int(box // 2 * (1 - _ease_out(t / drop)))
                picture = self.pictures[0]
            elif t < sink:
                y = hover_y - (1 if (int(t) // 8) % 2 else 0)
                picture = self.pictures[0]
            else:
                # Sinking into the Digimon, smaller as it goes.
                k = (t - sink) / 9
                picture = self.pictures[min(2, int(k * 3))]
                y = int(hover_y + (center[1] - picture.get_height() // 2 - hover_y) * _ease_out(k))
            if self._visible():
                surface.blit(picture, (center[0] - picture.get_width() // 2 if t >= sink else hover_x, y))
            return
        # Sparkles flying out of the Digimon.
        if end <= sink + 9:
            return
        k = (t - sink - 9) / (end - sink - 9)
        reach = runtime_globals.PET_WIDTH * 0.6 * _ease_out(k)
        u = self.unit
        for j in range(SPARKLES):
            if k > 0.6 and (int(t) + j) % 2:
                continue
            angle = math.radians(j * 360 / SPARKLES + 30)
            x = int(center[0] + math.cos(angle) * reach)
            y = int(center[1] + math.sin(angle) * reach)
            color = SPARKLE_COLORS[j % 2]
            surface.fill(color, (x - u // 2, y - u // 2, u, u))
            if k < 0.75:
                # A small cross while young, a dot at the end
                surface.fill(color, (x - u // 2 - u, y - u // 2, u, u))
                surface.fill(color, (x - u // 2 + u, y - u // 2, u, u))
                surface.fill(color, (x - u // 2, y - u // 2 - u, u, u))
                surface.fill(color, (x - u // 2, y - u // 2 + u, u, u))


class _Devolve:
    """Level Reverse: its item, then the Digimon's two forms trading places
    backwards."""

    def __init__(self, info):
        self.item = _Effect(info, DEVOLVE_ITEM, cheer=False) if info.get("icon") is not None else None
        self.old = info.get("old_frame")
        self.tick = 0.0
        self.drops = []
        self.silhouettes = {}
        self.rng = random.Random(hash(getattr(info.get("item"), "id", "")) & 0xFFFF)
        self.unit = max(1, runtime_globals.PET_HEIGHT // 24)

    def alive(self):
        return self.old is not None

    def hides_pet(self):
        """The old form stands in for the Digimon while its item comes, then
        the forms' silhouettes while they trade."""
        return self.tick < MORPH_TO

    def _silhouette(self, frame, colour, flip):
        key = (id(frame), colour, flip)
        picture = self.silhouettes.get(key)
        if picture is None:
            picture = pygame.mask.from_surface(frame).to_surface(setcolor=colour, unsetcolor=(0, 0, 0, 0))
            if flip:
                picture = pygame.transform.flip(picture, True, False)
            self.silhouettes[key] = picture
        return picture

    def _flipped(self, frame):
        key = (id(frame), "flipped")
        picture = self.silhouettes.get(key)
        if picture is None:
            picture = self.silhouettes[key] = pygame.transform.flip(frame, True, False)
        return picture

    @staticmethod
    def _new_frame(pet):
        sprites = runtime_globals.pet_sprites.get(pet) or []
        return sprites[0] if sprites else None

    def update(self, pet):
        speed = _speed()
        before = int(self.tick)
        self.tick += speed
        if self.item is not None and self.tick < MORPH_FROM:
            self.item.update(pet)
        if MORPH_FROM <= self.tick < MORPH_TO and int(self.tick) // 2 != before // 2:
            # Data draining down out of the Digimon, two cells at a time.
            for _ in range(2):
                x = pet.x + self.rng.uniform(0.15, 0.85) * runtime_globals.PET_WIDTH
                y = pet.y + self.rng.uniform(0.2, 0.7) * runtime_globals.PET_HEIGHT
                self.drops.append(_Crumb(x, y, 0.0, self.rng.uniform(0.0, 0.5) * self.unit,
                                         self.unit, COLD if self.rng.random() < 0.7 else (255, 255, 255)))
        self.drops = [d for d in self.drops if d.step(speed)]
        return self.tick < SETTLE or bool(self.drops)

    def draw(self, surface, pet, y_min):
        t = self.tick
        new = self._new_frame(pet)
        flip = getattr(pet, "direction", -1) == 1
        if t < MORPH_FROM:
            # Still the old form, as it was, while the item comes.
            old = self._flipped(self.old) if flip else self.old
            if new is not None:
                left, top = pet.place(new)
                surface.blit(old, (left + (new.get_width() - old.get_width()) // 2,
                                   top + new.get_height() - old.get_height()))
            else:
                surface.blit(old, pet.place(old))
            if self.item is not None:
                self.item.draw(surface, pet, y_min)
            return
        if t < MORPH_TO and new is not None:
            # Fast at first, slower and slower: the switches go as the square
            # root of the time; it ends on the new form.
            q = (t - MORPH_FROM) / (MORPH_TO - MORPH_FROM)
            shows_new = q > 0.95 or int(REVERSE_SWITCHES * math.sqrt(q)) % 2 == 1
            frame = new if shows_new else self.old
            picture = self._silhouette(frame, (255, 255, 255) if shows_new else COLD, flip)
            # Standing where the Digimon stands: centred, on its feet.
            left, top = pet.place(new)
            x = left + (new.get_width() - picture.get_width()) // 2
            y = top + new.get_height() - picture.get_height()
            surface.blit(picture, (x, y))
        elif t < SETTLE and new is not None and int(t) % 4 < 2:
            # The new form blinks in.
            surface.blit(self._silhouette(new, (255, 255, 255), flip), pet.place(new))
        for drop in self.drops:
            surface.fill(drop.color, (int(drop.x), int(drop.y), drop.size, drop.size))


class _Scene:
    """An item with a device scene of its own (ui.item_scenes), fed from the
    inventory: the Twin's Bomb (its chase, explosion and flat shape) and
    Banana (the Digimon slips on it), the same as in an Event. The main
    screen is the device's screen: what comes in comes from its edges, and
    the scene plays where the Digimon is (moved in so the Banana before it
    fits). The scene draws the Digimon; it stays put meanwhile."""

    def __init__(self, info):
        self.art = info.get("scene") or {}
        self.kind = self.art.get("kind")
        self.icon = info.get("icon")
        self.seconds = 0.0
        self.spot = None
        self.sounded = False
        self.cache = {}

    def alive(self):
        return self.kind in ("hit", "slip")

    @staticmethod
    def hides_pet():
        return True

    @staticmethod
    def _dot():
        """A dot of the device on the main screen: a sixteenth of a pet."""
        return max(1, runtime_globals.PET_WIDTH // 16)

    def _place(self, pet):
        dot = self._dot()
        x = pet.x
        if self.kind == "slip":
            x = max(x, -item_scenes.SLIP_BANANA_AT[0] * dot)
        self.spot = int(max(0, min(x, runtime_globals.SCREEN_WIDTH - runtime_globals.PET_WIDTH)))

    def update(self, pet):
        if self.spot is None:
            self._place(pet)
        sound = item_scenes.scene_sound(self.kind)
        if sound is not None and not self.sounded and self.seconds >= sound[1]:
            self.sounded = True
            runtime_globals.game_sound.play(sound[0])
        self.seconds += 1.0 / max(1, constants.FRAME_RATE)
        pet.x = self.spot
        if self.seconds < item_scenes.scene_seconds(self.kind):
            return True
        # As after an Event: the bombed one comes back in its LOSE frame (no
        # cheer); after the Banana it is just back.
        if pet.state in ("eat", "happy", "idle", "moving"):
            pet.set_state("lose" if self.kind == "hit" else "idle")
        return False

    # -------------------------------------------------------------- pictures
    def _scaled(self, picture, per_dot):
        """*picture*, drawn at *per_dot* pixels a dot, at the main screen's
        dot (cached)."""
        key = ("scaled", picture)
        out = self.cache.get(key)
        if out is None:
            dot = self._dot()
            w, h = picture.get_size()
            out = self.cache[key] = pygame.transform.scale(
                picture, (max(1, w * dot // per_dot), max(1, h * dot // per_dot)))
        return out

    def _art(self, key, index=0):
        frames = self.art.get(key) or []
        return self._scaled(frames[min(index, len(frames) - 1)], 3) if frames else None

    def _item(self):
        """The item's picture: the inventory's (6 pixels a dot when it
        divides so, as the Twin's 48-pixel items; else 3, the Event's)."""
        if self.icon is None:
            return None
        w, h = self.icon.get_size()
        return self._scaled(self.icon, 6 if not w % 6 and not h % 6 else 3)

    def _pet(self, pet, frame, right=False, turned=False):
        def get(index):
            try:
                return pet.get_right_sprite(index) if right else pet.get_sprite(index)
            except Exception:
                return None
        picture = frame_or_fallback(get, frame)
        if picture is None or not turned:
            return picture
        key = ("turned", picture)
        out = self.cache.get(key)
        if out is None:
            out = self.cache[key] = pygame.transform.rotate(picture, -90)
        return out

    # -------------------------------------------------------------- drawing
    def draw(self, surface, pet, y_min):
        if self.spot is None:
            return
        clip = surface.get_clip()
        try:
            if self.kind == "slip":
                self._draw_slip(surface, pet)
            else:
                self._draw_hit(surface, pet)
        finally:
            surface.set_clip(clip)

    def _draw_slip(self, surface, pet):
        dot = self._dot()
        width = runtime_globals.SCREEN_WIDTH
        ground = pet.y + runtime_globals.PET_HEIGHT
        # Cut at the ground, as the device's screen's bottom edge
        area = pygame.Rect(0, 0, width, int(ground))
        clip = surface.get_clip()
        surface.set_clip(area.clip(clip) if clip else area)
        for part, frame, (dx, dy), entering in item_scenes.slip_at(self.seconds):
            if part in ("pet", "turned"):
                picture = self._pet(pet, frame, turned=part == "turned")
                wide = runtime_globals.PET_WIDTH
            else:
                picture = self._item() if part == "banana" else self._art("slip")
                wide = picture.get_width() if picture is not None else 0
            if picture is None:
                continue
            left = self.spot + dx * dot
            left += item_scenes.entering_shift(entering, left, wide, 0, width, dot)
            at = (int(left), int(pet.y + dy * dot))
            if part == "pet":
                at = slot_pos(picture, at, (runtime_globals.PET_WIDTH, runtime_globals.PET_HEIGHT))
            blit_with_cache(surface, picture, at)

    def _chase_x(self, where):
        """The centre of a runner *where* screen widths from the Digimon's
        place (ui.item_scenes.run_at): +-1 is half a Digimon past that edge
        of the screen."""
        half = runtime_globals.PET_WIDTH / 2
        centre = self.spot + half
        if where >= 0:
            return centre + where * (runtime_globals.SCREEN_WIDTH + half - centre)
        return centre + where * (centre + half)

    def _draw_hit(self, surface, pet):
        t = self.seconds
        dot = self._dot()
        ground = pet.y + runtime_globals.PET_HEIGHT
        centre = self.spot + runtime_globals.PET_WIDTH // 2
        if t < item_scenes.FLIGHT_SECONDS:
            runner = item_scenes.run_at(item_scenes.BOMB_RUN, t)
            if runner is not None:
                where, way = runner
                picture = self._pet(pet, item_scenes.run_frame(t, way), right=way > 0)
                if picture is not None:
                    blit_with_cache(surface, picture, (int(self._chase_x(where)) - picture.get_width() // 2,
                                                       int(ground - picture.get_height())))
            # The Bomb stops as near the Digimon as in the Event
            near = item_scenes.BOMB_RUN_END * item_scenes.BOMB_REACH_DOTS * dot
            end = near / max(1.0, self._chase_x(1.0) - centre)
            bomb = item_scenes.run_at(item_scenes.BOMB_RUN, t - item_scenes.BOMB_LAG, end=end)
            picture = self._item()
            if bomb is not None and t >= item_scenes.BOMB_LAG and picture is not None:
                bottom = ground - item_scenes.BOMB_RISE * dot // 3
                blit_with_cache(surface, picture, (int(self._chase_x(bomb[0])) - picture.get_width() // 2,
                                                   int(bottom - picture.get_height())))
            return
        if t < item_scenes.FLIGHT_SECONDS + item_scenes.HIT_SECONDS:
            frames = self.art.get("hit") or []
            into = (t - item_scenes.FLIGHT_SECONDS) / item_scenes.HIT_SECONDS
            picture = self._art("hit", min(len(frames) - 1, int(into * len(frames)))) if frames else None
            x = centre
        else:
            # Then the Digimon stands in its LOSE frame (owner, 2026-12-06)
            picture = self._pet(pet, PetFrame.LOSE.value)
            x = centre
        if picture is not None:
            blit_with_cache(surface, picture, (int(x - picture.get_width() // 2),
                                               int(ground - picture.get_height())))


class _BurpmonChange:
    """A Digimon becoming Burpmon or leaving it (the Twin's scene,
    ui.item_scenes: BURPMON_*): the form it leaves shakes a dot left and
    right, the module's smoke covers its place (the device's whole screen
    around it), then the main screen draws the new form. *info* is what
    GamePet left in ``runtime_globals.burpmon_changes``: the old form's
    frames and its module."""

    def __init__(self, info):
        self.frames = info.get("frames") or []
        self.right = info.get("right")
        self.smoke = info.get("smoke") or []
        self.seconds = 0.0
        self.spot = None
        self.sounded = False
        self.cache = {}

    def alive(self):
        return bool(self.frames)

    @staticmethod
    def hides_pet():
        return True

    def update(self, pet):
        if self.spot is None:
            self.spot = pet.x
        if not self.sounded:
            self.sounded = True
            runtime_globals.game_sound.play(item_scenes.BURPMON_SOUND)
        self.seconds += 1.0 / max(1, constants.FRAME_RATE)
        pet.x = self.spot
        return self.seconds < item_scenes.burpmon_seconds(len(self.smoke))

    def _frame(self, pet):
        frames = self.frames
        picture = frame_or_fallback(lambda i: frames[i] if 0 <= i < len(frames) else None,
                                    item_scenes.BURPMON_FRAME)
        if picture is None or getattr(pet, "direction", -1) != 1:
            return picture
        from utils.sprite_utils import right_facing
        return right_facing(picture, self.right)

    def _smoke(self, index):
        """Smoke picture *index* (3 pixels a dot) at the main screen's dot."""
        key = ("smoke", index)
        out = self.cache.get(key)
        if out is None:
            picture = self.smoke[index]
            dot = max(1, runtime_globals.PET_WIDTH // 16)
            w, h = picture.get_size()
            out = self.cache[key] = pygame.transform.scale(picture, (max(1, w * dot // 3), max(1, h * dot // 3)))
        return out

    def draw(self, surface, pet, y_min):
        at = item_scenes.burpmon_at(self.seconds, len(self.smoke))
        if at is None or self.spot is None:
            return
        part, value = at
        ground = pet.y + runtime_globals.PET_HEIGHT
        centre = self.spot + runtime_globals.PET_WIDTH // 2
        if part == "shake":
            picture = self._frame(pet)
            dx = value * max(1, runtime_globals.PET_WIDTH // 16)
        else:
            picture = self._smoke(value)
            dx = 0
        if picture is not None:
            blit_with_cache(surface, picture, (int(centre + dx - picture.get_width() // 2),
                                               int(ground - picture.get_height())))


def burpmon_smoke(module_name):
    """The smoke pictures of *module_name*'s Burpmon change, [] when it has
    none."""
    module = (getattr(runtime_globals, "game_modules", None) or {}).get(module_name or "")
    if module is None:
        return []
    import os
    from utils.asset_utils import image_load

    def load(path):
        try:
            return image_load(path).convert_alpha() if os.path.exists(path) else None
        except Exception:
            return None
    return item_scenes.burpmon_art(module.folder_path, load)


class ItemUseAnimations:
    """The item animations of the main screen, one per Digimon; a Digimon's
    Burpmon change (``runtime_globals.burpmon_changes``) plays once it has
    none (after the meal that made it Burpmon)."""

    def __init__(self):
        self.shows = {}

    def _start_changes(self, pets):
        changes = getattr(runtime_globals, "burpmon_changes", None)
        if not changes:
            return
        for pet in [p for p in changes if p not in pets]:
            del changes[pet]                             # no longer in the party
        for index, pet in enumerate(pets):
            if pet is None or index in self.shows or pet not in changes:
                continue
            info = dict(changes.pop(pet))
            try:
                info["smoke"] = burpmon_smoke(info.get("module"))
                show = _BurpmonChange(info)
            except Exception as exc:                     # never stop the main screen
                runtime_globals.game_console.log(f"[ItemUseAnim] {exc}")
                continue
            if show.alive():
                self.shows[index] = show

    def load(self, entries):
        """Make the pictures for every entry of
        ``runtime_globals.game_pet_eating``."""
        self.shows = {}
        for index, info in list((entries or {}).items()):
            try:
                kind = info.get("kind")
                show = (_Effect(info) if kind == "effect" else _Devolve(info) if kind == "devolve"
                        else _Scene(info) if kind == "scene" else _Meal(info))
            except Exception as exc:                     # never stop the main screen
                runtime_globals.game_console.log(f"[ItemUseAnim] {exc}")
                show = None
            if show is not None and show.alive():
                self.shows[index] = show
            else:
                entries.pop(index, None)

    def update(self, pets):
        """One frame: bites, crumbs, the effect's timeline. A show whose
        Digimon has moved on is dropped, and its entry with it."""
        entries = getattr(runtime_globals, "game_pet_eating", None)
        self._start_changes(pets)
        for index in list(self.shows):
            pet = pets[index] if 0 <= index < len(pets) else None
            show = self.shows[index]
            if pet is None or not show.update(pet):
                del self.shows[index]
                if entries is not None and not isinstance(show, _BurpmonChange):
                    entries.pop(index, None)

    def hides(self, index):
        """Whether the main screen should leave Digimon *index* out this
        frame (a devolution draws its forms in its place)."""
        show = self.shows.get(index)
        return bool(show is not None and getattr(show, "hides_pet", None) and show.hides_pet())

    def draw(self, surface, pets, y_min=0):
        for index, show in self.shows.items():
            if 0 <= index < len(pets):
                show.draw(surface, pets[index], y_min)
