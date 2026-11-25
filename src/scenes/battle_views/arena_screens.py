"""
The ARENA's screens (UI rework 3.0, 2026-11-17), opened from the Battle
scene's ARENA tab, as the owner approved them from the mockups (A1-A6), in
place of the Connect scene's arena sub-views (their server calls kept):

    arena_match    BATTLE: searching, the opponent found, then straight into
                   the replay of the battle the server fought; nothing hints
                   at the result before it plays (owner, 2026-11-17: "we do
                   not want the player to know the result of the battle
                   before it plays"; it shows when the battle ends)
    arena_team     the season's team: its places, the season's filter, the
                   party picking, REGISTER (locked unless the team is the
                   season's size: owner, 2026-11-17, "lock teams with a
                   different number of expected characters"; twice, as it
                   locks them in the freezer); a registered team shown as it
                   stands
    arena_ranks    the season's table: the prizes, a row a team (W-L-D: the
                   owner wants them in RANKS and HISTORY), the focused team's
                   Digimon under it
    arena_history  the team's attacks and defences, W/L/D and the points;
                   A watches one (its replay comes back here)
    arena_rules    the season's dates, battle settings, prizes and who may
                   join
    arena_results  a finished season: rank, record, the coins; CLAIM

Each reads the tab's ArenaData (arena_data), and BACK returns to the ARENA
tab. Server calls run on worker threads; what they bring is taken on the
main thread (tick).
"""
import math
import threading

import pygame

from core import game_globals, runtime_globals
from models.animation import PetFrame
from scenes.battle_views.arena_data import ArenaData
from scenes.battle_views.link_common import (BLUE, GREEN, GRID, GRID_TALL, RED, Card, FramedScreen, PickStrip,
                                             arrows, fit, glyph, gold_plate, idle_frame, pet_art, plain_plate, radar,
                                             swords, wrap)
from services.omninet_service import omninet_service
from ui.battle_kit import (GOLD, WHITE, clip as _clip, fonts as _fonts, mix as _mix, picture as _picture,
                           plate_colors as _plate_colors, text as _text, title as _title)
from ui import pixel_art

MEDALS = {1: (255, 214, 92), 2: (210, 214, 226), 3: (220, 150, 90)}
_names_art = {}


