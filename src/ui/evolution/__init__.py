"""
The evolution cutscene (scenes.scene_evolution plays it).

    cutscene  EvolutionShow (what to play: an evolution, hatching, an item
              evolution or a jogress), the storyboards and
              EvolutionCutscene (time, layout, the beats)
    hero      the evolving forms on their dot grid
    layers    the backdrop and light around them
    audio     the music (assets/music/, a module's music/) and sounds
              (assets/evolution/)
    shows     the shows of real evolutions (queued by utils.evolution_shows)
    demo      the debug shortcut's playlist
"""
from ui.evolution.cutscene import TIERS, EvolutionCutscene, EvolutionShow, tier_for_stage
from ui.evolution.demo import demo_show

__all__ = ["TIERS", "EvolutionCutscene", "EvolutionShow", "demo_show", "tier_for_stage"]
