"""The Digivice Burst's Burst Points and Air Signal (2026-12-02).

The owner's readings and recordings (utilities/IC/burst minigame/): the Air
Signal's result (the owner's "blocks") runs 0-15, 0-3 nothing, 4-8 Aura, 9-11 Burst
Evolution 1, 12-14 Burst Evolution 2, 15 the F-Burst (the Full Burst and an
Aura), each result with its own five shots; every Digimon that can Burst
Evolve has 200 BP, and the training gives 0 BP for a 0, 5 for 1, 10 for 8,
40 for 15; a battle's Air Signal spends 10 for an Aura and 20 for any Burst
Evolution, the Full Burst too (2026-12-03). 9.mp4 took MegaSeadramon to Leviamon (Wikimon's Level 1),
12.mp4 to Boltmon (its Level 2). The module's Burst forms are temporary
evolutions of type "Burst" naming the results that give them (`air_signal`);
the first whose range holds the result wins. In battle a prompt comes first:
a wave plays the Air Signal in place of the RPM, A or nothing skips it. A
Burst lasts one battle, a round of a run too; its Aura adds 1 to every hit
that lands (2026-12-03).
"""
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)
IC = os.path.join(ROOT, "modules", "IC")

import pygame  # noqa: E402
import models.game_pet  # noqa: E402,F401  (the game's import order)
from core import runtime_globals  # noqa: E402
from utils import burst_utils, xros_utils  # noqa: E402

LEVIAMON = {"to": "Leviamon", "type": "Burst", "air_signal": [9, 11]}
BOLTMON = {"to": "Boltmon", "type": "Burst", "air_signal": [12, 14]}
FULL = {"to": "Boltmon", "type": "Burst"}


class Pet(SimpleNamespace):
    """A stand-in pet, hashable as a GamePet is (the Aura keeps a set)."""
    __hash__ = object.__hash__


def pet(bp=200, cap=200, temp=(), **fields):
    data = dict(module="IC", name="MegaSeadramon", version=3, stage=5, strength=0, dp=0,
                burst_points=cap, bp=bp, temp_evolve=list(temp))
    data.update(fields)
    return Pet(**data)


def load(name):
    with open(os.path.join(IC, name), encoding="utf-8-sig") as fh:
        return json.load(fh)


def monsters():
    data = load("monster.json")
    return data["monster"] if isinstance(data, dict) else data


def rotations(row):
    row = [int(c) for c in row] if isinstance(row, str) else list(row)
    return [row[k:] + row[:k] for k in range(len(row))]


