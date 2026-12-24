"""
The Shop scene's stock (UI rework 3.0, scenes.scene_shop): what each shelf
sells and what buying it does. Nothing here draws.

Omninet's shelves (MODULES, ITEMS, GAMEPLAY, COSMETICS, SPECIALS) are the
old Connect scene's five shop views (connect_views/shop_*_view.py, removed
2026-11-21 and backed up under utilities/backups/) without their
screens: the same listing calls, the same
purchase and download steps, the same saves. What changed for the player: a
purchase of something that is downloaded (a module, a background) downloads it
at once, with no second button.

A device's shops (shop.json, utils.currency_utils) are shelves too: one a
shop that is open to the party, sold for the device's own currency.

A shelf loads its listing on a worker thread the first time it is shown, and a
purchase or a download runs on one as well: the picture reads ``status``,
``Good.state`` / ``busy`` / ``progress`` and ``Stock.line``; ``Stock.stamp``
grows whenever one of them changed.
"""
import base64
import io
import os
import threading
import time

import pygame

from core import game_globals, runtime_globals
from services.omninet_service import omninet_service
from services.shop_image_cache import shop_image_cache
from utils import currency_utils

COINS, POINTS = "coins", "contribution_points"
NAMES = {"modules": "MODULES", "items": "ITEMS", "gameplay": "GAMEPLAY", "cosmetics": "COSMETICS",
         "specials": "SPECIALS"}
BLURBS = {"modules": "new devices to raise", "items": "items for your Digimon", "gameplay": "minigames",
          "cosmetics": "backgrounds", "specials": "bought with contribution points"}
#: The kinds of Special this Omnipet can use
SUPPORTED_SPECIALS = ("background",)


#: What a PNG file starts with (a downloaded picture is checked before it is saved)
_PNG = b"\x89PNG\r\n\x1a\n"


def log(text):
    runtime_globals.game_console.log(f"[Shop] {text}")


def balance(currency, module=None):
    if module is not None:
        return currency_utils.get_balance(module.name, currency)
    if currency == POINTS:
        return int(getattr(game_globals, "contribution_points", 0) or 0)
    return int(getattr(game_globals, "coins", 0) or 0)


def signed_in():
    return omninet_service.is_logged_in()


def _picture(raw):
    try:
        return pygame.image.load(io.BytesIO(raw)).convert_alpha() if raw else None
    except Exception:
        return None


def _local_picture(path):
    try:
        if path and os.path.exists(path):
            from utils.asset_utils import image_load
            return image_load(path).convert_alpha()
    except Exception as exc:
        log(f"picture {path}: {exc}")
    return None


class Good:
    """One thing on a shelf."""

    def __init__(self, shelf, good_id, name, price, by="", description="", version=""):
        self.shelf = shelf
        self.id = good_id
        self.name = name or "Unknown"
        self.price = max(0, int(price or 0))
        self.by = by
        self.version = version
        self.description = description or ""
        self.art = None             # the selection's picture
        self.big = None             # the card's wide picture (a module's logo)
        self.frames = None          # a minigame's icon playing: (pictures, ms a frame)
        self.count = None           # how many the player holds (re-buyable goods)
        #: "buy", "get" (the player's, not on this Omnipet yet), "update",
        #: "owned", or "closed" (cannot be bought here: ``why``)
        self.state = "buy"
        self.why = ""
        self.busy = None            # what is happening to it ("Buying", "Downloading 40%")
        self.progress = None        # 0-1 while a download reports one
        self.got_t = -9.0           # when it was got (time.time(): the hop)
        self.data = None            # the shelf's own record of it

    @property
    def currency(self):
        return self.shelf.currency_of(self)


