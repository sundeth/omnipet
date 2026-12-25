#=====================================================================
# JokenpoTraining (rock, paper, scissors against the pet)
#=====================================================================
"""
Jokenpo: the RakuRaku DinoKun's Game, a training for every module (owner,
DINOKUN plan D10, 2026-12-17: "jokenpo can become a real training for all
modules like the existing ones ... the minigame plays the 5 turns, excellent
is 3 turns or more, then great at 2, good at 1, bad at nothing, score as the
device does"). Its rules are training.jokenpo_rules: five rounds, all
played; the pet has to win ("win 3 or more of 5 and its mood improves"), and
its wins are the grade.

A round, on the DinoKun's background redrawn (training.kun_backdrop), hand
against hand: the player's big hand at the left, coming in off the screen's
edge, and the pet's paw at the right, by the pets, each with its play's
name on a plate under it (owner, 2026-12-19: "the minigame isnt very clear
on whats going on, maybe show the pets hand with the name of its play
under"):

    choose   the player's hand shows the hand chosen, its name under it;
             the pet's plate waits ("..."). Three tiles under the duel,
             Rock, Paper, Scissors, the chosen one with a 1-pixel highlight
             border and its name in the highlight colour. LEFT and RIGHT
             choose, A throws; with the mouse the highlight follows the
             pointer, a click or a tap on a tile throws that hand, anywhere
             else the one chosen. Left alone for CHOOSE_MS, the chosen hand
             is thrown (ours).
    shake    three beats, a note of the pet's tune each: the hand and the pet's paw as fists,
             bobbing on each beat (Flashy Effects; still without) (ours);
             the tiles out of play but the one thrown
    reveal   the hand thrown and the pet's paw, as the device draws them,
             the paw in its pet's own colour, both names under them; with
             Flashy Effects the two thrust in. At VERDICT_MS the verdict:
             WIN! in gold over the round's winner (the banners' letters),
             its name's plate gold, the loser's hand and plate greyed out
             (DRAW between the two on a draw, both plates pale), the
             round's lamp lights, the pets react together
             (a won round, the pet's, happy; a lost one angry; a draw idle),
             the round's tune, sparkles over the pets when they won (Flashy
             Effects; the device sparkles over its pet when it wins); with
             Flashy Effects the winner pushes forward and the loser gives.
             From SKIP_MS on the tiles are in play again: A or a click goes
             on to the next round, a click on a tile throws it at once

The sounds are the device's, from the owner's unit (2026-12-19, "the sound
would also be nice to have"; utilities/DINOKUN/tools/make_kun_sounds.py): sol
mi sol as a hand is there to choose and at every change of it, do re do for
the pet's hand (here under the shake, whose beat is a note long), do re mi fa
sol as the pet wins the round, sol fa mi re do as it loses, the key's click
with each press. One tune at a time.

The score, as the device keeps it, in dots: five lamps at the top, one a
round (gold: the pet won it; slate: the player did; pale: a draw). The pets
are the party's own: a Digimon in its own frames, a DinoKun in its own poses
(utils.kun_format: happy 4, angry 19, alternating with its neutral face, a
frame every 0.5 s). Every pet shares the one match. After the fifth round
the grade's banner (ui/banners/jokenpo.py) with the five lamps under it;
the training's effects are the modules' own (Training.apply_training_results;
GamePet.finish_training, with D17's Happiness where the module shows it). A
trophy for five wins of five (ours).

Ours: the tiles, the names, WIN! and DRAW, the greyed-out loser, the shake and
the motion, the timer, the colours, the trophy. The device's: the five
rounds, the hands, the paws, the sparkles, the grading by the pet's wins
(the booklet's three of five).

Flash safety (minigame-rework.md): nothing alternates faster than a pose's
0.5 s; a plate, a lamp and the loser's greying change once a round, and
the shake moves the fists (no light changes). Pi budget: every picture
(hands, paws and their darkened copies, plates, tags, tiles) is made when
the training is built, at the screen's whole scale; a frame is blits.
"""
import math

