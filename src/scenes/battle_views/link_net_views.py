"""
WIFI, DISCORD and VS (UI rework 3.0, 2026-11-17): battles with another
Omnipet on the same network or through Discord, as the owner approved from
the mockups (L6-L10), in place of the Connect scene's pet selection, menus
and confirmation. The networking stays in the old views (their cores,
link_core): WifiHostingView (lan_link: host, discover, connect),
DiscordView (the relay's rooms) and BattleConfirmView (the battle's
handshake: lan_battle.Session).

    wifi            L6-L8: HOST or JOIN, the team picked in the strip (up to
                    four); hosting shows the code and the address; JOIN
                    looks for Omnipets nearby, one row each, LOOK AGAIN
    discord         L9: HOST A ROOM and the rooms open now (owner: "N
                    enemies" rather than "N a side", where the room says);
                    not linked: LINK DISCORD opens the code entry
    battle_confirm  L10: both teams, each READY when it pressed START, then
                    the battle (CANCEL tells the opponent)
"""
import pygame

from core import game_globals, runtime_globals
from scenes.battle_views.link_common import (BLUE, GREEN, GRID, GRID_TALL, RED, Card, PickStrip, arrows,
                                             battle_reason, device_art, glyph, gold_plate, idle_frame, lamp, pet_art,
                                             radar, wrap)
from scenes.battle_views.link_core import CoreScreen, enabled, shown, text_of
from scenes.battle_views.link_device_views import _panel, _swords, link_art
from ui.battle_kit import (GOLD, fonts as _fonts, mix as _mix, picture as _picture, plate_colors as _plate_colors,
                           text as _text, title as _title)
from ui import pixel_art