class Rules(unittest.TestCase):
    def test_the_ranges(self):
        # 15: the owner's F-Burst (2026-12-02: "F-Burst is 15 air signal
        # blocks"), the Full Burst and an Aura; 10 Burst Evolution 1 again
        expected = ["nothing"] * 4 + ["aura"] * 5 + ["burst1"] * 3 + ["burst2"] * 3 + ["fullburst"]
        self.assertEqual([burst_utils.outcome(r) for r in range(16)], expected)
        self.assertEqual(burst_utils.MAX_RESULT, 15)
        self.assertEqual(burst_utils.BURST_LEVELS, {"burst1": 1, "burst2": 2, "fullburst": 3})
        self.assertEqual(set(burst_utils.AURA_OUTCOMES), {"aura", "fullburst"})
        self.assertEqual(burst_utils.outcome(-3), "nothing")
        self.assertEqual(burst_utils.outcome(99), "fullburst")

    def test_the_minigame_rows_are_the_owners_readings(self):
        # 0-14 his readings off the minigame; 15 capture 2927's (the F-Burst)
        readings = ("11111", "31333", "13333", "13333", "32144", "31442", "34124", "44244",
                    "24444", "13333", "13333", "13333", "34412", "21443", "13424", "24444")
        for result, row in enumerate(readings):
            self.assertEqual(burst_utils.pattern(result), [int(c) for c in row], result)

    def test_a_battle_throws_its_row_from_a_round_of_its_own(self):
        import random
        rng = random.Random(4)
        for result in range(16):
            seen = {tuple(burst_utils.battle_row(result, rng)) for _ in range(60)}
            self.assertTrue(seen <= {tuple(r) for r in rotations(burst_utils.pattern(result))}, result)
        self.assertGreater(len({tuple(burst_utils.battle_row(12, rng)) for _ in range(60)}), 1)

    def test_the_captures_send_the_rows(self):
        """IC ledger, 2026-12-02: MegaSeadramon's Burst battles' packet 4 is
        its result's row, from the first or the second round. (Not
        MirageGaogamon's, 2026-12-03: open, IC notes.)"""
        for capture, result, rounds in ((2930, 9, "13333"), (2931, 12, "23441"), (2927, 15, "24444")):
            self.assertIn([int(c) for c in rounds], rotations(burst_utils.pattern(result)), capture)
        # 2747, an Aura (MegaSeadramon 13, Water): a 7 or an 8
        self.assertTrue(any([4, 2, 4, 4, 4] in rotations(burst_utils.pattern(r)) for r in (7, 8)))

    def test_the_training_bp_are_the_owners_readings(self):
        """2026-12-02: 0, 1 and 8; 2026-12-06 (the BP screen before and
        after): 6, 9, 11, 14 and the F-Burst's 15 (65 -> 115)."""
        for result, bp in ((0, 0), (1, 5), (8, 10), (6, 5), (9, 15), (11, 15), (14, 20), (15, 50)):
            self.assertEqual(burst_utils.award(result), bp, result)
        awards = [burst_utils.award(r) for r in range(16)]
        self.assertEqual(awards, sorted(awards), "a better result never gives less")

    def test_the_battle_costs_are_the_owners_readings(self):
        """2026-12-03: an Aura spent 10 BP (capture 2937, a 6); a Burst
        Evolution 20, the Full Burst the same; nothing ASSUMED free."""
        self.assertEqual([burst_utils.cost(r) for r in range(16)],
                         [0] * 4 + [10] * 5 + [20] * 7)

    def test_the_purse_caps_the_result(self):
        p = pet(bp=10)
        self.assertEqual(burst_utils.max_points(p), 8)
        self.assertTrue(burst_utils.can_play(p))
        self.assertEqual(burst_utils.spend(p, 8), 10)
        self.assertEqual(p.bp, 0)
        self.assertFalse(burst_utils.can_play(p))
        self.assertEqual(burst_utils.max_points(pet(bp=40)), 15)
        self.assertEqual(burst_utils.max_points(pet(bp=20)), 15, "the Full Burst costs a Burst's 20")
        self.assertEqual(burst_utils.max_points(pet(bp=19)), 8)
        self.assertFalse(burst_utils.can_play(pet(bp=4)))
        self.assertFalse(burst_utils.can_play(pet(bp=9)), "under an Aura's 10 it could only score nothing")

    def test_training_earns_within_the_maximum(self):
        p = pet(bp=190)
        self.assertEqual(burst_utils.earn(p, 12), 10, "20 earned, 10 of them fit")
        self.assertEqual(p.bp, 200)
        self.assertEqual(burst_utils.earn(p, 12), 0)
        p = pet(bp=100)
        self.assertEqual(burst_utils.earn(p, 15), 50)
        self.assertEqual(burst_utils.earn(p, 0), 0)

    def test_no_bp_no_air_signal(self):
        p = pet(bp=0, cap=0)
        self.assertFalse(burst_utils.has_bp(p))
        self.assertFalse(burst_utils.can_play(p))

    def test_an_evolution_keeps_the_bp_and_fills_a_new_purse(self):
        self.assertEqual(burst_utils.carry_over(0, None, 200), 200)      # Botamon -> Koromon
        self.assertEqual(burst_utils.carry_over(0, 0, 200), 200)
        self.assertEqual(burst_utils.carry_over(200, 150, 200), 150)
        self.assertEqual(burst_utils.carry_over(200, 150, 0), 0)          # to a form without BP

    def test_a_form_reads_its_pets_bp(self):
        real = pet(bp=120)
        self.assertEqual(burst_utils.bp(SimpleNamespace(pet=real)), 120)


