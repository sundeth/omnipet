#=====================================================================
# Study (the DinoKun's lesson: a bonus game of the training menu)
#=====================================================================
"""
Study: the RakuRaku DinoKun's lesson, a bonus game of the training menu
(owner, DINOKUN plan D11, 2026-12-17: "study in the training, but works like
the IC, only kun pets can participate on it"). Its tile shows while a pet of
a `_kun` module is in the party, and only those pets play it
(training.training_modes.BONUS_MODES, ``format``).

On the device Study is an animation: Babykun behind its open book,
Mochikun and every later form behind a desk (DINOKUN_RESEARCH.md), and
each Study raises the pet's Education a grade. The game here is ours, short
and simple, on the DinoKun's background (training.kun_backdrop): three pages
of the open book, each with a few dots to count.

    open     the book's pages, blank (OPEN_MS)
    answer   one to nine dots on the pages; three tiles under the desk, the
             right count among them (out of play, darkened, while the page
             opens). LEFT and RIGHT choose (the chosen tile has a 1-pixel
             highlight border and its number in the highlight colour), A
             answers; with the mouse the highlight follows the pointer, a
             click or a tap on a tile answers it. Five lamps under the desk
             go out a second each: at the last, the page is missed
             (ANSWER_MS)
    show     the page's lamp lights (gold right, slate wrong), the right tile
             turns gold, the others darken, and the pet reacts: happy on a
             right answer, sad on a wrong one, in its own poses
             (utils.kun_format) (SHOW_MS; from SHOW_SKIP_MS A or a click
             turns the page)

The pet studies behind the device's desk (widened, ours) with the device's
book, also widened to hold three by three dots a page (ui.minigames.
kun_art): the first `_kun` pet of the party is drawn, its own frames, five
pixels a dot, the book in front of it. Every pet that plays shares the
pages.

The grade is the right answers: none Bad, one Good, two Great, three
Excellent. Its effects follow the grade as every training's do (owner,
2026-12-19: "should work as other minigames with grades depending on
success"): the module's tables by the grade (Training.apply_training_results:
effort, strength, weight, the TRAINING quest, the currencies; D17's
Happiness), and Education by EDUCATION_STEPS (ours, the Ver.20th's shape of
a strength table): Bad none, Good and Great a grade (the device's one a
study), Excellent two (utils.education).

Ours: the whole game (the counting, the tiles, the timer, the poses it asks
for, the widened desk and book, Education by the grade). The device's:
Study raising Education, the desk and the book.

Flash safety (minigame-rework.md): the poses change every 0.5 s, the
lamps once a second at most. Pi budget: every picture is made when the
training is built, at the screen's whole scale; a frame is blits.
"""
import random

import pygame

from core import runtime_globals
from training.jokenpo_training import (HIGHLIGHT, LAMP_COLOURS, PLATE, POSE_MS, TILE_DIM, keyed,
                                       kun_frame)
from training.kun_backdrop import Nursery, box
from training.training import Training
from ui.lcd_font import lcd_text
from ui.minigames import kun_art
from utils import education, kun_format, pet_formats
from utils.module_utils import get_module

PAGES = 3
#: Steps' lengths (ms, ours)
OPEN_MS = 500
ANSWER_MS = 5000
SHOW_MS = 1400
#: From this far into a page's show, A or a click turns the page
SHOW_SKIP_MS = 600
#: The counts a page may ask for, and how far the wrong tiles stray
COUNTS = range(1, 10)
SPREAD = 2

#: The layout, 1x in the play's 240 square (training.kun_backdrop.box)
PET_DOT = 5
BOOK_DOT = 6
DESK_DOT = 5
DESK_DOTS = 30
LAMP = 10
LAMP_GAP = 4
LAMP_TOP = 8
PET_TOP = 24
BOOK_TOP = 86
#: The pet's art stands this many of its dots below the book's top edge,
#: and shows at least PET_SHOWN of them over it (Babykun is short)
PET_SUNK = 3
PET_SHOWN = 7
TIMER = 6
TIMER_GAP = 4
TIMER_COUNT = 5
TILE_W, TILE_H = 52, 44
TILE_GAP = 8
TILE_BOTTOM = 230