class Shelf:
    key = ""
    name = ""
    blurb = ""
    currency = COINS
    module = None                  # a device's shop: its module
    icon = None                    # a device's shop: its own picture (48x48), or None

    def __init__(self, stock):
        self.stock = stock
        self.goods = []
        #: "idle" (not asked for yet), "loading", "ready", "failed"
        self.status = "idle"

    # ---- what the picture asks
    def currency_of(self, good):
        return self.currency

    def balance(self):
        return balance(self.currency, self.module)

    def closed(self):
        """Why the shelf cannot be used now ("" when it can)."""
        if game_globals.is_free_mode():
            return f"{self.name} is for Progress Mode. Free Mode has every module for free."
        if not signed_in():
            return "Sign in to Omninet to open this shelf."
        return ""

    def price(self, good):
        return good.price

    def label(self, good):
        """The good's button: (text, whether it can be pressed)."""
        if good.busy:
            return "...", False
        if good.state == "owned":
            return "OWNED", False
        if good.state == "closed":
            return "CLOSED", False
        if good.state == "get":
            return "GET", True
        if good.state == "update":
            return "UPDATE", True
        return ("GET" if self.price(good) <= 0 else "BUY"), True

    def asks(self, good):
        """BUY opens the panel: a price to pay that the player can pay."""
        return (good.state == "buy" and not good.busy and self.price(good) > 0
                and balance(good.currency, self.module) >= self.price(good))

    def short(self, good):
        """How much the player lacks for *good* (0: enough, or nothing to pay)."""
        if good.state != "buy":
            return 0
        return max(0, self.price(good) - balance(good.currency, self.module))

    # ---- loading
    def show(self):
        """The shelf is on screen: load it if it never was (or failed)."""
        if self.status in ("idle", "failed") and not self.closed():
            self.status = "loading"
            self.stock.touch()
            threading.Thread(target=self._load_safely, daemon=True).start()

    def _load_safely(self):
        try:
            goods = self.load()
        except Exception as exc:
            log(f"{self.key}: loading failed: {exc}")
            goods = None
        if goods is None:
            self.status = "failed"
        else:
            self.goods = goods
            self.status = "ready"
        self.stock.touch()
        if goods:
            try:
                self.load_art(goods)
            except Exception as exc:
                log(f"{self.key}: art: {exc}")

    def load(self):
        """The shelf's goods (worker thread); None when the listing failed."""
        return []

    def load_art(self, goods):
        """The goods' pictures, one after another (worker thread)."""

    def focus(self, good):
        """*good* is the one shown large: what only that needs."""

    # ---- buying
    def press(self, good):
        """A on *good*'s button (after the panel, where it asks). False when
        nothing could be done."""
        if good.busy or self.stock.busy is not None:
            return False
        if good.state in ("owned", "closed"):
            self.stock.say(good.why or f"{good.name} is already yours", sound="cancel")
            return False
        lacking = self.short(good)
        if lacking:
            self.stock.say(self.short_line(good, lacking), sound="cancel")
            return False
        self.stock.busy = good
        good.busy = "Buying" if good.state == "buy" else "Downloading"
        good.progress = None
        self.stock.touch()
        threading.Thread(target=self._work_safely, args=(good,), daemon=True).start()
        return True

    def short_line(self, good, lacking):
        word = "points" if good.currency == POINTS else "coins"
        return f"{lacking} {word} short for {good.name}"

    def _work_safely(self, good):
        try:
            line = self.work(good)
            good.got_t = time.time()
            self.stock.say(line or f"{good.name} is ready", sound="happy2")
        except ShopError as exc:
            self.stock.say(str(exc), sound="cancel")
        except Exception as exc:
            log(f"{self.key}: {good.name}: {exc}")
            self.stock.say("Error, try again", sound="cancel")
        finally:
            good.busy = None
            good.progress = None
            self.stock.busy = None
            self.stock.touch()

    def work(self, good):
        """Buy and/or fetch *good* (worker thread); the line to show, or
        raise ShopError."""

    def purchase(self, good, kind):
        """Omninet's purchase of *good*; the balance the server left is kept."""
        ok, message = omninet_service.purchase_item(kind, good.id)
        if not ok:
            raise ShopError(message or "Purchase refused")
        if good.currency == POINTS:
            left = omninet_service.last_points_remaining
            game_globals.contribution_points = (left if left is not None
                                                else game_globals.contribution_points - good.price)
        else:
            # the balance the server left, not the listed price
            left = omninet_service.last_coins_remaining
            game_globals.coins = left if left is not None else game_globals.coins - good.price
        self.stock.touch()