import pygame

from core import runtime_globals
from models.animation import PetFrame
from training import jokenpo_rules as rules
from training.kun_backdrop import Nursery, box, column_width
from training.training import Training
from ui import pixel_art
from ui.fx_settings import flashy
from ui.lcd_font import lcd_text
from ui.minigames import kun_art
from utils import pet_formats
from utils.sprite_utils import resize_pet_frame

HANDS = rules.HANDS
#: Steps' lengths (ms, ours)
CHOOSE_MS = 8000
BEAT_MS = 300                   # the shake: three beats, "jan, ken, pon"
SHAKE_BEATS = 3
REVEAL_MS = 2200
#: In the reveal: the hands thrust in for CLASH_MS; the verdict at
#: VERDICT_MS, the winner's push taking PUSH_MS; from SKIP_MS a press or a
#: click goes on to the next round
CLASH_MS = 160
VERDICT_MS = 450
PUSH_MS = 150
SKIP_MS = VERDICT_MS + 400
#: A pose's frame (the game's standard, utils.kun_format)
POSE_MS = 500

#: The layout, 1x in the play's 240 square (training.kun_backdrop.box)
HAND_DOT = 6
DUEL_TOP = 30                   # the device screen's top: the hand at its row 3
LAMP = 10
LAMP_GAP = 4
LAMP_TOP = 8
TILE_W, TILE_H = 56, 60
TILE_GAP = 6
TILE_TOP = 156
TILE_DOT = 4
PETS_MIDDLE = 78                # the pets stand centred on the duel's middle
PETS_X = 180
PETS_X2 = (160, 194)            # two columns, from four pets
PET_GAP = 6
BOB = 4
#: The plays' names under the duel: a plate's size, its top, and its centre
#: from the field's left (the player's fist; the pet's paw)
NAME_W, NAME_H = 46, 13
NAME_TOP = 118
HAND_NAME_X = 27
PAW_NAME_X = 90
#: WIN! over the round's winner, DRAW between the two: the word's top
TAG_TOP = 24
#: Motion with Flashy Effects (px, 1x): the hands' thrust as they are
#: thrown; the winner's push and the loser's give at the verdict
THRUST = 4
PUSH = 3

#: Colours
LAMP_COLOURS = {None: (124, 164, 150), "pet": (255, 204, 0), "player": (95, 128, 151), "draw": (226, 234, 228)}
PLATE = ((95, 128, 151), (66, 92, 112))         # plate, its rim
HIGHLIGHT = (255, 216, 0)
LABEL = (236, 242, 246)
#: A plate (a name, WIN, DRAW, a tile) by its state: plate, rim, ink
PLATES = {
    "plain": (PLATE[0], PLATE[1], LABEL),
    "win": ((255, 204, 0), (176, 122, 0), (60, 40, 0)),
    "lose": ((58, 76, 90), (40, 54, 66), (146, 160, 168)),
    "draw": ((226, 234, 228), (150, 170, 160), (40, 50, 56)),
}
#: A tile out of play (during the shake and the reveal)
TILE_DIM = ((70, 92, 108), (52, 70, 84), (150, 164, 172))
#: The round's loser (and a tile's hand out of play) faded this far toward
#: the slate: greyed out, not darkened into another skin
FADE = ((95, 128, 151), 150)
#: WIN! and DRAW in the banners' letters: (top, middle, bottom), outline
WIN_INK = (((255, 240, 150), (255, 204, 0), (226, 150, 0)), (60, 40, 0))
DRAW_INK = (((255, 255, 255), (226, 234, 228), (176, 196, 190)), (52, 70, 84))
KEY = kun_art.KEY


