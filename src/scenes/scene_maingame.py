"""
Scene Main Game
The main scene where pets live, eat, sleep, move, and interact.
"""
import platform
import random
import pygame
import datetime
import math
import os

from ui.ui_constants import TEXT_FONT
from ui.windows.window_background import WindowBackground
from ui.windows.window_clock import WindowClock
from ui.windows.window_mainmenu import WindowMenu
from ui import sleep_room
from core import game_globals, runtime_globals
from utils import ailments, art_overrides, evolution_shows, need_meters, sleep_rules
import core.constants as constants
from utils.pet_utils import (distribute_pets_evenly, draw_pet_outline, field_limit_note, get_selected_pets,
                             over_field_limit)
from utils.pygame_utils import blit_with_cache
from utils.scene_utils import change_scene
from utils.inventory_utils import add_to_inventory, get_item_by_name
from utils.module_utils import get_module
from utils.quest_event_utils import ensure_daily_quests, get_hourly_random_event, roll_over_day
from utils.asset_utils import image_load
from utils import accessory_utils
from ui.item_use_anim import ItemUseAnimations
from ui.components.offer_prompt import OfferPrompt
from core import pet_stats

#=====================================================================
# SceneMainGame
#=====================================================================
class SceneMainGame:
    """
    Handles the main game scene, including pets, menu navigation, and interactions.
    """

    #: Input that is no press: it answers no call (handle_event).
    PASSIVE_INPUTS = frozenset(("MOUSE_MOTION", "DRAG_START", "DRAG_MOTION", "DRAG_END", "SCROLL"))

    def __init__(self) -> None:
        """
        Initializes the main game scene.
        """
        self.background = WindowBackground()
        self.menu = WindowMenu()
        self.clock = WindowClock()
        self.fade_out_timer = 1800
        self.selection_mode = "menu"
        self.pet_selection_index = 0
        # Pet under the mouse cursor (mouse mode only), for the hover outline.
        self.hovered_pet_index = -1
        HEARTS_SIZE = int(8 * runtime_globals.UI_SCALE)
        self.sprites = {
            "heart_empty": pygame.transform.scale(image_load(constants.HEART_EMPTY_ICON_PATH).convert_alpha(), (HEARTS_SIZE, HEARTS_SIZE)),
            "heart_half": pygame.transform.scale(image_load(constants.HEART_HALF_ICON_PATH).convert_alpha(), (HEARTS_SIZE, HEARTS_SIZE)),
            "heart_full": pygame.transform.scale(image_load(constants.HEART_FULL_ICON_PATH).convert_alpha(), (HEARTS_SIZE, HEARTS_SIZE))
        }

        self.cleaning = False
        self.cleaning_x = runtime_globals.SCREEN_WIDTH
        self.cleaning_speed = constants.CLEANING_SPEED * runtime_globals.UI_SCALE * (30 / constants.FRAME_RATE)
        self._hearts_cache = {}

        # A new day draws the XAI number again and drops yesterday's quests;
        # also checked once a second in update().
        roll_over_day()

        # Items the inventory just gave: meals eaten bite by bite, effects
        # dropping into the Digimon (ui.item_use_anim)
        self.item_anims = ItemUseAnimations()
        self.load()

        self.frame_counter = 0  # Tracks frames for time updates
        # Ensure the global last-input frame is synced when the scene is created
        runtime_globals.last_input_frame = self.frame_counter
        self._screensaver_cache = None
        # Screensaver rendering cache (the font is made once)
        from utils.asset_utils import font_load
        self._ss_time_font = font_load(TEXT_FONT, int(72 * runtime_globals.UI_SCALE))

        # Latched screensaver alert flags. Alerts can only be cleared through
        # the menus, which dismisses the screensaver — so once a flag latches
        # True while the screensaver is up, we stop re-validating it. The
        # flags reset on every screensaver entry and OFF→ON transitions are
        # polled about once per second (not per frame).
        self._ss_active = False
        self._ss_show_alert = False
        self._ss_show_poop = False
        self._ss_show_sick = False
        self._ss_last_check_frame = 0
        self._ss_time_str = ""

        # Screensaver position randomizer: change position every minute (frame-based)
        self._ss_position = (0, 0)  # offset from center (x_offset, y_offset)
        self._ss_last_position_frame = self.frame_counter

        # Event system variables
        self.event_stage = 0  # 0 = no event, 1 = alert/choice, 2 = animation
        self.event_alert_blink = 0  # Counter for blinking alert icon
        self.event_alert_timeout = 0  # Frame counter for 1-minute timeout
        self.event_gift_x = -100  # X position for gift animation
        self.event_gift_timer = 0  # Timer for gift animation phases
        self.event_sound_played = False  # Track if alert sound was played

        # A Friend just won in a special encounter comes back to the main
        # screen to show itself off. It is a throwaway pet drawn for a second,
        # deliberately NOT part of the party.
        self.friend_show = None
        self.friend_show_frames = 0

        # The pet whose `confirm` route was last announced (_offer_pet), so
        # the offer's call sounds once, and the prompt that asks
        self._offer_announced = None
        self.offer_prompt = OfferPrompt()
        # The pointer's shake (_pointer_shaken), made when something waits for one
        self._shake_detector = None

        # Cached event sprites to avoid loading/scaling every frame
        self.event_sprites = {
            'alert': None,
            'gift': None
        }

        ensure_daily_quests()

        # Initialize event timer if not set
        if game_globals.event_time is None:
            game_globals.event_time = 60  # 60 minutes until first event check

        # A party over the limit (a 1.0 save with Max Pets at 9 or 10): the
        # player chooses who goes to the freezer before anything else; the
        # freezer keeps them there until the party fits.
        if len(game_globals.pet_list) > constants.PARTY_LIMIT and not runtime_globals.game_state_update:
            runtime_globals.game_console.log(
                f"[SceneMainGame] Party of {len(game_globals.pet_list)} is over the limit of "
                f"{constants.PARTY_LIMIT}: opening the freezer.")
            change_scene("freezer")

        # The Care scene's CLEAN (scenes.scene_care): the game's own flush,
        # here where the poops are (owner, 2026-12-18); its sound was the tag's
        if runtime_globals.care_flush:
            runtime_globals.care_flush = False
            self.start_cleaning(sound=False)

    def update(self) -> None:
        """
        Updates all game objects (pets, background, poops, cleaning effect).
        """
        # Android: evolutions while the game was away are offered first, before
        # this screen shows the evolved pets or moves them on.
        if runtime_globals.away_evolutions and not runtime_globals.game_state_update:
            change_scene("away_evolutions")
            return

        # Increment the frame counter
        self.frame_counter += 1
        # The icons' motions; an icon's press ends here and opens what it stands for
        self.menu.update()
        self.offer_prompt.update()
        if self._shake_detector is not None:
            self._shake_detector.update()
        # A game left on this screen past midnight starts the new day here,
        # not only when the scene is next rebuilt (once a second).
        if self.frame_counter % constants.FRAME_RATE == 0 and roll_over_day():
            ensure_daily_quests()
        # Ensure last_input_frame exists (use frames to avoid frequent time.time() calls)
        if not hasattr(runtime_globals, 'last_input_frame'):
            runtime_globals.last_input_frame = self.frame_counter

        # Update pets and poops only if necessary
        for pet in game_globals.pet_list:
            pet.update()
        # Two or more asleep share one bed in the corner (ui.sleep_room)
        sleep_room.arrange(game_globals.pet_list)
        self.item_anims.update(game_globals.pet_list)

        # A pet that evolved plays its cutscene now, before this screen draws
        # the new form (utils.evolution_shows); a card pack on screen finishes
        # first.
        if evolution_shows.pending() and not runtime_globals.game_state_update:
            from ui.card_reveal import REVEAL
            if not REVEAL.active:
                change_scene("evolution")

        for poop in game_globals.poop_list:
            poop.update()

        # Handle fade-out timer
        if self.fade_out_timer > 0:
            self.fade_out_timer -= 1
            if self.fade_out_timer <= 0:
                runtime_globals.main_menu_index = -1
                runtime_globals.selected_pets = []

        # Update cleaning animation only if active
        if self.cleaning:
            self.update_cleaning()

        # Update event system
        self.update_events()

        # Show off a Friend just won in a special encounter
        self.update_friend_celebration()

        # Track the pet under the mouse cursor for the hover outline
        # (mouse mode only -- touch has no hover, GPIO/keyboard use the
        # pet-selection highlight instead).
        if runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE:
            self.hovered_pet_index = self.get_pet_index_at(
                runtime_globals.game_input.get_mouse_position())
        elif self.hovered_pet_index != -1:
            self.hovered_pet_index = -1

        # Update background and game messages
        self.background.update()
        runtime_globals.game_message.update()

    def update_cleaning(self) -> None:
        """
        Updates the screen cleaning animation.
        """
        if not self.cleaning:
            return

        self.cleaning_x -= self.cleaning_speed
        for poop in game_globals.poop_list:
            poop.x -= self.cleaning_speed

        if self.cleaning_x <= -runtime_globals.misc_sprites["Wash"].get_width():
            game_globals.poop_list.clear()
            self.cleaning = False
            self.cleaning_x = runtime_globals.SCREEN_WIDTH
            runtime_globals.game_sound.play("happy")
            for pet in game_globals.pet_list:
                # The iC Reliability penalty is per pair accumulated since
                # the last flush, so cleaning begins a new episode.
                pet.unflushed_poops = 0
                # Cleaned in time: no poop costs a care mistake now.
                pet.poop_mistake_timers = []
                module = get_module(pet.module)
                if module.care_flush_disturbance_sleep:
                    pet.check_disturbed_sleep()
                if not pet._is_blocked_by_sleep():
                    pet.set_state("happy2")
            runtime_globals.game_console.log("[SceneMainGame] Cleaning complete.")

    def update_friend_celebration(self) -> None:
        """Show a newly won Friend for a moment, then let it go.

        The Friend is already recorded in the save by the time the battle
        hands back; this is only the little celebration — two seconds of it.
        It is built as a throwaway GamePet so it animates like any other pet,
        and is never added to the party.
        """
        pending = getattr(runtime_globals, "friend_celebration", None)
        if pending and self.friend_show is None:
            runtime_globals.friend_celebration = None
            try:
                from utils.xros_utils import friend_monster
                from models.game_pet import GamePet
                module = get_module(pending["module"])
                entry = friend_monster(module, pending["name"])
                if entry:
                    data = dict(entry)
                    data["module"] = pending["module"]
                    pet = GamePet(data)
                    pet.x = (runtime_globals.SCREEN_WIDTH - runtime_globals.PET_WIDTH) // 2
                    pet.set_state("happy2")
                    self.friend_show = pet
                    self.friend_show_frames = int(2 * game_globals.configuration.frame_rate)
                    runtime_globals.game_sound.play("happy")
            except Exception as exc:
                runtime_globals.game_console.log(f"[Friend] celebration failed: {exc}")

        if self.friend_show is not None:
            self.friend_show.update()
            self.friend_show_frames -= 1
            if self.friend_show_frames <= 0:
                # Drop the sprite cache entry with it — nothing else refers to
                # this pet, and pet_sprites is keyed by the object.
                runtime_globals.pet_sprites.pop(self.friend_show, None)
                self.friend_show = None

    def update_events(self) -> None:
        """
        Updates the event system - checks for new events every hour based on XAI and pet awakeness.
        """
        # One tick a minute drives both event systems.
        minute_tick = self.frame_counter % (game_globals.configuration.frame_rate * 60) == 0

        from models.event_clock import EventClock
        if game_globals.event is None:
            if minute_tick and self.event_stage == 0:
                from utils.xros_utils import tick_friend_event
                from utils.event_utils import scheduled_event
                EventClock.tick(game_globals, get_hourly_random_event, tick_friend_event,
                                choose_scheduled=lambda: scheduled_event(
                                    game_globals.pet_list, runtime_globals.game_modules,
                                    datetime.datetime.now()))
        elif game_globals.event is not None and self.event_stage == 0:
            if game_globals.event:
                self.event_stage = 1  # Move to alert stage
                self.event_alert_timeout, self.event_sound_played = EventClock.initial_alert(
                    game_globals.event, game_globals.configuration.frame_rate)
                runtime_globals.game_console.log(f"[Event] New event: {game_globals.event.name}")
        
        # Stage 2: Alert stage - blink alert icon and wait for player input
        elif game_globals.event is not None and self.event_stage == 1:
            # Play alert sound once
            if not self.event_sound_played:
                runtime_globals.game_sound.play("need_attention")
                self.event_sound_played = True
            
            # Blink counter for alert icon
            self.event_alert_blink += 1
            
            # 1-minute timeout: dismiss event if player doesn't respond
            self.event_alert_timeout += 1
            if EventClock.expired(self.event_alert_timeout, game_globals.configuration.frame_rate):
                runtime_globals.game_console.log(f"[Event] Event timed out after 1 minute: {game_globals.event.name}")
                game_globals.event = None
                self.event_stage = 0
                self.event_alert_timeout = 0
                return
        
        # Stage 3: Animation stage - handle event execution
        elif game_globals.event is not None and self.event_stage == 2:
            from models.game_event import EventType
            
            if game_globals.event.type == EventType.ITEM_PACKAGE:
                self.update_gift_animation()
            elif game_globals.event.type == EventType.ENEMY_BATTLE:
                # Change to battle scene
                runtime_globals.game_console.log(f"[Event] Starting battle event: {game_globals.event.name}")
                # Set battle parameters based on event
                # The event names which enemy it is about (a Friend encounter picks
                # a specific one), so carry it through rather than letting the
                # battle re-resolve by area alone.
                runtime_globals.special_encounter = [game_globals.event.module,
                                                     game_globals.event.area,
                                                     game_globals.event.round,
                                                     game_globals.event.name,
                                                     getattr(game_globals.event, "journey", "") or None]
                runtime_globals.special_event = {
                    "id": game_globals.event.id,
                    "encounter": [game_globals.event.module, game_globals.event.area,
                                  game_globals.event.round]}
                change_scene("battle")
                # Reset event
                game_globals.event = None
                self.event_stage = 0
            elif game_globals.event.type == EventType.BATTLE_RUN:
                # Every round of the area in turn; the battle pays the reward
                # (battle.battle_encounter, `special_run`).
                event = game_globals.event
                runtime_globals.game_console.log(f"[Event] Starting battle run: {event.name}")
                runtime_globals.special_run = {
                    "name": event.name, "item": event.item,
                    "item_quantity": event.item_quantity,
                    "reward_round": getattr(event, "reward_round", 0)}
                runtime_globals.special_encounter = [event.module, event.area, event.round, None,
                                                     getattr(event, "journey", "") or None]
                runtime_globals.special_event = {
                    "id": event.id, "encounter": [event.module, event.area, event.round]}
                change_scene("battle")
                game_globals.event = None
                self.event_stage = 0
            elif game_globals.event.type == EventType.CARD_BATTLE:
                # The opponent was drawn when the event fired; the battle
                # fights that monster and pays the card's rewards.
                event = game_globals.event
                runtime_globals.game_console.log(f"[Event] Starting card battle: {event.name} vs {event.opponent}")
                runtime_globals.card_battle = {
                    "module": event.module, "event_id": event.id, "name": event.name,
                    "opponent": getattr(event, "opponent", ""),
                    "opponent_version": getattr(event, "opponent_version", 0)}
                runtime_globals.special_encounter = [event.module, -1, 1, None]
                change_scene("battle")
                game_globals.event = None
                self.event_stage = 0
            elif game_globals.event.type == EventType.SHOP_ACCESS:
                # A random or scheduled shop event opens the shop when
                # accepted (a battle-triggered one opened it at once). A
                # one-visit shop (the iC's DigiShops after a connection) is
                # entered straight away and gone once left (the Shop scene,
                # on that shop alone: runtime_globals.shop_visit).
                from utils.event_utils import grant_shop_access, _announce, ONE_VISIT
                event = game_globals.event
                game_globals.event = None
                self.event_stage = 0
                if int(getattr(event, "access_minutes", 0) or 0) == ONE_VISIT:
                    runtime_globals.game_sound.play("happy")
                    runtime_globals.shop_visit = (event.module, event.shop)
                    change_scene("shop")
                else:
                    grant_shop_access(event.module, event.shop, getattr(event, "access_minutes", 0))
                    _announce(f"{event.shop} opened!")
                    runtime_globals.game_sound.play("happy")

    def update_gift_animation(self) -> None:
        """
        Handles the gift animation for ITEM_PACKAGE events.
        """
        gift_move_duration = 4 * game_globals.configuration.frame_rate  # 4 seconds
        if self.event_gift_timer < gift_move_duration:
            # Smooth movement using easing
            progress = self.event_gift_timer / gift_move_duration
            # Ease-out cubic for smoother deceleration
            eased_progress = 1 - (1 - progress) ** 3
            start_x = -100
            end_x = runtime_globals.SCREEN_WIDTH // 2 - 24  # Center position
            self.event_gift_x = start_x + (end_x - start_x) * eased_progress
            self.event_gift_timer += 1
        
        # Phase 2: Gift "opens" - show item only (2 seconds)
        elif self.event_gift_timer < gift_move_duration + (2 * game_globals.configuration.frame_rate):
            self.event_gift_x = runtime_globals.SCREEN_WIDTH // 2 - 24  # Keep centered

            # On first frame of this phase, add item to inventory using utils
            if self.event_gift_timer == gift_move_duration:
                item_name = game_globals.event.item
                item_quantity = game_globals.event.item_quantity
                module_name = game_globals.event.module
                
                # Get the item object to use its ID instead of name
                item_obj = get_item_by_name(module_name, item_name)
                if item_obj:
                    add_to_inventory(item_obj.id, item_quantity)
                    runtime_globals.game_console.log(f"[Event] Received {item_quantity}x {item_name} (ID: {item_obj.id})")
                else:
                    # Fallback: use item name as ID if item object not found
                    add_to_inventory(item_name, item_quantity)
                    runtime_globals.game_console.log(f"[Event] Received {item_quantity}x {item_name} (fallback)")

            self.event_gift_timer += 1
        
        # Phase 3: Animation complete, make pets happy and cleanup
        else:
            # Make all pets happy and play sound only once when cleaning up
            if self.event_gift_timer == gift_move_duration + (2 * game_globals.configuration.frame_rate):
                for pet in game_globals.pet_list:
                    pet.set_state("happy2")
                runtime_globals.game_sound.play("happy")
            
            # Reset event system
            game_globals.event = None
            self.event_stage = 0
            self.event_gift_timer = 0
            self.event_gift_x = -100

    def load(self):
        """
        Loads the scene, preparing pets, background, and any necessary resources.
        """
        # Reload pet sprites in case settings changed
        for pet in getattr(game_globals, "pet_list", []):
            if pet and pet not in runtime_globals.pet_sprites:
                pet.load_sprite()

        # Keep poops seated on the pets' ground plane for the current
        # resolution.  Their absolute Y can go stale after a resolution change
        # (e.g. via the settings menu); this is idempotent and leaves pets
        # untouched, so it's safe on every entry to the game scene.
        try:
            from utils.pet_utils import align_poops_to_ground
            align_poops_to_ground()
        except Exception:
            pass

        # The items the inventory just gave (ui.item_use_anim): a meal eaten
        # bite by bite on the Digimon's chewing frame, an effect dropping into
        # the Digimon. Every picture is made here, once.
        if not hasattr(self, "item_anims"):
            self.item_anims = ItemUseAnimations()
        self.item_anims.load(getattr(runtime_globals, "game_pet_eating", {}))

        # Also sync last-input-frame when the scene is (re)loaded so screensaver timing is correct
        runtime_globals.last_input_frame = getattr(self, 'frame_counter', 0)

    def _render_screensaver_surface(self):
        """Render the full screensaver surface (clock + latched alert icons).

        Called only when the cached surface was invalidated (minute change,
        position change, or an alert latching on) — never per frame.
        """
        surf = pygame.Surface((runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT))
        surf.fill((0, 0, 0))

        time_str = self._ss_time_str or datetime.datetime.now().strftime("%H:%M")
        text = self._ss_time_font.render(time_str, True, constants.FONT_COLOR_DEFAULT)

        # Use randomized offset from center (set once per minute)
        offset_x, offset_y = getattr(self, '_ss_position', (0, 0))
        center_x = (runtime_globals.SCREEN_WIDTH // 2) + offset_x
        center_y = (runtime_globals.SCREEN_HEIGHT // 2) + offset_y
        x = center_x - (text.get_width() // 2)
        y = center_y - (text.get_height() // 2)
        blit_with_cache(surf, text, (x, y))

        # Alert icons under the clock — driven by the latched flags.
        group_y = y + text.get_height()
        if self._ss_show_poop:
            poop_sprite = runtime_globals.misc_sprites.get('PoopInverted')
            if poop_sprite:
                blit_with_cache(surf, poop_sprite, (x, group_y))

        if self._ss_show_sick:
            sick_sprite = runtime_globals.misc_sprites.get('SickInverted')
            if sick_sprite:
                blit_with_cache(surf, sick_sprite, (center_x - (sick_sprite.get_width() // 2), group_y))

        if self._ss_show_alert:
            call_sprite = runtime_globals.misc_sprites.get('CallSignInverted')
            if call_sprite:
                blit_with_cache(surf, call_sprite, (x + text.get_width() - call_sprite.get_width(), group_y))

        return surf

    def update_mouse_hover(self):
        """Update menu selection based on mouse hover and handle pet area clicks."""
        if runtime_globals.INPUT_MODE != runtime_globals.MOUSE_MODE:
            return

        mouse_pos = runtime_globals.game_input.get_mouse_position()
        # Menu hitboxes are static — skip the hit-test while the mouse is still.
        if mouse_pos == getattr(self, '_last_menu_hover_pos', None):
            return
        self._last_menu_hover_pos = mouse_pos
        # Ask WindowMenu for the hovered index using its authoritative hitboxes
        hovered_index = self.menu.get_menu_index_at(mouse_pos)
        
        # Index 9 is the call sign icon — never selectable via mouse
        if hovered_index == 9:
            hovered_index = -1
        
        # Update menu index based on hover (-1 if not hovering any)
        if hovered_index != runtime_globals.main_menu_index:
            runtime_globals.main_menu_index = hovered_index

    def get_pet_index_at(self, mouse_pos):
        """Return the index of the pet whose sprite rect contains mouse_pos, or -1."""
        for i, pet in enumerate(game_globals.pet_list):
            rect = pygame.Rect(pet.x, pet.y,
                               runtime_globals.PET_WIDTH, runtime_globals.PET_HEIGHT)
            if rect.collidepoint(mouse_pos):
                return i
        return -1

    def is_mouse_in_pet_area(self, mouse_pos):
        """Check if mouse is in the pet area (from pet Y to pet Y + height across full screen width)."""
        if not game_globals.pet_list:
            return False
        
        mouse_x, mouse_y = mouse_pos
        
        # Find the pet area bounds - use Y range from pets
        min_pet_y = min(pet.y for pet in game_globals.pet_list)
        max_pet_y = max(pet.y + runtime_globals.PET_HEIGHT for pet in game_globals.pet_list)
        
        # Pet area spans full screen width, from minimum pet Y to maximum pet Y + height
        pet_area_rect = pygame.Rect(0, min_pet_y, runtime_globals.SCREEN_WIDTH, max_pet_y - min_pet_y)
        
        return pet_area_rect.collidepoint(mouse_x, mouse_y)

    def draw(self, surface: pygame.Surface) -> None:
        """
        Draws the cached static surface and dynamic elements like pets, poops, and animations.
        """
        # Update menu selection based on mouse hover (desktop only).
        # Touch should be click-driven, so we intentionally do NOT update
        # hover state when in TOUCH_MODE.
        if runtime_globals.INPUT_MODE == runtime_globals.MOUSE_MODE:
            self.update_mouse_hover()
        
        # Screensaver: check timeout (seconds) using frame-based timing to avoid frequent time.time() calls
        timeout = game_globals.configuration.screen_timeout
        last_frame = getattr(runtime_globals, 'last_input_frame', self.frame_counter)
        elapsed_frames = self.frame_counter - last_frame
        timeout_frames = int(timeout * constants.FRAME_RATE) if timeout and timeout > 0 else 0

        if (timeout and timeout > 0 and elapsed_frames >= timeout_frames
                and not getattr(self, '_screensaver_disabled', False)):
            # Entering the screensaver: reset latched alert flags and force an
            # immediate condition check + render.
            if not self._ss_active:
                self._ss_active = True
                self._ss_show_alert = False
                self._ss_show_poop = False
                self._ss_show_sick = False
                self._ss_time_str = datetime.datetime.now().strftime("%H:%M")
                self._ss_last_check_frame = self.frame_counter - constants.FRAME_RATE
                self._screensaver_cache = None

            # Poll OFF→ON transitions about once per second. Latched flags are
            # never re-validated: clearing them requires the menus, which
            # dismisses the screensaver (and resets the flags on re-entry).
            if (self.frame_counter - self._ss_last_check_frame) >= constants.FRAME_RATE:
                self._ss_last_check_frame = self.frame_counter
                changed = False
                if not self._ss_show_alert and self.menu.check_alert():
                    self._ss_show_alert = True
                    changed = True
                if not self._ss_show_poop and game_globals.poop_list:
                    self._ss_show_poop = True
                    changed = True
                if not self._ss_show_sick and any(ailments.ailing(p) for p in game_globals.pet_list):
                    self._ss_show_sick = True
                    changed = True
                # The screensaver clock has no seconds, so it changes 1/min.
                time_str = datetime.datetime.now().strftime("%H:%M")
                if time_str != self._ss_time_str:
                    self._ss_time_str = time_str
                    changed = True
                if changed:
                    self._screensaver_cache = None

            # Change screensaver position once per minute (frame-based). If position changes, invalidate cache.
            minute_frames = constants.FRAME_RATE * 60
            if (self.frame_counter - getattr(self, '_ss_last_position_frame', 0)) >= minute_frames:
                # pick a new random offset but keep clock roughly on-screen
                max_x = int(runtime_globals.SCREEN_WIDTH * 0.25)
                max_y = int(runtime_globals.SCREEN_HEIGHT * 0.15)
                new_pos = (random.randint(-max_x, max_x), random.randint(-max_y, max_y))
                if new_pos != getattr(self, '_ss_position', (0, 0)):
                    self._ss_position = new_pos
                    self._screensaver_cache = None
                self._ss_last_position_frame = self.frame_counter

            if self._screensaver_cache is None:
                try:
                    self._screensaver_cache = self._render_screensaver_surface()
                except Exception:
                    # Fallback simple render if anything fails
                    s = pygame.Surface((runtime_globals.SCREEN_WIDTH, runtime_globals.SCREEN_HEIGHT))
                    s.fill((0, 0, 0))
                    self._screensaver_cache = s

            blit_with_cache(surface, self._screensaver_cache, (0, 0))
            return
        elif self._ss_active:
            # Leaving the screensaver — latches re-arm on next entry.
            self._ss_active = False

        # Draw the static layers directly: the background is one cached blit,
        # the menu is two cached strips, the clock two cached plates (remade
        # once a minute). Each keeps its own cache, so nothing full-screen is
        # rebuilt per second (the old composite re-allocated a screen-sized
        # surface every second just because the clock showed seconds).
        self.background.draw(surface)
        # The lights: the room dark when every light is off, the bed's
        # corner when its sleepers' are; never where the menu's icons sit
        # (ui.sleep_room)
        sleep_room.draw_room(surface, game_globals.pet_list, self.menu)
        self.menu.draw(surface)
        if game_globals.showClock:
            self.clock.draw(surface)

        # Draw pets and their overlays
        pets = game_globals.pet_list
        selected_pets = set(runtime_globals.selected_pets) if runtime_globals.selected_pets else set()
        show_hearts = runtime_globals.show_hearts
        sleep_room.draw_bed(surface)

        for i, pet in enumerate(pets):
            if self.item_anims.hides(i):
                continue            # a devolution draws its forms there (ui.item_use_anim)
            self.draw_pet(surface, pet, i, selected_pets, show_hearts)

        # Draw poops only if present
        if game_globals.poop_list:
            for poop in game_globals.poop_list:
                poop.draw(surface)

        # Draw cleaning animation only if active
        if self.cleaning:
            self.draw_cleaning(surface)

        # Draw food animation for eating pets
        self.draw_food_anims(surface)

        # A newly won Friend, celebrating over the top of the party
        if self.friend_show is not None:
            self.friend_show.draw(surface)

        # A C'mon Switch close-up, over everything
        accessory_utils.draw_closeup(surface)

        # Draw event animations and alerts
        self.draw_events(surface)

        # An evolution offer waiting for the player (the Mini Xros Wars)
        self.draw_offer(surface)

        # Draw game messages last
        runtime_globals.game_message.draw(surface)

    def _offer_pet(self):
        """The first pet holding an evolution offer (GamePet.evolution_offer,
        a met `confirm` route), or None. An event or a dying pet comes first."""
        if self.event_stage > 0 or any(getattr(p, "dying", False) for p in game_globals.pet_list):
            return None
        return next((p for p in game_globals.pet_list if getattr(p, "evolution_offer", None)), None)

    def draw_offer(self, surface: pygame.Surface) -> None:
        """The Mini Xros Wars' question after a win over a material: DigiXros
        into the route's form (YES) or not (NO), ui.components.offer_prompt."""
        pet = self._offer_pet()
        if pet is None:
            self._offer_announced = None
            return
        if self._offer_announced is not pet:
            self._offer_announced = pet
            self.offer_prompt.reset()
            runtime_globals.game_sound.play("need_attention")
        self.offer_prompt.draw(surface, str(pet.evolution_offer.get("to", "")))

    def _answer_offer(self, event_type, event_data=None) -> bool:
        """The offer's prompt takes the press: YES takes the offered evolution,
        NO declines it (GamePet.accept_offer, decline_offer), when its press
        is over. True when the prompt took the input."""
        pet = self._offer_pet()
        if pet is None:
            return False

        def answer(key):
            if getattr(pet, "evolution_offer", None) is None:
                return
            if key == "yes":
                runtime_globals.game_console.log(f"[Xros] {pet.name} accepted {pet.evolution_offer.get('to')}")
                pet.accept_offer()
            else:
                runtime_globals.game_console.log(f"[Xros] {pet.name} declined {pet.evolution_offer.get('to')}")
                pet.decline_offer()
        return self.offer_prompt.handle(event_type, event_data, answer)

    def draw_pet(self, surface: pygame.Surface, pet, index: int, selected_pets: set, show_hearts: bool) -> None:
        """
        Draws a single pet with selection/outline indicators.
        """
        # In the shared bed, frozen, or awake in the dark: the room draws it
        if sleep_room.in_bed(pet):
            return
        if sleep_room.draw_pet(surface, pet):
            if sleep_rules.frozen(pet):
                return
        else:
            pet.draw(surface)

        # Only fetch the frame when an outline is actually drawn: the picture
        # the pet drew (pet.shown_frame: a DinoKun's own pose, facing its
        # way), so the outline traces what is on the screen
        is_selected = pet in selected_pets
        is_highlighted = (self.selection_mode == "pet" and index == self.pet_selection_index)
        is_hovered = index == self.hovered_pet_index
        frame = pet.shown_frame()[1] if (is_selected or is_highlighted or is_hovered) else None
        if frame is not None:
            if is_selected:
                draw_pet_outline(surface, frame, *pet.place(frame), color=constants.FONT_COLOR_BLUE)  # blue outline
            if is_highlighted:
                draw_pet_outline(surface, frame, *pet.place(frame), color=constants.FONT_COLOR_YELLOW)  # yellow highlight
            elif is_hovered:
                draw_pet_outline(surface, frame, *pet.place(frame), color=constants.FONT_COLOR_YELLOW)  # mouse hover

        if show_hearts and pet.stage > 0:
            module = get_module(pet.module)
            care_fixed_4_hearts = getattr(module, 'care_fixed_4_hearts', True) if module else True
            if care_fixed_4_hearts:
                total_hearts = 4
                factor = 1
            else:
                stomach = getattr(pet, 'stomach', 4)
                total_hearts = max(1, min(4, stomach // 2))
                factor = 2
            heart_size = int(8 * runtime_globals.UI_SCALE)
            hearts_width = total_hearts * heart_size
            hearts_x = pet.x + runtime_globals.PET_WIDTH // 2 - hearts_width // 2
            hearts_y = pet.y + runtime_globals.PET_HEIGHT
            # A device that shows its stomach (the iC) fills the hearts again
            # in new colours past the fourth (owner, 2026-11-24; ui.hearts)
            stomach_shown = pet_stats.shows_stomach(pet_stats.parse_visible_stats(
                getattr(module, "visible_stats", []) if module else []))
            # (a meter's own pictures, where its module has them: the
            # DinoKun's bowls and glasses, taller than a heart)
            art = art_overrides.meter_art("hunger", pet)
            self.draw_hearts(surface, hearts_x, hearts_y, pet.hunger, total_hearts, factor, layered=stomach_shown,
                             art=art)
            row = int((8 if art else 6) * runtime_globals.UI_SCALE)
            # The Strength row only on a device that has the meter (not the
            # iC or Digimon World, whose Strength is never filled).
            if pet_stats.tracks_strength(getattr(module, "visible_stats", []) if module else ["Strength"]):
                hearts_y += row
                self.draw_hearts(surface, hearts_x, hearts_y, pet.strength, total_hearts, factor)
            # Thirst under it where the module has the meter (the DinoKun;
            # owner, 2026-12-19): with Hunger, its basic needs
            if need_meters.shown(module, "thirst"):
                value, hearts, points = pet_stats.heart_meter(
                    "thirst", need_meters.value(pet, "thirst"), 4, ["Thirst"],
                    meter_max=need_meters.cap(module, "thirst"))
                self.draw_hearts(surface, pet.x + runtime_globals.PET_WIDTH // 2 - hearts * heart_size // 2,
                                 hearts_y + row, value, hearts, points, art=art_overrides.meter_art("thirst", pet))

    def draw_cleaning(self, surface: pygame.Surface) -> None:
        """
        Draws the cleaning animation.
        """
        wash_sprite = runtime_globals.misc_sprites.get("Wash")
        if wash_sprite:
            pet_x = (24 * runtime_globals.UI_SCALE) + (runtime_globals.SCREEN_HEIGHT - runtime_globals.PET_HEIGHT) // 2
            surface.blit(wash_sprite, (self.cleaning_x, pet_x - (wash_sprite.get_height() - runtime_globals.PET_HEIGHT)))

    def draw_food_anims(self, surface: pygame.Surface) -> None:
        """
        Draws the item animations (ui.item_use_anim): meals being eaten,
        effects working on the Digimon. Kept clear of the menu icons.
        """
        y_offset = 20 * runtime_globals.UI_SCALE if game_globals.showClock else 5 * runtime_globals.UI_SCALE
        self.item_anims.draw(surface, game_globals.pet_list, y_offset + 2 * runtime_globals.MENU_ICON_SIZE)

    def draw_events(self, surface: pygame.Surface) -> None:
        """
        Draws event-related graphics: alert icon and gift animation.
        """
        # Stage 1: Draw blinking alert icon when event is available
        if game_globals.event is not None and self.event_stage == 1:
            # Blink every 30 frames (1 second at 30fps)
            if (self.event_alert_blink // 30) % 2 == 0:
                # Load and cache alert sprite if not already cached
                if not self.event_sprites['alert']:
                    alert_sprite = image_load(constants.ALERT_ICON_PATH).convert_alpha()
                    self.event_sprites['alert'] = pygame.transform.scale(alert_sprite, 
                                                        (int(32 * runtime_globals.UI_SCALE), int(32 * runtime_globals.UI_SCALE)))
                
                # Position in top-right corner
                x = 4 * runtime_globals.UI_SCALE
                y = 68 * runtime_globals.UI_SCALE if game_globals.showClock else 52 * runtime_globals.UI_SCALE
                surface.blit(self.event_sprites['alert'], (x, y))
        
        # Stage 2: Draw gift animation for ITEM_PACKAGE events
        elif game_globals.event is not None and self.event_stage == 2:
            from models.game_event import EventType
            
            if game_globals.event.type == EventType.ITEM_PACKAGE:
                gift_move_duration = 4 * game_globals.configuration.frame_rate  # 4 seconds
                
                # Phase 1: Show gift sprite moving to center
                if self.event_gift_timer < gift_move_duration:
                    # Load and cache gift sprite if not already cached
                    if not self.event_sprites['gift']:
                        gift_sprite = image_load(constants.GIFT_PATH).convert_alpha()
                        self.event_sprites['gift'] = pygame.transform.scale(gift_sprite,
                                                           (int(48 * runtime_globals.UI_SCALE), int(48 * runtime_globals.UI_SCALE)))

                    # Calculate Y position with floating effect
                    base_y = runtime_globals.SCREEN_HEIGHT // 2 - self.event_sprites['gift'].get_height() // 2
                    float_offset = int(5 * runtime_globals.UI_SCALE * 
                                     pygame.math.Vector2(0, 1).rotate(self.event_gift_timer * 3).y)
                    y = base_y + float_offset
                    
                    surface.blit(self.event_sprites['gift'], (int(self.event_gift_x), y))
                
                # Phase 2: Show item sprite only (gift "opened")
                else:
                    item_name = game_globals.event.item
                    item_sprite = None
                    
                    # Try to load item sprite from modules
                    item_sprite_path = f"modules/{game_globals.event.module}/items/{item_name}.png"
                    if os.path.exists(item_sprite_path):
                        item_sprite = image_load(item_sprite_path).convert_alpha()
                        item_sprite = pygame.transform.scale(item_sprite, (int(48 * runtime_globals.UI_SCALE), int(48 * runtime_globals.UI_SCALE)))

                    
                    # Calculate center position
                    center_x = runtime_globals.SCREEN_WIDTH // 2
                    center_y = runtime_globals.SCREEN_HEIGHT // 2
                    
                    if item_sprite:
                        # Show item sprite with floating effect
                        float_offset = int(8 * runtime_globals.UI_SCALE * 
                                         pygame.math.Vector2(0, 1).rotate(self.event_gift_timer * 2).y)
                        item_x = center_x - item_sprite.get_width() // 2
                        item_y = center_y - item_sprite.get_height() // 2 + float_offset
                        surface.blit(item_sprite, (item_x, item_y))
                        
                        # Show quantity text below item
                        from utils.asset_utils import font_load
                        font = font_load(TEXT_FONT, int(20 * runtime_globals.UI_SCALE))
                        quantity_text = font.render(f"+{game_globals.event.item_quantity}", True, constants.FONT_COLOR_DEFAULT)
                        text_x = center_x - quantity_text.get_width() // 2
                        text_y = item_y + item_sprite.get_height() + 5
                        surface.blit(quantity_text, (text_x, text_y))
                    else:
                        # Fallback: show item name and quantity as text
                        from utils.asset_utils import font_load
                        font = font_load(TEXT_FONT, int(24 * runtime_globals.UI_SCALE))
                        text_surface = font.render(f"+{game_globals.event.item_quantity} {item_name}", 
                                                 True, constants.FONT_COLOR_DEFAULT)
                        text_x = center_x - text_surface.get_width() // 2
                        text_y = center_y - text_surface.get_height() // 2
                        surface.blit(text_surface, (text_x, text_y))

    def draw_hearts(self, surface: pygame.Surface, x: int, y: int, value: int, total_hearts: int = 4, factor: int = 1,
                    layered: bool = False, art: dict = None) -> None:
        """
        Draws heart icons to represent hunger, strength or thirst.
        total_hearts controls how many hearts to show (2, 3, or 4 depending on module).
        factor controls how many value points equal one full heart.
        layered: the value may pass the hearts (a device showing its stomach):
        past the last heart they fill again in new colours (ui.hearts).
        art: the meter's own pictures in the hearts' place ({"full", "half",
        "empty"}, utils.art_overrides.meter_art).
        The picture depends only on those, so it is drawn once: keyed by
        the position too, the cache grew with every step a Digimon took and
        every row was redrawn each second.
        """
        layered = bool(layered and factor == 1 and value > total_hearts)
        cache_key = (value, total_hearts, factor, layered, id(art["full"]) if art else None)
        heart_surface = self._hearts_cache.get(cache_key)

        if heart_surface is None and layered and not art:
            from ui import hearts as ui_hearts
            heart_size = int(8 * runtime_globals.UI_SCALE)
            heart_surface = pygame.Surface((total_hearts * heart_size, heart_size), pygame.SRCALPHA)
            for i, kind in enumerate(pet_stats.layered_heart_fill(value, total_hearts, factor)):
                base, layer = ui_hearts.split(kind)
                sprite = self.sprites.get(f"heart_{base}") or self.sprites["heart_empty"]
                heart_surface.blit(ui_hearts.layered(sprite, layer), (i * heart_size, 0))
            self._hearts_cache[cache_key] = heart_surface

        if heart_surface is None:
            heart_size = int(8 * runtime_globals.UI_SCALE)
            heart_surface = pygame.Surface((total_hearts * heart_size, heart_size), pygame.SRCALPHA)
            sprites = {kind: pygame.transform.scale(picture, (heart_size, heart_size))
                       for kind, picture in art.items()} if art else {
                kind: self.sprites[f"heart_{kind}"] for kind in ("full", "half", "empty")}
            # Round value up to nearest half-heart step so e.g. 3.25 displays as 3.5 (half heart)
            step = factor * 0.5
            rounded_value = math.ceil(value / step) * step if step > 0 else value
            for i in range(total_hearts):
                heart_x = i * heart_size
                if rounded_value >= (i + 1) * factor:
                    heart_sprite = sprites["full"]
                elif rounded_value >= i * factor + (factor / 2):
                    heart_sprite = sprites["half"]
                else:
                    heart_sprite = sprites["empty"]
                heart_surface.blit(heart_sprite, (heart_x, 0))
            self._hearts_cache[cache_key] = heart_surface

        blit_with_cache(surface, heart_surface, (x, y))

    def handle_event(self, event) -> None:
        """
        Handles keyboard and GPIO button inputs in the main game scene.
        """
        event_type, event_data = event

        # The screensaver is up: this input only wakes the screen, as the
        # devices do ("press any button to turn the screen back on"). The
        # press used to act as well, opening the icon still under the cursor.
        waking = getattr(self, "_ss_active", False) and event_type not in self.PASSIVE_INPUTS

        # Reset timers on any input
        self.fade_out_timer = 60 * constants.FRAME_RATE
        runtime_globals.last_input_frame = getattr(self, 'frame_counter', 0)

        if waking:
            self._ss_active = False
            return

        # Any input ends a C'mon Switch close-up, and does nothing else.
        if accessory_utils.closeup_active():
            accessory_utils.end_closeup()
            return

        # An evolution offer's prompt answers A, B and the pointer first.
        if self._answer_offer(event_type, event_data):
            return

        # Handle mouse/touch clicks in pet area to toggle hearts view and menu
        # clicks. An event alert takes priority: this block used to swallow the
        # click (toggling the hearts view) and return before the event handler
        # below ever saw it, so an event could only be accepted with A.
        event_active = self.event_stage > 0 and game_globals.event
        if event_type == "LCLICK" and not event_active:
            if event_data and "pos" in event_data:
                mouse_pos = event_data["pos"]
                
                # Check if clicking on a menu item using WindowMenu hitboxes
                clicked_index = self.menu.get_menu_index_at(mouse_pos)
                if clicked_index >= 0:
                    # Update menu index to the clicked item and log
                    runtime_globals.main_menu_index = clicked_index
                    runtime_globals.game_console.log(f"[SceneMainGame] Menu item {clicked_index} clicked")
                    # Don't return here - let handle_action_keys process the click action
                else:
                    # Check if any dying pet needs B presses - LCLICK in the
                    # pet area counts as a B press
                    dying_pet_saved = False
                    if self.is_mouse_in_pet_area(mouse_pos):
                        for pet in game_globals.pet_list:
                            if pet.death_save_b_counter > 0:
                                pet.death_save_b_counter -= 1
                                dying_pet_saved = True
                                if pet.death_save_b_counter == 0:
                                    runtime_globals.game_console.log(f"[Death Save] {pet.name} B-press requirement met (touch)!")
                    if not dying_pet_saved:
                        # Click directly on a pet toggles its selection (same
                        # as A on keyboard/joystick); clicking anywhere else
                        # outside the menu toggles the hearts view.
                        clicked_pet = self.get_pet_index_at(mouse_pos)
                        if clicked_pet >= 0:
                            self.toggle_pet_selection(clicked_pet)
                            runtime_globals.game_sound.play("menu")
                        else:
                            runtime_globals.show_hearts = not runtime_globals.show_hearts
                            runtime_globals.game_sound.play("menu")
                            runtime_globals.game_console.log(f"[SceneMainGame] Hearts view toggled: {runtime_globals.show_hearts}")
                    return
                
        # Handle event system inputs
        if self.event_stage > 0 and game_globals.event:
            if self.event_stage == 1 and event_type in ["A", "B", "LCLICK"]:
                # Alert stage - any button to proceed to animation
                self.event_stage = 2
                self.event_gift_timer = 0
                runtime_globals.game_sound.play("menu")
                runtime_globals.game_console.log(f"[Events] Proceeding to animation for event: {game_globals.event.name}")
                return
            elif self.event_stage == 2:
                # Animation stage input handling
                from models.game_event import EventType
                if game_globals.event.type == EventType.ITEM_PACKAGE:
                    gift_move_duration = 4 * constants.FRAME_RATE  # 4 seconds
                    if event_type in ["A", "LCLICK"] and self.event_gift_timer > gift_move_duration:  # Accept item after gift opens
                        # Complete event (cleanup handled in update_gift_animation)
                        pass  # Let the animation finish naturally
                    elif event_type in ["B", "RCLICK"]:
                        # Decline item - immediate cleanup
                        game_globals.event = None
                        game_globals.event_time = None
                        self.event_stage = 0
                        self.event_gift_timer = 0
                        runtime_globals.game_sound.play("menu")
                        runtime_globals.game_console.log("[Events] Declined event")
                        return
                else:
                    # Other event types - A to complete after 0.5 seconds
                    if event_type in ["A", "LCLICK"] and self.event_gift_timer > constants.FRAME_RATE // 2:
                        game_globals.event = None
                        game_globals.event_time = None
                        self.event_stage = 0
                        self.event_gift_timer = 0
                        runtime_globals.game_sound.play("menu")
                        runtime_globals.game_console.log("[Events] Completed event")
                        return
            # Return early if in event mode to prevent normal input processing
            if self.event_stage > 0:
                return

        # A pointer shaken back and forth is a shake too (no motion sensor
        # on a PC or a phone without one)
        if self._pointer_shaken(event_type, event_data):
            event_type = "SHAKE"

        if event_type == "Y" or event_type == "SHAKE":
            for pet in game_globals.pet_list:
                if pet.stage == 0:
                    pet.shake_counter += 1
                # Handle death save shake counter
                if pet.death_save_shake_counter > 0:
                    pet.death_save_shake_counter -= 1
                    if pet.death_save_shake_counter == 0:
                        runtime_globals.game_console.log(f"[Death Save] {pet.name} shake requirement met!")
            
        if event_type in ["B", "RCLICK"]:
            for pet in game_globals.pet_list:
                # Handle death save B-press counter
                if pet.death_save_b_counter > 0:
                    pet.death_save_b_counter -= 1
                    if pet.death_save_b_counter == 0:
                        runtime_globals.game_console.log(f"[Death Save] {pet.name} B-press requirement met!")

        if event_type == "SELECT":
            self.selection_mode = "pet" if self.selection_mode == "menu" else "menu"
            runtime_globals.game_sound.play("menu")
            runtime_globals.game_console.log(f"[SceneMainGame] Switched selection mode to {self.selection_mode}")
            return

        self.handle_debug_keys(event_type)

        if self.selection_mode == "menu":
            self.menu.move_selection(event_type)
            self.handle_action_keys(event_type)
        elif self.selection_mode == "pet":
            self.handle_pet_selection_keys(event_type)

    def handle_debug_keys(self, event_type) -> None:
        """
        Debugging shortcuts (debug mode): F11 plays the evolution cutscene
        with a stand-in pair (ui.evolution.demo_show), F12 opens the debug
        scene.
        """
        if event_type == "F11" and game_globals.configuration.debug_mode:
            from ui.evolution import demo_show
            runtime_globals.evolution_shows = [demo_show()]
            runtime_globals.game_sound.play("menu")
            change_scene("evolution")
            runtime_globals.game_console.log("[DEBUG] Playing the evolution cutscene demo")
        if event_type == "F12" and game_globals.configuration.debug_mode:
            # Open debug scene
            runtime_globals.game_sound.play("menu")
            change_scene("debug")
            runtime_globals.game_console.log("[DEBUG] Opening debug scene")

    def _pointer_shaken(self, event_type, event_data) -> bool:
        """Whether this pointer motion ends a shake: the mouse moved, or a
        finger dragged, quickly back and forth (the minigames' detector,
        ui.minigames.count_match.ShakeDetector, its reach in this screen's
        pixels). Only while something waits for a shake: an egg (PENC, PENOG
        and PENPROG eggs hatch shaken) or a death save (D-3, PEN*); otherwise
        a pointer moving about would never be read as one."""
        if event_type not in ("MOUSE_MOTION", "DRAG_MOTION"):
            return False
        pos = event_data.get("pos") if isinstance(event_data, dict) else None
        if pos is None:
            return False
        if not any(pet.stage == 0 or getattr(pet, "death_save_shake_counter", 0) > 0
                   for pet in game_globals.pet_list):
            self._shake_detector = None
            return False
        if getattr(self, "_shake_detector", None) is None:
            from ui.minigames.count_match import ShakeDetector
            self._shake_detector = ShakeDetector()
            self._shake_detector.shake_threshold = int(self._shake_detector.shake_threshold
                                                       * max(1.0, runtime_globals.UI_SCALE))
        return self._shake_detector.add_mouse_position(pos)

    def _any_pet_dying_or_dead(self):
        """Return True if any pet is dying or dead."""
        return any(pet.state == "dead" or getattr(pet, 'dying', False) for pet in game_globals.pet_list)

    def handle_action_keys(self, event_type) -> None:
        """
        Handles Enter, Escape, and equivalent GPIO button actions for menu selection.
        """
        index = runtime_globals.main_menu_index
        blocked = self._any_pet_dying_or_dead()

        if event_type in ["A", "LCLICK"]:
            self._press_menu(index, blocked)
        elif event_type == "B" and index >= 0:
            runtime_globals.game_sound.play("cancel")
            runtime_globals.main_menu_index = -1  # Deselect menu
        elif event_type in ["START", "RCLICK"] or (platform.system() == "Windows" and event_type == "B"):  # Maps to ESC (PC) & "START" button (Pi)
            if blocked:
                runtime_globals.game_sound.play("cancel")
                return
            # start_scene already plays the "menu" sound — playing "cancel"
            # here too made both sounds fire together.
            self.start_scene("settings")

        elif event_type == "L":  # Rotate screen upside-down
            runtime_globals.game_sound.play("menu")
            game_globals.configuration.rotated = True

        elif event_type == "R":
            runtime_globals.game_sound.play("menu")
            distribute_pets_evenly()

        elif event_type == "X":
            runtime_globals.game_sound.play("menu")
            runtime_globals.show_hearts = not runtime_globals.show_hearts


    def _press_menu(self, index: int, blocked: bool) -> None:
        """A press on icon *index* (ui.press's look, drawn by WindowMenu): what
        opens another scene waits for the press to end, what cannot be done
        now shakes, cleaning starts at once (it stays on this screen)."""
        if self.menu.pressing:
            # Already answered: no second sound from the game's input
            sound = runtime_globals.game_sound
            sound.play_requests = getattr(sound, "play_requests", 0) + 1
            return
        command = 0 <= index <= 8
        if blocked and index != 7:
            # Only library (index 7) is allowed when a pet is dying/dead
            runtime_globals.game_sound.play("cancel")
            if command:
                self.menu.refuse(index)
            return
        if not command:
            return
        if not self._menu_can_open(index):
            self.menu.refuse(index)
            self._open_menu_item(index)     # says why: its sound, its message
        elif index == 4 and not self._care_party():
            self.menu.press(index, sound=None)
            self._open_menu_item(index)
        else:
            self.menu.press(index, lambda: self._open_after_press(index))

    def _menu_can_open(self, index: int) -> bool:
        """Whether icon *index* would do something now (the checks of
        start_training, start_battle, start_cleaning, heal_sick_pets)."""
        if index == 2:
            return any(pet.can_train() for pet in get_selected_pets())
        if index == 3:
            fighters = [pet for pet in get_selected_pets() if pet.can_battle()]
            return bool(fighters) and not over_field_limit(fighters)
        if index == 4:
            # With a DinoKun or a Tamagotchi in the party it opens the Care scene
            return self._care_party() or (bool(game_globals.poop_list) and self._can_flush())
        if index == 6:
            return any(ailments.ailing(pet) for pet in game_globals.pet_list)
        return True

    def _open_after_press(self, index: int) -> None:
        """The press is over: open the icon, unless the game moved on during it."""
        if runtime_globals.game_state_update:
            return
        if index != 7 and self._any_pet_dying_or_dead():
            return
        self._open_menu_item(index)

    def _open_menu_item(self, index: int) -> None:
        if index == 0:
            self.start_scene("status")
        elif index == 1:
            self.start_scene("feeding")
        elif index == 2:
            self.start_training()
        elif index == 3:
            self.start_battle()
        elif index == 4:
            if self._care_party():
                self.start_scene("care")
            else:
                self.start_cleaning()
        elif index == 5:
            self.start_scene("sleepmenu")
        elif index == 6:
            self.heal_sick_pets()
        elif index == 7:
            self.start_scene("library")
        elif index == 8:
            self.start_connect()

    def start_scene(self, scene_name: str) -> None:
        """
        Helper to start a new scene.
        Forces all non-sleeping/non-dead pets to idle before switching.
        """
        # Force non-sleeping/dead pets to idle to cancel eating/other animations
        for pet in game_globals.pet_list:
            if pet.state not in ("nap", "dead") and not pet.should_sleep():
                pet.set_state("idle")
        runtime_globals.game_sound.play("menu")
        runtime_globals.game_state = scene_name
        runtime_globals.game_state_update = True
        runtime_globals.game_console.log(f"[SceneMainGame] Switched to {scene_name}")

    def handle_pet_selection_keys(self, event_type) -> None:
        total_pets = len(game_globals.pet_list)

        if event_type == "LEFT":
            self.pet_selection_index = (self.pet_selection_index - 1) % total_pets
            runtime_globals.game_sound.play("menu")

        elif event_type == "RIGHT":
            self.pet_selection_index = (self.pet_selection_index + 1) % total_pets
            runtime_globals.game_sound.play("menu")

        elif event_type == "A":
            self.toggle_pet_selection(self.pet_selection_index)
            runtime_globals.game_sound.play("menu")


    def toggle_pet_selection(self, pet_index: int) -> None:
        """
        Toggles pet selection on Enter press.
        """
        pet = game_globals.pet_list[pet_index]
        if pet in runtime_globals.selected_pets:
            runtime_globals.selected_pets.remove(pet)
            runtime_globals.game_console.log(f"[SceneMainGame] Deselected {pet.name}")
        else:
            runtime_globals.selected_pets.append(pet)
            runtime_globals.game_console.log(f"[SceneMainGame] Selected {pet.name}")

    def start_training(self) -> None:
        """
        Checks if training is possible and starts it.
        """
        can_train = any(pet.can_train() for pet in get_selected_pets())
        if can_train:
            self.start_scene("training")
        else:
            runtime_globals.game_sound.play("cancel")
            runtime_globals.game_console.log("[SceneMainGame] Cannot start training: no eligible pets.")

    def start_battle(self) -> None:
        """
        Checks if battle is possible and starts it.
        """
        fighters = [pet for pet in get_selected_pets() if pet.can_battle()]
        if over_field_limit(fighters):
            # One lane each on the battle screen: the player chooses who
            # fights here, on the main screen, where Digimon are selected.
            runtime_globals.game_sound.play("cancel")
            runtime_globals.game_message.add_slide(field_limit_note("battle"), (255, 255, 0))
            self.selection_mode = "pet"
            runtime_globals.game_console.log(
                f"[SceneMainGame] Cannot start battle: {len(fighters)} Digimon, "
                f"{constants.FIELD_LIMIT} at most.")
            return
        can_train = bool(fighters)
        if can_train:
            self.start_scene("battle")
        else:
            runtime_globals.game_sound.play("cancel")
            runtime_globals.game_console.log("[SceneMainGame] Cannot start battle: no eligible pets.")

    def start_connect(self) -> None:
        """
        Opens the Shop scene (UI rework 3.0: the Connect scene's successor).
        """
        self.start_scene("shop")

    def start_cleaning(self, sound=True) -> None:
        """
        Starts the screen cleaning action if there are poops. A device that
        refuses to flush while the Digimon sleeps (`care_flush_blocked_sleeping`:
        the Digimon Mini) refuses it while every pet sleeps on one. *sound*
        False: the Care scene's CLEAN, whose tag already played it.
        """
        if not game_globals.poop_list or not self._can_flush():
            if sound:
                runtime_globals.game_sound.play("cancel")
            return
        if sound:
            runtime_globals.game_sound.play("menu")
        self.cleaning = True
        self.cleaning_x = runtime_globals.SCREEN_WIDTH

    @staticmethod
    def _care_party() -> bool:
        """Whether the poop button opens the Care scene: a hatched, living
        `_kun` pet (a DinoKun) or one with Discipline (a Tamagotchi) is in
        the party (scenes.scene_care, 2026-12-18). Without one the button
        flushes here, as it always has."""
        from utils import discipline
        from utils.kun_format import is_kun_pet
        return any(pet.stage > 0 and pet.state != "dead"
                   and (is_kun_pet(pet) or discipline.shown(get_module(pet.module)))
                   for pet in game_globals.pet_list)

    @staticmethod
    def _can_flush() -> bool:
        """A pet awake, or a sleeping one whose module does not refuse it."""
        pets = [p for p in game_globals.pet_list if p.state != "dead"]
        return not pets or any(
            p.state != "nap" or not getattr(get_module(p.module), "care_flush_blocked_sleeping", False)
            for p in pets)

    def heal_sick_pets(self) -> None:
        """
        The heal icon: opens the healing scene whenever a Digimon is sick or
        injured (owner, 2026-11-20: always, also with one kind only; the dose
        is given there, scenes.scene_healing.give_dose). Nobody ailing:
        cancel.
        """
        if not any(ailments.ailing(pet) for pet in game_globals.pet_list):
            runtime_globals.game_sound.play("cancel")
            runtime_globals.game_console.log("[SceneMainGame] No sick pets to heal.")
            return
        self.start_scene("healing")