class Picking(unittest.TestCase):
    def test_burst_forms_are_not_in_the_chooser(self):
        p = pet(temp=[LEVIAMON, BOLTMON, {"to": "Other", "type": "Mode Change"}])
        self.assertEqual([e["to"] for e in xros_utils.get_available_temp_evolutions(p)], ["Other"])

    def test_the_result_picks_the_first_range_holding_it(self):
        p = pet(temp=[LEVIAMON, BOLTMON, FULL])
        self.assertIsNone(xros_utils.burst_evolution_for(p, 8))
        self.assertEqual(xros_utils.burst_evolution_for(p, 9)["to"], "Leviamon")
        self.assertEqual(xros_utils.burst_evolution_for(p, 11)["to"], "Leviamon")
        self.assertIs(xros_utils.burst_evolution_for(p, 12), BOLTMON)
        self.assertIs(xros_utils.burst_evolution_for(p, 14), BOLTMON)

    def test_an_entry_without_a_range_is_never_given(self):
        self.assertIsNone(xros_utils.burst_evolution_for(pet(temp=[FULL]), 14))

    def test_its_other_requirements_still_hold(self):
        gated = dict(LEVIAMON, unlock="locked")
        with patch.object(xros_utils, "is_unlocked", lambda *a: False):
            self.assertIsNone(xros_utils.burst_evolution_for(pet(temp=[gated]), 9))


class ModuleData(unittest.TestCase):
    def setUp(self):
        self.v3 = {m["name"]: m for m in monsters() if m.get("version") == 3}

    def test_every_form_that_can_burst_has_200_bp(self):
        for name, m in self.v3.items():
            bursts = [e for e in m.get("temporary-evolution") or [] if e.get("type") == "Burst"]
            self.assertEqual(m.get("burst_points", 0), 200 if bursts else 0, name)
        self.assertEqual(self.v3["Botamon"].get("burst_points", 0), 0)

    def test_the_entries_are_burst_with_their_ranges(self):
        for name, m in self.v3.items():
            entries = m.get("temporary-evolution") or []
            for e in entries:
                self.assertEqual(e["type"], "Burst", name)
                self.assertNotIn("unlock", e, name)
                self.assertIn(e["to"], self.v3, name)
            if not entries:
                continue
            ranges = [e.get("air_signal") for e in entries]
            if m["stage"] >= 6:
                self.assertEqual(ranges, [[9, 15]], name)
            else:
                # the Full Burst first: the first range holding a result wins
                self.assertEqual(ranges, [[15, 15], [9, 11], [12, 14]], name)

    def test_the_captures(self):
        mega = pet(temp=self.v3["MegaSeadramon"]["temporary-evolution"])
        for result in (9, 10, 11):
            self.assertEqual(xros_utils.burst_evolution_for(mega, result)["to"], "Leviamon", result)
        self.assertEqual(xros_utils.burst_evolution_for(mega, 12)["to"], "Boltmon")
        # The owner's F-Burst, 15 blocks: "evolves to the level 2 burst evo"
        full = xros_utils.burst_evolution_for(mega, 15)
        self.assertEqual((full["to"], full["air_signal"]), ("Boltmon", [15, 15]))
        # The forms' own DigiROMs: 2930 Leviamon 22, Dark; 2927 and 2931 Boltmon 17, Dark
        for name, power in (("Leviamon", 220), ("Boltmon", 170)):
            self.assertEqual((self.v3[name]["power"], self.v3[name]["digisoul"]), (power, "Dark"), name)

    def test_module_shows_bp_and_has_no_gate(self):
        module = load("module.json")
        stats = [s.strip() for s in module["visible_stats"].split(",")]
        self.assertIn("Burst Points", stats)
        self.assertFalse([u for u in module.get("unlocks") or [] if u.get("name") == "air_signal"])