class ShopError(Exception):
    """A purchase or download that did not happen; its text is shown."""


# --------------------------------------------------------------------- MODULES
class ModuleShelf(Shelf):
    key = "modules"

    def closed(self):
        # Free Mode has the modules without an account
        if game_globals.is_free_mode() or signed_in():
            return ""
        return "Sign in to Omninet to open this shelf."

    def price(self, good):
        return 0 if game_globals.is_free_mode() else good.price

    def _state(self, good):
        from utils import game_version
        from utils.module_utils import needs_newer_game_text
        data = good.data if isinstance(good.data, dict) else {}
        good.why = ""
        installed = runtime_globals.game_modules.get(good.name)
        owned = game_globals.is_free_mode() or game_globals.purchases.owns_module(good.id)
        # No version of it this game can run (Omninet's ``compatible``, or
        # a minimum the game does not meet): greyed with the game it needs,
        # not hidden, so the player learns an update is worth having.
        if data.get("compatible") is False or not game_version.satisfies(data.get("min_game_version")):
            good.why = needs_newer_game_text(data.get("min_game_version")
                                             or data.get("latest_min_game_version"))
            return "owned" if owned and installed is not None else "closed"
        if not owned:
            return "buy"
        if installed is None:
            return "get"
        latest = data.get("latest_version")
        if latest and str(latest) != str(good.version) \
                and not game_version.satisfies(data.get("latest_min_game_version")):
            # A newer version, made for a newer game
            good.why = f"{latest}: {needs_newer_game_text(data.get('latest_min_game_version'))}"
        return "owned" if str(installed.version) == str(good.version) else "update"

    def load(self):
        ok, data = omninet_service.get_shop_modules()
        if not ok:
            return None
        goods = []
        for mod in data or []:
            author = mod.get("author") or mod.get("owner_nickname", "")
            good = Good(self, mod.get("id", ""), mod.get("name", "Unknown"), mod.get("price", 0),
                        by=f"by {author}" if author else "", description=mod.get("description", ""),
                        version=str(mod.get("version", "1.0")))
            good.data = mod
            good.state = self._state(good)
            goods.append(good)
        return goods

    def _sprite(self, good, kind, file_name):
        cached = shop_image_cache.get(good.id, kind)
        if cached is not None:
            return cached
        installed = runtime_globals.game_modules.get(good.name)
        surface = None
        if installed is not None and getattr(installed, "folder_path", None):
            surface = _local_picture(os.path.join(installed.folder_path, file_name))
        if surface is None:
            surface = omninet_service.get_module_sprite(good.id, kind)
        if surface is not None:
            shop_image_cache.put(good.id, kind, surface)
        return surface

    def load_art(self, goods):
        for good in goods:
            if good.art is None:
                good.art = self._sprite(good, "icon", "BattleIcon.png")
                self.stock.touch()

    def focus(self, good):
        if good.big is not None or getattr(good, "_logo", False):
            return
        good._logo = True

        def fetch():
            try:
                good.big = self._sprite(good, "logo", "logo.png")
                self.stock.touch()
            except Exception as exc:
                log(f"logo {good.name}: {exc}")
        threading.Thread(target=fetch, daemon=True).start()

    def work(self, good):
        free = game_globals.is_free_mode()
        if good.state == "buy":
            self.purchase(good, "module")
            game_globals.purchases.add_module(good.id, good.name)
            game_globals.save()
            if good.price <= 0:
                # The free first module is spent: the others' prices changed
                self._reprice()
        good.state = self._state(good)
        good.busy = "Downloading"
        self.stock.touch()
        self._download(good, mark_owned=free)
        good.state = self._state(good)
        return f"{good.name} is installed"

    def _reprice(self):
        ok, modules = omninet_service.get_shop_modules()
        if not ok:
            return
        prices = {m.get("id"): m.get("price") for m in modules or [] if isinstance(m, dict)}
        for good in self.goods:
            if isinstance(prices.get(good.id), int):
                good.price = prices[good.id]

    def _download(self, good, mark_owned):
        from utils.module_utils import get_modules_dir, load_modules
        from utils.module_utils import install_zip_into, safe_module_folder

        def progress(pct, _done, _total):
            good.busy, good.progress = f"Downloading {pct}%", pct / 100.0
            self.stock.touch()

        def sync_progress(text, done=None, total=None):
            # The sprite sync is several round trips long: something moves
            detail = text.split(": ", 1)[-1]
            good.busy = f"{done * 100 // total}% {detail}" if total else detail.capitalize()
            good.progress = (done / total) if total else None
            self.stock.touch()

        ok, data = omninet_service.download_module_zip(good.id, progress_cb=progress)
        if not ok or not isinstance(data, (bytes, bytearray)):
            log(f"download failed for {good.name}: {data if isinstance(data, str) else ''}")
            raise ShopError("Download failed, try again")
        target = os.path.join(get_modules_dir(), safe_module_folder(good.name, good.id))
        if not install_zip_into(target, bytes(data), good.name):
            from utils import module_utils
            raise ShopError(module_utils.last_install_refusal or "Install failed, try again")
        if mark_owned:
            game_globals.purchases.add_module(good.id, good.name)
            game_globals.save()
        # The new module shows everywhere (the egg selection, the Library...)
        try:
            load_modules()
        except Exception as exc:
            log(f"load_modules() failed after the install: {exc}")
        # Its sprites from the Digimon Database, when that can be reached
        try:
            from services.sprite_sync_service import sprite_sync_service
            module = runtime_globals.game_modules.get(good.name)
            if module is not None and sprite_sync_service.is_available():
                good.busy, good.progress = "Checking sprites", None
                self.stock.touch()
                count = sprite_sync_service.update_module(module, progress_cb=sync_progress)
                log(f"sprite sync for {good.name}: {count} updated")
        except Exception as exc:
            log(f"sprite sync failed: {exc}")


