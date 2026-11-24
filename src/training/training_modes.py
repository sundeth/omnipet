"""
The training minigames' tables: what the Training scene
(scenes.scene_training) offers, in what order, and what the shop sells.

Moved 2026-11-21 out of the old training menu (the scene before UI rework
3.0, backed up under utilities/backups/src/scenes/), which held them; the
names are unchanged.
"""

from battle.ic_attacks import is_ic_native
from training.building_smash import BuildingSmash
from training.classic_shuffle import ClassicShuffleTraining
from training.count_bar_training import CountBarTraining
from training.count_classic_training import CountMatchClassicTraining
from training.count_training import CountMatchTraining
from training.count_z_training import CountMatchZTraining
from training.digi_mash import DigiMash
from training.digi_whack import DigiWhack
from training.dummy_training import DummyTraining
from training.excite_training import ExciteTraining
from training.gotcha import Gotcha
from training.head_training import HeadToHeadTraining
from training.mogera_training import MogeraTraining
from training.poop_dodge import PoopDodge
from training.rpm_training import RPMTraining
from training.shake_training import ShakeTraining
from training.shuffle import Shuffle
from training.tag_training import TagTraining
from training.twin_training import TwinTraining
from utils.pet_utils import get_training_targets

# Gameplay shop item IDs for training modes
TRAINING_GAMEPLAY_IDS = {
    "count_classic": "b2c3d4e5-0002-4000-b000-000000000001",  # Count Match (Classic)
    "count_z": "b2c3d4e5-0002-4000-b000-000000000002",        # Count Match (Z)
    "count": "b2c3d4e5-0002-4000-b000-000000000003",          # Count Match (Color)
    "head": "b2c3d4e5-0002-4000-b000-000000000004",           # Head Charge
    "mogera": "b2c3d4e5-0002-4000-b000-000000000005",         # Mogera
    "excite": "b2c3d4e5-0002-4000-b000-000000000006",         # Xai Bar (Excite)
    "punch": "b2c3d4e5-0002-4000-b000-000000000007",          # Punch
    "count_bar": "b2c3d4e5-0002-4000-b000-000000000008",      # Count Bar
    "rpm": "b2c3d4e5-0002-4000-b000-000000000009",            # RPM
    # Tag Training: its own purchase (owner, 2026-11-11); the entry is added
    # to Omninet's gameplay.json by utilities/claude/omninet_gameplay_entries_20261111.py
    "tag": "b2c3d4e5-0002-4000-b000-00000000000a",
    "classic_shuffle": "b2c3d4e5-0002-4000-b000-00000000000b",  # Classic Shuffle (the DMC's trainings)
    "twin": "b2c3d4e5-0002-4000-b000-00000000000c",             # Command (the Digimon Twin's training)
}

#: Every training minigame the menu can offer. The menu orders them itself
#: (``order_training_modes``): ``name`` is what the alphabetical part sorts
#: on, so it follows the name shown on the tile, and ``minigames`` lists the module.json ``battle_minigame`` values that
#: put this one at the front for a pet from that module; ``modules`` (optional)
#: names modules whose own training it is without being their battle minigame
#: (``module_trains``). Head Charge has no battle counterpart, so no module
#: asks for it. Adding a minigame is one entry here.
TRAINING_MODES = {
    "dummy": {
        "name": "Dummy", "phase": "dummy", "cls": DummyTraining,
        "decorators": ["Dummy"], "minigames": ("Dummy Bar",),
        "min_targets": 1,
    },
    "head": {
        "name": "Head to Head", "phase": "headtohead", "cls": HeadToHeadTraining,
        "decorators": ["HeadToHead"], "minigames": (),
        "min_targets": 2,
    },
    # The Ver.20th's tag battle charge (two meters, then the Dummy's wall).
    # Its tag battle is not implemented, so no module asks for it. ``label``
    # stands in for a tile's art where there is none (SceneTraining._art).
    "tag": {
        "name": "Tag Training", "label": "TAG", "phase": "tag", "cls": TagTraining,
        "decorators": ["Tag"], "minigames": (),
        "min_targets": 2,
    },
    # The Digital Monster's trainings (DMOG, DMC, DMH: one a version), one at
    # random a play (owner, 2026-11-11). It is the DMOG's and the DMC's own
    # training (``modules``: it comes first for their Digimon) and not a
    # battle minigame: their battles have none.
    "classic_shuffle": {
        "name": "Classic Shuffle", "label": "CLASSIC\nSHUFFLE", "phase": "classic_shuffle",
        "cls": ClassicShuffleTraining, "decorators": ["ClassicShuffle"], "minigames": (),
        "modules": ("DMOG", "DMC"),
        "min_targets": 1,
    },
    # The Digimon Twin's training, Command (the guide's word for what the
    # mashing enters): a charge for every attack, three waves. The TWIN
    # module's battle minigame too.
    "twin": {
        "name": "Command", "label": "COMMAND", "phase": "twin", "cls": TwinTraining,
        "decorators": ["Twin"], "minigames": ("Command",),
        "min_targets": 1,
    },
    "count": {
        "name": "Count Match Color", "phase": "count", "cls": CountMatchTraining,
        "decorators": ["CountMatch"], "minigames": ("Count Match Color",),
        "min_targets": 1,
    },
    "count_bar": {
        "name": "Count Bar", "phase": "count_bar", "cls": CountBarTraining,
        "decorators": ["CountBar"], "minigames": ("Count Bar",),
        "min_targets": 1,
    },
    # The Digivice iC's. It shares the Count Bar's attack ladder -- the two
    # devices use the same pool of rows -- and differs in the charge: a rate
    # against the Digimon's own RPM target rather than a press count.
    "rpm": {
        "name": "RPM", "phase": "rpm", "cls": RPMTraining,
        "decorators": ["RPM"], "minigames": ("RPM",),
        "min_targets": 1,
    },
    "count_classic": {
        "name": "Count Match Classic", "phase": "count_classic",
        "cls": CountMatchClassicTraining,
        "decorators": ["CountMatch_Classic"], "minigames": ("Count Match Classic",),
        "min_targets": 1,
    },
    "count_z": {
        "name": "Count Match Z", "phase": "count_z", "cls": CountMatchZTraining,
        "decorators": ["CountMatch_Z"], "minigames": ("Count Match Z",),
        "min_targets": 1,
    },
    "excite": {
        "name": "Excite", "phase": "excite", "cls": ExciteTraining,
        "decorators": ["Excite"], "minigames": ("Xai Bar", "Xai Roll+Bar"),
        "min_targets": 1,
    },
    "punch": {
        "name": "Punch", "phase": "punch", "cls": ShakeTraining,
        "decorators": ["Punch"], "minigames": ("Punch",),
        "min_targets": 1,
    },
    "mogera": {
        "name": "Mogera", "phase": "mogera", "cls": MogeraTraining,
        "decorators": ["Mogera"], "minigames": ("Mogera",),
        "min_targets": 1,
    },
}