class Status(unittest.TestCase):
    def rows(self, p, stats):
        from ui import status_fields
        module = SimpleNamespace(care_fixed_4_hearts=True, strength_max=0, use_condition_hearts=False,
                                 load_event_extras=lambda: {})
        p.hunger, p.stomach, p.strength, p.effort, p.dp, p.energy = 4, 4, 0, 0, 0, 0
        return {r["key"]: r for r in status_fields._care(p, module, stats)}

    def test_the_row_shows_only_with_bp(self):
        shown = self.rows(pet(bp=190), ["Burst Points"])
        self.assertEqual(shown["bp"]["text"], "190/200")
        self.assertNotIn("bp", self.rows(pet(bp=0, cap=0), ["Burst Points"]))      # an iC Digimon
        self.assertNotIn("bp", self.rows(pet(bp=190), ["Power"]))                  # not a visible stat

    def test_it_heads_the_third_column(self):
        """Owner, 2026-12-02: "put burst points on column 3"."""
        from ui import status_fields
        self.assertNotIn("bp", status_fields.FIGHT)
        self.assertEqual(status_fields.REST[0], "bp")

    def test_the_meter_lights_a_tenth_a_segment(self):
        from ui.components import status_board
        P = {"title": (255, 200, 0), "background": (10, 10, 10), "panel": (60, 60, 60),
             "text": (200, 200, 200), "soft": (220, 220, 220)}
        meter = status_board.bp_meter(190, 200, 70, P)
        self.assertEqual(meter.get_width(), 70)
        lit = [meter.get_at((x, 4))[:3] == (255, 200, 0) for x in range(70)]
        self.assertTrue(any(lit))
        # nine of ten: the last segment's place is dark
        self.assertFalse(lit[64])
        pygame.font.init()
        canvas = pygame.Surface((80, 30))
        row = {"key": "bp", "kind": "bp", "text": "190/200", "value": 190, "hi": 200}
        status_board.StatusBoard._draw_cell(SimpleNamespace(), canvas, row, 2, 2, 73, 22, P)


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now


class MinigameCase(unittest.TestCase):
    """The minigame on a fake clock."""

    def setUp(self):
        for target, value in (("game_console", SimpleNamespace(log=lambda *_: None)),
                              ("game_sound", SimpleNamespace(play=Mock(), stop=lambda *_: None)),
                              ("SCREEN_WIDTH", 240), ("SCREEN_HEIGHT", 240)):
            p = patch.object(runtime_globals, target, value, create=True)
            p.start()
            self.addCleanup(p.stop)
        self.clock = Clock()
        p = patch("pygame.time.get_ticks", self.clock)
        p.start()
        self.addCleanup(p.stop)
        self.ui = SimpleNamespace(ui_scale=1, ui_offset_x=0, ui_offset_y=0)

    def game(self, **kw):
        from ui.minigames.air_signal import AirSignal
        g = AirSignal(self.ui, own_ready=False, **kw)
        g.start()
        return g

    def press(self, g, at, kind="A"):
        self.clock.now = at
        return g.handle_event((kind, None))

    def over_middle(self, g):
        """The first time (ms) a pillar with points left covers the middle."""
        for t in range(0, 20000, 10):
            self.clock.now = t
            if g.would_score():
                return t
        self.fail("no pillar reached the middle")