# ----------------------------------------------------------------------- ITEMS
class ItemShelf(Shelf):
    key = "items"

    def load(self):
        from utils.module_utils import shop_item_effect_known
        ok, data = omninet_service.get_shop_items()
        if not ok:
            return None
        goods = []
        for row in data or []:
            item_id = row.get("id", "")
            sprite_name = row.get("sprite_name") or row.get("icon") or ""
            # What the inventory needs to show and use the item (it works on
            # every Digimon, whatever its module)
            json_data = row.get("json_data") or {}
            meta = game_globals.shop_items_data.setdefault(item_id, {})
            meta.update({"id": item_id, "name": row.get("name", "Unknown"),
                         "description": row.get("description", ""), "sprite_name": sprite_name,
                         "cross_module": True})
            # The listing carries no effect; keep one fetched after a purchase
            if json_data or not shop_item_effect_known(meta):
                meta.update({"effect": json_data.get("effect", ""), "status": json_data.get("status", ""),
                             "amount": json_data.get("amount", 1), "boost_time": json_data.get("boost_time", 0),
                             "protocol_value": json_data.get("protocol_value", 0),
                             "attack_sprite": json_data.get("attack_sprite", 0),
                             "digisoul": json_data.get("digisoul", "")})
            good = Good(self, item_id, row.get("name", "Unknown"), row.get("price", 0), by="Item",
                        description=row.get("description", ""))
            good.count = game_globals.purchases.get_item_quantity(item_id)
            good.data = sprite_name
            goods.append(good)
        return goods

    def load_art(self, goods):
        for good in goods:
            art = _local_picture(os.path.join("assets", "items", good.data.lower())) if good.data else None
            if art is None:
                art = shop_image_cache.get(good.id, "icon", kind="item")
            if art is None:
                art = omninet_service.get_shop_sprite("item", good.id)
                if art is not None:
                    shop_image_cache.put(good.id, "icon", art, kind="item")
            good.art = art
            self.stock.touch()

    def work(self, good):
        from utils.module_utils import ensure_shop_item_data, ensure_shop_item_icon
        self.purchase(good, "item")
        # One item for this purchase row (the account sync then does not
        # count it again), and its effect from the server
        game_globals.purchases.apply_item_purchase(good.id, omninet_service.last_purchase_id)
        ensure_shop_item_data(good.id)
        ensure_shop_item_icon(good.id)
        game_globals.save()
        good.count = game_globals.purchases.get_item_quantity(good.id)
        return f"{good.name} is in your inventory (x{good.count})"