def keyed(picture, s):
    """*picture* (1x, keyed) at the screen's whole scale *s*, ready to blit."""
    out = pixel_art.upscale(picture, s)
    if pygame.display.get_surface() is not None:
        out = out.convert()
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def dimmed(picture):
    """*picture* (1x, keyed on KEY) faded toward the slate, the key kept:
    the round's loser, a tile's hand out of play."""
    out = pygame.Surface(picture.get_size())
    out.fill(KEY)
    out.blit(picture, (0, 0))
    key = pygame.mask.from_threshold(out, KEY, (1, 1, 1, 255))
    veil = pygame.Surface(out.get_size())
    veil.fill(FADE[0])
    veil.set_alpha(FADE[1])
    out.blit(veil, (0, 0))
    key.to_surface(out, setcolor=KEY, unsetcolor=None)
    out.set_colorkey(KEY)
    return out


def word(text, ink):
    """*text* in the banners' letters (1x, keyed), two pixels a block."""
    from ui.components.minigame_banners import render_word
    colours, outline = ink
    return render_word(text, 2, colours, outline)


def plate(text, state, width, dot=1, height=None):
    """A plate (1x, keyed) in *state*'s colours with *text* centred on it."""
    fill, rim, ink = PLATES[state] if state in PLATES else state
    label = lcd_text(text, dot=dot, ink=ink)
    height = height or label.get_height() + 2 + 2 * dot
    width = max(width, label.get_width() + 6)
    out = pygame.Surface((width, height))
    out.fill(rim)
    out.fill(fill, (1, 1, width - 2, height - 2))
    out.blit(label, ((width - label.get_width()) // 2, (height - label.get_height()) // 2 + 1))
    return out


def pet_places(n):
    """Where *n* pets stand (1x, the play's square): [(centre x, top, size)]."""
    n = max(1, n)
    cols = 1 if n <= 3 else 2
    rows = -(-n // cols)
    size = 48 if rows * 48 + (rows - 1) * PET_GAP <= 110 and cols == 1 else 32
    top = PETS_MIDDLE - (rows * size + (rows - 1) * PET_GAP) // 2
    places = []
    for i in range(n):
        r, c = divmod(i, cols)
        cx = PETS_X if cols == 1 else PETS_X2[c]
        places.append((cx, top + r * (size + PET_GAP), size))
    return places


def kun_frame(frame, height):
    """A frame of a device's own format (a `_kun` one is wider than tall for the grown forms) at *height*
    pixels, its own grid scaled whole where it can be."""
    native = pixel_art.native_pixels(frame)
    w, h = native.get_size()
    if height % h == 0:
        return pygame.transform.scale(native, (w * height // h, height))
    return pygame.transform.scale(frame, (frame.get_width() * height // frame.get_height(), height))


def pose_frames(pet, size):
    """*pet*'s pictures for the three poses the game shows, at *size* px:
    {"idle": [...], "happy": [...], "angry": [...]}. A DinoKun's or a
    Tamagotchi's own poses (utils.pet_formats); a Digimon's frames."""
    out = {}
    if pet_formats.own_set(pet):
        for pose in ("idle", "happy", "angry"):
            out[pose] = [kun_frame(f, size) for f in pet_formats.pose(pet, pose)]
    else:
        frames = runtime_globals.pet_sprites.get(pet) or []

        def frame(enum):
            if enum.value < len(frames) and frames[enum.value] is not None:
                return resize_pet_frame(frames[enum.value], size)
            return None
        idle = [f for f in (frame(PetFrame.IDLE1), frame(PetFrame.IDLE2)) if f is not None]
        out["idle"] = idle
        out["happy"] = [f for f in (frame(PetFrame.HAPPY), frame(PetFrame.IDLE1)) if f is not None]
        out["angry"] = [f for f in (frame(PetFrame.ANGRY), frame(PetFrame.IDLE1)) if f is not None]
    for pose in ("happy", "angry"):
        out[pose] = out[pose] or out["idle"]
    return out


def ease_out(k):
    """0..1 eased out (a quick start, a soft landing)."""
    k = max(0.0, min(1.0, k))
    return 1 - (1 - k) * (1 - k)


class JokenpoTraining(Training):
    """Jokenpo (see the module docstring)."""

    BANNERS = "jokenpo"
    BACKDROP_PHASES = ("charge", "result")
    #: A pet's reaction to a round, by its outcome
    REACTIONS = {"pet": "happy", "player": "angry", "draw": "idle"}
    #: A round's sound, by its outcome: the device's tunes (a draw's is not
    #: recorded: the game's beep)
    SOUNDS = {"pet": "kun_win", "player": "kun_lose", "draw": "menu"}
    #: The device's tunes: one at a time, a new one cuts the last short
    TUNES = ("kun_choose", "kun_hand", "kun_win", "kun_lose")

    def __init__(self, ui_manager, rng=None):
        super().__init__(ui_manager)
        self.match = rules.Match(rng)
        self.choice = 0
        self.thrown = None
        self.last = None
        self.step = "choose"
        self.step_started = pygame.time.get_ticks()
        self._verdict = False
        self._banner_started = False
        self._trophy = False
        self._layout_key = None
        self.make_backdrop()
        self.prepare()

    def make_backdrop(self):
        stage = self.__dict__.get("_stage")
        if stage is None:
            stage = self._stage = Nursery().prepare()
        return stage

    # ------------------------------------------------------------ pictures
    def prepare(self):
        """Every picture at the screen's scale, once a screen size."""
        key = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, tuple(self.pets))
        if key == self._layout_key:
            return
        self._layout_key = key
        s = self.s = max(1, int(runtime_globals.UI_SCALE))
        w, h = -(-runtime_globals.SCREEN_WIDTH // s), -(-runtime_globals.SCREEN_HEIGHT // s)
        bx, by, side = box(w, h)
        self.bx, self.by = bx, by
        col = column_width(side)
        self.field_x = bx + col
        # The player's hand, its arm running off the screen's left edge; the
        # pet's paw in its pet's colour; each also darkened (the loser)
        arm = -(-self.field_x // HAND_DOT) + 1
        self.hand_x = self.field_x - arm * HAND_DOT
        first = self.pets[0] if self.pets else None
        frames = runtime_globals.pet_sprites.get(first) if first is not None else None
        colour = kun_art.paw_colour(frames[0] if frames else None)
        self.hands, self.paws = {}, {}
        for hand in HANDS:
            picture = kun_art.hand_picture(hand, HAND_DOT, arm=arm)
            self.hands[hand] = (keyed(picture, s), keyed(dimmed(picture), s))
            picture = kun_art.paw_picture(hand, HAND_DOT, colour)
            self.paws[hand] = (keyed(picture, s), keyed(dimmed(picture), s))
        # The tiles: a plate each (in play, chosen, out of play), the hand
        # and its name
        self.tiles = []
        left = bx + (side - 3 * TILE_W - 2 * TILE_GAP) // 2
        for k, hand in enumerate(HANDS):
            rect = pygame.Rect(left + k * (TILE_W + TILE_GAP), by + TILE_TOP, TILE_W, TILE_H)
            self.tiles.append((rect, self._tile(hand, "plain"), self._tile(hand, "lit"), self._tile(hand, "dim")))
        # The plays' names and the verdict's tags
        self.names = {}
        for hand in HANDS:
            for state in PLATES:
                self.names[(hand, state)] = keyed(plate(hand.capitalize(), state, NAME_W, height=NAME_H), s)
        self.names[("wait", "plain")] = keyed(plate("...", "plain", NAME_W, height=NAME_H), s)
        self.tags = {"win": keyed(word("WIN!", WIN_INK), s), "draw": keyed(word("DRAW", DRAW_INK), s)}
        self.lamp_pictures = {}
        # The pets
        self.places = pet_places(len(self.pets))
        self.poses = [pose_frames(pet, size * s) for pet, (_x, _y, size) in zip(self.pets, self.places)]

    def _tile(self, hand, state):
        if state == "dim":
            fill, rim, ink = TILE_DIM
        else:
            fill, rim, ink = PLATE[0], PLATE[1], HIGHLIGHT if state == "lit" else LABEL
        out = pygame.Surface((TILE_W, TILE_H))
        out.fill(rim)
        out.fill(fill, (1, 1, TILE_W - 2, TILE_H - 2))
        if state == "lit":
            pygame.draw.rect(out, HIGHLIGHT, out.get_rect(), 1)
        icon = kun_art.hand_picture(hand, TILE_DOT, closed=True)
        if state == "dim":
            icon = dimmed(icon)
        out.blit(icon, ((TILE_W - icon.get_width()) // 2, 4))
        label = lcd_text(hand.capitalize(), dot=1, ink=ink)
        out.blit(label, ((TILE_W - label.get_width()) // 2, TILE_H - 11))
        return keyed(out, self.s)

    def lamps(self, gap=LAMP_GAP, size=LAMP):
        """The five rounds' lamps in a row (screen px), as they stand: a
        round's lamp lights with its verdict."""
        rounds = self.match.rounds
        if self.step == "reveal" and not self._verdict and self.phase == "charge":
            rounds = rounds[:-1]
        state = tuple(result for *_, result in rounds)
        key = (state, gap, size)
        picture = self.lamp_pictures.get(key)
        if picture is None:
            width = rules.ROUNDS * size + (rules.ROUNDS - 1) * gap
            out = pygame.Surface((width, size))
            out.fill(KEY)
            for k in range(rules.ROUNDS):
                colour = LAMP_COLOURS[state[k] if k < len(state) else None]
                out.fill(colour, (k * (size + gap), 0, size, size))
            picture = self.lamp_pictures[key] = keyed(out, self.s)
        return picture

    # ------------------------------------------------------------ steps
    def set_step(self, step):
        self.step = step
        self.step_started = pygame.time.get_ticks()

    def elapsed(self):
        return pygame.time.get_ticks() - self.step_started

    def tune(self, name):
        """Play *name*, one of the device's tunes cut short for it."""
        sound = runtime_globals.game_sound
        for other in self.TUNES:
            sound.stop(other)
        sound.play(name)

    def _finish_alert_phase(self):
        super()._finish_alert_phase()
        self.set_step("choose")
        self.tune("kun_choose")

    def update_charge_phase(self):
        ms = self.elapsed()
        if self.step == "choose":
            if ms >= CHOOSE_MS:
                self.throw()
        elif self.step == "shake":
            if ms >= BEAT_MS * SHAKE_BEATS:
                self.reveal()
        elif self.step == "reveal":
            if not self._verdict and ms >= VERDICT_MS:
                self.verdict()
            if ms >= REVEAL_MS:
                self.next_round()

    def throw(self, hand=None):
        """The player throws *hand* (or the one chosen)."""
        if self.phase != "charge" or self.step != "choose":
            return
        if hand is not None:
            self.choice = HANDS.index(hand)
        self.thrown = HANDS[self.choice]
        self.set_step("shake")
        self.tune("kun_hand")

    def reveal(self):
        """The hands open: the round is played (its verdict shows at
        VERDICT_MS)."""
        self.last = self.match.play(self.thrown)
        self._verdict = False
        self.set_step("reveal")

    def verdict(self):
        """The round's winner shown: its sound, the pets' sparkles."""
        self._verdict = True
        result = self.last[2]
        self.tune(self.SOUNDS[result])
        if result == "pet" and flashy():
            s = self.s
            for (cx, top, _size) in self.places:
                self.fx.sparkle((self.bx + cx) * s, (self.by + top) * s, 6)

    def next_round(self):
        """On from a round's reveal: the next choice, or the result."""
        if self.step != "reveal":
            return
        if not self._verdict:
            self.verdict()
        if self.match.over:
            self.phase = "result"
            self.frame_counter = 0
        else:
            self.set_step("choose")
            self.tune("kun_choose")

    def tiles_live(self):
        """Whether the tiles take the pointer: while choosing, and once a
        reveal's verdict has shown long enough (they then go on)."""
        if self.phase != "charge":
            return False
        return self.step == "choose" or (self.step == "reveal" and self.elapsed() >= SKIP_MS)

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        """LEFT and RIGHT choose, A throws; with the mouse the highlight
        follows the pointer, and a click or a tap on a tile throws its hand,
        anywhere else the one chosen. After a round's verdict, A or a click
        goes on to the next round (a click on a tile throws it at once)."""
        if self.phase != "charge":
            return
        kind, data = event
        pos = data.get("pos") if isinstance(data, dict) else None
        if kind == "MOUSE_MOTION":
            if pos and self.tiles_live():
                hand = self.tile_at(pos)
                if hand is not None:
                    self.choice = HANDS.index(hand)
            return
        if kind in ("LEFT", "RIGHT"):
            if self.step == "choose":
                self.choice = (self.choice + (1 if kind == "RIGHT" else -1)) % len(HANDS)
                self.tune("kun_choose")
                runtime_globals.game_sound.play("kun_press")
            return
        if kind not in ("A", "LCLICK", "DRAG_END"):
            return
        hand = self.tile_at(pos) if pos and kind != "A" else None
        if kind == "DRAG_END" and hand is None:
            return
        if self.step == "reveal":
            if not self.tiles_live():
                return
            self.next_round()
            if self.phase != "charge" or hand is None:
                runtime_globals.game_sound.play("kun_press")
                return
        if self.step == "choose":
            runtime_globals.game_sound.play("kun_press")
            self.throw(hand)

    def tile_at(self, pos):
        """The hand of the tile at screen point *pos*, or None."""
        s = self.s
        for k, (rect, *_pictures) in enumerate(self.tiles):
            if pygame.Rect(rect.x * s, rect.y * s, rect.w * s, rect.h * s).collidepoint(pos):
                return HANDS[k]
        return None

    # ------------------------------------------------------------ drawing
    def pose(self):
        if self.step == "reveal" and self.last and self._verdict:
            return self.REACTIONS[self.last[2]]
        return "idle"

    def duel(self):
        """What the duel shows now: (player's hand, pet's paw or None, the
        verdict ("pet", "player", "draw") or None, the hand's and the paw's
        offsets in 1x px (dx, dy))."""
        hand_off, paw_off = [0, 0], [0, 0]
        if self.step == "shake":
            if flashy():
                k = (self.elapsed() % BEAT_MS) / BEAT_MS
                bob = -int(round(BOB * math.sin(math.pi * k)))
                hand_off[1] = paw_off[1] = bob
            return rules.ROCK, rules.ROCK, None, hand_off, paw_off
        if self.step == "reveal" and self.last:
            player, paw, result = self.last
            ms = self.elapsed()
            if flashy():
                if ms < CLASH_MS:
                    thrust = int(round(THRUST * math.sin(math.pi * ms / CLASH_MS)))
                    hand_off[0] += thrust
                    paw_off[0] -= thrust
                if self._verdict and result != "draw":
                    push = int(round(PUSH * ease_out((ms - VERDICT_MS) / PUSH_MS)))
                    if result == "pet":             # the paw pushes, the hand gives
                        paw_off[0] -= push
                        hand_off[0] -= push
                        hand_off[1] += push // 2
                    else:
                        hand_off[0] += push
                        paw_off[0] += push
                        paw_off[1] += push // 2
            return player, paw, (result if self._verdict else None), hand_off, paw_off
        return HANDS[self.choice], None, None, hand_off, paw_off

    def draw_duel(self, surface):
        s = self.s
        top = self.by + DUEL_TOP
        player, paw, result, hand_off, paw_off = self.duel()
        hand_row = kun_art.HAND_AT[1]
        picture = self.hands[player][1 if result == "pet" else 0]
        surface.blit(picture, ((self.hand_x + hand_off[0]) * s, (top + hand_row * HAND_DOT + hand_off[1]) * s))
        if paw is not None:
            col, row = kun_art.PAW_AT[paw]
            picture = self.paws[paw][1 if result == "player" else 0]
            surface.blit(picture, ((self.field_x + col * HAND_DOT - 1 + paw_off[0]) * s,
                                   (top + row * HAND_DOT - 1 + paw_off[1]) * s))
        # The names under them (none while the fists shake)
        if self.step == "shake":
            return
        hand_state = paw_state = "plain"
        if result == "pet":
            hand_state, paw_state = "lose", "win"
        elif result == "player":
            hand_state, paw_state = "win", "lose"
        elif result == "draw":
            hand_state = paw_state = "draw"
        y = (self.by + NAME_TOP) * s
        name = self.names[(player, hand_state)]
        surface.blit(name, ((self.field_x + HAND_NAME_X) * s - name.get_width() // 2, y))
        name = self.names[(paw, paw_state)] if paw is not None else self.names[("wait", "plain")]
        surface.blit(name, ((self.field_x + PAW_NAME_X) * s - name.get_width() // 2, y))
        # The verdict's tag: WIN over the winner, DRAW between the two
        if result is not None:
            tag = self.tags["draw" if result == "draw" else "win"]
            centre = {"player": HAND_NAME_X, "pet": PAW_NAME_X}.get(result, (HAND_NAME_X + PAW_NAME_X) // 2)
            surface.blit(tag, ((self.field_x + centre) * s - tag.get_width() // 2, (self.by + TAG_TOP) * s))

    def draw_play(self, surface):
        self.prepare()
        s = self.s
        now = pygame.time.get_ticks()
        bx, by = self.bx, self.by
        lamps = self.lamps()
        surface.blit(lamps, ((bx + 120) * s - lamps.get_width() // 2, (by + LAMP_TOP) * s))
        self.draw_duel(surface)
        # The pets, together
        pose = self.pose()
        since = now - self.step_started - VERDICT_MS if pose != "idle" else now
        for i, ((cx, ptop, size), frames) in enumerate(zip(self.places, self.poses)):
            pictures = frames.get(pose) or frames.get("idle")
            if not pictures:
                continue
            offset = 0 if pose != "idle" else i
            picture = pictures[(max(0, since) // POSE_MS + offset) % len(pictures)]
            x = (bx + cx) * s - picture.get_width() // 2
            y = (by + ptop + size) * s - picture.get_height()
            self.fx.shadow(surface, (bx + cx) * s, (by + ptop + size + 1) * s, int(size * s * 0.6))
            surface.blit(picture, (x, y))
        # The tiles: in play, or out of play but the one thrown
        live = self.tiles_live()
        for k, (rect, plain, lit, dim) in enumerate(self.tiles):
            chosen = k == self.choice
            picture = lit if chosen else (plain if live else dim)
            surface.blit(picture, (rect.x * s, rect.y * s))

    def draw_charge(self, surface):
        self.draw_play(surface)

    def draw_result(self, surface):
        """The grade's banner, the five lamps under its band; the trophy for
        five of five."""
        if not self._banner_started:
            self._banner_started = True
            self.play_grade_banner(self.get_attack_count())
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(surface)
            s = self.s
            lamps = self.lamps(gap=6, size=12)
            y = runtime_globals.SCREEN_HEIGHT // 2 + (32 + 14) * s
            surface.blit(lamps, (runtime_globals.SCREEN_WIDTH // 2 - lamps.get_width() // 2, y))
        else:
            self.draw_play(surface)
        if self.perfect():
            self.draw_trophy_notification(surface)

    # ------------------------------------------------------------ the outcome
    def perfect(self):
        return self.match.over and self.match.pet_wins == rules.ROUNDS

    def get_attack_count(self):
        return self.match.grade

    def check_victory(self):
        return self.match.won

    def check_and_award_trophies(self):
        """A trophy for five wins of five (ours)."""
        if self.perfect():
            for pet in self.pets:
                pet.award_trophies(1)
            runtime_globals.game_console.log("[TROPHY] Jokenpo: five of five! Trophy awarded.")