class Minigame(MinigameCase):
    def test_the_stream_is_the_devices(self):
        from ui.minigames import air_signal as a
        widths = [s.w for s in a.stream()]
        self.assertEqual(widths, [w for w, _gap in a.STREAM])
        self.assertEqual(sum(w + gap for w, gap in a.STREAM), 74, "12.mp4: about 74 dots")
        self.assertEqual(sum(a.per_shadow(w) for w in widths), 13, "the 14th needs the free waving")

    def test_the_pillars_move_right_a_dot_at_a_time(self):
        from ui.minigames.air_signal import SPEED
        g = self.game()
        first = g.shadows[0].cols(g.shift())
        self.clock.now = int(1000 / SPEED) + 1
        self.assertEqual(g.shadows[0].cols(g.shift()), (first[0] + 1, first[1] + 1))

    def test_the_meter_fills_from_the_middle_out_right_first(self):
        from ui.minigames.air_signal import MIDDLE_COLS, bar_column
        self.assertEqual(bar_column(0), (MIDDLE_COLS[0], 2, 2), "the centre, lit from the start")
        cols = [bar_column(k)[0] for k in range(1, 15)]
        self.assertEqual(cols[:4], [18, 13, 20, 11], "right, left, right, left")
        self.assertEqual(sorted(cols), sorted(set(cols)), "one bar a point")
        self.assertTrue(all(0 <= c < 32 for c in cols))
        self.assertEqual([bar_column(k)[2] for k in (1, 13, 14)], [2, 6, 6], "tall at the ends")

    def test_a_pillar_scores_its_share_and_no_more(self):
        from ui.minigames.air_signal import MIN_GAP_MS, per_shadow
        g = self.game()
        t = self.over_middle(g)
        shadow = g.at_middle()
        self.press(g, t)
        self.press(g, t + MIN_GAP_MS - 50)       # too soon: not counted, not a miss
        self.assertEqual(g.get_result(), 1)
        for k in range(1, 6):
            self.press(g, t + k * (MIN_GAP_MS + 10))
        self.assertIs(g.at_middle(), shadow, "still the same pillar")
        self.assertEqual(g.get_result(), per_shadow(shadow.w))

    def test_a_wave_in_the_light_shows_the_bar_and_holds_the_hand(self):
        from ui.minigames.air_signal import MISS_LOCK_MS
        g = self.game()
        self.press(g, 10)                         # before the first pillar
        self.assertEqual(g.get_result(), 0)
        self.assertEqual(g.marks.current(10), "miss")
        t = self.over_middle(g)
        if t < 10 + MISS_LOCK_MS:
            self.press(g, t)
            self.assertEqual(g.get_result(), 0, "the hand is still in the way")
        self.press(g, max(t, 10 + MISS_LOCK_MS + 10))
        self.assertEqual(g.get_result(), 1)
        self.assertEqual(g.marks.current(self.clock.now), "ok")

    def test_every_wave_counts_the_same(self):
        for kind in ("A", "Y", "LCLICK", "SHAKE", "WAVE"):
            g = self.game()
            t = self.over_middle(g)
            self.press(g, t, kind)
            self.assertEqual(g.get_result(), 1, kind)

    def test_the_answers_hold_their_time(self):
        from ui.minigames.air_signal import MARK_HOLD_MS, MARK_MS, Marks
        m = Marks()
        m.add("ok", 0)
        m.add("miss", 50)                          # too soon to replace it
        self.assertEqual(m.current(100), "ok")
        self.assertEqual(m.current(MARK_HOLD_MS), "miss")
        self.assertIsNone(m.current(MARK_HOLD_MS + MARK_MS + 10))
        m.add("ok", MARK_HOLD_MS + MARK_MS + 20)   # the blank holds too
        self.assertIsNone(m.current(MARK_HOLD_MS + MARK_MS + 20))
        self.assertEqual(m.current(2 * MARK_HOLD_MS + MARK_MS), "ok")

    def play(self, g, until=None):
        """Wave whenever a wave would score, to *until* points."""
        for t in range(0, 30000, 10):
            self.clock.now = t
            g.update()
            if g.is_time_up():
                return t
            if g.would_score() and (until is None or g.get_result() < until):
                g.handle_event(("A", None))
        self.fail("it never ended")

    def test_a_perfect_play_reaches_the_f_burst_in_the_free_waving(self):
        g = self.game()
        self.play(g)
        self.assertEqual(g.get_result(), 15)
        self.assertEqual(g.outcome(), "fullburst")

    def test_under_8_there_is_no_free_waving(self):
        from ui.minigames.air_signal import SETTLE_MS
        g = self.game()
        end = self.play(g, until=7)
        self.assertEqual(g.get_result(), 7)
        self.assertAlmostEqual(end, g.stream_ms() + SETTLE_MS, delta=10)

    def test_at_8_the_hand_waves_freely_a_moment(self):
        from ui.minigames.air_signal import SETTLE_MS, TAIL_MS
        g = self.game()
        end = self.play(g, until=8)
        self.assertAlmostEqual(end, g.stream_ms() + TAIL_MS + SETTLE_MS, delta=10)

    def test_the_purse_ends_the_play(self):
        from ui.minigames.air_signal import SETTLE_MS
        g = self.game(limit=1)
        t = self.over_middle(g)
        self.press(g, t)
        self.assertFalse(g.is_counting())
        self.press(g, t + 400)
        self.assertEqual(g.get_result(), 1)
        self.clock.now = t + SETTLE_MS
        self.assertTrue(g.is_time_up())

    def test_b_skips_outside_training(self):
        g = self.game()
        t = self.over_middle(g)
        self.press(g, t)
        self.press(g, t + 10, "B")
        self.assertTrue(g.skipped)
        self.assertTrue(g.is_time_up())
        self.assertEqual(g.get_result(), 0, "a skip scores nothing")
        g = self.game()
        g.in_training = True
        self.press(g, 10, "B")
        self.assertFalse(g.skipped, "training's B is its own EXIT")

    def test_the_skip_button_takes_a_click(self):
        surface = pygame.Surface((240, 240))
        g = self.game()
        g.draw(surface)
        self.assertIsNotNone(g._skip_rect)
        self.clock.now = 10
        g.handle_event(("LCLICK", {"pos": g._skip_rect.center}))
        self.assertTrue(g.skipped)

    def test_its_shapes_are_solid(self):
        """The device's dots drawn solid, no gap between them (owner,
        2026-12-02: "youre using checkered sprites, we dont use sprites like
        that"): the dark band is one colour, a pillar is one colour."""
        from ui.minigames import air_signal as a
        band = a.band_picture(0, 1)
        top_row = [tuple(band.get_at((x, y)))[:3] for x in range(240) for y in range(0, 7)]
        self.assertEqual(set(top_row), {a.DOT_ON}, "the band's top row: solid")
        field = a.field_picture(a.DOT_ON, 1)
        colors = {tuple(field.get_at((x, y)))[:3] for x in range(0, 60) for y in range(field.get_height())}
        self.assertEqual(colors, {a.DOT_ON}, "a pillar: solid")

    def test_it_draws_in_every_phase(self):
        surface = pygame.Surface((240, 240))
        g = AirSignal_with_ready(self)
        self.clock.now = 100
        g.draw(surface)                           # READY
        g = self.game()
        g.draw(surface)
        for k in range(16):
            g.result = k                          # every meter, 8 inverted, 15 the F-Burst's
            g.draw(surface)
        g.result = 9
        self.clock.now = g.play_end_ms() + 1000
        g.update()
        g.draw(surface)
        self.assertEqual(g.outcome(), "burst1")