# -------------------------------------------------------------------- GAMEPLAY
class GameplayShelf(Shelf):
    key = "gameplay"

    def load(self):
        from training.training_modes import TRAINING_GAMEPLAY_IDS
        from ui import minigame_icons
        ok, data = omninet_service.get_shop_gameplay()
        if not ok:
            return None
        keys = {gameplay_id: key for key, gameplay_id in TRAINING_GAMEPLAY_IDS.items()}
        goods = []
        for row in data or []:
            good = Good(self, row.get("id", ""), row.get("name", "Unknown"), row.get("price", 0),
                        by="Minigame, shaken" if row.get("requires_accelerometer") else "Minigame",
                        description=row.get("description", ""))
            if game_globals.purchases.owns_gameplay(good.id):
                good.state = "owned"
            icon = None
            if keys.get(good.id):
                # A gameplay that is not a training minigame has no icon
                try:
                    icon = minigame_icons.load_icon(keys[good.id])
                except Exception:
                    icon = None
            if icon:
                good.art = icon[0]
                good.frames = (icon[2], icon[3]) if icon[2] else None
            goods.append(good)
        return goods

    def work(self, good):
        self.purchase(good, "gameplay")
        game_globals.purchases.add_gameplay(good.id)
        game_globals.save()
        good.state = "owned"
        return f"{good.name} is in Training"


