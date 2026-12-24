# UI crawl findings

Bugs the release crawlers found in the reworked scenes (UI rework 3.0), 2026-11-29, while the crawlers were brought
up to the new UI: `tests/release/menu_crawl.py` (every screen by keyboard and by touch, UI-01..UI-06, UI-10),
`tests/release/scene_sweep.py` (every scene at every resolution) and `tests/release/full_crawl.py` (every scene in
every state). Strike an entry through with the date when it is fixed.

## Bugs

### 1. ~~A tap on the open shelf's tab plays no sound (UI-06)~~ Fixed 2026-11-29

`ShopBoard._click_tab` answers the open shelf's tab with "cancel", as the Library does.

- **What:** inside a shop (SHOP > a module's shop, or OMNINET), tapping or clicking the tab of the shelf already open
  does nothing and plays nothing. Every other tap answers with "menu" or "cancel". The tab's hit goes through
  `press.then(..., wait=True)`, which claims the press's sound (`ui.press.play(claim=True)`: `VirtualPetGame.dispatch_input`
  then does not answer it with "cancel"), and the action it waits for plays no sound when the shelf is the open one.
- **Where:** `src/ui/components/shop_board.py:572-574`, `ShopBoard.open_shelf`: `if index == self.sec: return`;
  reached from `_click_tab` (`:1032`), registered at `:1067` (`self.hit(r.inflate(2, 4), lambda n=n: self._click_tab(n))`).
- **Reproduce:** `python -B tests/release/menu_crawl.py --mode touch --depth 3 --no-record --md out.md`: "Inputs that
  changed the screen without a sound": `tap WindowMenu.icon_rects[8] > tap ShopBoard 'SHOP' hits[1] > tap ShopBoard
  'IC' hits[0]` (the IC shelf's own tab), the same on each shelf and on OMNINET.
- **Fix (suggested):** answer the open tab with "cancel" (as the Library's tabs do: `LibraryView.open_tab` returns without
  claiming, so the game's own "cancel" plays), e.g. `_click_tab` plays `cancel` when `index == self.sec`.

### 2. ~~The online shop asks for a minigame icon with no name (minor)~~ Fixed 2026-11-29

`stock.py` loads an icon only for a gameplay that is a training minigame.

- **What:** after buying an item on an online shelf, the shop's stock looks up a minigame icon for every good, with an
  empty key for goods that have none, so `ui.minigame_icons` opens `assets/ui/minigame_icons/variants.json` (no
  minigame folder) and `.../.json`. Both are missing and handled (no icon), so nothing shows; the full crawl lists it
  as `asset_failed` (the optional `<key>/variants.json` of a real minigame is no longer listed).
- **Where:** `src/scenes/shop_views/stock.py:483`, `minigame_icons.load_icon(keys.get(good.id, ""))`.
- **Reproduce:** `python -B tests/release/full_crawl.py --quick --section shop_online --res 240x240`: `asset_failed`
  `assets/ui/minigame_icons/variants.json` (first at `shop_online:shelf items: bought`).
- **Fix (suggested):** only call `load_icon` for a good that has a key.

## To check (work in progress elsewhere on 2026-11-29)

- ~~**The tutorial's touch SKIP pill reaches 1 px below the screen (UI-03):**~~ Fixed 2026-11-29: `SceneTutorial._place_skip` keeps it inside the 240 square. in the tutorial opened from Settings, the
  menu crawl (keyboard, `default`) found `SkipOverlay@(145, 228, 87, 13)`: 228 + 13 = 241 > 240, off the canvas and
  outside the 240 square. `src/ui/components/skip_overlay.py` (HEIGHT 13) is placed by the tutorial at y 228; the file
  had uncommitted changes from the tutorial work the same day, so this is noted, not judged. Path: `B > ... >` the
  Settings row that starts the tutorial (see the crawl's report).

## Reviewed, not bugs

- The evolution cutscene (`SceneEvolution`) and a PvP battle or replay (`SceneBattlePvP`) play no sound on A or B
  right after entering: both say `plays_own_input_sounds()` (gameplay input). `scene_sweep.py` lists them under "Inputs
  that played no sound" for review, as it has since 2026-11-12 for the PvP scene.
- Offline, the Shop logs `[OmninetService] Request error: ConnectionError(...)` (the menu crawl's "logged" on the
  default fixtures): the harness refuses the network; the shop shows its offline state.
