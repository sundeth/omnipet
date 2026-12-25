"""
The debug shortcut's playlist (F11 on the main screen in debug mode): the
Agumon line from its egg up, an armor evolution and a jogress, so the
cutscene's look can be worked on before it is hooked to real evolutions.
Any song of the library can be put on it, to hear how each fits.
"""
from core import game_globals, runtime_globals
from ui.evolution import audio
from ui.evolution.cutscene import EvolutionShow
from models.animation import PetFrame
from ui.evolution.shows import digisoul_frame, item_frames, native_frames, pet_frames, pose_frames

#: (kind, module, from, to, partner / item / materials / DigiSoul fed, style):
#: DMC's egg, then PEN20 (it has the whole line, MetalGarurumon and Omnimon
#: in one style), then D-3's Adventure 02 armor evolution; after the
#: jogress, a real route of each style (cutscene.STYLES, 2026-11-03).
PLAYLIST = (
    ("hatch", "DMC", "DmC Ver 1", "Botamon", "", ""),
    ("evolution", "PEN20", "Botamon", "Koromon", "", ""),
    ("evolution", "PEN20", "Koromon", "Agumon", "", ""),
    ("evolution", "PEN20", "Agumon", "Greymon", "", ""),
    ("evolution", "PEN20", "Greymon", "MetalGreymon (Vaccine)", "", ""),
    ("evolution", "PEN20", "MetalGreymon (Vaccine)", "WarGreymon", "", ""),
    ("digimental", "D-3", "Veemon", "Flamedramon", "Courage DigiMental", ""),
    ("jogress", "PEN20", "WarGreymon", "Omnimon", "MetalGarurumon", ""),
    # Stage 7: the fifth tier (Super Ultimate).
    ("evolution", "PEN20", "Paildramon", "Imperialdramon: Fighter Mode", "", ""),
    # PENGZ: 30% when these die, the only way to it.
    ("evolution", "PENGZ", "Metal Greymon: G-Erosion Mode", "Skull Greymon: G-Erosion Mode", "", "death"),
    ("digimental", "D-3", "Seraphimon", "BlackSeraphimon", "Darkness DigiMental", "dark"),
    # Holy on an armor route: the golden DigiMentals' (Miracles, Destiny).
    ("digimental", "D-3", "Rapidmon", "Rapidmon Armor", "Destiny DigiMental", "holy"),
    ("evolution", "DMX", "TobuCatmon", "MetalGreymon (Vaccine) (X Antibody)", "", "x"),
    ("evolution", "PENGZ", "Agumon", "Greymon: G-Erosion Mode", "", "gcell"),
    # Fed Dragon and Holy DigiSoul (the route takes Dragon, Bird or Holy);
    # Agumon's own, Dragon, behind.
    ("evolution", "IC", "Koromon", "Agumon", ("Dragon", "Holy"), "digisoul"),
    ("evolution", "DW1", "Greymon", "Sukamon", "", "virus"),
    ("evolution", "DMC", "Agumon", "Numemon", "", "dud"),
    ("evolution", "DMX", "Craniamon (X Antibody)", "Alphamon", "", "holy"),
    ("evolution", "DMX", "DarkKnightmon (X Antibody)", "Lucemon (X Antibody)", "", "demon"),
    # XWM: a win over Ballistamon, taken; three materials at once (a look at
    # more friends: XWM takes one per win); and the revert to the starter,
    # Sparrowmon given back (its DigiXros's material).
    ("digixros", "XWM", "Shoutmon", "Shoutmon X2", "Ballistamon", ""),
    ("digixros", "XWM", "Shoutmon", "Shoutmon X4", ("Ballistamon", "Dorulumon", "Starmon"), ""),
    ("release", "XWM", "Shoutmon X5", "Shoutmon", "Sparrowmon", ""),
    ("evolution", "PENPROG", "Gigimon", "Guilmon", "", "night"),
    # Its 07:00-12:00 route.
    ("evolution", "PENPROG", "Gigimon", "Agumon", "", "day"),
)

#: The song every entry plays, a key of the song library (UP/DOWN in the
#: scene, kept until the game closes); None plays what the game would: the
#: module's song for the kind, else the kind's default.
song = None


def song_choices():
    """What UP/DOWN go through: None, then the library's songs in order."""
    return [None] + audio.game_song_names()


def _module_with(preferred, names):
    """*preferred* if it has every one of *names*, else the first module that
    does, else None."""
    modules = runtime_globals.game_modules
    order = ([preferred] if preferred in modules else []) + [m for m in modules if m != preferred]
    for module_name in order:
        module = modules[module_name]
        if all(module.find_monster(name) for name in names):
            return module
    return None


def demo_show(index=0):
    """Playlist entry *index* (wrapping), built from the installed modules;
    a pair from the party (or placeholders) when its module is missing."""
    index %= len(PLAYLIST)
    kind, preferred, first, second, extra, style = PLAYLIST[index]
    materials = list(extra) if isinstance(extra, tuple) and kind == "digixros" else []
    if materials:
        extra = materials.pop(0)
    paired = kind in ("jogress", "digixros", "release")
    names = [first, second] + ([extra] if paired and extra else []) + materials
    module = _module_with(preferred, names)
    if module is not None:
        def record(name):
            return module.find_monster(name) or {}

        frames = native_frames(module, first, 3) if kind == "hatch" else pet_frames(module, first)
        # The chosen song, else the module's for the kind (its Customization
        # tab), as a real evolution would play it.
        show = EvolutionShow(first, frames, second, pet_frames(module, second),
                             to_stage=record(second).get("stage", 4), kind=kind,
                             music=audio.module_song(module, kind) if song is None else song,
                             module=module.name, style=style)
        if kind == "release":
            # The material given back
            show.partner_name, show.partner_frames = extra, pet_frames(module, extra) if extra else []
            show.title = f"{first} > {second}" + (f" ({extra} given back)" if extra else "")
        elif kind in ("jogress", "digixros"):
            show.partner_name, show.partner_frames = extra, pet_frames(module, extra)
            show.materials = [(name, pet_frames(module, name)) for name in materials]
            show.title = " + ".join([first, extra] + materials) + f" > {second}"
        elif kind in ("digimental", "item"):
            show.item_name, show.item_frames = extra, item_frames(module, extra)
            show.title = f"{first} + {extra} > {second}"
        elif kind == "hatch":
            show.title = f"Egg > {second}"
        else:
            show.title = f"{first} > {second}"
        if style == "digisoul":
            show.digisoul = list(extra)
            show.digisoul_frames = [digisoul_frame(name) for name in extra]
            show.digisoul_own = record(second).get("digisoul", "")
            show.digisoul_own_frame = digisoul_frame(show.digisoul_own) if show.digisoul_own else None
        elif style == "death":
            # It falls in its lose pose; on the main screen it dies where
            # the first pet of the party stands.
            show.pose_frames = pose_frames(module, first, PetFrame.LOSE.value)
            show.pet_index = 0 if game_globals.pet_list else -1
        if style:
            show.title += f" ({style})"
    else:
        pets = list(game_globals.pet_list[:2])
        modules = runtime_globals.game_modules
        names = [pet.name for pet in pets] + ["Digimon"] * (2 - len(pets))
        frames = [native_frames(modules[pet.module], pet.name) if pet.module in modules else []
                  for pet in pets] + [[]] * (2 - len(pets))
        show = EvolutionShow(names[0], frames[0], names[1], frames[1], music=song or "",
                             title=f"{names[0]} > {names[1]} ({preferred} missing)")
    show.demo, show.demo_index = True, index
    return show