class Prompt(MinigameCase):
    """A battle's prompt (owner, 2026-12-02): a block plays the Air Signal;
    A, or nothing at all, skips it."""

    def prompted(self):
        from ui.minigames.air_signal import AirSignal
        self.clock.now = 0
        g = AirSignal(self.ui, prompt=True)
        g.start()
        return g

    def test_it_waits_and_nothing_counts(self):
        g = self.prompted()
        self.assertTrue(g.prompting)
        for t in (0, 500, 2900):
            self.clock.now = t
            g.update()
            self.assertFalse(g.is_counting() or g.is_ready() or g.is_settling() or g.is_time_up(), t)

    def test_nothing_done_skips(self):
        from ui.minigames.air_signal import PROMPT_MS
        g = self.prompted()
        self.clock.now = PROMPT_MS - 10
        g.update()
        self.assertFalse(g.skipped)
        self.clock.now = PROMPT_MS
        g.update()
        self.assertTrue(g.skipped and g.is_time_up())
        self.assertEqual(g.get_result(), 0)

    def test_a_skips(self):
        g = self.prompted()
        self.press(g, 400, "A")
        self.assertTrue(g.skipped and g.is_time_up())

    def test_the_skip_button_skips(self):
        surface = pygame.Surface((240, 240))
        g = self.prompted()
        g.draw(surface)
        self.clock.now = 10
        g.handle_event(("LCLICK", {"pos": g._skip_rect.center}))
        self.assertTrue(g.skipped)

    def test_a_block_starts_the_play(self):
        from ui.minigames.air_signal import PROMPT_MS, READY_MS
        for kind in ("Y", "SHAKE", "WAVE", "LCLICK"):
            g = self.prompted()
            self.press(g, 1000, kind)
            self.assertFalse(g.prompting or g.skipped, kind)
            self.assertTrue(g.is_ready(), "its READY first")
            self.clock.now = 1000 + PROMPT_MS          # the prompt's wait no longer runs
            g.update()
            self.assertFalse(g.skipped)
            self.clock.now = 1000 + READY_MS
            self.assertFalse(g.is_ready())
        t = self.over_middle(g)
        self.press(g, t)
        self.assertEqual(g.get_result(), 1, "then A waves")

    def test_it_draws(self):
        from ui.minigames.air_signal import PROMPT_MS
        surface = pygame.Surface((240, 240))
        g = self.prompted()
        for t in (0, PROMPT_MS // 2, PROMPT_MS - 1):
            self.clock.now = t
            g.draw(surface)


def AirSignal_with_ready(case):
    from ui.minigames.air_signal import AirSignal
    g = AirSignal(case.ui, own_ready=True)
    g.start()
    return g


class Battle(unittest.TestCase):
    """BattleEncounter._finish_air_signal on a stand-in encounter."""

    def setUp(self):
        for target, value in (("game_console", SimpleNamespace(log=lambda *_: None)),):
            p = patch.object(runtime_globals, target, value)
            p.start()
            self.addCleanup(p.stop)

    def finish(self, result, *pets, skipped=False, minigame="RPM", team=None):
        from battle.battle_encounter import BattleEncounter
        encounter = SimpleNamespace(
            air_signal=SimpleNamespace(get_result=lambda: result, skipped=skipped),
            air_signal_pets=list(pets), air_signal_rows={}, aura_pets=set(), _xros_area=lambda p: 0,
            _play_forms=Mock(), _after_burst=Mock(), _minigame=lambda: minigame,
            battle_player=SimpleNamespace(team1=list(team if team is not None else pets)))
        BattleEncounter._finish_air_signal(encounter)
        return encounter

    def test_a_burst_plays_its_form_and_spends_the_bp(self):
        p = pet(temp=[LEVIAMON, BOLTMON, FULL])
        e = self.finish(12, p)
        e._play_forms.assert_called_once_with([(p, dict(BOLTMON, burst_level=2))], after=e._after_burst)
        self.assertEqual(p.bp, 180)
        self.assertFalse(e.aura_pets)

    def test_an_f_burst_gives_its_form_and_an_aura(self):
        full = dict(FULL, air_signal=[15, 15])
        p = pet(temp=[full, LEVIAMON, BOLTMON])
        e = self.finish(15, p)
        e._play_forms.assert_called_once_with([(p, dict(full, burst_level=3))], after=e._after_burst)
        self.assertIn(p, e.aura_pets, "the F-Burst wraps its form in an Aura")
        self.assertEqual(p.bp, 180, "the Full Burst costs a Burst's 20")

    def test_a_short_purse_gives_an_aura_instead(self):
        p = pet(bp=10, temp=[LEVIAMON, BOLTMON])
        e = self.finish(12, p)
        e._play_forms.assert_not_called()
        e._after_burst.assert_called_once_with()
        self.assertIn(p, e.aura_pets)
        self.assertEqual(p.bp, 0)
        self.assertIn(e.air_signal_rows[p], rotations(burst_utils.pattern(8)), "the row it paid for")

    def test_nothing_goes_on_to_the_chooser(self):
        p = pet(temp=[LEVIAMON])
        e = self.finish(2, p)
        e._after_burst.assert_called_once_with()
        self.assertFalse(e.aura_pets)
        self.assertEqual(p.bp, 200, "nothing costs nothing (ASSUMED)")

    def test_played_it_is_the_charge(self):
        """Every pet throws the row of its result; one without BP the
        result's (it charged with the same hand)."""
        p, partner = pet(temp=[LEVIAMON, BOLTMON]), pet(name="Agumon", stage=3, bp=0, cap=0)
        e = self.finish(12, p, team=[p, partner])
        self.assertEqual(set(e.air_signal_rows), {p, partner})
        for who in (p, partner):
            self.assertIn(e.air_signal_rows[who], rotations("34412"))

    def test_skipped_nothing_is_spent_and_the_battle_charges(self):
        p = pet(temp=[LEVIAMON, BOLTMON])
        e = self.finish(0, p, skipped=True)
        e._after_burst.assert_called_once_with()
        e._play_forms.assert_not_called()
        self.assertEqual((p.bp, e.air_signal_rows, e.aura_pets), (200, {}, set()))

    def test_another_lines_battle_keeps_its_own_charge(self):
        p = pet(temp=[LEVIAMON, BOLTMON])
        e = self.finish(12, p, minigame="Count Match Color")
        self.assertEqual(e.air_signal_rows, {})
        e._play_forms.assert_called_once()

    def test_an_aura_adds_to_every_landing_hit(self):
        """The Air Signal's Aura: an Attack +1 weapon's packet 3, so its
        Attack (2026-12-03); not in PvP, and the 10X/20X item adds none."""
        from battle.battle_encounter import BattleEncounter
        p, other = pet(), pet(name="Agumon")
        form = SimpleNamespace(pet=p)
        e = SimpleNamespace(pvp_mode=False, aura_pets={p})
        self.assertEqual(BattleEncounter._aura_attack(e, p), burst_utils.AURA_ATTACK)
        self.assertEqual(BattleEncounter._aura_attack(e, form), 1, "its Burst form fights in it")
        self.assertEqual(BattleEncounter._aura_attack(e, other), 0)
        e.pvp_mode = True
        self.assertEqual(BattleEncounter._aura_attack(e, p), 0)

    def test_a_burst_ends_with_its_battle(self):
        """A run's round won: the Burst forms and the Aura end, any other
        temporary evolution stays, and the next round offers the Air Signal
        again (owner, 2026-12-03: "burst dont carry for the next battle")."""
        from battle.battle_encounter import BattleEncounter
        burster, xrosser = pet(), pet(name="Shoutmon")
        burst_form = SimpleNamespace(pet=burster, evo={"type": "Burst"}, release=Mock())
        xros_form = SimpleNamespace(pet=xrosser, evo={"type": "DigiXros"}, release=Mock())
        e = SimpleNamespace(aura_pets={burster}, air_signal_prompted=True,
                            xros_forms={burster: burst_form, xrosser: xros_form},
                            battle_player=SimpleNamespace(team1=[burst_form, xros_form]))
        self.assertEqual(BattleEncounter._end_burst(e), [burster])
        burst_form.release.assert_called_once_with()
        xros_form.release.assert_not_called()
        self.assertEqual(e.xros_forms, {xrosser: xros_form})
        self.assertEqual(e.battle_player.team1, [burster, xros_form])
        self.assertEqual((e.aura_pets, e.air_signal_prompted), (set(), False))

    def test_after_it_the_fight_starts_without_ready(self):
        from battle.battle_encounter import BattleEncounter
        e = SimpleNamespace(air_signal_rows={"pet": [1, 3, 3, 3, 3]}, reset_minigames=Mock(),
                            _start_battle_phase=Mock())
        BattleEncounter._enter_alert_phase(e)
        e._start_battle_phase.assert_called_once()
        e.reset_minigames.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