# ------------------------------------------------------------------- COSMETICS
class CosmeticShelf(Shelf):
    key = "cosmetics"

    def _state(self, good):
        if not game_globals.purchases.owns_cosmetic(good.id):
            return "buy"
        return "owned" if good.id in game_globals.shop_backgrounds else "get"

    def load(self):
        ok, data = omninet_service.get_shop_cosmetics()
        if not ok:
            return None
        goods = []
        for row in data or []:
            kind = row.get("cosmetic_type") or row.get("type", "Background")
            good = Good(self, row.get("id", ""), row.get("name", "Unknown"), row.get("price", 0),
                        by=str(kind).capitalize(), description=row.get("description")
                        or "A background for the main screen.")
            good.data = dict(row, sprite_name=row.get("sprite_name") or row.get("preview") or "",
                             cosmetic_type=kind)
            good.state = self._state(good)
            goods.append(good)
        return goods

    def load_art(self, goods):
        for good in goods:
            name = good.data["sprite_name"]
            art = _local_picture(os.path.join("assets", "ui", "backgrounds", name)) if name else None
            if art is None:
                art = shop_image_cache.get(good.id, "preview", kind="cosmetic")
            if art is None:
                art = omninet_service.get_shop_sprite("cosmetic", good.id)
                if art is not None:
                    shop_image_cache.put(good.id, "preview", art, kind="cosmetic")
            good.art = art
            self.stock.touch()

    def work(self, good):
        if good.state == "buy":
            self.purchase(good, "cosmetic")
            game_globals.purchases.add_cosmetic(good.id)
            game_globals.save()
            good.state = self._state(good)
        good.busy = "Downloading"
        self.stock.touch()
        self._download(good)
        good.state = self._state(good)
        return f"{good.name}: Settings > Background"

    def _download(self, good):
        """The background's pictures into the player's save folder, listed in
        game_globals.shop_backgrounds for the Settings' background choice."""
        row = good.data
        ok, data = omninet_service.download_cosmetic(good.id)
        if not ok or not isinstance(data, dict):
            raise ShopError("Download failed, try again")
        if str(row.get("cosmetic_type") or "").lower() != "background":
            return
        # the player's own save folder: bought per account
        out_dir = os.path.join(game_globals.get_save_dir(), "cosmetics", "backgrounds")
        os.makedirs(out_dir, exist_ok=True)
        sprites = data.get("sprites") or {}
        if not sprites:
            base = row["sprite_name"]
            sprites = {f"{base if base.startswith('bg_') else 'bg_' + base}.png": ""}
        saved, preview = {}, None
        for sprite_name, b64 in sprites.items():
            try:
                raw = base64.b64decode(b64 or "")
            except Exception:
                raw = b""
            surface = _picture(raw)
            if surface is None:
                # Omninet's download names the files but leaves their pictures
                # empty: the shop's own picture of the background stands in
                if preview is None:
                    preview = omninet_service.get_shop_sprite_bytes("cosmetic", good.id) or b""
                raw = preview
                surface = _picture(raw)
            if surface is None:
                continue
            path = os.path.join(out_dir, sprite_name)
            with open(path, "wb") as handle:
                handle.write(raw)
            saved[sprite_name] = path
            shop_image_cache.put(good.id, sprite_name, surface, kind="background")
        if not saved:
            log(f"{good.name}: the download has no picture")
            raise ShopError("Download failed, try again")
        game_globals.shop_backgrounds[good.id] = {
            "id": good.id, "name": good.name, "label": good.name, "sprite_name": row["sprite_name"],
            "day_night": bool(row.get("day_night", True)), "high_res": bool(row.get("high_res", False)),
            "sprite_paths": saved}
        try:
            game_globals.save()
        except Exception:
            pass


# -------------------------------------------------------------------- SPECIALS
def save_background_special(special_id, name, data):
    """Write a downloaded background Special's pictures into the player's save
    folder and register it with the shop's backgrounds. Returns the number of
    pictures saved (0: nothing usable, nothing registered)."""
    out_dir = os.path.join(game_globals.get_save_dir(), "cosmetics", "backgrounds")
    os.makedirs(out_dir, exist_ok=True)
    saved = {}
    for file_name, b64 in (data.get('sprites') or {}).items():
        file_name = os.path.basename(str(file_name))
        if not file_name.lower().endswith('.png'):
            continue
        try:
            raw = base64.b64decode(b64 or "")
        except Exception:
            continue
        if not raw.startswith(_PNG):
            continue
        path = os.path.join(out_dir, file_name)
        with open(path, 'wb') as fh:
            fh.write(raw)
        saved[file_name] = path
    if not saved:
        return 0
    game_globals.shop_backgrounds[special_id] = {
        'id': special_id,
        'name': name,
        'label': (data.get('json_data') or {}).get('label') or name,
        'sprite_name': data.get('sprite_name') or '',
        'day_night': bool(data.get('day_night')),
        'high_res': bool(data.get('high_res')),
        'sprite_paths': saved,
        'source': 'special',
    }
    game_globals.save()
    return len(saved)


