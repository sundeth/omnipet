"""The `_vb` sprite formats: a Vital Bracelet card's own frames (VB, VBE, VH).

Owner, 2026-12-22: a fully new format, with the poses the device lacks shown
as they already were ("use the animations with the frames like they are now
like eat using win"). A set holds each card drawing once, at its own pixels.

    <name>_vb.zip      a Digimon: 0-11 the card's slots 1-12 (64 x 56), 12 its
                       splash portrait (80 x 160, optional)
    <name>_vbegg.zip   an egg: 0-7 the device's eight drawings in order

Both live in the HD library (`monsters_hidef`, a module's or the shared one)
beside the `_dmc` sets. No module names them: `name_format` stays "$_dmc" (a
module's Color and Dot sets are still `_dmc`), and where the HD library has a
`_vb` set and a `_dmc` one in the same place, the `_vb` one is drawn
(utils.sprite_utils). A Digimon drawn from one is still a Digimon
(`own_poses` False): its food, its words and its scenes are the `_dmc` ones.

The cards have no eating, refusing, angry or sick drawing: idle and win stand
for eating, the dodge for refusing and losing, the attack for anger, down for
sleep and sickness (owner, 2026-12-22).
How the devices play them: utilities/VB/VB_FORMAT_PLAN.md.
"""
from utils.pet_formats import DODGE, SPECIAL, PetFormat

SPLASH = 12
#: the frames of a set that are not the splash
FRAMES = 12
EGG_FRAMES = 8

#: pose -> its own frames
SLOTS = {
    "idle": (0, 1),         # required
    "walk": (2, 3),
    "run": (4, 5),
    "train": (6, 7),
    "win": (8,),
    "down": (9,),           # asleep, beaten
    "attack": (10,),
    "dodge": (11,),         # a shot that misses it (battle); often its run's drawing
}

#: own frame -> the one shown when a set lacks it: a baby has only idle,
#: walk 1, win and down. The device's stand-ins (as VitalWear plays them),
#: but for the dodge: here it is also refusing and losing, a baby's down.
STAND_INS = {2: 0, 3: 0, 4: 0, 5: 1, 6: 0, 7: 1, 8: 1, 9: 0, 10: 1, 11: 9}

#: `_dmc` frame -> the `_vb` frame shown for it (models.animation.PetFrame).
#: The training drawings have the device's props in them (a punch bag,
#: weights): only the Punch minigame shows them (training_frames); a battle's
#: wind-up (TRAIN1, TRAIN2) is idle, then the attack (owner, 2026-12-22).
DMC_FROM_VB = {
    0: 0, 1: 1, 2: 8, 3: 10, 4: 0, 5: 10, 6: 0, 7: 10,
    8: 0, 9: 8, 10: 11, 11: 9, 12: 9, 13: 9, 14: 11,
}

#: a pet's state -> its frames on the main screen, where the `_dmc`
#: animation would show others
STATES = {
    "moving": (2, 3),
    "sick": (9, 0), "lose": (11, 0),
}

EGG_SLOTS = {
    "idle": (0, 1),                 # the wobble; required
    "hatch": (2, 3, 4, 5, 6, 7),    # what the card draws next, whatever it is
}
#: The hatching, as the devices play every card's drawings (an egg cracking, a
#: coin turning, a light growing): a beat each, a pair twice, the next pair
#: twice, then the last two (DC Heroes and DC Villains filmed on a Vital Hero,
#: youtu.be/La6iuVbkNmI at 4:26 and 6:18, read 2026-12-22)
HATCH_ORDER = (2, 3, 2, 3, 4, 5, 4, 5, 6, 7)
#: an egg has the wobble, and hatches on HAPPY (Animation.HATCH): the burst
DMC_FROM_EGG = {0: 0, 1: 1, 2: 7}


class VbFormat(PetFormat):
    """A format whose sets stand beside `_dmc` ones: missing frames have
    stand-ins one by one, and SPECIAL is the card's splash, if it has one."""
    own_poses = False

    def __init__(self, suffix, frames, slots, dmc, stand_ins, splash=None, states=None):
        super().__init__(suffix, frames, slots, dict(slots), {}, dmc, states)
        self.dodge = slots.get("dodge", (None,))[0]
        self.stand_ins, self.splash = stand_ins, splash

    def complete(self, frames):
        """*frames* with every frame but the splash present; {} without an idle."""
        last = self.frames if self.splash is None else self.splash + 1
        out = {k: v for k, v in frames.items() if isinstance(k, int) and 0 <= k < last}
        if 0 not in out and 1 not in out:
            return {}
        out.setdefault(0, out.get(1))
        out.setdefault(1, out[0])
        for n in range(2, self.frames):
            if n not in out:
                out[n] = out[self.stand_ins[n]]
        return out

    def dmc_view(self, full, own=None):
        view = {dmc: full[n] for dmc, n in self.dmc.items() if n in full}
        if self.splash in full:
            view[SPECIAL] = full[self.splash]
        # The dodge, in battle, only where the card draws one (a baby's not)
        if own is not None and self.dodge in own:
            view[DODGE] = own[self.dodge]
        return view

    def dmc_right(self, right):
        return self.dmc_view(right, right)


def training_frames(pet):
    """A card pet's two training drawings (the Punch minigame's), or []; a
    baby's are its idle ones."""
    from core import runtime_globals
    fmt, own = runtime_globals.pet_own_frames.get(pet) or (None, None)
    return [own[n] for n in SLOTS["train"] if n in own] if fmt is FORMAT else []


FORMAT = VbFormat("_vb", FRAMES, SLOTS, DMC_FROM_VB, STAND_INS, SPLASH, STATES)
#: an egg lacking a crack shows the one before it
EGG_FORMAT = VbFormat("_vbegg", EGG_FRAMES, EGG_SLOTS, DMC_FROM_EGG,
                      {n: n - 1 for n in range(2, EGG_FRAMES)})
EGG_FORMAT.poses["hatch"] = HATCH_ORDER