def name_art(name, size=32, flip=False):
    """A Digimon called *name* in the first installed module that has it, at
    *size* (whole), or None (the ranks and history name the Digimon only)."""
    key = (name, size, flip)
    if key in _names_art:
        return _names_art[key]
    art = None
    from utils.sprite_utils import load_pet_sprites
    for module in list(runtime_globals.game_modules.values()):
        try:
            if not module.find_monster(name):
                continue
            sprites = load_pet_sprites(name, module.folder_path, getattr(module, "name_format", "$_dmc"), size=None,
                                       scale=1, primary_sprite_format=getattr(module, "primary_sprite_format", "Color"),
                                       secondary_sprite_format=getattr(module, "secondary_sprite_format", "HD"),
                                       pixel_perfect=True)
        except Exception:
            continue
        frame = sprites.get(0) if sprites else None
        if frame is None:
            continue
        art = pixel_art.native_pixels(frame)
        w, h = art.get_size()
        art = (pygame.transform.scale(art, (w * size // h, size)) if size % h == 0
               else pygame.transform.smoothscale(art.convert_alpha(), (max(1, w * size // h), size)))
        if flip:
            art = pygame.transform.flip(art, True, False)
        break
    _names_art[key] = art
    return art


def medal(s, center, rank, palette):
    color = MEDALS.get(rank)
    if color is None:
        text = _text(str(rank), palette["text"])
        s.blit(text, (center[0] - text.get_width() // 2, center[1] - text.get_height() // 2))
        return
    pygame.draw.circle(s, _mix(color, (0, 0, 0), 0.45), center, 7)
    pygame.draw.circle(s, color, center, 6)
    text = _text(str(rank), (24, 10, 18))
    s.blit(text, (center[0] - text.get_width() // 2 + 1, center[1] - text.get_height() // 2))


def season_name(season):
    from scenes.connect_views.arena_rules_view import _format_season_name
    return _format_season_name(season or {}) if season else "NO SEASON"


class ArenaScreen(FramedScreen):
    TITLE = "ARENA"
    TAB = "arena"

    def data(self):
        return ArenaData.peek() or ArenaData.get(refresh=False)

    def panel(self, size, fill=None, line=None, cut=5):
        key = ("panel", size, fill, line, cut)
        if key not in self._cache:
            colors = _plate_colors(self.palette, line=line,
                                   fill=fill or _mix(self.palette["panel_shadow"], (0, 0, 0), 0.2))
            self._cache[key] = pixel_art.bevel_shape(size[0], size[1], colors, left="point", right="point", cut=cut)
        return self._cache[key]

    def button_card(self, key, word, size, description, gold=False, off=None, icon=None, armed=False):
        """A button tile: a word (an icon before it), on a gold plate for
        the way on."""
        w, h = size

        def paint(lit, arrow=-1):
            def draw(s):
                x = w // 2
                ink = ((130, 120, 125) if off else (RED if armed else (GOLD if (lit and gold) else
                                                                     (self.palette["highlight"] if lit
                                                                      else self.palette["text"]))))
                if icon is not None:
                    art = pixel_art.tint(icon, (110, 110, 110)) if off else icon
                    s.blit(art, (22 - art.get_width() // 2, h // 2 - art.get_height() // 2))
                if gold:
                    _title(s, word, (42 if icon is not None else 12, h // 2 - 9), ink)
                    arrows(s, w - 26, h // 2, lit, self.palette, arrow, off=bool(off))
                else:
                    text = _text(word, ink)
                    s.blit(text, (x - text.get_width() // 2, h // 2 - text.get_height() // 2))
            return _picture(size, draw)
        frames = [paint(True, k % 4 if k % 4 < 3 else -1) for k in range(4)] if (gold and not off) else []
        card = Card(key, word, paint(False), paint(True), off or description,
                    plate=gold_plate(self.palette, disabled=bool(off), armed=armed) if gold else None,
                    frames=frames, frame_ms=110, art_box=True)
        card.refusal = off
        return card

    def back_to_tab(self):
        self.change_view("main_menu", tab="arena")


# ---------------------------------------------------------------- A1 MATCH
class MatchView(ArenaScreen):
    """BATTLE: the server finds an opponent and fights; the replay plays at
    once. A battle found after CANCEL still counts and is told on the tab."""

    TITLE = "ARENA"
    STAGE = pygame.Rect(0, 0, 232, 150)
    GO = pygame.Rect(0, 154, 232, 40)
    #: (ms) the search shown at least this long; the opponent this long
    SEARCH_MS, FOUND_MS, FADE_MS = 1200, 1700, 500

    def setup(self, **_ignored):
        self.GRID_RECT = GRID_TALL
        data = self.data()
        team = (data.team if data else None) or {}
        self.team_id = team.get("id")
        self.mine = list(data.sprites) if data else []
        self.phase = "search"
        self.message = ""
        self.result = None
        self.since = None
        self.battle = None
        self.notice = None
        self.theirs = []
        self.nickname = ""
        self.left = False
        if not self.team_id:
            self.phase, self.message = "failed", "No team this season"
            return

        def worker():
            try:
                self.result = omninet_service.find_battle(self.team_id)
            except Exception as exc:  # pylint: disable=broad-except
                self.result = (False, str(exc))
        threading.Thread(target=worker, daemon=True).start()

    def screen_text(self):
        return "Finding an opponent..."

    def layout(self):
        return [("go", self.GO)]

    def card(self, key, size):
        if self.phase == "search":
            return self.button_card("go", "CANCEL", size, "Leave: a battle found still counts")
        if self.phase == "failed":
            return self.button_card("go", "BACK", size, self.message or "No battle")
        def draw(s):
            text = _text("THE BATTLE STARTS", self.palette["line"])
            s.blit(text, (size[0] // 2 - text.get_width() // 2, size[1] // 2 - text.get_height() // 2))
        card = Card("go", "", _picture(size, draw), None, "The battle plays; its result shows at its end",
                    plate=plain_plate(self.palette, fill=_mix(self.palette["panel_shadow"], (0, 0, 0), 0.3)),
                    art_box=True)
        card.refusal = "The battle is starting"
        return card

    def act(self, key):
        if self.phase in ("search", "failed"):
            runtime_globals.game_sound.play("cancel")
            self.left = True
            self.back_to_tab()

    def on_back(self):
        if self.phase in ("found", "plays"):
            return True                        # the replay is on its way
        self.left = True
        self.back_to_tab()
        return True

    def tick(self, ms):
        if self.since is None:
            self.since = ms
        if self.phase == "search" and self.result is not None and ms - self.since >= self.SEARCH_MS:
            ok, data = self.result
            if ok and isinstance(data, dict) and data.get("battle_found"):
                from scenes.connect_views.arena_view import battle_notice
                self.battle = data.get("battle") or {}
                self.notice = battle_notice(self.battle, self.team_id)
                self._read_opponent()
                self.phase, self.since = "found", ms
                runtime_globals.game_sound.play("menu")
            else:
                message = data.get("message") if isinstance(data, dict) else str(data)
                runtime_globals.game_sound.play("cancel")
                self.phase, self.message = "failed", message or "No opponent found"
            self.refresh("go")
            self.scene.set_description(self.message if self.phase == "failed" else
                                       "The battle plays; its result shows at its end")
        elif self.phase == "found" and ms - self.since >= self.FOUND_MS + self.FADE_MS:
            self.phase = "plays"
            self._play()

    def _read_opponent(self):
        from battle.arena import replay as arena_replay
        from utils.arena_replay import _local_pet
        attacker = str(self.battle.get("team1_id")) == str(self.team_id)
        try:
            _mine, theirs, _result, _a, _b = arena_replay.viewer_side(self.battle.get("battle_log"), attacker)
        except Exception:  # pylint: disable=broad-except
            theirs = (self.battle.get("battle_log") or {}).get("defender" if attacker else "attacker") or {}
        self.nickname = theirs.get("nickname") or "A RIVAL"
        pets = []
        for entry in theirs.get("pets") or []:
            try:
                pets.append(_local_pet(entry))
            except Exception:  # pylint: disable=broad-except
                pets.append(entry.get("name"))
        self.theirs = pets

    def _play(self):
        """The replay of the battle just fought; the tab tells the result
        when it is over."""
        from utils.arena_replay import start_replay
        runtime_globals.arena_notice = self.notice
        problem = start_replay(self.battle, self.team_id, return_view="main_menu", return_kwargs={"tab": "arena"},
                               return_scene="battle")
        if problem:
            # The battle counted; only its playback is unavailable.
            runtime_globals.arena_notice = None
            text = (self.notice or {}).get("text", "")
            self.phase, self.message = "failed", f"{text} ({problem})"
            self.refresh("go")
            self.scene.set_description(self.message)

    def cleanup(self):
        for pet in self.theirs:
            if pet is not None and not isinstance(pet, str):
                runtime_globals.pet_sprites.pop(pet, None)
        super().cleanup()

    # ------------------------------------------------------------ drawing
    def moving(self, ms):
        return True

    def decor(self, canvas, x, ms):
        palette = self.palette
        r = self.STAGE.move(x, 0)
        canvas.blit(self.panel(r.size, fill=_mix(palette["panel_shadow"], (10, 8, 30), 0.5), cut=6), r)
        if self.phase == "search" or (self.phase == "failed" and self.battle is None):
            center = (r.centerx, r.y + 64)
            if self.phase == "search":
                radar(canvas, center, ms / 1000, (140, 180, 255), _mix(palette["panel_shadow"], (10, 8, 30), 0.5),
                      reach=44, period=1.5)
            lens = glyph("lens", WHITE)
            canvas.blit(lens, (center[0] - 8, center[1] - 8))
            if self.phase == "search":
                text = _text("Finding an opponent" + "." * ((ms // 400) % 4), palette["text"])
                canvas.blit(text, (r.centerx - text.get_width() // 2, r.bottom - 28))
            else:
                for i, line in enumerate(wrap(self.message, r.w - 20)[:3]):
                    text = _text(line, palette["text"])
                    canvas.blit(text, (r.centerx - text.get_width() // 2, r.bottom - 44 + i * 12))
            return
        age = ms - (self.since or ms)
        k = min(1.0, age / 400)
        k = 1 - (1 - k) ** 3
        word = "OPPONENT FOUND" if self.phase == "found" and age < self.FOUND_MS else "FIGHT!"
        title = _text(word, GOLD, True)
        _title(canvas, word, (r.centerx - title.get_width() // 2, r.y + 6), GOLD)
        card = pygame.Rect(r.x + 10, r.y + 26, r.w - 20, 54).move(int(80 * (1 - k)), 0)
        canvas.blit(self.panel(card.size, fill=palette["panel_shadow"], line=GOLD), card)
        name, big = fit(self.nickname.upper(), 110, big=True)
        _title(canvas, name, (card.x + 8, card.y + 6), palette["highlight"], big=big)
        for j, pet in enumerate(self.theirs[:3]):
            art = name_art(pet, 32) if isinstance(pet, str) else pet_art(pet, idle_frame(ms, j * 300), 32)
            if art is not None:
                canvas.blit(art, (card.right - 40 - j * 34, card.y + 12 - ((ms // 500 + j) % 2)))
        vs = _text("VS", GOLD, True)
        _title(canvas, "VS", (r.centerx - vs.get_width() // 2, r.y + 86), GOLD)
        mine = pygame.Rect(r.x + 10, r.y + 104, r.w - 20, 40)
        label = _text("YOUR TEAM", palette["line"])
        canvas.blit(label, (mine.x + 4, mine.centery - label.get_height() // 2))
        for j, pet in enumerate(self.mine[:3]):
            if pet is None:
                continue
            art = pet_art(pet, idle_frame(ms, j * 300), 32, flip=True)
            if art is not None:
                canvas.blit(art, (mine.x + 90 + j * 36, mine.y + 4))
        if self.phase in ("found", "plays") and age >= self.FOUND_MS:
            veil = pygame.Surface(r.size, pygame.SRCALPHA)
            veil.fill((10, 4, 8, int(200 * min(1.0, (age - self.FOUND_MS) / self.FADE_MS))))
            canvas.blit(veil, r)
            text = _text("The battle plays...", WHITE)
            canvas.blit(text, (r.centerx - text.get_width() // 2, r.centery + 6))


# ---------------------------------------------------------------- A2 TEAM
class TeamView(ArenaScreen):
    TITLE = "TEAM"
    SLOTS = pygame.Rect(0, 0, 232, 62)
    FILTER = pygame.Rect(0, 64, 232, 40)
    GO = pygame.Rect(0, 106, 232, 46)

    def setup(self, **_ignored):
        from scenes.connect_views.arena_team_creation_view import team_size_range
        data = self.data()
        self.season = (data.season if data else None) or {}
        self.team = data.team if data else None
        self.restrictions = self.season.get("restrictions") or {}
        self.low, self.high = team_size_range(self.season)
        self.server_modules = None
        self.modules_note = "Checking the arena's modules..."
        self.armed = False
        self.submitting = False
        self.outcome = None
        if self.team:
            self.GRID_RECT = GRID_TALL
            return
        self.strip = PickStrip(self.high, reason=self._reason, chosen=[], on_change=self._picked,
                               note=lambda pet: f"{pet.name}: A to put it in the team")

        def worker():
            try:
                ok, data = omninet_service.get_arena_modules()
            except Exception as exc:  # pylint: disable=broad-except
                ok, data = False, str(exc)
            if ok and isinstance(data, dict):
                self.server_modules = {m.get("name") for m in data.get("modules") or []}
                self.modules_note = None
            else:
                self.modules_note = str(data if isinstance(data, str) else "Arena modules unavailable")[:60]
            self._modules_in = True
        self._modules_in = False
        threading.Thread(target=worker, daemon=True).start()

    def _reason(self, pet):
        from scenes.connect_views.arena_team_creation_view import _pet_passes
        ok, reason = _pet_passes(pet, self.restrictions, self.server_modules, self.season.get("id"))
        return None if ok else f"{pet.name}: {reason}"

    def _picked(self):
        self.armed = False
        self.refresh("go")

    def screen_text(self):
        if self.team:
            return "Your team this season"
        return f"Pick {self._size_text()} Digimon below, then REGISTER"

    def _size_text(self):
        from scenes.connect_views.arena_team_creation_view import size_text
        return size_text(self.low, self.high)

    def count(self):
        return len(self.strip.chosen) if self.strip else 0

    def complete(self):
        return self.low <= self.count() <= self.high

    def layout(self):
        if self.team:
            return [("filter", self.FILTER.move(0, 46))]
        return [("filter", self.FILTER), ("go", self.GO)]

    def card(self, key, size):
        if key == "filter":
            return self._filter_card(size)
        if self.submitting:
            off = "Registering the team..."
        elif self.server_modules is None:
            off = self.modules_note or "Checking the arena's modules..."
        elif not self.complete():
            left = self.low - self.count()
            off = (f"Teams of {self._size_text()} this season: pick {left} more below" if left > 0
                   else f"Teams of {self._size_text()} this season")
        else:
            off = None
        if self.armed:
            from scenes.connect_views.arena_team_creation_view import format_local_moment, _parse_server_time
            when = format_local_moment(_parse_server_time(self.season.get("ends_at")))
            text = f"Locks them in the freezer until {when}: press again"
        else:
            text = "Registers the team"
        icon = swords() if not off else pygame.transform.scale(glyph("lock", (200, 180, 180)), (32, 32))
        card = self.button_card("go", "SURE?" if self.armed else "REGISTER", size, text, gold=True, off=off,
                                icon=icon, armed=self.armed)
        return card

    def _filter_card(self, size):
        chips = rule_chips(self.season)
        lines = self.season.get("config") or {}

        def paint(lit):
            def draw(s):
                x = 8
                for chip in chips[:3]:
                    w = _fonts()[1].size(chip)[0] + 10
                    s.blit(pixel_art.bevel_shape(w, 15, _plate_colors(self.palette, fill=_mix(
                        self.palette["panel_shadow"], GOLD, 0.15)), left="point", right="point", cut=3), (x, 4))
                    s.blit(_text(chip, self.palette["text"]), (x + 5, 5))
                    x += w + 4
                label = _text("SEASON FILTER: A FOR THE RULES" if lit else "SEASON FILTER", self.palette["line"])
                s.blit(label, (8, 24))
            return _picture(size, draw)
        del lines
        return Card("filter", "FILTER", paint(False), paint(True), filter_text(self.season), art_box=True)

    def act(self, key):
        if key == "filter":
            runtime_globals.game_sound.play("menu")
            self.change_view("arena_rules", back="arena_team")
            return
        if key != "go" or self.submitting:
            return
        if not self.armed:
            runtime_globals.game_sound.play("menu")
            self.armed = True
            self.refresh("go")
            return
        self._register()

    def _register(self):
        from scenes.connect_views.arena_team_creation_view import (_parse_server_time, _pet_to_upload,
                                                                    format_local_moment)
        from utils import arena_pets
        runtime_globals.game_sound.play("menu")
        self.submitting = True
        self.armed = False
        self.refresh("go")
        chosen = list(self.strip.chosen)
        pets = [_pet_to_upload(pet) for pet in chosen]

        def worker():
            try:
                ok, data = omninet_service.create_team(pets, team_name=None)
            except Exception as exc:  # pylint: disable=broad-except
                ok, data = False, str(exc)
            if ok:
                team = data if isinstance(data, dict) else {}
                until = _parse_server_time(team.get("season_ends_at"))
                lock = {"until": until or 0, "team_id": str(team.get("id") or ""),
                        "season_id": str(team.get("season_id") or ""), "season_name": team.get("season_name") or ""}
                try:
                    arena_pets.mark_team(chosen, team)
                    stored = until is not None and game_globals.lock_pets_for_arena(chosen, lock)
                except Exception as exc:  # pylint: disable=broad-except
                    runtime_globals.game_console.log(f"[TeamView] freezer lock failed: {exc}")
                    stored = False
                runtime_globals.arena_notice = (f"Team registered! Locked until {format_local_moment(until)}."
                                                if stored else "Team registered.")
                self.outcome = ("done", None)
            else:
                self.outcome = ("failed", str(data if isinstance(data, str) else "Failed to create team")[:80])
        threading.Thread(target=worker, daemon=True).start()

    def tick(self, ms):
        if self.strip is not None and getattr(self, "_modules_in", False):
            self._modules_in = False
            self.strip.refresh()
            self.refresh("go")
        if self.outcome is not None:
            what, message = self.outcome
            self.outcome = None
            if what == "done":
                ArenaData.get(refresh=True)
                self.back_to_tab()
                return
            runtime_globals.game_sound.play("cancel")
            self.submitting = False
            self.refresh("go")
            self.note(message)

    def on_back(self):
        if self.submitting:
            return True
        self.back_to_tab()
        return True

    # ------------------------------------------------------------ drawing
    def moving(self, ms):
        return True

    def decor(self, canvas, x, ms):
        palette = self.palette
        slots = self.SLOTS.move(x, 0)
        if self.team:
            slots = slots.inflate(0, 40).move(0, 20)
        canvas.blit(self.panel(slots.size, cut=6), slots)
        hexagon = self._cache.get("hex")
        if hexagon is None:
            hexagon = self._cache["hex"] = pixel_art.hexagon_shape(*pixel_art.hexagon_size(25), _plate_colors(palette))
            self._cache["hex_on"] = pixel_art.hexagon_shape(*pixel_art.hexagon_size(25), _plate_colors(
                palette, line=GOLD))
        if self.team:
            pets = list(self.data().sprites) if self.data() else []
            places = len((self.team or {}).get("pets") or []) or len(pets) or 1
        else:
            pets = self.strip.chosen
            places = self.high
        step = slots.w // max(1, places)
        cy = slots.centery + 2 if self.team else slots.y + 31
        for k in range(places):
            cx = slots.x + step // 2 + k * step
            filled = k < len(pets) and pets[k] is not None
            art_hex = self._cache["hex_on"] if filled else hexagon
            canvas.blit(art_hex, (cx - art_hex.get_width() // 2, cy - art_hex.get_height() // 2))
            if filled:
                art = pet_art(pets[k], idle_frame(ms, k * 400), 32)
                if art is not None:
                    canvas.blit(art, (cx - art.get_width() // 2, cy - 18 - ((ms // 500 + k) % 2)))
            elif not self.team:
                number = _text(str(k + 1), palette["line"], True)
                canvas.blit(number, (cx - number.get_width() // 2, cy - number.get_height() // 2))
        if self.team:
            from scenes.connect_views.arena_team_creation_view import format_local_moment, _parse_server_time
            when = format_local_moment(_parse_server_time(self.team.get("season_ends_at")
                                                          or self.season.get("ends_at")))
            _title(canvas, "REGISTERED", (slots.x + 8, slots.y + 4), GOLD, big=False)
            # The date whole: a shorter wording when the plate is too narrow
            # (the audit of 2026-11-24 found "...18:0" cut at its edge)
            room = slots.w - 16
            line = next((t for t in (f"In the freezer until {when}", f"Freezer until {when}")
                         if _fonts()[1].size(t)[0] <= room), None) or _clip(f"Freezer until {when}", room)
            text = _text(line, palette["text"])
            canvas.blit(text, (slots.x + 8, slots.bottom - 16))


def rule_chips(season):
    """The season's filter in short chips (stages, attributes), or ANY."""
    from scenes.connect_views.arena_rules_view import _attribute_name
    restrictions = (season or {}).get("restrictions") or {}
    chips = []
    stages = restrictions.get("allowed_stages")
    if stages:
        names = {1: "BABY I", 2: "BABY II", 3: "CHILD", 4: "ADULT", 5: "PERFECT", 6: "ULTIMATE"}
        stages = sorted(int(s) for s in stages)
        first, last = names.get(stages[0], str(stages[0])), names.get(stages[-1], str(stages[-1]))
        chips.append(first if first == last else f"{first}-{last}")
    for value in restrictions.get("allowed_attributes") or []:
        chips.append(_attribute_name(value).upper())
    if restrictions.get("allowed_modules"):
        chips.append(f"{len(restrictions['allowed_modules'])} DEVICES")
    return chips or ["ANY DIGIMON"]


def filter_text(season):
    from scenes.connect_views.arena_rules_view import _attribute_name
    restrictions = (season or {}).get("restrictions") or {}
    if not restrictions:
        return "This season: any Digimon may join"
    parts = []
    if restrictions.get("allowed_stages"):
        parts.append("stages " + ", ".join(str(s) for s in restrictions["allowed_stages"]))
    if restrictions.get("allowed_attributes"):
        parts.append(" or ".join(_attribute_name(v) for v in restrictions["allowed_attributes"]))
    if restrictions.get("allowed_modules"):
        parts.append(", ".join(restrictions["allowed_modules"]))
    return "This season: " + "; ".join(parts)


# ---------------------------------------------------------------- A3 RANKS
class RanksView(ArenaScreen):
    TITLE = "RANKS"
    PRIZES = pygame.Rect(0, 0, 232, 20)
    ROWS_TOP, ROW_H, SHOWN = 22, 21, 6
    PANEL = pygame.Rect(0, 152, 232, 44)

    def setup(self, **_ignored):
        self.GRID_RECT = GRID_TALL
        data = self.data()
        self.season = (data.season if data else None) or {}
        self.rows = None
        self.error = None
        self.focus_row = 0
        self._arrived = False

        def worker():
            try:
                ok, data = omninet_service.get_season_standings(self.season.get("id"))
            except Exception as exc:  # pylint: disable=broad-except
                ok, data = False, str(exc)
            if ok and isinstance(data, list):
                self.rows = data
            else:
                self.rows = []
                self.error = data if isinstance(data, str) else "Ranks unavailable"
            self._arrived = True
        if self.season.get("id"):
            threading.Thread(target=worker, daemon=True).start()
        else:
            self.rows, self.error, self._arrived = [], "No season running", True

    def screen_text(self):
        return "The season's table"

    def layout(self):
        if not self.rows:
            return [("none", pygame.Rect(0, self.ROWS_TOP, 232, 40))]
        return [(f"row:{i}", pygame.Rect(0, self.ROWS_TOP + i * self.ROW_H, 232, self.ROW_H - 1))
                for i in range(len(self.rows))]

    def start_focus(self):
        if self.rows:
            mine = next((i for i, r in enumerate(self.rows) if r.get("is_you")), 0)
            return f"row:{mine}"
        return "none"

    def build(self, focus=None, pop=True):
        super().build(focus, pop)
        if self.rows:
            self.grid.set_layout([rect for _k, rect in self.layout()],
                                 (0, self.ROWS_TOP, 232, self.SHOWN * self.ROW_H))
            self.grid.scroll_to_cursor()

    def card(self, key, size):
        if key == "none":
            text = "Loading the table..." if self.rows is None else (self.error or "No teams yet")
            return self.message_card(key, size, text)
        i = int(key.split(":")[1])
        row = self.rows[i]
        mine = bool(row.get("is_you"))
        palette = self.palette

        def paint(lit):
            def draw(s):
                medal(s, (12, size[1] // 2), int(row.get("rank") or i + 1), palette)
                name, _big = fit(str(row.get("nickname") or "?"), 92)
                s.blit(_text(name, GOLD if mine else (palette["highlight"] if lit else palette["text"])), (24, 4))
                s.blit(_text(str(row.get("score", 0)), palette["highlight"]), (122, 4))
                s.blit(_text(f"{row.get('wins', 0)}-{row.get('losses', 0)}-{row.get('draws', 0)}", palette["line"]),
                       (164, 4))
            return _picture(size, draw)
        text = (f"#{row.get('rank', i + 1)} {row.get('nickname') or '?'}: {row.get('score', 0)} points, "
                f"{row.get('wins', 0)} won, {row.get('losses', 0)} lost, {row.get('draws', 0)} drawn")
        fill = _mix(palette["panel_shadow"], GOLD, 0.25) if mine else None
        return Card(key, "", paint(False), paint(True), text, art_box=True,
                    plate=plain_plate(palette, fill=fill, line=GOLD if mine else None, cut=3))

    def message_card(self, key, size, text):
        def draw(s):
            line = _text(text, self.palette["text"])
            s.blit(line, (size[0] // 2 - line.get_width() // 2, size[1] // 2 - line.get_height() // 2))
        art = _picture(size, draw)
        return Card(key, "", art, art, text, art_box=True)

    def _on_card(self, card):
        if card.key.startswith("row:"):
            self.focus_row = int(card.key.split(":")[1])
            self._version += 1

    def tick(self, ms):
        if self._arrived:
            self._arrived = False
            self.build(self.start_focus())

    # ------------------------------------------------------------ drawing
    def decor(self, canvas, x, ms):
        palette = self.palette
        p = self.PRIZES.move(x, 0)
        prizes = prize_coins(self.season)
        if prizes:
            canvas.blit(_text("PRIZES", palette["line"]), (p.x + 4, p.y + 4))
            for k, coins in enumerate(prizes[:3]):
                px = p.x + 60 + k * 58
                medal(canvas, (px, p.centery), k + 1, palette)
                canvas.blit(_text(str(coins), GOLD), (px + 10, p.y + 4))
        else:
            canvas.blit(_text(season_name(self.season), palette["line"]), (p.x + 4, p.y + 4))
        if not self.rows:
            return
        row = self.rows[min(self.focus_row, len(self.rows) - 1)]
        panel = self.PANEL.move(x, 0)
        canvas.blit(self.panel(panel.size), panel)
        canvas.blit(_text(str(row.get("nickname") or "?"), palette["highlight"]), (panel.x + 8, panel.y + 5))
        canvas.blit(_text("W-L-D", palette["line"]), (panel.x + 8, panel.y + 22))
        canvas.blit(_text(f"{row.get('wins', 0)}-{row.get('losses', 0)}-{row.get('draws', 0)}", palette["text"]),
                    (panel.x + 52, panel.y + 22))
        for j, name in enumerate((row.get("pets") or [])[:3]):
            art = name_art(str(name), 32)
            if art is not None:
                canvas.blit(art, (panel.right - 40 - j * 36, panel.y + 6))


def prize_coins(season):
    config = (season or {}).get("config") or {}
    prizes = config.get("rank_prizes") or []
    multiplier = float((season or {}).get("reward_multiplier") or 1.0)
    return [int(round(int(c) * multiplier)) for c in prizes]


# ---------------------------------------------------------------- A4 HISTORY
class HistoryView(RanksView):
    TITLE = "HISTORY"

    def setup(self, team_id=None, team_name=None, **_ignored):
        self.GRID_RECT = GRID_TALL
        data = self.data()
        self.team = (data.pending or data.team) if data else None
        self.team_id = team_id or (self.team or {}).get("id")
        self.team_name = team_name
        self.season = (data.season if data else None) or {}
        self.rows = None
        self.error = None
        self.focus_row = 0
        self._arrived = False
        self.watching = None
        try:
            from utils import arena_pets
            arena_pets.mark_defences_seen(self.team_id, (self.team or {}).get("defences"))
        except Exception:  # pylint: disable=broad-except
            pass

        def worker():
            try:
                ok, data = omninet_service.get_team_battles(self.team_id)
            except Exception as exc:  # pylint: disable=broad-except
                ok, data = False, str(exc)
            if ok and isinstance(data, dict):
                self.rows = data.get("battles", []) or []
            elif ok and isinstance(data, list):
                self.rows = data
            else:
                self.rows = []
                self.error = data if isinstance(data, str) else "Failed to load the battles"
            self._arrived = True
        if self.team_id:
            threading.Thread(target=worker, daemon=True).start()
        else:
            self.rows, self.error, self._arrived = [], "No team this season", True

    def screen_text(self):
        return "Your team's battles: A watches one"

    def start_focus(self):
        return "row:0" if self.rows else "none"

    def card(self, key, size):
        if key == "none":
            text = "Loading the battles..." if self.rows is None else (self.error or "No battles yet")
            return self.message_card(key, size, text)
        i = int(key.split(":")[1])
        battle = self.rows[i]
        palette = self.palette
        attack = battle.get("role", "attack") == "attack"
        result = "D" if battle.get("is_draw") else ("W" if battle.get("won") else "L")
        color = {"W": GREEN, "L": RED, "D": palette["text"]}[result]
        delta = int(battle.get("score_change") or 0)
        when = str(battle.get("fought_at") or "")
        when = when.split("T")[0][5:] if "T" in when else when

        def paint(lit):
            def draw(s):
                icon = glyph("sword" if attack else "shield", palette["text"])
                s.blit(icon, (4, size[1] // 2 - 8))
                s.blit(pixel_art.bevel_shape(16, 13, _plate_colors(palette, line=color, fill=_mix(
                    palette["panel_shadow"], color, 0.3)), left="point", right="point", cut=2), (24, 3))
                s.blit(_text(result, color), (29, 4))
                s.blit(_text(f"{delta:+d}" if delta else "0", GOLD if delta > 0 else (RED if delta < 0
                                                                                      else palette["text"])), (46, 4))
                name, _big = fit(str(battle.get("opponent_nickname") or "?"), 92)
                s.blit(_text(name, palette["highlight"] if lit else palette["text"]), (78, 4))
                s.blit(_text(when, palette["line"]), (size[0] - 44, 4))
            return _picture(size, draw)
        verb = "You attacked" if attack else "Attacked while away by"
        word = {"W": "won", "L": "lost", "D": "drew"}[result]
        text = f"{verb} {battle.get('opponent_nickname') or '?'}: {word} ({delta:+d}). A: WATCH"
        return Card(key, "", paint(False), paint(True), text, art_box=True, plate=plain_plate(palette, cut=3))

    def act(self, key):
        if not key.startswith("row:") or self.watching:
            return
        battle = self.rows[int(key.split(":")[1])]
        battle_id = battle.get("id")
        if not battle_id:
            self.note("This battle has no replay")
            return
        runtime_globals.game_sound.play("menu")
        self.note("Loading the battle...")
        self.watching = "loading"

        def worker():
            try:
                self.watching = omninet_service.get_battle(battle_id)
            except Exception as exc:  # pylint: disable=broad-except
                self.watching = (False, str(exc))
        threading.Thread(target=worker, daemon=True).start()

    def tick(self, ms):
        super().tick(ms)
        if isinstance(self.watching, tuple):
            ok, data = self.watching
            self.watching = None
            if ok and isinstance(data, dict):
                from utils.arena_replay import start_replay
                problem = start_replay(data, self.team_id, return_view="arena_history",
                                       return_kwargs={"team_id": self.team_id, "team_name": self.team_name},
                                       return_scene="battle")
                if problem:
                    self.note(problem)
            else:
                self.note(str(data if isinstance(data, str) else "Failed to load the battle"))

    def decor(self, canvas, x, ms):
        palette = self.palette
        p = self.PRIZES.move(x, 0)
        team = self.team or {}
        for k, (label, value, color) in enumerate((("W", team.get("wins", 0), GREEN), ("L", team.get("losses", 0), RED),
                                                   ("D", team.get("draws", 0), palette["text"]))):
            bx = p.x + 6 + k * 44
            canvas.blit(pixel_art.bevel_shape(18, 15, _plate_colors(palette, line=color, fill=_mix(
                palette["panel_shadow"], color, 0.3)), left="point", right="point", cut=3), (bx, p.y + 2))
            canvas.blit(_text(label, color), (bx + 6, p.y + 4))
            canvas.blit(_text(str(value), palette["text"]), (bx + 22, p.y + 4))
        points = _text(f"{team.get('score', 0)} PTS", GOLD)
        canvas.blit(points, (p.right - 6 - points.get_width(), p.y + 4))
        if not self.rows:
            return
        battle = self.rows[min(self.focus_row, len(self.rows) - 1)]
        panel = self.PANEL.move(x, 0)
        canvas.blit(self.panel(panel.size), panel)
        canvas.blit(_text(str(battle.get("opponent_nickname") or "?"), palette["highlight"]),
                    (panel.x + 8, panel.y + 5))
        canvas.blit(_text("A: WATCH", GOLD), (panel.x + 8, panel.y + 23))
        for j, name in enumerate((battle.get("opponent_pets") or [])[:3]):
            art = name_art(str(name), 32)
            if art is not None:
                canvas.blit(art, (panel.right - 40 - j * 36, panel.y + 6))


# ---------------------------------------------------------------- A5 RULES
class RulesView(ArenaScreen):
    TITLE = "RULES"
    CARDS = (("when", (0, 0, 232, 46)), ("battle", (0, 48, 232, 46)), ("prizes", (0, 96, 232, 30)),
             ("filter", (0, 128, 232, 68)))

    def setup(self, back=None, **_ignored):
        self.GRID_RECT = GRID_TALL
        data = self.data()
        self.season = (data.season if data else None) or {}
        self.back = back

    def screen_text(self):
        return season_name(self.season)

    def on_back(self):
        if self.back:
            self.change_view(self.back)
        else:
            self.back_to_tab()
        return True

    def layout(self):
        return [(key, pygame.Rect(rect)) for key, rect in self.CARDS]

    def card(self, key, size):
        from scenes.connect_views.arena_rules_view import _format_moment
        from scenes.connect_views.arena_team_creation_view import size_text, team_size_range
        palette = self.palette
        season = self.season
        config = season.get("config") or {}
        start = _format_moment(season.get("starts_at") or season.get("start_date", ""))
        end = _format_moment(season.get("ends_at") or season.get("end_date", ""))
        data = self.data()
        left = data.time_left() if data else ""
        per_day = config.get("attacks_per_day", "-")
        charge = config.get("charge", 2)
        charge_text = "RANDOM" if charge == "random" else str(charge)
        low, high = team_size_range(season)
        prizes = prize_coins(season)

        def paint(lit):
            def draw(s):
                ink = palette["highlight"] if lit else palette["line"]
                s.blit(_text(key.upper() if key != "filter" else "WHO CAN JOIN", ink), (8, 4))
                if key == "when":
                    s.blit(_text(f"{start}  to  {end}", palette["text"]), (60, 4))
                    if left:
                        s.blit(_text(f"{left} left", GOLD), (8, 24))
                elif key == "battle":
                    try:
                        dots = int(per_day)
                    except (TypeError, ValueError):
                        dots = 0
                    for k in range(min(dots, 12)):
                        s.fill(GOLD, (8 + k * 7, 21, 5, 5))
                    s.blit(_text(f"{per_day} A DAY", palette["text"]), (12 + min(dots, 12) * 7, 18))
                    s.blit(_text(f"CHARGE: {charge_text}", palette["text"]), (8, 30))
                    s.blit(_text(f"TEAMS OF {size_text(low, high)}", palette["text"]), (130, 30))
                elif key == "prizes":
                    if prizes:
                        for k, coins in enumerate(prizes[:3]):
                            px = 70 + k * 54
                            medal(s, (px, size[1] // 2 + 1), k + 1, palette)
                            s.blit(_text(str(coins), GOLD), (px + 10, size[1] // 2 - 5))
                    else:
                        s.blit(_text("NONE", palette["text"]), (70, 4))
                else:
                    x = 8
                    for chip in rule_chips(season):
                        w = _fonts()[1].size(chip)[0] + 8
                        if x + w > size[0] - 6:
                            break
                        s.blit(pixel_art.bevel_shape(w, 15, _plate_colors(palette, fill=_mix(
                            palette["panel_shadow"], GOLD, 0.15)), left="point", right="point", cut=3), (x, 20))
                        s.blit(_text(chip, palette["text"]), (x + 4, 21))
                        x += w + 3
                    modules = (season.get("restrictions") or {}).get("allowed_modules") or []
                    from scenes.battle_views.link_common import device_art
                    for j, name in enumerate(modules[:5]):
                        s.blit(device_art(name, 2), (8 + j * 40, 40))
            return _picture(size, draw)
        text = {"when": f"{season_name(season)}: {start} to {end}, the results at its end",
                "battle": f"{per_day} attacks a day; charge {charge_text.lower()}; teams of {size_text(low, high)}",
                "prizes": "Coins by final rank" if prizes else "No prizes this season",
                "filter": filter_text(season)}[key]
        return Card(key, "", paint(False), paint(True), text, art_box=True, plate=plain_plate(palette))


# ---------------------------------------------------------------- A6 RESULTS
class ResultsView(ArenaScreen):
    TITLE = "ARENA"
    STAGE = pygame.Rect(0, 0, 232, 150)
    GO = pygame.Rect(0, 154, 232, 40)

    def setup(self, **_ignored):
        self.GRID_RECT = GRID_TALL
        data = self.data()
        self.team = (data.pending if data else None) or {}
        self.pets = list(data.sprites) if data else []
        self.claiming = False
        self.claimed = None
        self.since = None

    def screen_text(self):
        return "Your team's season is over"

    def layout(self):
        return [("claim", self.GO)]

    def card(self, key, size):
        off = "Claiming..." if self.claiming else None
        return self.button_card("claim", "CLAIM", size, "The coins go to your purse; the team leaves the freezer",
                                gold=True, off=off)

    def act(self, key):
        if key != "claim" or self.claiming:
            return
        runtime_globals.game_sound.play("menu")
        self.claiming = True
        self.refresh("claim")

        def worker():
            try:
                ok, data = omninet_service.claim_team_rewards()
                if ok and isinstance(data, dict):
                    if data.get("new_balance") is not None:
                        game_globals.coins = int(data["new_balance"])
                    claimed = int(data.get("coins_claimed") or 0)
                    if claimed:
                        runtime_globals.arena_notice = {"kind": "win", "text": f"+{claimed} coins claimed!"}
                else:
                    runtime_globals.game_console.log(f"[ResultsView] claim failed: {data!r}")
            except Exception as exc:  # pylint: disable=broad-except
                runtime_globals.game_console.log(f"[ResultsView] claim raised: {exc}")
            try:
                game_globals.save()
            except Exception:  # pylint: disable=broad-except
                pass
            self.claimed = True
        threading.Thread(target=worker, daemon=True).start()

    def tick(self, ms):
        if self.since is None:
            self.since = ms
        if self.claimed:
            self.claimed = None
            ArenaData.get(refresh=True)
            self.back_to_tab()

    def moving(self, ms):
        return True

    def decor(self, canvas, x, ms):
        palette = self.palette
        team = self.team
        r = self.STAGE.move(x, 0)
        canvas.blit(self.panel(r.size, fill=_mix(palette["panel_shadow"], (10, 8, 30), 0.45), cut=6), r)
        name = f"{team.get('season_name') or 'THE SEASON'} IS OVER".upper()
        name, big = fit(name, r.w - 16, big=True)
        width = _fonts()[0 if big else 1].size(name)[0]
        _title(canvas, name, (r.centerx - width // 2, r.y + 6), WHITE, big=big)
        rank = team.get("final_rank") or team.get("rank")
        try:
            rank = int(rank)
        except (TypeError, ValueError):
            rank = None
        color = MEDALS.get(rank, palette["text"])
        cup = pygame.transform.scale(_cup(color), (32, 32))
        canvas.blit(cup, (r.x + 24, r.y + 32 - ((ms // 500) % 2)))
        word = {1: "1ST", 2: "2ND", 3: "3RD"}.get(rank, f"{rank}TH" if rank else "-")
        text = _text(word, color, True)
        _title(canvas, word, (r.x + 40 - text.get_width() // 2, r.y + 68), color)
        canvas.blit(_text(f"{team.get('score', 0)} PTS", GOLD), (r.x + 84, r.y + 30))
        canvas.blit(_text(f"{team.get('wins', 0)}W  {team.get('losses', 0)}L  {team.get('draws', 0)}D",
                          palette["text"]), (r.x + 84, r.y + 46))
        coins = int(team.get("rewarded_coins") or 0)
        shown = min(coins, int(max(0, ms - (self.since or ms) - 600) * coins / 1200)) if coins else 0
        _title(canvas, f"+{shown}" if coins else "NO COINS", (r.x + 84, r.y + 62), GOLD)
        rows = team.get("pets") or []
        if rows and any("battles" in p for p in rows):
            battles = max(int(p.get("battles") or 0) for p in rows)
            wins = max(int(p.get("wins") or 0) for p in rows)
            line = _text(f"Each Digimon: +{battles} battles, {wins} won", palette["line"])
            canvas.blit(line, (r.centerx - line.get_width() // 2, r.y + 92))
        happy = coins and shown >= coins
        for j, pet in enumerate(self.pets[:3]):
            if pet is None:
                continue
            frame = PetFrame.HAPPY.value if happy and (ms // 500 + j) % 2 else idle_frame(ms, j * 300)
            art = pet_art(pet, frame, 32) or pet_art(pet, 0, 32)
            hop = -round(3 * abs(math.sin(ms / 1000 * math.pi * 2 + j))) if happy else 0
            if art is not None:
                canvas.blit(art, (r.centerx - 54 + j * 38, r.y + 108 + hop))


def _cup(color):
    s = pygame.Surface((16, 16), pygame.SRCALPHA)
    s.fill(color, (3, 2, 10, 2))
    pygame.draw.polygon(s, color, [(3, 3), (12, 3), (11, 8), (9, 10), (6, 10), (4, 8)])
    s.fill(color, (7, 10, 2, 3))
    s.fill(color, (5, 13, 6, 2))
    s.fill(_mix(color, WHITE, 0.6), (5, 4, 1, 4))
    s.fill(color, (1, 4, 2, 1))
    s.fill(color, (1, 4, 1, 3))
    s.fill(color, (13, 4, 2, 1))
    s.fill(color, (14, 4, 1, 3))
    return s


__all__ = ["MatchView", "TeamView", "RanksView", "HistoryView", "RulesView", "ResultsView", "name_art", "BLUE",
           "GRID"]
