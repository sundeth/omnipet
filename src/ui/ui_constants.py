BLACK = (31,32,38)
GREY = (162, 173, 193)

PURPLE_DARK = (76, 46, 77)
PURPLE = (204, 82, 133)
PURPLE_LIGHT = (255, 238, 217)

GREEN_DARK = (46, 77, 69)
GREEN = (102, 204, 82)
GREEN_LIGHT = (217, 255, 218)

BLUE_DARK = (46, 62, 77)
BLUE = (82, 163, 204)
BLUE_LIGHT = (217, 255, 248)

YELLOW_DARK = (153, 89, 46)
YELLOW = (179, 145, 45)
YELLOW_LIGHT = (255, 255, 217)

RED_DARK = (77, 39, 46)
RED = (204, 82, 82) 
RED_LIGHT = (255, 217, 217)

# New color schemes for different scenes
GRAY_DARK = (64, 64, 64)
GRAY = (162, 173, 193)
GRAY_LIGHT = (247, 250, 254)

YELLOW_BRIGHT_DARK = (153, 138, 46)
YELLOW_BRIGHT = (255, 235, 59)
YELLOW_BRIGHT_LIGHT = (255, 253, 217)

RED_DARK_VARIANT_DARK = (102, 31, 31)
RED_DARK_VARIANT = (226, 49, 49)
RED_DARK_VARIANT_LIGHT = (255, 204, 204)

CYAN_DARK = (46, 77, 77)
CYAN = (82, 204, 204)
CYAN_LIGHT = (217, 255, 255)

VIOLET_DARK = (58, 60, 92)          # Deep blue-violet, cool and muted
VIOLET = (138, 145, 255)            # Soft periwinkle violet (not magenta)
VIOLET_LIGHT = (232, 235, 255)      # Pale lavender-blue background

# AnimatedSprite-specific colors (used by the full-screen AnimatedSprite component)
# These are intentionally separate from some of the generic UI color names to
# avoid changing existing theme values used elsewhere in the UI.
COMBAT_BLUE = (11, 23, 39)
COMBAT_YELLOW = (255, 255, 0)
ANIM_BLACK = (0, 0, 0)

LIME_DARK = (69, 77, 46)
LIME = (139, 195, 74)
LIME_LIGHT = (230, 255, 217)

# The Shop scene's (UI rework 3.0, 2026-11-20): a theme no other scene has
ORANGE_DARK = (92, 52, 30)
ORANGE = (232, 136, 62)
ORANGE_LIGHT = (255, 236, 214)

TEAL_DARK = (33, 77, 64)
TEAL = (38, 166, 120)
TEAL_LIGHT = (217, 248, 235)

# NAVY — deep navy used by the first-time setup scene.  Visually quiet
# so the player's focus stays on the setup instructions and buttons.
NAVY_DARK = (12, 22, 46)
NAVY = (50, 90, 168)
NAVY_LIGHT = (210, 222, 255)

# LILAC — the Care scene's (the DinoKun's spa, 2026-12-18): soap and bath
# water, the one hue left between the eggs' VIOLET and Status's PURPLE
LILAC_DARK = (66, 46, 90)
LILAC = (176, 118, 222)
LILAC_LIGHT = (244, 232, 255)

# ===============================
# Scene Color Theme Mapping
# ===============================
# Suggested color themes for each scene to provide visual distinction:
#
# Welcome screen: GRAY (neutral, welcoming)
# SceneBattle: RED (intense, combat)
# SceneBattlePvP: RED_DARK_VARIANT (darker red for PvP intensity)
# SceneDigidex: CYAN (cool, informational like a digital database)
# SceneEggSelection: LIME (fresh, nature-like for egg selection)
# SceneFreezer: CYAN (cold, icy blue theme)
# SceneInventory: BLUE (current - organized, structured)
# SceneLibrary: YELLOW_BRIGHT (bright, knowledge-focused yellow)
# SceneSettings: GRAY (neutral, functional)
# SceneShop: ORANGE (a market's awning)
# SceneSleep: BLUE/YELLOW (current - alternating themes)
# SceneStatus: PURPLE (current - main character theme)
# SceneTraining: GREEN (current - growth, development)
# Main game scene: No theme (uses icon sprites only)

# Base sizes for 240x240 resolution (1x scale)
BASE_RESOLUTION = 240
TITLE_FONT = "assets/fonts/digimon_basic.ttf"
TEXT_FONT = "assets/fonts/proggy_small.ttf"

# Font sizes per scale level (to avoid blurry text)
TITLE_FONT_SIZES = {1: 24, 2: 48, 3: 72, 4: 96}
TEXT_FONT_SIZES = {1: 16, 2: 32, 3: 48, 4: 64}

# Border sizes per scale level
BORDER_SIZES = {1: 2, 2: 4, 3: 6, 4: 8}
