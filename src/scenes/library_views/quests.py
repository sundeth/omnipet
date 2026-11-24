"""
The Library's QUESTS tab: the three daily quests, a row each. The plate takes
its state's colour as the old panels did (red not started, yellow under way,
green ready to claim, grey claimed); the reward sits in a well, a segment a
step, and a finished quest has a CLAIM chip. A claims the focused quest,
START every finished one.
"""
import math
import os

import pygame

from core import game_globals, constants
from models.game_quest import QuestStatus, RewardType
from scenes.library_views.base import Pane
from ui import library_kit as kit
from ui import pixel_art
from utils.asset_utils import image_load


def quest_state(quest):
    if quest.status == QuestStatus.SUCCESS:
        return "claim"
    if quest.status == QuestStatus.FINISHED:
        return "done"
    return "open" if quest.current_amount > 0 else "new"


def reward_text(quest):
    if quest.reward_type == RewardType.ITEM:
        return f"{quest.reward_value} x{quest.reward_quantity}"
    if quest.reward_type == RewardType.EXPERIENCE:
        return f"{quest.reward_value} EXP"
    if quest.reward_type == RewardType.TROPHY:
        return f"{quest.reward_value} trophies"
    if quest.reward_type == RewardType.VITAL_VALUES:
        return f"{quest.reward_value} Vital Values"
    return str(quest.reward_value)


class QuestPane(Pane):
    GAP = 4

    def __init__(self, view):
        super().__init__(view)
        self.rh = min(56, (self.h - 2 * self.GAP) // 3)
        self.focus = next((i for i, q in enumerate(self.quests()) if quest_state(q) == "claim"), 0)
        self.claim_t = {}
        self._icons = {}

    @staticmethod
    def quests():
        return list(game_globals.quests[:3])

    def state(self):
        return tuple((q.id, q.status, q.current_amount) for q in self.quests())

    def move(self, dx, dy):
        n = self.focus + dy
        if dy and 0 <= n < len(self.quests()):
            self.focus, self.line = n, None
            self.sound()
            return True
        return False

    def go(self, index):
        if index != self.focus:
            self.focus, self.line = index, None

    def dragged(self, sx, sy):
        pass

    def press(self):
        quests = self.quests()
        if not quests:
            return
        self.focus = min(self.focus, len(quests) - 1)
        quest = quests[self.focus]
        self.press_t = self.t
        self.busy()
        state = quest_state(quest)
        if state == "claim":
            self.view.scene.claim_quest(quest)
            self.claim_t[quest.id] = self.t
            self.line = f"Got {reward_text(quest)}"
        elif state != "done":
            self.nope(f"{quest.target_amount - quest.current_amount} more to go")

    def start(self):
        ready = [q for q in self.quests() if quest_state(q) == "claim"]
        if not ready:
            return self.nope("Nothing to claim yet")
        for quest in ready:
            self.claim_t[quest.id] = self.t
        self.view.scene.claim_all_quests()
        self.line = "Got " + ", ".join(reward_text(q) for q in ready)
        self.busy()

    def describe(self):
        if self.line:
            return self.line
        quests = self.quests()
        if not quests:
            return "No quests today"
        quest = quests[min(self.focus, len(quests) - 1)]
        state = quest_state(quest)
        if state == "claim":
            return f"Done! A claims {reward_text(quest)}"
        if state == "done":
            return f"{quest.name}: claimed"
        return f"{quest.module} quest: {reward_text(quest)}"

    # ------------------------------------------------------------ drawing
    def _icon(self, quest):
        """The reward's picture in a 32 px box (None for experience)."""
        key = (quest.module, quest.reward_type, str(quest.reward_value))
        if key not in self._icons:
            art = None
            try:
                if quest.reward_type == RewardType.ITEM:
                    from utils.inventory_utils import get_item_by_name
                    item = get_item_by_name(quest.module, quest.reward_value)
                    path = f"modules/{quest.module}/items/{item.sprite_name}.png" if item else ""
                    if path and os.path.exists(path):
                        art = image_load(path).convert_alpha()
                elif quest.reward_type == RewardType.TROPHY:
                    art = image_load(constants.TROPHIES_ICON_PATH).convert_alpha()
                elif quest.reward_type == RewardType.VITAL_VALUES:
                    art = image_load(constants.HEART_FULL_ICON_PATH).convert_alpha()
            except (pygame.error, FileNotFoundError, AttributeError):
                art = None
            self._icons[key] = pixel_art.fit_icon(art, 32) if art is not None else None
        return self._icons[key]

    def row(self, i):
        return pygame.Rect(0, i * (self.rh + self.GAP), self.w, self.rh)

    def draw(self, canvas, ox, oy, P, dt, active):
        quests = self.quests()
        if not quests:
            kit.T(canvas, "No quests today", ox + self.w // 2, oy + self.h // 2 - 4, P["dim"], "c")
            return
        self.focus = min(self.focus, len(quests) - 1)
        cap = kit.cap_height()
        for i, quest in enumerate(quests):
            k = self.pop(i)
            home = self.row(i).move(ox, oy)
            r0 = home.move(int((1 - k) * 20), 0)
            focused = active and i == self.focus
            state = quest_state(quest)
            done, claim = state == "done", state == "claim"
            Q = kit.quest_palette(P, kit.QUEST_COLORS[state])
            r = kit.plate(canvas, r0.move(self.shake() if focused else 0, 0), Q, dim=done,
                          pressed=focused and self.pressed())
            canvas.fill(Q["line"], (r.x + 1, r.y + 4, 2, r.h - 8))
            wr = kit.well(canvas, (r.x + 6, r.y + (r.h - 36) // 2, 36, 36), Q)
            pic = self._icon(quest)
            ct = self.claim_t.get(quest.id)
            hop = 0
            if ct is not None and self.t - ct < 0.4:
                hop = -int(math.sin((self.t - ct) / 0.4 * math.pi) * 6)
            elif claim and focused:
                hop = -(int(self.t * 2) % 2)
            if pic is not None:
                canvas.blit(kit.darkened(pic) if done else pic, (wr.x + 2, wr.y + 2 + hop))
            elif quest.reward_type == RewardType.EXPERIENCE:
                kit.L(canvas, "EXP", wr.centerx, wr.centery - 4, P["dim"] if done else P["title"], "c")
            ink = P["dim"] if done else P["text"]
            tx = wr.right + 6
            kit.T(canvas, quest.name, tx, r.y + 7, ink, maxw=r.right - tx - 58)
            kit.T(canvas, f"{quest.module}  {reward_text(quest)}", tx, r.y + 9 + cap + 4, P["dim"], maxw=r.right - tx - 58)
            bw = r.w - (tx - r.x) - 92
            color = kit.mix(Q["line"], P["background"], 0.45) if done else Q["line"]
            kit.segments(canvas, tx, r.bottom - 13, bw, 5, int(quest.target_amount), int(quest.current_amount), Q, color)
            kit.L(canvas, f"{quest.current_amount}/{quest.target_amount}", tx + bw + 5, r.bottom - 15, ink)
            if claim:
                kit.chip(canvas, Q, r.right - 51, r.y + (r.h - 21) // 2, "CLAIM", lit=focused,
                         pressed=focused and self.pressed())
            elif done:
                kit.put_icon(canvas, "check", r.right - 18, r.centery, kit.GREEN)
            self.hit(home, self.press, lambda i=i: self.go(i))
        if active:
            self.cursor.draw(canvas, self.row(self.focus).move(ox, oy), P, self.t, dt)