class SpecialShelf(Shelf):
    key = "specials"
    currency = POINTS

    def currency_of(self, good):
        return POINTS if (good.data or {}).get("currency") == POINTS else COINS

    def _state(self, good):
        if not game_globals.purchases.owns_special(good.id):
            return "buy" if good.data["special_type"] in SUPPORTED_SPECIALS else "closed"
        return "owned" if good.id in game_globals.shop_backgrounds else "get"

    def load(self):
        # Points are earned on the Database, outside the game: read the
        # balances afresh each time the shelf loads
        ok, info = omninet_service.refresh_user_info()
        if ok and isinstance(info, dict) and info.get("contribution_points") is not None:
            game_globals.contribution_points = int(info["contribution_points"])
            if info.get("coins") is not None:
                game_globals.coins = int(info["coins"])
        ok, data = omninet_service.get_shop_specials()
        if not ok:
            return None
        goods = []
        for row in data or []:
            kind = (row.get("special_type") or "").lower()
            words = "Premium background" if kind == "background" else kind.capitalize() or "Special"
            description = row.get("description") or ""
            if kind == "background" and row.get("day_night"):
                description = description or "Changes with the hour: day, dusk and night."
            good = Good(self, str(row.get("id", "")), row.get("name", "Unknown"), row.get("price", 0), by=words,
                        description=description)
            good.data = dict(row, special_type=kind, currency=row.get("currency") or COINS)
            good.state = self._state(good)
            good.why = "Needs a newer Omnipet" if good.state == "closed" else ""
            goods.append(good)
        return goods

    def load_art(self, goods):
        for good in goods:
            if good.data["special_type"] != "background":
                continue
            art = shop_image_cache.get(good.id, "preview", kind="special")
            if art is None:
                art = omninet_service.get_special_preview(good.id, small=True)
                if art is not None:
                    shop_image_cache.put(good.id, "preview", art, kind="special")
            good.art = art
            self.stock.touch()

    def work(self, good):
        if good.state == "buy":
            self.purchase(good, "special")
            game_globals.purchases.add_special(good.id)
            game_globals.save()
            good.state = self._state(good)
        # A bought background is no use until it is on this device
        good.busy = "Downloading"
        self.stock.touch()
        ok, data = omninet_service.download_special(good.id)
        if not ok or not isinstance(data, dict):
            raise ShopError("Download failed, try again")
        if (data.get("special_type") or good.data["special_type"]) == "background":
            if not save_background_special(good.id, good.name, data):
                log(f"{good.name}: the download has no picture")
                raise ShopError("Download failed, try again")
        good.state = self._state(good)
        return f"{good.name}: Settings > Background"