#: The Digivice iC's own minigames (Bonus). On the devices they earn Fight
#: Money rather than train, so they belong to no battle protocol and are
#: never sold: their tiles show while an iC Digimon is in the party, and only
#: iC Digimon play them. Device order, 10X then 20X, under
#: the books' names (Master Book scans 63-64; the 20X booklet pp. 23-24).
#: ``cls`` is None until the minigame is written (no tile is offered for
#: it). ``label`` stands in for the tile's art until that exists.
BONUS_MODES = {
    "building_smash": {
        "name": "Building Smash", "label": "BUILDING\nSMASH", "cls": BuildingSmash,
        "decorators": ["BuildingSmash"], "min_targets": 1,
    },
    "poop_dodge": {
        "name": "Poop Dodge", "label": "POOP\nDODGE", "cls": PoopDodge,
        "decorators": ["PoopDodge"], "min_targets": 1,
    },
    "shuffle": {
        "name": "Shuffle", "label": "SHUFFLE", "cls": Shuffle,
        "decorators": ["Shuffle"], "min_targets": 1,
    },
    "digi_whack": {
        "name": "Digi Whack", "label": "DIGI\nWHACK", "cls": DigiWhack,
        "decorators": ["DigiWhack"], "min_targets": 1,
    },
    "digi_mash": {
        "name": "Digi Mash", "label": "DIGI\nMASH", "cls": DigiMash,
        "decorators": ["DigiMash"], "min_targets": 1,
    },
    "gotcha": {
        "name": "Gotcha!", "label": "GOTCHA!", "cls": Gotcha,
        "decorators": ["Gotcha"], "min_targets": 1,
    },
}


def bonus_targets():
    """The training targets that may play the Bonus minigames: iC Digimon.
    The selected pets (or the whole party when none is selected) that can
    train -- the pets the minigames themselves are played by (ICMinigame)."""
    return [pet for pet in get_training_targets() if is_ic_native(pet)]


def module_trains(spec, module_name, module):
    """Whether minigame *spec* is *module*'s own: its battle minigame, or a
    training the minigame names the module for (Classic Shuffle: the DMOG's
    and the DMC's, whose battles have no minigame)."""
    if module_name and str(module_name).upper() in spec.get("modules", ()):
        return True
    return getattr(module, "battle_minigame", None) in spec["minigames"]


def order_training_modes(owned_keys, pets, modules, dummy_first=False):
    """Order the minigames the menu shows.

    The minigames the pets' own modules battle with come first, in the order
    of the pets that ask for them, and everything else follows alphabetically.
    ``dummy_first`` replaces that first part with Dummy alone.

    Args:
        owned_keys: TRAINING_MODES keys the player may use.
        pets: the pets whose modules decide the front of the list.
        modules: module name -> loaded GameModule.
        dummy_first: put Dummy first and ignore the pets' modules.
    """
    owned = [key for key in TRAINING_MODES if key in owned_keys]
    front = []
    if dummy_first:
        if "dummy" in owned:
            front.append("dummy")
    else:
        for pet in pets:
            name = getattr(pet, "module", None)
            module = modules.get(name)
            for key in owned:
                if module_trains(TRAINING_MODES[key], name, module) and key not in front:
                    front.append(key)
    rest = sorted((key for key in owned if key not in front),
                  key=lambda key: TRAINING_MODES[key]["name"].lower())
    return front + rest
