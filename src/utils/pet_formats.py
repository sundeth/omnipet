"""Sprite formats of a device's own, beside the Digimon's `_dmc`.

A module names one with its `"name_format"` (`"$_kun"`, `"$_chi"`): its sets
hold the poses its device shows, in slots of their own. The scenes written
for Digimon ask for the `_dmc` frames 0-15; the loader gives a set to them
through the format's table (`dmc_view`) and keeps the whole set for what asks
for the device's own poses (`pose`; runtime_globals.pet_own_frames).

    utils.kun_format   the RakuRaku DinoKun's 32 frames
    utils.chi_format   the Tamagotchis' 22 frames
    utils.vb_format    a Vital Bracelet card's own frames (`_vb`, `_vbegg`):
                       no module names it, the HD library is searched for it

A format is data: which frames a pose has (SLOTS), the order it plays them
in (POSES), what it shows when a set has none of them (FALLBACK) and the
`_dmc` frame each one stands for. "Better to duplicate frames than try to
code all the rules" (owner, 2026-12-17): a frame two poses share is in the
set twice, a mirrored one is stored mirrored.
"""

SPECIAL = 15          # `_dmc` frame 15: a critical hit's, only from a set's own attack
DODGE = 16            # after the `_dmc` frames (models.animation.PetFrame): only from a set's own


class PetFormat:
    #: whether the pet's scenes show this format's poses (`pose`) in place of
    #: a Digimon's `_dmc` frames
    own_poses = True

    def __init__(self, suffix, frames, slots, poses, fallback, dmc, states=None):
        self.suffix, self.frames = suffix, frames
        self.slots, self.poses, self.fallback = slots, poses, fallback
        self.dmc = dmc
        #: a pet's state -> its two frames on the main screen, where the
        #: `_dmc` animation would mix two poses; {} = the `_dmc` animation
        self.states = states or {}

    def named(self, name_format):
        """Whether a module's `name_format` names sets of this format."""
        return bool(name_format) and str(name_format).endswith(self.suffix)

    def is_pet(self, pet) -> bool:
        """Whether *pet*'s module draws it in this format."""
        from utils.module_utils import get_module
        try:
            module = get_module(getattr(pet, "module", None))
        except Exception:
            module = None
        return self.named(getattr(module, "name_format", "") if module else "")

    def _pose_of(self, frame):
        for pose, slots in self.slots.items():
            if frame in slots:
                return pose
        return None

    def complete(self, frames):
        """*frames* ({own frame: picture}) with every frame present.

        A pose the set has some frames of repeats them in its missing slots;
        a pose it has none of shows its fallback's (slot by slot, round).
        Empty when the set has no idle frame at all."""
        out = {k: v for k, v in frames.items() if isinstance(k, int) and 0 <= k < self.frames}
        if 0 not in out and 1 not in out:
            return {}

        def resolve(pose, seen=()):
            slots = self.slots[pose]
            have = [out[s] for s in slots if s in out]
            if have:
                return [out.get(s, have[i % len(have)]) for i, s in enumerate(slots)]
            if pose in seen:
                return []
            fb = self.fallback.get(pose, "idle")
            if isinstance(fb, tuple):
                pics = [resolve(self._pose_of(f), seen + (pose,)) for f in fb]
                pics = [p[self.slots[self._pose_of(f)].index(f)] for p, f in zip(pics, fb) if p]
            else:
                pics = resolve(fb, seen + (pose,))
            return [pics[i % len(pics)] for i in range(len(slots))] if pics else []

        full = {}
        for pose, slots in self.slots.items():
            for s, pic in zip(slots, resolve(pose)):
                full[s] = pic
        return full

    def dmc_view(self, full, own=None):
        """The `_dmc` frames 0-15 of a completed set (*full*, from
        `complete`). *own* is the set as loaded: SPECIAL is given only when
        it has an attack frame of its own."""
        view = {dmc: full[n] for dmc, n in self.dmc.items() if n in full}
        attack = self.slots["attack"][0]
        if own is not None and attack in own:
            view[SPECIAL] = own[attack]
        return view

    def dmc_right(self, right):
        """A set's right-facing frames (`<n>R.png`, own numbers) as `_dmc` ones."""
        view = {dmc: right[n] for dmc, n in self.dmc.items() if n in right}
        attack = self.slots["attack"][0]
        if attack in right:
            view[SPECIAL] = right[attack]
        return view

    def play(self, full, pose):
        """The pictures *pose* plays, in order, from a completed set."""
        return [full[f] for f in self.poses.get(pose, self.poses["idle"]) if f in full]