RIGHT_PLATE = ((255, 204, 0), (176, 122, 0))
DIGIT = (236, 242, 246)
DIGIT_DARK = (60, 40, 0)
TIMER_COLOURS = ((255, 108, 0), (124, 164, 150))      # lit, out
#: Education grades a study gives, by its grade (Bad, Good, Great, Excellent;
#: ours: the Ver.20th's strength table's shape, the device's one a study)
EDUCATION_STEPS = (0, 1, 1, 2)
KEY = kun_art.KEY


def make_questions(rng, pages=PAGES):
    """*pages* questions: (count, the spots its dots take, the three counts
    offered, ascending). No two pages in a row ask the same count."""
    spots = kun_art.quiz_spots()
    questions = []
    last = None
    for _ in range(pages):
        count = rng.choice([c for c in COUNTS if c != last])
        last = count
        near = [c for c in COUNTS if c != count and abs(c - count) <= SPREAD]
        choices = sorted([count] + rng.sample(near, 2))
        questions.append((count, tuple(sorted(rng.sample(range(len(spots)), count))), tuple(choices)))
    return questions


class Study(Training):
    """Study (see the module docstring)."""

    BANNERS = "study"
    BACKDROP_PHASES = ("charge", "result")

    def __init__(self, ui_manager, rng=None):
        super().__init__(ui_manager)
        # Only the `_kun` pets study (the scene offers it to them alone)
        self.pets = [pet for pet in self.pets if kun_format.is_kun_pet(pet)]
        self.pet = self.pets[0] if self.pets else None
        self.rng = rng or random.Random()
        self.questions = make_questions(self.rng)
        self.answers = []               # True/False a page
        self.page = 0
        self.choice = 1
        self.answered = None            # the count given (None: missed)
        self.step = "open"
        self.step_started = pygame.time.get_ticks()
        self._banner_started = False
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
        key = (runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT, self.pet)
        if key == self._layout_key:
            return
        self._layout_key = key
        s = self.s = max(1, int(runtime_globals.UI_SCALE))
        w, h = -(-runtime_globals.SCREEN_WIDTH // s), -(-runtime_globals.SCREEN_HEIGHT // s)
        self.bx, self.by, side = box(w, h)
        book = kun_art.quiz_book_picture(BOOK_DOT)
        self.book_size = book.get_size()
        self.books = [keyed(book, s)]
        spots = kun_art.quiz_spots()
        for count, taken, _choices in self.questions:
            page = book.copy()
            for k in taken:
                col, row = spots[k]
                page.fill(kun_art.INK, (col * BOOK_DOT, row * BOOK_DOT, BOOK_DOT, BOOK_DOT))
            self.books.append(keyed(page, s))
        self.desk = keyed(kun_art.desk_picture(DESK_DOTS, DESK_DOT), s)
        # The tiles: a plate each, lit when chosen, gold when right
        left = self.bx + (side - 3 * TILE_W - 2 * TILE_GAP) // 2
        self.tile_rects = [pygame.Rect(left + k * (TILE_W + TILE_GAP), self.by + TILE_BOTTOM - TILE_H,
                                       TILE_W, TILE_H) for k in range(3)]
        self._tiles = {}
        self._lamps = {}
        # The pet, five pixels a dot, its art's foot sunk behind the book
        self.poses = {}
        self.pet_rise = 0
        if self.pet is not None and pet_formats.own_set(self.pet):
            height = 16 * PET_DOT * s
            for pose in ("idle", "happy", "sad"):
                self.poses[pose] = [kun_frame(f, height) for f in pet_formats.pose(self.pet, pose)]
            idle = self.poses["idle"][0] if self.poses.get("idle") else None
            if idle is not None:
                # How far the frame's top stands over the book's top edge
                art = idle.get_bounding_rect(min_alpha=1)
                dot = PET_DOT * s
                shown = max(art.h - PET_SUNK * dot, min(art.h, PET_SHOWN * dot))
                self.pet_rise = art.top + shown

    def tile(self, number, state):
        """A tile (*state*: "plain", "lit", "right" or "dim", out of play)
        with *number* on it."""
        key = (number, state)
        found = self._tiles.get(key)
        if found is None:
            plate, rim = {"right": RIGHT_PLATE, "dim": TILE_DIM[:2]}.get(state, PLATE)
            out = pygame.Surface((TILE_W, TILE_H))
            out.fill(rim)
            out.fill(plate, (1, 1, TILE_W - 2, TILE_H - 2))
            if state == "lit":
                pygame.draw.rect(out, HIGHLIGHT, out.get_rect(), 1)
            ink = {"plain": DIGIT, "lit": HIGHLIGHT, "right": DIGIT_DARK, "dim": TILE_DIM[2]}[state]
            digit = lcd_text(str(number), dot=3, ink=ink)
            out.blit(digit, ((TILE_W - digit.get_width()) // 2, (TILE_H - 21) // 2))
            found = self._tiles[key] = keyed(out, self.s)
        return found

    def lamp_row(self, states, size, gap, colours):
        key = (tuple(states), size, gap)
        found = self._lamps.get(key)
        if found is None:
            out = pygame.Surface((len(states) * size + (len(states) - 1) * gap, size))
            out.fill(KEY)
            for k, state in enumerate(states):
                out.fill(colours(state), (k * (size + gap), 0, size, size))
            found = self._lamps[key] = keyed(out, self.s)
        return found

    def page_lamps(self, size=LAMP, gap=LAMP_GAP):
        states = [self.answers[k] if k < len(self.answers) else None for k in range(PAGES)]
        return self.lamp_row(states, size, gap,
                             lambda state: LAMP_COLOURS[None if state is None else ("pet" if state else "player")])

    def timer_lamps(self):
        if self.step == "answer":
            left = TIMER_COUNT - min(TIMER_COUNT, self.elapsed() * TIMER_COUNT // ANSWER_MS)
        elif self.step == "open":
            left = TIMER_COUNT
        else:
            left = 0
        return self.lamp_row([k < left for k in range(TIMER_COUNT)], TIMER, TIMER_GAP,
                             lambda lit: TIMER_COLOURS[0 if lit else 1])

    # ------------------------------------------------------------ steps
    def set_step(self, step):
        self.step = step
        self.step_started = pygame.time.get_ticks()

    def elapsed(self):
        return pygame.time.get_ticks() - self.step_started

    def _finish_alert_phase(self):
        super()._finish_alert_phase()
        self.set_step("open")

    def update_charge_phase(self):
        ms = self.elapsed()
        if self.step == "open":
            if ms >= OPEN_MS:
                self.choice = 1
                self.set_step("answer")
        elif self.step == "answer":
            if ms >= ANSWER_MS:
                self.answer(None)
        elif self.step == "show":
            if ms >= SHOW_MS:
                self.next_page()

    def next_page(self):
        """On from a page's show: the next page, or the result."""
        if self.step != "show":
            return
        self.page += 1
        if self.page >= PAGES:
            self.phase = "result"
            self.frame_counter = 0
        else:
            self.set_step("open")

    def question(self):
        return self.questions[min(self.page, PAGES - 1)]

    def answer(self, number):
        """The count given for this page (None: the time ran out)."""
        if self.phase != "charge" or self.step != "answer":
            return
        count, _taken, choices = self.question()
        self.answered = number
        right = number == count
        self.answers.append(right)
        if number in choices:
            self.choice = choices.index(number)
        self.set_step("show")
        runtime_globals.game_sound.play("happy2" if right else "attack_fail")
        if right:
            self.fx.sparkle(self.pet_centre_x(), (self.by + PET_TOP + 16) * self.s, 6)

    def pet_centre_x(self):
        return (self.bx + 120) * self.s

    # ------------------------------------------------------------ input
    def handle_event(self, event):
        """LEFT and RIGHT choose, A answers; with the mouse the highlight
        follows the pointer, and a click or a tap on a tile answers it. In a
        page's show, from SHOW_SKIP_MS, A or a click turns the page."""
        if self.phase != "charge":
            return
        kind, data = event
        pos = data.get("pos") if isinstance(data, dict) else None
        if self.step == "show":
            if kind in ("A", "LCLICK") and self.elapsed() >= SHOW_SKIP_MS:
                self.next_page()
            return
        if self.step != "answer":
            return
        choices = self.question()[2]
        if kind == "MOUSE_MOTION":
            k = self.tile_at(pos) if pos else None
            if k is not None:
                self.choice = k
        elif kind in ("LEFT", "RIGHT"):
            self.choice = (self.choice + (1 if kind == "RIGHT" else -1)) % len(choices)
            runtime_globals.game_sound.play("kun_press")
        elif kind == "A":
            self.answer(choices[self.choice])
        elif kind in ("LCLICK", "DRAG_END"):
            k = self.tile_at(pos) if pos else None
            if k is not None:
                self.answer(choices[k])

    def tile_at(self, pos):
        s = self.s
        for k, rect in enumerate(self.tile_rects):
            if pygame.Rect(rect.x * s, rect.y * s, rect.w * s, rect.h * s).collidepoint(pos):
                return k
        return None

    # ------------------------------------------------------------ drawing
    def pose(self):
        if self.step == "show" and self.answers:
            return "happy" if self.answers[-1] else "sad"
        return "idle"

    def draw_play(self, surface):
        self.prepare()
        s = self.s
        bx, by = self.bx, self.by
        now = pygame.time.get_ticks()
        lamps = self.page_lamps()
        surface.blit(lamps, ((bx + 120) * s - lamps.get_width() // 2, (by + LAMP_TOP) * s))
        # The pet behind the book
        book_w, book_h = self.book_size
        book_x = bx + 120 - book_w // 2
        pose = self.pose()
        pictures = self.poses.get(pose) or self.poses.get("idle")
        if pictures:
            since = now - self.step_started if pose != "idle" else now
            picture = pictures[(since // POSE_MS) % len(pictures)]
            y = (by + BOOK_TOP) * s - self.pet_rise
            surface.blit(picture, (self.pet_centre_x() - picture.get_width() // 2, y))
        # The desk under the book, the book on it
        desk = self.desk
        desk_top = by + BOOK_TOP + book_h
        surface.blit(desk, ((bx + 120) * s - desk.get_width() // 2, desk_top * s))
        page = 0
        if self.step in ("answer", "show") and self.phase == "charge":
            page = self.page + 1
        surface.blit(self.books[page], (book_x * s, (by + BOOK_TOP) * s))
        # The timer, then the tiles
        timer = self.timer_lamps()
        timer_y = desk_top + len(kun_art.DESK) * DESK_DOT + 4
        surface.blit(timer, ((bx + 120) * s - timer.get_width() // 2, timer_y * s))
        count, _taken, choices = self.question()
        for k, rect in enumerate(self.tile_rects):
            number = choices[k]
            if self.step == "show" and number == count:
                state = "right"
            elif k == self.choice and self.step in ("answer", "show"):
                state = "lit"
            elif self.step == "answer":
                state = "plain"
            else:
                state = "dim"                   # out of play: the page opening, shown
            surface.blit(self.tile(number, state), (rect.x * s, rect.y * s))

    def draw_charge(self, surface):
        self.draw_play(surface)

    def draw_result(self, surface):
        """The grade's banner, the three pages' lamps under its band."""
        if not self._banner_started:
            self._banner_started = True
            self.play_grade_banner(self.get_attack_count())
        if self.animated_sprite.is_animation_playing():
            self.animated_sprite.draw(surface)
            s = self.s
            lamps = self.page_lamps(size=12, gap=6)
            y = runtime_globals.SCREEN_HEIGHT // 2 + (32 + 14) * s
            surface.blit(lamps, (runtime_globals.SCREEN_WIDTH // 2 - lamps.get_width() // 2, y))
        else:
            self.draw_play(surface)

    # ------------------------------------------------------------ the outcome
    def get_attack_count(self):
        return sum(1 for right in self.answers if right)

    def check_victory(self):
        return self.get_attack_count() > 0

    def check_and_award_trophies(self):
        """None: Study is no contest."""

    def education_steps(self):
        """The Education grades this study gives (EDUCATION_STEPS by the
        grade)."""
        grade = max(0, min(3, self.get_attack_count()))
        return EDUCATION_STEPS[grade]

    def apply_training_results(self):
        """A training's effects by the grade (Training), then Education by
        it too."""
        paid = super().apply_training_results()
        steps = self.education_steps()
        if steps:
            for pet in self.pets:
                try:
                    module = get_module(pet.module)
                except KeyError:
                    module = None
                education.raise_grade(pet, module, steps)
        return paid