def _button(view, key, size, word, description, gold=False, icon=None, off=None):
    palette = view.palette
    w, h = size

    def paint(lit, arrow=-1):
        def draw(s):
            ink = (130, 120, 125) if off else (GOLD if (lit and gold) else (palette["highlight"] if lit
                                                                           else palette["text"]))
            if gold:
                if icon is not None:
                    s.blit(icon, (22 - icon.get_width() // 2, h // 2 - icon.get_height() // 2))
                _title(s, word, (42 if icon is not None else 12, h // 2 - 9), ink)
                arrows(s, w - 26, h // 2, lit, palette, arrow, off=bool(off))
            else:
                text = _text(word, ink)
                s.blit(text, (w // 2 - text.get_width() // 2, h // 2 - text.get_height() // 2))
        return _picture(size, draw)
    frames = [paint(True, k % 4 if k % 4 < 3 else -1) for k in range(4)] if (gold and not off) else []
    card = Card(key, word, paint(False), paint(True), off or description, art_box=True, frames=frames, frame_ms=110,
                plate=gold_plate(palette, disabled=bool(off)) if gold else None)
    card.refusal = off
    return card


def enemies_text(count):
    """"3 enemies" (owner, 2026-11-17: not "3 a side"), "1 enemy"."""
    try:
        count = int(count)
    except (TypeError, ValueError):
        return str(count)
    return f"{count} enem{'y' if count == 1 else 'ies'}"


def entry_art(entry, size=32, flip=False):
    """A Digimon an opponent told us about (lan_battle.team_entry)."""
    from scenes.battle_views.arena_screens import name_art
    return name_art(str((entry or {}).get("name") or ""), size, flip)


def scene_discord(scene):
    """The Battle scene's Discord client (one a scene)."""
    if getattr(scene, "discord", None) is None:
        from services.discord_service import DiscordModule
        scene.discord = DiscordModule()
    return scene.discord


# ---------------------------------------------------------------- L6-L8 WIFI
class WifiView(CoreScreen):
    TITLE = "WIFI"
    HOST = pygame.Rect(0, 0, 114, 112)
    JOIN = pygame.Rect(118, 0, 114, 112)
    TEAM = pygame.Rect(0, 116, 232, 36)
    STAGE = pygame.Rect(0, 0, 232, 150)

    def setup(self, selected_pets=None, **kwargs):
        self.strip = PickStrip(4, reason=battle_reason, chosen=selected_pets,
                               on_change=lambda: self.refresh(), note=lambda pet: f"{pet.name}: A for the team")
        super().setup(selected_pets=list(self.strip.chosen), **kwargs)

    def make_core(self, proxy, change_view, selected_pets=None, **_ignored):
        from scenes.connect_views.wifi_hosting_view import WifiHostingView
        return WifiHostingView(proxy, change_view, selected_pets=selected_pets, is_online_mode=False)

    def shape(self):
        core = self.core
        return (core.phase, len(core.hosts) if core.phase == "device_list" else 0, text_of(core.status_label))

    def screen_text(self):
        phase = self.core.phase
        if phase == "host_join_menu":
            return "HOST waits for another Omnipet; JOIN looks for one"
        return text_of(self.core.status_label) or text_of(self.core.heading_label) or "WiFi"

    def layout(self):
        phase = self.core.phase
        if phase == "host_join_menu":
            return [("host", self.HOST), ("join", self.JOIN)]
        if phase == "device_list":
            hosts = self.core.hosts[:3]
            rows = [(f"host:{i}", pygame.Rect(0, i * 38, 232, 36)) for i in range(len(hosts))]
            return rows + [("again", pygame.Rect(0, len(hosts) * 38, 232, 30))]
        return [("cancel", pygame.Rect(0, 154, 232, 40))]

    def card(self, key, size):
        palette = self.palette
        team = len(self.strip.chosen)
        if key in ("host", "join"):
            off = None if team else "Pick your team below"
            wifi = link_art("wifi")

            def paint(lit, ms=0):
                def draw(s):
                    r = pygame.Rect(0, 0, *size)
                    if key == "host":
                        center = (r.centerx, r.y + 44)
                        if lit:
                            radar(s, (center[0], center[1] - 4), ms / 1000, GOLD, palette["panel_shadow"], reach=30)
                        if wifi is not None:
                            s.blit(wifi, (center[0] - wifi.get_width() // 2, center[1] - wifi.get_height() // 2))
                    else:
                        join_art(s, r, ms, lit, palette)
                    word = key.upper()
                    width = _fonts()[0].size(word)[0]
                    _title(s, word, (size[0] // 2 - width // 2, size[1] - 22),
                           (130, 120, 125) if off else (palette["highlight"] if lit else palette["text"]))
                return _picture(size, draw)
            frames = [] if off else [paint(True, k * 150) for k in range(16)]
            card = Card(key, key.upper(), paint(False), paint(True), off or (
                "Wait for another Omnipet on this network" if key == "host" else "Look for Omnipets on this network"),
                art_box=True, frames=frames, frame_ms=150)
            card.refusal = off
            return card
        if key.startswith("host:"):
            host = self.core.hosts[int(key.split(":")[1])]
            name = host.get("name") or host.get("address", "")
            count = int(host.get("pets") or 0)

            def paint(lit):
                def draw(s):
                    s.blit(device_art("DMC", 2), (8, size[1] // 2 - 12))
                    s.blit(_text(str(name)[:20] or "Omnipet", palette["highlight"] if lit else palette["text"]),
                           (48, 4))
                    s.blit(_text(f"code {host.get('code', '----')}", palette["line"]), (48, 19))
                    if count:
                        s.blit(_text(enemies_text(count), palette["line"]), (size[0] - 70, 19))
                return _picture(size, draw)
            card = Card(key, str(name), paint(False), paint(True),
                        f"Join {name or host.get('code', '')}" + (f": {enemies_text(count)}" if count else ""),
                        art_box=True)
            card.refusal = None
            return card
        if key == "again":
            return _button(self, "again", size, "LOOK AGAIN", "Look for Omnipets again")
        return _button(self, "cancel", size, "CANCEL", "Stop: back to HOST or JOIN")

    def act(self, key):
        core = self.core
        if key in ("host", "join"):
            core.selected_pets = list(self.strip.chosen)
            core._on_host_join_select(0 if key == "host" else 1)
        elif key.startswith("host:"):
            core.selected_pets = list(self.strip.chosen)
            core._on_device_select(int(key.split(":")[1]))
        elif key == "again":
            core._on_device_select(len(core.hosts))
        elif key == "cancel":
            core._on_cancel()

    def on_back(self):
        core = self.core
        if core.phase in ("hosting", "searching", "connecting"):
            core._on_cancel()
        elif core.phase == "device_list":
            core._on_device_list_back()
        else:
            self.change_view("main_menu", tab="link")
        return True

    def tick(self, ms):
        super().tick(ms)
        menu = self.core.phase == "host_join_menu"
        if self.strip.selector.visible != menu and not self._hidden:
            self.strip.selector.visible = menu
            self.strip.selector.focusable = menu
        # Without the strip the grid takes its room: the hosting, looking
        # and joining screens' button sits under their panel (it was cut
        # by the strip's edge, owner 2026-11-18)
        height = (GRID if menu else GRID_TALL)[3]
        base = self.grid.base_rect or self.grid.rect
        if base.height != height:
            self.grid.set_size(base.width, height)

    def decor(self, canvas, x, ms):
        palette = self.palette
        core = self.core
        if core.phase == "host_join_menu":
            team = self.TEAM.move(x, 0)
            canvas.blit(_panel(self, team.size), team)
            canvas.blit(_text("YOUR TEAM", palette["highlight"]), (team.x + 8, team.y + 4))
            chosen = self.strip.chosen
            canvas.blit(_text(f"{len(chosen)} of up to 4: tap below", palette["text"]), (team.x + 8, team.y + 19))
            for k, pet in enumerate(chosen):
                small = pet_art(pet, idle_frame(ms, k * 300), 16)
                if small is not None:
                    canvas.blit(small, (team.right - 22 - (len(chosen) - 1 - k) * 20, team.y + 10))
            return
        if core.phase == "device_list":
            if not core.hosts:
                text = _text(text_of(core.heading_label) or "No Omnipet found", palette["text"])
                canvas.blit(text, (x + 116 - text.get_width() // 2, 60))
            return
        r = self.STAGE.move(x, 0)
        canvas.blit(_panel(self, r.size), r)
        center = (r.x + 44, r.y + 58)
        if core.phase in ("hosting", "searching"):
            radar(canvas, center, ms / 1000, GOLD, _mix(palette["panel_shadow"], (0, 0, 0), 0.2), reach=34)
        art = link_art("wifi")
        if art is not None:
            canvas.blit(art, (center[0] - art.get_width() // 2, center[1] - art.get_height() // 2))
        heading = {"hosting": "HOSTING", "searching": "LOOKING", "connecting": "JOINING"}.get(core.phase, "WIFI")
        _title(canvas, heading, (r.x + 92, r.y + 10), palette["highlight"])
        if core.phase == "hosting":
            canvas.blit(_text("Your code", palette["text"]), (r.x + 92, r.y + 32))
            code = getattr(core, "host_code", "") or ""
            _title(canvas, code, (r.x + 92, r.y + 48), GOLD)
            address = text_of(core.address_label).replace("IP: ", "")
            canvas.blit(_text(address, palette["line"]), (r.x + 92, r.y + 78))
            for k, pet in enumerate(core.selected_pets[:4]):
                art2 = pet_art(pet, idle_frame(ms, k * 300), 32)
                if art2 is not None:
                    canvas.blit(art2, (r.x + 92 + k * 34, r.y + 94))
        status = text_of(core.status_label) + ("." * ((ms // 400) % 4) if core.phase != "connecting" else "")
        canvas.blit(_text(status[:36], palette["text"]), (r.x + 12, r.bottom - 18))


def join_art(s, r, ms, lit, palette):
    """JOIN's picture: the Omnipets nearby (three devices) and the lens
    passing over them, the one under it lifting (owner, 2026-11-17: "join
    button looks bad")."""
    cx, cy = r.centerx, r.y + 44
    k = (ms / 2400 + 0.25) % 1.0 if lit else 0.25
    import math
    lens_x = int(cx - 30 + 60 * (0.5 - 0.5 * math.cos(k * math.pi * 2)))
    for j, line in enumerate(("DMC", "PENZ", "DMX")):
        x = cx - 30 + j * 30
        near = abs(x - lens_x) < 10
        art = device_art(line, 2, dim_it=lit and not near)
        s.blit(art, (x - art.get_width() // 2, cy + 8 - art.get_height() // 2 - (2 if near and lit else 0)))
    ink = palette["highlight"] if lit else palette["text"]
    pygame.draw.circle(s, (24, 10, 18), (lens_x + 1, cy - 11), 9, 3)
    pygame.draw.circle(s, ink, (lens_x, cy - 12), 9, 2)
    for i in range(4):
        s.fill(ink, (lens_x + 6 + i, cy - 6 + i, 3, 2))


# ---------------------------------------------------------------- L9 DISCORD
class DiscordScreen(CoreScreen):
    TITLE = "DISCORD"

    def setup(self, selected_pets=None, **kwargs):
        self.discord = scene_discord(self.scene)
        self.linked = bool(self.discord.get_account_name())
        #: UNLINK asks once: pressed again it unlinks, anything else forgets it
        self.unlink_armed = False
        self.strip = PickStrip(4, reason=battle_reason, chosen=selected_pets,
                               on_change=lambda: self.refresh(), note=lambda pet: f"{pet.name}: A for the team")
        super().setup(selected_pets=list(self.strip.chosen), **kwargs)
        if self.linked:
            self.core._show_phase("browsing")

    def make_core(self, proxy, change_view, selected_pets=None, **_ignored):
        from scenes.connect_views.discord_view import DiscordView
        return DiscordView(proxy, change_view, selected_pets=selected_pets, is_online_mode=True,
                           discord_module=self.discord)

    def shape(self):
        core = self.core
        return (self.linked, core.phase, len(core.available_rooms), text_of(core.browser_status),
                text_of(core.host_status), self.unlink_armed)

    def screen_text(self):
        if not self.linked:
            return "Link this Omnipet to your Discord account first"
        if self.core.phase == "hosting":
            return text_of(self.core.host_status).replace("\n", " ")
        return text_of(self.core.browser_status) or "Discord rooms"

    def layout(self):
        if not self.linked:
            return [("link", pygame.Rect(0, 108, 232, 44))]
        core = self.core
        if core.phase == "hosting":
            return [("cancel", pygame.Rect(0, 112, 232, 40))]
        # The account on top (UI rework 3.0, the Shop mockup's screen 5: the
        # Connect scene's CONFIG held UNLINK), then the rooms
        rooms = core.available_rooms[:2]
        out = [("unlink", pygame.Rect(0, 0, 232, 26)), ("host", pygame.Rect(0, 29, 232, 34))]
        out += [(f"room:{i}", pygame.Rect(0, 66 + i * 30, 232, 28)) for i in range(len(rooms))]
        out.append(("again", pygame.Rect(0, 66 + len(rooms) * 30, 232, 24)))
        return out

    def start_focus(self):
        keys = [k for k, _r in self.layout()]
        return "room:0" if "room:0" in keys else "host" if "host" in keys else keys[0]

    def card(self, key, size):
        palette = self.palette
        team = len(self.strip.chosen)
        if key == "link":
            return _button(self, "link", size, "LINK DISCORD", "Type the code the Omnipet bot gives you in Discord",
                           gold=True)
        if key == "unlink":
            name = str(self.discord.get_account_name() or "")[:16]
            armed = self.unlink_armed

            def paint(lit):
                def draw(s):
                    s.blit(link_discord_icon(), (8, size[1] // 2 - 8))
                    s.blit(_text("LINKED AS", palette["line"]), (34, 1))
                    s.blit(_text(name, palette["highlight"] if lit else palette["text"]), (34, 12))
                    word = _text("UNLINK?" if armed else "UNLINK", GOLD if armed else
                                 palette["highlight"] if lit else palette["line"])
                    s.blit(word, (size[0] - 10 - word.get_width(), size[1] // 2 - word.get_height() // 2))
                return _picture(size, draw)
            return Card(key, "UNLINK", paint(False), paint(True),
                        f"A again unlinks {name}. B cancels" if armed
                        else "Unlink this Omnipet from your Discord account", art_box=True)
        if key == "host":
            return _button(self, "host", size, "HOST A ROOM", "A room others can join, with your team below",
                           gold=True, off=None if team else "Pick your team below")
        if key == "again":
            return _button(self, "again", size, "LOOK AGAIN", "Look for open rooms again")
        if key == "cancel":
            return _button(self, "cancel", size, "CANCEL", "Close the room")
        room = self.core.available_rooms[int(key.split(":")[1])]
        who = room.get("host") or room.get("name") or "?"
        enemies = room.get("team_size") or room.get("pets")
        enemies = len(enemies) if isinstance(enemies, list) else enemies

        def paint(lit):
            def draw(s):
                s.blit(link_discord_icon(), (8, size[1] // 2 - 8))
                s.blit(_text(str(who)[:22], palette["highlight"] if lit else palette["text"]), (34, 4))
                s.blit(_text(enemies_text(enemies) if enemies else "open room", palette["line"]), (34, 19))
            return _picture(size, draw)
        card = Card(key, str(who), paint(False), paint(True),
                    f"Join {who}'s room" + (f": {enemies_text(enemies)}" if enemies else ""), art_box=True)
        card.refusal = None if team else "Pick your team below"
        return card

    def act(self, key):
        core = self.core
        core.selected_pets = list(self.strip.chosen)
        if key == "unlink":
            if not self.unlink_armed:
                runtime_globals.game_sound.play("menu")
                self.unlink_armed = True
                return
            runtime_globals.game_sound.play("cancel")
            self.discord.logout()
            self.unlink_armed = False
            self.linked = False
            return
        self.unlink_armed = False
        if key == "link":
            runtime_globals.game_sound.play("menu")
            self.change_view("link_dialog", is_online_mode=True, return_view="discord",
                             discord_module=self.discord)
        elif key == "host":
            core._start_hosting()
        elif key == "again":
            core._on_refresh()
        elif key == "cancel":
            core._on_host_cancel()
            core._show_phase("browsing")
        elif key.startswith("room:"):
            core._on_room_select(int(key.split(":")[1]))

    def on_back(self):
        if self.unlink_armed:
            self.unlink_armed = False
            return True
        if self.linked and self.core.phase == "hosting":
            self.core._on_host_cancel()
            self.core._show_phase("browsing")
            return True
        self.change_view("main_menu", tab="link")
        return True

    def decor(self, canvas, x, ms):
        palette = self.palette
        if not self.linked:
            r = pygame.Rect(x, 0, 232, 104)
            canvas.blit(_panel(self, r.size), r)
            canvas.blit(pygame.transform.scale(link_discord_icon(), (32, 32)), (r.x + 12, r.y + 12))
            _title(canvas, "NOT LINKED", (r.x + 56, r.y + 8), GOLD)
            lines = wrap("In the Omnipet Discord server, ask the bot for a link code, then type it here.", 160)
            for i, line in enumerate(lines[:4]):
                canvas.blit(_text(line, palette["text"]), (r.x + 56, r.y + 28 + i * 13))
            return
        if self.core.phase == "hosting":
            r = pygame.Rect(x, 0, 232, 108)
            canvas.blit(_panel(self, r.size), r)
            radar(canvas, (r.x + 40, r.y + 50), ms / 1000, GOLD, _mix(palette["panel_shadow"], (0, 0, 0), 0.2),
                  reach=30)
            canvas.blit(pygame.transform.scale(link_discord_icon(), (32, 32)), (r.x + 24, r.y + 34))
            _title(canvas, "YOUR ROOM", (r.x + 84, r.y + 10), palette["highlight"])
            for i, line in enumerate(text_of(self.core.host_status).split("\n")[:3]):
                canvas.blit(_text(line, palette["text"]), (r.x + 84, r.y + 32 + i * 13))
            for k, pet in enumerate(self.core.selected_pets[:4]):
                art = pet_art(pet, idle_frame(ms, k * 300), 32)
                if art is not None:
                    canvas.blit(art, (r.x + 84 + k * 34, r.y + 66))


def link_discord_icon():
    from scenes.battle_views.battle_tabs_view import BattleTabsView
    art = BattleTabsView._bubbles()
    return pygame.transform.scale(art, (art.get_width() * 16 // art.get_height(), 16))


# ---------------------------------------------------------------- L10 VS
class VersusScreen(CoreScreen):
    TITLE = "WIFI"
    YOU = pygame.Rect(0, 0, 232, 66)
    MID = pygame.Rect(0, 68, 232, 18)
    THEM = pygame.Rect(0, 88, 232, 66)

    def setup(self, **kwargs):
        self.GRID_RECT = GRID_TALL
        if kwargs.get("connection_mode") == "discord":
            self.TITLE = "DISCORD"
            kwargs.setdefault("discord_module", scene_discord(self.scene))
        super().setup(**kwargs)
        self.title = self.TITLE

    def make_core(self, proxy, change_view, **kwargs):
        from scenes.connect_views.battle_confirm_view import BattleConfirmView
        return BattleConfirmView(proxy, change_view, **kwargs)

    def state(self):
        session = self.core.session
        if session is None:
            return "unavailable"
        return session.state

    def shape(self):
        session = self.core.session
        return (self.state(), bool(session and session.opponent), bool(session and session.opponent_ready))

    def screen_text(self):
        return text_of(self.core.status_label) or "Both press START"

    def layout(self):
        state = self.state()
        if state == "confirm":
            return [("start", pygame.Rect(0, 158, 232, 38))]
        return [("cancel", pygame.Rect(0, 158, 232, 38))]

    def card(self, key, size):
        state = self.state()
        if key == "start":
            return _button(self, "start", size, "START", "Ready: the battle starts when both are", gold=True,
                           icon=_swords())
        word = "BACK" if state in ("closed", "unavailable") else "CANCEL"
        return _button(self, "cancel", size, word, "Leaves before the battle (the opponent is told)")

    def act(self, key):
        if key == "start":
            self.core._on_start()
        else:
            self.core._on_cancel()

    def on_back(self):
        self.core._on_cancel()
        return True

    def team(self, canvas, rect, label, arts, ready, waiting, ms, flip, side=None):
        """A team's plate; *side*: its colour in the battle (the PvP HP
        bar's: yours red, the opponent's blue)."""
        palette = self.palette
        fill = _mix(palette["panel_shadow"], GOLD, 0.15) if ready else _mix(palette["panel_shadow"], (0, 0, 0), 0.2)
        key = ("team", rect.size, ready)
        if key not in self._cache:
            self._cache[key] = pixel_art.bevel_shape(rect.w, rect.h, _plate_colors(palette, fill=fill,
                                                                                   line=GOLD if ready else None),
                                                     left="point", right="point", cut=6)
        canvas.blit(self._cache[key], rect)
        canvas.blit(_text(label[:22], side or palette["highlight"]), (rect.x + 8, rect.y + 5))
        lamp(canvas, (rect.right - 12, rect.y + 11), GREEN if ready else GOLD,
             on=ready or (ms // 500) % 2 == 0, palette=palette)
        word = "READY" if ready else ("choosing" + "." * ((ms // 400) % 4) if waiting else "")
        text = _text(word, GREEN if ready else palette["text"])
        canvas.blit(text, (rect.right - 22 - text.get_width(), rect.y + 5))
        for k, art in enumerate(arts[:4]):
            if art is None:
                continue
            px = rect.x + 12 + k * 40 if not flip else rect.right - 12 - (k + 1) * 40
            hop = -((ms // 500 + k) % 2) if ready else 0
            canvas.blit(art, (px, rect.bottom - art.get_height() - 4 + hop))

    def decor(self, canvas, x, ms):
        palette = self.palette
        core = self.core
        session = core.session
        mine = [pet_art(p, idle_frame(ms, k * 300), 32, flip=True) for k, p in enumerate(core.selected_pets)]
        self.team(canvas, self.YOU.move(x, 0), "YOU", mine, bool(session and session.ready), True, ms, False,
                  side=RED)
        theirs, name = [], core.enemy_name or "RIVAL"
        if session is not None and session.opponent:
            name = session.opponent.get("name") or name
            theirs = [entry_art(e, 32) for e in session.opponent.get("team") or []]
        mid = self.MID.move(x, 0)
        vs = _text("VS", GOLD, True)
        _title(canvas, "VS", (mid.centerx - vs.get_width() // 2, mid.y), GOLD)
        if theirs:
            canvas.blit(_text(enemies_text(len(theirs)), palette["text"]), (mid.right - 70, mid.y + 3))
        self.team(canvas, self.THEM.move(x, 0), f"RIVAL  {name}", theirs,
                  bool(session and session.opponent_ready), bool(session and session.opponent), ms, True,
                  side=BLUE)
        status = text_of(core.status_label)
        if self.state() in ("closed", "unavailable") and status:
            text = _text(status[:34], RED)
            canvas.blit(text, (x + 116 - text.get_width() // 2, mid.y + 3))


__all__ = ["WifiView", "DiscordScreen", "VersusScreen", "BLUE", "GRID", "glyph", "enabled", "shown",
           "game_globals"]