# ------------------------------------------------------------- a device's shop
class DeviceShelf(Shelf):
    """One shop of a party module's shop.json, sold for the module's own
    currency (utils.currency_utils). Nothing is fetched: its goods are read
    when it is shown, and buying is immediate."""

    def __init__(self, stock, module, shop):
        super().__init__(stock)
        self.module, self.shop = module, shop
        self.key = f"{module.name}/{shop.get('name', '')}"
        self.name = str(shop.get("name", "Shop")).upper()
        self.title = str(shop.get("name", "Shop"))
        self.blurb = f"the {module.name}'s own shop"
        self.currency = shop.get("currency", "")
        self.icon = _local_picture(os.path.join(module.folder_path, "icons", f"{shop.get('icon')}.png")) \
            if shop.get("icon") else None
        self.device_icon = _local_picture(os.path.join(module.folder_path, "BattleIcon.png"))

    def closed(self):
        return ""

    def minutes_left(self):
        """Minutes a visiting shop (event_only) stays open; None for a shop
        that is simply open."""
        if not self.shop.get("event_only"):
            return None
        until = ((getattr(game_globals, "shop_access", None) or {}).get(self.module.name, {})
                 .get(self.shop.get("name")))
        if not until:
            return None
        return max(0, int((until - time.time() + 59) // 60))

    def show(self):
        self.goods = self.load()
        self.status = "ready"
        self.stock.touch()

    def load(self):
        from utils.inventory_utils import get_inventory_value
        goods = []
        for offer in currency_utils.shop_stock(self.module, self.shop):
            good = Good(self, f"{offer.kind}:{offer.name}", offer.name, offer.price, by=self.title,
                        description=offer.description)
            good.data = offer
            good.art = self._art(offer)
            if offer.kind == "item":
                good.count = get_inventory_value(offer.item.id)
            goods.append(good)
        return goods

    def _art(self, offer):
        try:
            if offer.kind == "item":
                name = offer.item.sprite_name
                name = name if str(name).lower().endswith(".png") else f"{name}.png"
                art = _local_picture(os.path.join(self.module.folder_path, "items", name))
                # every item's frame the same size, as the inventory draws them
                from ui import pixel_art
                return pixel_art.fit_icon(art, 48) if art is not None else None
            if offer.kind == "card":
                from utils.card_utils import load_card_sprite
                return load_card_sprite(self.module.name, offer.card, "front", 48, 48)
            return _local_picture(os.path.join(self.module.folder_path, offer.pack.get("sprite") or ""))
        except Exception as exc:
            log(f"{self.key}: art of {offer.name}: {exc}")
            return None

    def unit(self):
        return currency_utils.currency_unit(self.module.name, self.currency)

    def amount(self, value):
        return currency_utils.format_amount(self.module.name, self.currency, value)

    def short_line(self, good, lacking):
        return f"{self.amount(lacking)} short for {good.name}"

    def press(self, good):
        from utils.inventory_utils import MAX_ITEM_STACK, get_inventory_value, is_full
        offer = good.data
        if offer.kind == "item" and is_full(offer.item.id):
            self.stock.say(f"You have {MAX_ITEM_STACK} {good.name}", sound="cancel")
            return False
        cards = currency_utils.buy(self.module, self.shop, offer)
        if cards is None:
            self.stock.say(self.short_line(good, self.short(good)), sound="fail")
            return False
        good.got_t = time.time()
        log(f"bought {offer.name} for {offer.price} {self.currency} at {self.shop.get('name')}")
        if offer.kind == "card_pack":
            from utils.card_utils import announce_cards
            announce_cards(cards, self.module.name, offer.pack.get("id"))
            self.stock.say(f"{good.name} opened: {len(cards)} card{'s' if len(cards) != 1 else ''}", sound="happy2")
        elif offer.kind == "card":
            self.stock.say(f"{good.name} card obtained", sound="happy2")
        else:
            good.count = get_inventory_value(offer.item.id)
            self.stock.say(f"{good.name} is in your inventory (x{good.count})", sound="happy2")
        self.stock.touch()
        return True


# ------------------------------------------------------------------- the stock
class Stock:
    """Every shelf the Shop has now: Omninet's five, then the party's
    devices' open shops, a row a device."""

    def __init__(self):
        self.stamp = 0
        self.busy = None                # the good being bought or downloaded
        self.line, self.line_t = "", -9.0
        self._sound = None
        self.online = []
        for cls in (ModuleShelf, ItemShelf, GameplayShelf, CosmeticShelf, SpecialShelf):
            shelf = cls(self)
            shelf.name, shelf.blurb = NAMES[shelf.key], BLURBS[shelf.key]
            self.online.append(shelf)
        #: [(module, [DeviceShelf, ...]), ...] in the party's order
        self.devices = []
        groups = {}
        for module, shop in currency_utils.party_shops():
            if module.name not in groups:
                groups[module.name] = []
                self.devices.append((module, groups[module.name]))
            groups[module.name].append(DeviceShelf(self, module, shop))

    def touch(self):
        self.stamp += 1

    def say(self, line, sound=None):
        """A line for the description bar (any thread); its sound is played
        by the scene's thread (``take_sound``)."""
        self.line, self.line_t = line, time.time()
        self._sound = sound
        self.touch()

    def take_sound(self):
        sound, self._sound = self._sound, None
        return sound

    def current_line(self, seconds=2.6):
        return self.line if self.line and time.time() - self.line_t < seconds else ""