def formats():
    from utils import chi_format, kun_format
    return (kun_format.FORMAT, chi_format.FORMAT)


def of(name_format):
    """The format a module's `name_format` names, or None (`_dmc`, HD...)."""
    return next((f for f in formats() if f.named(name_format)), None)


def hd_formats():
    """The formats whose sets stand beside `_dmc` ones in the HD library and
    are drawn before them (utils.sprite_utils), whatever the module."""
    from utils import vb_format
    return (vb_format.FORMAT, vb_format.EGG_FORMAT)


class OwnSet(dict):
    """A whole set ({own frame: surface}) as the loader hands it over, with
    the format it was found in."""
    format = None


def of_pet(pet):
    """The format of *pet*'s module, or None for a Digimon's `_dmc`."""
    from utils.module_utils import get_module
    try:
        module = get_module(getattr(pet, "module", None))
    except Exception:
        module = None
    return of(getattr(module, "name_format", "") if module else "")


#: What player text calls a pet of each format, (one, many) (owner,
#: 2026-12-21: `_dmc` Digimon, `_chi` Tamagotchi, `_kun` DinoKun; a mixed
#: party "pets"). None is the Digimon's `_dmc`.
WORDS = {None: ("Digimon", "Digimon"), "_chi": ("Tamagotchi", "Tamagotchi"), "_kun": ("DinoKun", "DinoKun")}
MIXED = ("pet", "pets")


def words(pets=None):
    """(one, many): what player text calls *pets* (default: the party).
    One format among them: its word; several: "pet", "pets"; none (an empty
    party): the game's own, Digimon."""
    if pets is None:
        from core import game_globals
        pets = game_globals.pet_list
    kinds = {getattr(of_pet(p), "suffix", None) for p in pets or () if p is not None}
    if not kinds:
        return WORDS[None]
    return WORDS.get(kinds.pop(), MIXED) if len(kinds) == 1 else MIXED


def module_words(module_name):
    """(one, many) for a module's own pets, by its `name_format`."""
    from utils.module_utils import get_module
    try:
        module = get_module(module_name)
    except Exception:
        module = None
    fmt = of(getattr(module, "name_format", "") if module else "")
    return WORDS.get(getattr(fmt, "suffix", None), MIXED)


def noun(pets=None, many=True):
    """The word for *pets* (`words`): the plural by default."""
    return words(pets)[1 if many else 0]


def worded(text, pets=None):
    """*text* with its {one} and {many} filled in with `words(pets)`."""
    if not text or "{" not in text:
        return text
    one, many = words(pets)
    return text.replace("{one}", one).replace("{many}", many)


def only_own(pets) -> bool:
    """Whether *pets* (the party; empty slots ignored) all have a format of
    their own, and there is one: the standard Food and Vitamin then leave the
    item menu (DinoKun D3, owner 2026-12-17; a Tamagotchi has its own meals
    too)."""
    party = [p for p in pets or () if p is not None]
    return bool(party) and all(of_pet(p) is not None for p in party)


def own_set(pet):
    """(format, whole set) of a pet whose device has poses of its own, or
    None for a Digimon, one drawn from its card's `_vb` set included."""
    from core import runtime_globals
    found = runtime_globals.pet_own_frames.get(pet)
    return found if found and found[0].own_poses else None


def pose(pet, name):
    """The pictures *pet* plays for its format's pose *name*, in order; []
    for a Digimon or a pet with no such set loaded. A pose the format lacks
    plays its idle."""
    fmt, full = own_set(pet) or (None, None)
    return fmt.play(full, name) if fmt else []
