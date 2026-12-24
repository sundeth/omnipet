"""
Evolution cutscene
==================

One core sequence for every evolution, built from the beats the three
PlayStation Digimon World games share, with the anime's escalation on top:
an evolution to a higher stage adds layers and length (the storyboards in
`TIERS`). Hatching, item (armor) evolutions and jogress have their own
storyboards over the same layers (`KIND_BEATS`). Research and decisions:
utilities/claude/docs/evolution-cutscene.md.

    enter    the world breaks into blocks around the Digimon (DW1's black-out)
    focus    the Digimon alone in the digital space, rings pulsing at its feet
    charge   energy flows in; it flickers, faster and faster
    scan     a scanline turns it into its wireframe, bottom to top (DW3)
    shatter  the wireframe comes apart cell by cell, faster and faster, each
             cell with a streak and a ring flash, flickering toward white (DW1)
    morph    its silhouette and the new one trade places, faster and faster
    storm    glow balls grow over it until the screen is white (DW1)
    white    the white-out, on a bar line of the music
    build    the light opens on the new form: its cells pop in, or fly in
             from every side (Digimon Story Time Stranger)
    fill     a scanline colours its wireframe, top to bottom (DW3)
    name     the new form, its name typed on a card
    exit     back to the game, in blocks

    hatching:  shake (the egg rocks left and right in bursts, as the iC's
               does before it hatches), crack (the hatching frame 2, the
               shell flying off)
    item:      descend (the item comes down over the Digimon and glints),
               merge (it sinks into it, engulfed in a pillar of the item's
               colour: Adventure 02's armor evolution)
    jogress:   orbs (each partner collapses into an orb of its colour; the
               two spiral together: DW3, DW2's counter-spin), fuse (the
               storm in both colours); the new form's cells fly in from each
               partner's side in its colour
    DigiXros:  XWM's permanent one (a material beaten and taken) is drawn
               by ui.evolution.xros_mini (owner, 2026-12-01: its own, after
               the DMXW's DEVICE) on the devices' beats: start, arrive (each
               material, a blip), leader, xslash (the X), name (the curtains
               part on the new form, the DigiXros band), exit
    release:   XWM's DigiXros undone (its death route, back to the starter;
               owner, 2026-12-03), drawn by ui.evolution.xros_mini as the
               DigiXros in reverse: start (the form), xslash (the X), split
               (it comes apart), leave (each material back to the right, a
               blip), back (the starter steps back), name (its band), exit
    kun:       a `_kun` device's form change, the hatching too (the
               DinoKun; owner, 2026-12-18), drawn by ui.evolution.kun_egg:
               every one a little hatching. focus, gather (dots of light
               land on it), shell (an egg closes round it), rock, crack,
               burst (on a bar line: the shell flies apart), fill (the new
               form a row of dots at a time), name; the endings' variants
               add rise (the Angel's egg lifts into light) or gloom (the
               Demon's sky darkens, smoke, eyes in the egg). The hatching is
               the device's own where the module has its drawings (owner,
               2026-12-19; ui.evolution.kun_burst): spark (a dot of light
               grows in the dark), blaze (it bursts, large and small in
               turn), close (to a bar), grow (the newborn's outline), born
               (light spreads from it), name
    chi:       a `_chi` device's form change, the hatching too (the
               Tamagotchi; owner, 2026-12-21), drawn by ui.evolution.
               chi_evolution on the main screen: with Flashy Effects off
               the device's (its tune as the screen's rows close, the old
               pet once more, closing again, the new one; the egg wobbling,
               its burst, the baby), on ours on the same beats: call,
               close (blinds of the new form's colour), dark, again (the
               old pet hops and glows, stars drift in), close2, dark2,
               name (the blinds part, stars burst, its plate), exit
    Super Ultimate (tier 5): prism (the wireframe splits into the seven
               colours of the rainbow, fanning round it), implode (the world
               and the form drawn into one point of light), nova (it bursts
               in rainbow rings and rays into the white-out)

The styles (`STYLES`, 2026-11-03) vary an evolution by what its route is:
death (omen: the main screen as it was, the death sound starting; haunt:
the dying Digimon glitching with its tomb on the sound's tones; fade: the
screen going black as the last tone ends; flash; bones: the flesh falls
from it; then a black-out and the new form rising), dark (darkness instead
of light; the Darkness DigiMental rises from below, binds the Digimon and
corrupts it), x (X-Antibody: the X orb lighting up behind it, the scans
crossing as an X), gcell (G-Cells eroding the form), digisoul (the DigiSoul
fed charging in, the new form's own faint behind), virus (glitching under
static), dud (a bad form: the charge fizzles), holy (light from above; an
item's, the golden DigiMentals': its crest blazing behind the Digimon,
golden rings rising), demon (a Demon Lord: dark fire), night (the night
sky) and day (the day sky). A route chooses one (its `cutscene`,
utils.evolution_shows); death and digisoul come from the route itself.

The new form is revealed in its mood (`MOOD_FRAMES`, owner 2026-11-03):
happy into the Child and Adult stages, angry from Perfect up and after an
armor evolution or a jogress (whose partners are angry too).

Time is seconds on a clock advanced by the real frame time, clamped so a
hitch slows the scene instead of skipping it: the same length at 30 and
60 fps. The layout is rebuilt whenever the render size changes.
"""
import math
import random
from dataclasses import dataclass, field, replace

import pygame

import core.constants as constants
from core import runtime_globals
from ui.evolution import audio
from ui.evolution.hero import HeroSprite, display_format
from ui.evolution.layers import (
    BLACK, GOLD, WHITE, Banner, BlockWipe, CodeRain, DaySky, Flames, FloorRings, GlyphRing, NameRows,
    NightSky, Palette, Pillar, Rays, Sparkles, Starburst, Static, Streaks, clamp01,
    ease_in, ease_out, iris_close, iris_open, mix,
)
from utils.asset_utils import image_load

#: digimental: an armor evolution (a DigiMental); item: any other item's;
#: digixros: a permanent DigiXros (XWM: a material beaten, then taken);
#: release: a DigiXros undone (XWM's revert to the starter); kun: a `_kun`
#: device's form change or hatching (the DinoKun's egg of light).
#: "farewell" is a Tamagotchi's death (ui.evolution.chi_farewell; 2026-12-21),
#: "chi" its form change or hatching (ui.evolution.chi_evolution; 2026-12-21).
KINDS = ("evolution", "hatch", "digimental", "item", "jogress", "digixros", "release", "kun", "farewell", "chi")
#: Variants of a storyboard by what its route is (EvolutionShow.style).
STYLES = ("", "death", "dark", "x", "gcell", "digisoul", "virus", "dud", "holy", "demon", "night",
          "day")
#: The white-out's colours (Storyboard.flash; "static" is white under noise).
FLASHES = {"white": WHITE, "black": BLACK, "atomic": (175, 225, 255), "static": WHITE}
#: A form's dead flesh and its bones (a death evolution).
DEAD = (96, 96, 96)
BONE = (232, 224, 204)
#: The reveal's animations: the sprite frame played in turn with idle frame
#: 0, as the main screen does (models.animation: HAPPY 2, ANGRY 3).
MOOD_FRAMES = {"happy": 2, "angry": 3}
#: A Super Ultimate's prism and nova.
RAINBOW = ((255, 70, 70), (255, 160, 50), (255, 235, 80), (90, 230, 110), (80, 220, 255),
           (90, 120, 255), (200, 100, 255))
#: The device's death sound (assets/dmc_sounds/16.wav, measured): four long
#: tones, (start, end) in seconds; the last, lower and longer, ends its main
#: part. A death evolution's glitches follow them.
DEATH_TONES = ((0.0, 2.04), (3.07, 5.11), (6.14, 8.18), (9.21, 12.25))
#: Seconds into a death evolution the glitches start and the fade to black
#: (owner, 2026-11-03: "after about 5 seconds ... at 10 seconds start the
#: fade to black and at 12 the full blown animation").
HAUNT_FROM = 4.4
FADE_FROM = 10.0
#: The X-Antibody's orb (the owner's picture, 2026-11-03) and its seven
#: orbs: centres as fractions of its size, in the order they light up; and
#: an orb's radius, a fraction of its width.
X_ORB_PATH = "assets/ui/x/antibody.png"
X_ORBS = ((0.308, 0.297), (0.684, 0.297), (0.688, 0.493), (0.684, 0.695), (0.308, 0.695),
          (0.302, 0.493), (0.498, 0.493))
X_ORB_RADIUS = 0.062


@dataclass
class EvolutionShow:
    """One evolution for the cutscene: the forms' names and native sprite
    frames (0 and 1, the idle animation; 2 and 3, happy and angry, for the
    reveal; an egg's are idle, idle and hatching)."""
    from_name: str
    from_frames: list = field(default_factory=list)
    to_name: str = ""
    to_frames: list = field(default_factory=list)
    #: The new form's Evolution Stage; picks the tier unless *tier* is set.
    to_stage: int = 4
    tier: int = 0
    #: "evolution", "hatch" (from_* is the egg), "digimental", "item" or
    #: "jogress".
    kind: str = "evolution"
    #: The module's song for the kind (audio.module_song): its own music/
    #: file or one of the game's (assets/music/); "" plays the kind's
    #: default.
    music: str = ""
    #: The module the song is looked up in first.
    module: str = ""
    #: Jogress: the second Digimon (from_* is the first, drawn on the left);
    #: a DigiXros's first material.
    partner_name: str = ""
    partner_frames: list = field(default_factory=list)
    #: A DigiXros's further materials: (name, frames) each.
    materials: list = field(default_factory=list)
    #: Item evolution: the item used and its sprite.
    item_name: str = ""
    item_frames: list = field(default_factory=list)
    #: The name card's label; empty for the storyboard's.
    label: str = ""
    #: A variant of the storyboard (STYLES); "" the plain one. Kind "kun":
    #: its variant (KUN_BEATS: "", "angel", "demon", "hatch",
    #: "burst").
    style: str = ""
    #: The old form in a pose to open on (a death evolution: its lose pose,
    #: sprite frame 14).
    pose_frames: list = field(default_factory=list)
    #: Style "digisoul": the DigiSoul fed (the most fed first: one to three)
    #: and their icons (assets/digisoul/); and the new form's own DigiSoul,
    #: drawn faint behind it.
    digisoul: list = field(default_factory=list)
    digisoul_frames: list = field(default_factory=list)
    digisoul_own: str = ""
    digisoul_own_frame: object = None
    #: The party slot of the evolving pet: a death's prelude hides it on the
    #: main screen and draws the dying form in its place; -1, none.
    pet_index: int = -1
    #: Kind "farewell" (a Tamagotchi's death, ui.evolution.chi_farewell): the
    #: module's angel and skull and its stars, in the pet's format, the age,
    #: the weight in its unit, and whether it is a Dot set ({"angel",
    #: "skull", "stars", "age", "weight", "dot"}); from_frames are its sick
    #: drawings.
    farewell: dict = field(default_factory=dict)
    #: Kind "chi" (a Tamagotchi's form change or hatching, ui.evolution.
    #: chi_evolution): the forms' own `_chi` drawings in the pet's format,
    #: the egg's burst, the module's stars and the new form's colour
    #: ({"old", "new", "joy", "burst", "stars", "colour", "dot"}); its
    #: style "hatch" for a hatching.
    chi: dict = field(default_factory=dict)
    #: The debug shortcut's playlist entry (ui.evolution.demo): holds on the
    #: name card; *title* names it in the scene's hint.
    demo: bool = False
    demo_index: int = 0
    title: str = ""


@dataclass(frozen=True)
class Storyboard:
    """A tier's or kind's beats ((name, seconds), ...), the layers it adds,
    its music and its sound cues ((beat, seconds after its start, sound),
    a negative time counting back from the beat's start)."""
    label: str
    beats: tuple
    rows: bool = False      # the names sliding past
    rain: bool = False      # falling DigiCode
    pillar: bool = False    # the column of light
    ring: bool = False      # the DigiCode ring on the floor
    burst: bool = False     # the starbursts behind the new form
    fly: bool = False       # the new form's cells fly in (else pop in)
    gold: bool = False      # golden accents
    crown: bool = False     # a second DigiCode ring over the head (Super Ultimate)
    dark: bool = False      # darkness: a dark storm and column, a black-out
    #: Whose default song plays (songs.json `defaults`); "" none.
    music: str = "evolution"
    cues: tuple = ()
    #: The white-out: "white", "black", "static" (a virus) or "atomic"
    #: (G-Cells); FLASHES.
    flash: str = "white"
    #: The scene's colour; None, the new form's (an item's).
    theme: tuple = None
    #: Where the new form's cells fly in from: "around", "above", "below".
    pieces: str = "around"
    #: The floor ring's DigiCode ("" its own).
    ring_text: str = ""
    #: The beats the music starts on and fades out on ("": the first frame,
    #: the exit).
    music_from: str = ""
    music_until: str = ""
    #: Seconds before the white-out the music starts (0: on *music_from*): a
    #: longer item or jogress storyboard keeps its song's peak there.
    music_lead: float = 0.0
    style: str = ""


#: Digimon World 1's evolution sounds on the beats it plays them at: two as
#: the body starts to come apart, one per breaking piece (three here), the
#: swell before the flash storm, leading into the white-out.
EVOLUTION_CUES = (
    ("morph", 0.0, "dw1_start"),
    ("shatter", 0.0, "dw1_start"),
    ("shatter", 0.0, "dw1_pulse"),
    ("shatter", 0.25, "dw1_shard_a"),
    ("shatter", 0.65, "dw1_shard_b"),
    ("shatter", 1.05, "dw1_shard_c"),
    ("white", -1.2, "dw1_swell"),
)

# The music (assets/music/dw3_evolution.wav) has a bar every 1.5 s
# from 1.25 s: each tier's white-out starts on one (2.75, 4.25, 5.75, 7.25,
# 8.75).
#: By the new form's stage: 1 up to Child, 2 Adult, 3 Perfect, 4 Ultimate,
#: 5 Super Ultimate (stage 7 and up).
TIERS = {
    1: Storyboard("Evolution", (
        ("enter", 0.35), ("focus", 0.4), ("charge", 0.7), ("morph", 0.85), ("storm", 0.45),
        ("white", 0.15), ("build", 0.6), ("name", 1.5), ("exit", 0.35)),
        cues=EVOLUTION_CUES),
    2: Storyboard("Evolution", (
        ("enter", 0.35), ("focus", 0.6), ("charge", 0.6), ("scan", 0.7), ("shatter", 1.3),
        ("storm", 0.7), ("white", 0.2), ("build", 0.7), ("fill", 0.6), ("name", 1.7),
        ("exit", 0.35)), rows=True, cues=EVOLUTION_CUES),
    3: Storyboard("Super Evolution", (
        ("enter", 0.35), ("focus", 0.6), ("charge", 1.4), ("scan", 0.7), ("shatter", 1.7),
        ("storm", 1.0), ("white", 0.25), ("build", 1.0), ("fill", 0.6), ("name", 1.8),
        ("exit", 0.35)), rows=True, rain=True, pillar=True, burst=True, fly=True,
        cues=EVOLUTION_CUES),
    4: Storyboard("Ultimate Evolution", (
        ("enter", 0.35), ("focus", 1.0), ("charge", 1.9), ("scan", 0.8), ("shatter", 2.0),
        ("storm", 1.2), ("white", 0.3), ("build", 1.1), ("fill", 0.6), ("name", 2.0),
        ("exit", 0.35)), rows=True, rain=True, pillar=True, ring=True, burst=True, fly=True,
        gold=True, cues=EVOLUTION_CUES),
    # The Super Ultimates (超究極): the longest, and its own (owner,
    # 2026-11-03: "too similar with stage 5>6, also can be longer"; then
    # "maybe too much": fewer rings and rays, a bar shorter). The wireframe
    # splits into the rainbow, the world implodes into a point that bursts
    # (nova) instead of the storm, and a crown of DigiCode turns over the
    # head; the white-out two bars after tier 4's (10.25 s).
    5: Storyboard("Super Ultimate Evolution", (
        ("enter", 0.35), ("focus", 1.4), ("charge", 2.4), ("scan", 0.8), ("prism", 1.2),
        ("shatter", 1.6), ("implode", 1.2), ("nova", 1.3), ("white", 0.4), ("build", 1.4),
        ("fill", 0.7), ("name", 2.4), ("exit", 0.35)), rows=True, rain=True, pillar=True, ring=True,
        burst=True, fly=True, gold=True, crown=True,
        cues=EVOLUTION_CUES + (("prism", 0.0, "dw1_pulse"), ("implode", 0.0, "dw1_start"),
                               ("nova", 0.0, "dw1_shard_c"))),
}

KIND_BEATS = {
    "hatch": (
        ("enter", 0.35), ("focus", 0.8), ("shake", 1.8), ("crack", 0.7), ("white", 0.12),
        ("build", 0.6), ("name", 1.6), ("exit", 0.35)),
    # White-out at 5.1 s, the peak of Digimon World 2's music (it builds
    # from 3.75 s); the track ends with the name card.
    "item": (
        ("enter", 0.35), ("focus", 0.5), ("descend", 1.1), ("merge", 0.8), ("scan", 0.6),
        ("shatter", 1.0), ("storm", 0.75), ("white", 0.25), ("build", 1.0), ("fill", 0.6),
        ("name", 1.8), ("exit", 0.35)),
    # White-out at 6.4 s, where the jogress music lifts.
    "jogress": (
        ("enter", 0.35), ("focus", 0.9), ("charge", 1.0), ("scan", 0.7), ("orbs", 2.2),
        ("fuse", 1.25), ("white", 0.3), ("build", 1.2), ("fill", 0.6), ("name", 2.2),
        ("exit", 0.35)),
    # A permanent DigiXros (XWM: ui.evolution.xros_mini draws it, 2026-12-01)
    # on the devices' beats, each as long as its sound (the DMXW's DEVICE,
    # ui.components.xros_animation): enter and start together xros_start's
    # 1.1 s, a material 0.4 s (ARRIVE_EACH) with a blip, the leader 0.5 s,
    # the X 1.2 s (xros_animation), the reveal 5.4 s (xros_evolution: the
    # curtains part over 3 s, then the form and its name). No white-out.
    "digixros": (
        ("enter", 0.35), ("start", 0.75), ("arrive", 0.4), ("leader", 0.5), ("xslash", 1.2),
        ("name", 5.4), ("exit", 0.35)),
    # A DigiXros undone (XWM's revert to the starter; ui.evolution.xros_mini,
    # 2026-12-03), the DigiXros in reverse on the same sounds: the form, the
    # X, it comes apart, each material leaves (ARRIVE_EACH, a blip), the
    # starter steps back, its band (the devices' fail). With no material
    # known, straight from the X to the starter (storyboard). No white-out.
    "release": (
        ("enter", 0.35), ("start", 0.75), ("xslash", 1.2), ("split", 0.5), ("leave", 0.0),
        ("back", 0.5), ("name", 2.6), ("exit", 0.35)),
}
# A `_kun` device's form changes and its hatching (the DinoKun; ui.evolution.
# kun_egg, owner 2026-12-18: "more in line with the others with 2 variations
# for the angel/demon ... applied to all including the egg hatch"): every
# one a little hatching, an egg of light round the pet. By variant
# (EvolutionShow.style of kind "kun"): "" an evolution, "angel" and "demon"
# the endings, "hatch" a hatching with none of its device's, "burst" the
# device's own (ui.evolution.kun_burst). Timed to the module's own music
# (2026-12-19, utilities/DINOKUN/tools/build_music.py, 120 bpm): an
# evolution's beats start on its eighth notes, the rock on bar 2, the burst
# on bar 3 at 4.25 s; the endings' on their beats (the Angel's in 3/4, the
# Demon's in 4/4), the gather on bar 1 at 1.25 s, the burst on the bar at
# 7.25 s. No white-out.
KUN_BEATS = {
    "": (
        ("enter", 0.35), ("focus", 0.4), ("gather", 0.75), ("shell", 0.75), ("rock", 1.5), ("crack", 0.5),
        ("burst", 0.5), ("fill", 0.5), ("name", 2.0), ("exit", 0.35)),
    "angel": (
        ("enter", 0.35), ("focus", 0.9), ("gather", 1.0), ("shell", 1.0), ("rise", 1.5), ("rock", 1.5),
        ("crack", 1.0), ("burst", 0.5), ("fill", 1.0), ("name", 2.5), ("exit", 0.35)),
    "demon": (
        ("enter", 0.35), ("focus", 0.9), ("gather", 1.0), ("shell", 1.0), ("gloom", 1.5), ("rock", 1.5),
        ("crack", 1.0), ("burst", 0.5), ("fill", 1.0), ("name", 2.5), ("exit", 0.35)),
    "hatch": (
        ("enter", 0.35), ("focus", 0.8), ("rock", 1.6), ("crack", 0.8), ("burst", 0.6), ("fill", 0.5),
        ("name", 1.6), ("exit", 0.35)),
    # The device's own hatching, where the module has its drawings
    # (ui.evolution.kun_burst; owner, 2026-12-19)
    "burst": (
        ("enter", 0.35), ("spark", 2.45), ("blaze", 3.2), ("close", 1.2), ("grow", 1.8), ("born", 0.8),
        ("name", 1.9), ("exit", 0.35)),
}
#: Their cards: the endings say which they are (2026-12-19, the owner left
#: it to us), as the Digimon's dark evolution does.
KUN_LABELS = {"": "Evolution", "angel": "Holy Evolution", "demon": "Dark Evolution", "hatch": "Hatched",
              "burst": "Hatched"}
#: Digimon World 1's sounds as the others place them (a pulse as it starts
#: to charge, a shard per crack, the swell 1.2 s before the climax) and
#: Digimon World 3's Digitama crack on the burst; the endings a whoosh as
#: the egg rises or the dark comes. The hatching has no music: the device's
#: jingle on its card, as the Digimon one.
_KUN_CUES = (("gather", 0.0, "dw1_pulse"), ("crack", 0.0, "dw1_shard_a"), ("crack", 0.3, "dw1_shard_b"),
             ("burst", -1.2, "dw1_swell"), ("burst", 0.0, "digitama"))
KUN_CUES = {
    "": _KUN_CUES,
    "angel": _KUN_CUES + (("rise", 0.0, "dw1_start"), ("crack", 0.7, "dw1_shard_c")),
    "demon": _KUN_CUES + (("gloom", 0.0, "dw1_start"), ("crack", 0.7, "dw1_shard_c")),
    "hatch": (("rock", 0.0, "dw1_pulse"), ("crack", 0.0, "dw1_shard_a"), ("burst", 0.0, "digitama"),
              ("name", 0.0, "evolution")),
    # (the device hatches in silence)
    "burst": (("spark", 0.35, "dw1_pulse"), ("blaze", -1.2, "dw1_swell"), ("born", 0.0, "digitama"),
              ("name", 0.0, "evolution")),
}
#: A `_kun` route's cutscene (utils.evolution_shows.route_show's style) ->
#: the variant it plays: the module data says which ending is which (the
#: DinoKun's routes into the Angel choose "holy", into the Demon "demon").
KUN_STYLES = {"holy": "angel", "demon": "demon", "dark": "demon"}
KIND_CUES = {
    "hatch": (("shake", 0.0, "dw1_pulse"), ("crack", 0.0, "digitama"), ("name", 0.0, "evolution")),
    # No swell: Digimon World 2's music builds to the white-out itself.
    "item": (("descend", 0.0, "dw1_pulse"), ("merge", 0.5, "dw1_start"),
             ("shatter", 0.15, "dw1_shard_a"), ("shatter", 0.45, "dw1_shard_b"),
             ("shatter", 0.75, "dw1_shard_c")),
    "jogress": (("orbs", 0.0, "dw1_start"), ("orbs", 0.0, "dw1_pulse"),
                ("orbs", 0.8, "dw1_shard_a"), ("orbs", 1.6, "dw1_shard_b"),
                ("white", -1.2, "dw1_swell")),
    # The devices' own sounds, as the temporary DigiXros plays them.
    "digixros": (("enter", 0.0, "xros_start"), ("arrive", 0.0, "menu"),
                 ("xslash", 0.0, "xros_animation"), ("name", 0.0, "xros_evolution")),
    "release": (("enter", 0.0, "xros_start"), ("xslash", 0.0, "xros_animation"), ("name", 0.0, "fail")),
}

STYLE_BEATS = {
    # The death (owner, 2026-11-03: "a very rare evolution sequence ... extra
    # juicy and longer"): the main screen as it was while the device's death
    # sound starts; from about 5 s the dying Digimon glitches with its tomb
    # on the sound's tones, harder and harder; from 10 s the screen fades to
    # black; as the last tone ends (12.25 s) a flash, and the evolution. The
    # music starts with the flash, so the black-out falls on its bar line
    # (4.25 s in).
    "death": (
        ("omen", HAUNT_FROM), ("haunt", FADE_FROM - HAUNT_FROM), ("fade", DEATH_TONES[-1][1] - FADE_FROM),
        ("flash", 0.35), ("bones", 2.0), ("storm", 1.9), ("white", 0.3), ("build", 1.2), ("fill", 0.6),
        ("name", 2.2), ("exit", 0.35)),
    # A dud: the charge gives out, a puff of smoke, and the new form drops in.
    "dud": (
        ("enter", 0.35), ("focus", 0.5), ("charge", 1.2), ("fizzle", 1.1), ("smoke", 0.7),
        ("drop", 0.9), ("name", 1.6), ("exit", 0.35)),
    # The Darkness DigiMental: it rises out of the floor, its tendrils bind
    # the Digimon, it sinks in, and the darkness spreads through the form
    # from its edges before it breaks.
    "dark": (
        ("enter", 0.35), ("focus", 0.6), ("descend", 1.4), ("bind", 1.8), ("merge", 0.9),
        ("corrupt", 1.3), ("shatter", 1.0), ("storm", 0.8), ("white", 0.3), ("build", 1.2),
        ("fill", 0.6), ("name", 2.2), ("exit", 0.35)),
    # Holy on an item: the golden DigiMentals' (Miracles, Destiny; owner,
    # 2026-11-03). It comes down slowly in the light, its crest blazes huge
    # behind the Digimon with golden rings rising round it, and the new form
    # comes down from above.
    "holy": (
        ("enter", 0.35), ("focus", 0.6), ("descend", 1.3), ("crest", 1.9), ("merge", 0.9),
        ("scan", 0.6), ("shatter", 1.0), ("storm", 0.8), ("white", 0.35), ("build", 1.3),
        ("fill", 0.6), ("name", 2.4), ("exit", 0.35)),
}
STYLE_CUES = {
    # The device's death sound from the start, cut by the flash as its main
    # part ends (it runs 58 s).
    "death": (("omen", 0.0, "death"), ("flash", 0.0, "!death"), ("flash", 0.0, "dw1_start"),
              ("bones", 0.4, "dw1_shard_a"), ("bones", 0.9, "dw1_shard_b"), ("bones", 1.4, "dw1_shard_c"),
              ("white", -1.2, "dw1_swell")),
    "dud": (("charge", 0.0, "dw1_pulse"), ("fizzle", 0.35, "fail")),
    "dark": (("descend", 0.0, "dw1_pulse"), ("bind", 0.2, "dw1_shard_a"), ("bind", 0.8, "dw1_shard_b"),
             ("merge", 0.5, "dw1_start"), ("corrupt", 0.6, "dw1_pulse"), ("shatter", 0.15, "dw1_shard_a"),
             ("shatter", 0.45, "dw1_shard_b"), ("shatter", 0.75, "dw1_shard_c")),
    "holy": (("descend", 0.0, "dw1_pulse"), ("crest", 0.0, "dw1_start"), ("crest", 0.9, "dw1_pulse"),
             ("merge", 0.5, "dw1_start"), ("shatter", 0.15, "dw1_shard_a"), ("shatter", 0.45, "dw1_shard_b"),
             ("shatter", 0.75, "dw1_shard_c")),
}
#: The scene's colour by style (else the new form's): blood red, violet,
#: G-Cell red, sickly green, holy gold.
STYLE_THEMES = {"death": (215, 35, 45), "dark": (140, 60, 205), "demon": (150, 50, 210),
                "gcell": (235, 55, 40), "virus": (110, 230, 90), "holy": (255, 222, 140)}
#: Where a kind's song peaks, seconds in: a longer storyboard of the kind
#: starts it that long before its white-out (Storyboard.music_lead).
SONG_PEAKS = {"item": 5.1, "jogress": 6.4}
#: Seconds the X-Antibody's orb takes to light up: two bars of the music, so
#: the white-out stays on its bar line. It blinks in, its first orb lights
#: at XORB_FIRST and one more every XORB_EACH, and from XORB_GLOW all pulse.
XORB = 3.0
XORB_FIRST = 0.45
XORB_EACH = 0.3
XORB_GLOW = 2.4
#: The X's orbs' pink.
X_PINK = (255, 90, 220)
#: Each orb's blip, and the pulse when all are lit.
XORB_CUES = tuple(("xorb", XORB_FIRST + i * XORB_EACH, "menu") for i in range(len(X_ORBS))) + (
    ("xorb", XORB_GLOW, "dw1_pulse"),)
#: Seconds a DigiXros's arrive takes for each material: the devices' friend
#: beat (ui.components.xros_animation.XrosAnimation.SEG_PER_FRIEND).
ARRIVE_EACH = 0.4

# Shatter, in fractions of the beat: the first cell leaves at SHATTER_FIRST,
# the last at SHATTER_FIRST + SHATTER_SPREAD (by the square root of its
# place, so slowly and then all at once), and each flies for SHARD_FLIGHT.
SHATTER_FIRST = 0.04
SHATTER_SPREAD = 0.52
SHARD_FLIGHT = 0.4
# Build: a cell flies in for PIECE_FLIGHT of the beat.
PIECE_FLIGHT = 0.45
#: Times the silhouettes trade places in a morph.
MORPH_SWITCHES = 14
#: Seconds of the name card's opening and typing (the same at every tier).
NAME_TYPING = 1.4
#: Turns the jogress orbs make as they spiral together.
ORB_TURNS = 3.0


def tier_for_stage(stage):
    """The storyboard tier for an evolution to *stage* (3 Child, 4 Adult,
    5 Perfect, 6 Ultimate, 7 and up Super Ultimate)."""
    try:
        stage = int(stage)
    except (TypeError, ValueError):
        return 2
    return 1 if stage <= 3 else 2 if stage == 4 else 3 if stage == 5 else 4 if stage == 6 else 5


def _rename(board, old, new):
    """*board* with beat *old* (and its cues) renamed *new*."""
    return replace(board, beats=tuple((new if name == old else name, length) for name, length in board.beats),
                   cues=tuple((new if beat == old else beat, at, sound) for beat, at, sound in board.cues))


def _styled(board, style, kind):
    """*board* in *style* (STYLES). Death and dud replace an evolution's
    beats, dark and holy an item evolution's; the others vary those of an
    evolution, an item one or a jogress."""
    if not style or style not in STYLES or kind in ("hatch", "digixros", "release", "kun", "farewell", "chi"):
        return board
    theme = STYLE_THEMES.get(style)
    item = kind in ("digimental", "item")
    if style == "death":
        return replace(board, label="Dark Evolution", beats=STYLE_BEATS["death"], cues=STYLE_CUES["death"],
                       style=style, theme=theme, dark=True, flash="black", rows=True, rain=False,
                       pillar=False, ring=True, ring_text="DARKEVOLUTION", burst=True, fly=True,
                       gold=False, crown=False, pieces="below", music="evolution", music_from="flash")
    if style == "dud":
        return replace(board, beats=STYLE_BEATS["dud"], cues=STYLE_CUES["dud"], style=style,
                       rows=False, rain=False, pillar=False, ring=False, burst=False, gold=False,
                       crown=False, music="evolution", music_until="fizzle")
    if style == "holy" and item:
        # The golden DigiMentals' (黄金のアーマー進化), in the item's colour,
        # golden; an armor evolution's card says so.
        return replace(board, label="Golden Armor Evolution" if kind == "digimental" else board.label,
                       beats=STYLE_BEATS["holy"], cues=STYLE_CUES["holy"], style=style, gold=True, ring=True,
                       burst=True, fly=True, pieces="above", music_lead=SONG_PEAKS["item"])
    board = replace(board, style=style, theme=theme or board.theme)
    if style == "dark":
        board = replace(board, dark=True, flash="black", pieces="below", gold=False)
        if item:
            return replace(board, beats=STYLE_BEATS["dark"], cues=STYLE_CUES["dark"],
                           music_lead=SONG_PEAKS["item"])
        # A fallen form: the darkness spreads through it for the scan.
        return _rename(board, "scan", "corrupt")
    if style == "demon":
        return replace(board, dark=True, flash="black", pieces="below", ring=True,
                       ring_text="SEVENGREATDEMONLORDS", gold=False)
    if style == "holy":
        return replace(board, pillar=True, ring=True, burst=True, fly=True, pieces="above")
    if style == "x":
        # The X-Antibody's orb lights up after the charge (or the item's
        # merge), orb by orb; then the scans cross as an X. Two bars long, so
        # an evolution's white-out stays on its bar line; an item's or a
        # jogress's song starts later instead.
        board = _rename(_rename(_rename(board, "scan", "xscan"), "morph", "xscan"), "fill", "xfill")
        beats, added = [], False
        for name, length in board.beats:
            beats.append((name, length))
            if name in ("charge", "merge") and not added:
                beats.append(("xorb", XORB))
                added = True
        lead = SONG_PEAKS.get("item" if item else kind, 0.0)
        # The orb stands where the column of light would (it hid the X).
        return replace(board, beats=tuple(beats), music_lead=lead, cues=board.cues + XORB_CUES,
                       pillar=False, label="X Evolution" if kind == "evolution" else board.label)
    if style == "gcell":
        return replace(_rename(_rename(board, "scan", "erode"), "morph", "erode"), flash="atomic", gold=False)
    if style == "virus":
        return replace(_rename(_rename(board, "shatter", "glitch"), "morph", "glitch"), flash="static",
                       gold=False, crown=False)
    if style == "digisoul":
        # The charge takes one more bar of the music, to be seen.
        board = _rename(board, "charge", "soul")
        return replace(board, beats=tuple((name, length + 1.5 if name == "soul" else length)
                                          for name, length in board.beats))
    return board                # night, day: the sky over the backdrop


def storyboard(show):
    """(tier, Storyboard) for *show*: its tier's, or its kind's beats over
    the tier's layers."""
    tier = (int(show.tier) - 1) % len(TIERS) + 1 if show.tier else tier_for_stage(show.to_stage)
    board = TIERS[tier]
    if show.kind == "hatch":
        board = replace(TIERS[1], label="Hatched", beats=KIND_BEATS["hatch"], music="",
                        cues=KIND_CUES["hatch"])
    elif show.kind in ("digimental", "item"):
        # The same storyboard and song (an armor evolution is an item
        # evolution); an armor evolution's card says so.
        board = replace(board, label="Armor Evolution" if show.kind == "digimental" else "Evolution",
                        beats=KIND_BEATS["item"], pillar=True, burst=True, fly=True,
                        music="item", cues=KIND_CUES["item"])
    elif show.kind == "jogress":
        # Into a Super Ultimate too, no crown and no halo: the jogress as it
        # was (owner, 2026-11-03).
        board = replace(board, label="Jogress Evolution", beats=KIND_BEATS["jogress"],
                        pillar=False, fly=True, crown=False, music="jogress", cues=KIND_CUES["jogress"])
    elif show.kind == "digixros":
        # Each further material takes half a second more to arrive, with
        # its own call.
        more = len(show.materials)
        board = replace(board, label="DigiXros", rows=True, rain=False, pillar=False, ring=False,
                        crown=False, burst=True, fly=False, music="",
                        cues=KIND_CUES["digixros"] + tuple(("arrive", ARRIVE_EACH * (i + 1), "menu")
                                                           for i in range(more)),
                        beats=tuple((name, length + ARRIVE_EACH * more if name == "arrive" else length)
                                    for name, length in KIND_BEATS["digixros"]))
    elif show.kind == "release":
        # Each material given back leaves on its own beat, with its call;
        # none known, the X gives the starter at once.
        given = (1 if show.partner_name else 0) + len(show.materials)
        beats = tuple((name, ARRIVE_EACH * given if name == "leave" else length)
                      for name, length in KIND_BEATS["release"]
                      if given or name not in ("split", "leave", "back"))
        board = replace(TIERS[1], label="DigiXros Release", beats=beats, music="",
                        cues=KIND_CUES["release"] + tuple(("leave", ARRIVE_EACH * i, "menu")
                                                          for i in range(given)))
    elif show.kind == "kun":
        # The evolution music (or the module's song) under every form change
        # but the hatching, as the Digimon ones
        variant = show.style if show.style in KUN_BEATS else ""
        board = replace(TIERS[1], label=KUN_LABELS[variant], beats=KUN_BEATS[variant],
                        music="" if variant in ("hatch", "burst") else "evolution", cues=KUN_CUES[variant])
    elif show.kind == "farewell":
        # A Tamagotchi's death: the device's, or ours with Flashy Effects
        # (ui.evolution.chi_farewell); its tone, no song
        from ui.evolution import chi_farewell
        from ui.fx_settings import flashy
        board = replace(TIERS[1], label="Farewell", beats=chi_farewell.beats(flashy()), music="",
                        cues=chi_farewell.CUES, theme=chi_farewell.NIGHT)
    elif show.kind == "chi":
        # A Tamagotchi's form change or hatching: the device's, or ours with
        # Flashy Effects (ui.evolution.chi_evolution), ours under the
        # module's song where it has one and the music is on (the song opens
        # with the device's tune, which otherwise sounds alone)
        from ui.evolution import chi_evolution
        from ui.fx_settings import flashy
        lively, variant = flashy(), "hatch" if show.style == "hatch" else ""
        song = bool(lively and not variant and show.music and audio.evolution_music_on())
        board = replace(TIERS[1], label="Hatched" if variant else "Evolution",
                        beats=chi_evolution.beats(lively, variant), music="evolution" if song else "",
                        cues=chi_evolution.cues(variant, song))
    board = _styled(board, show.style, show.kind)
    if show.label:
        board = replace(board, label=show.label)
    return tier, board


def moods(show):
    """(the evolving forms' mood, the new form's): MOOD_FRAMES or None, the
    idle animation (owner, 2026-11-03). Into the Child and Adult stages
    happy, from Perfect up angry; an armor evolution angry; a jogress angry
    before and after. A hatching, a DigiXros and its release stay idle."""
    if show.kind == "jogress":
        return "angry", "angry"
    if show.kind == "digimental":
        return None, "angry"
    if show.kind not in ("evolution", "item"):
        return None, None
    try:
        stage = int(show.to_stage)
    except (TypeError, ValueError):
        return None, None
    return None, None if stage <= 2 else "happy" if stage <= 4 else "angry"


def tomb_frame(show=None):
    """The tomb the dying Digimon leaves (its module's grave, in its format:
    utils.art_overrides), the game's own without one, or None."""
    try:
        from core import game_globals
        from utils import art_overrides
        pets = getattr(game_globals, "pet_list", None) or []
        index = getattr(show, "pet_index", -1)
        if 0 <= index < len(pets):
            grave = art_overrides.grave(pets[index])
            if grave is not None:
                return grave
        module = runtime_globals.game_modules.get(getattr(show, "module", "") or "")
        grave = art_overrides.grave(module_folder=getattr(module, "folder_path", None))
        if grave is not None:
            return grave
        return image_load(constants.DEAD_FRAME_PATH).convert_alpha()
    except Exception:
        return None


class EvolutionCutscene:
    """Plays one `EvolutionShow`. ``update`` once per frame, ``draw`` onto
    the render surface; ``finished`` when it is over."""

    def __init__(self, show, snapshot=None, seed=None):
        self.show = show
        self.kind = show.kind if show.kind in KINDS else "evolution"
        # A jogress's two partners, a DigiXros's leader and material: the one
        # on the left turns to face the other.
        paired = self.kind in ("jogress", "digixros")
        self.old = HeroSprite(show.from_name, show.from_frames, mirror=paired)
        self.new = HeroSprite(show.to_name, show.to_frames)
        # A release's material given back, when one is known
        given = self.kind == "release" and bool(show.partner_name)
        self.partner = HeroSprite(show.partner_name, show.partner_frames) if paired or given else None
        #: A DigiXros's further materials, in a row after the first (a
        #: release's, given back).
        self.extras = ([HeroSprite(name, frames) for name, frames in show.materials]
                       if self.kind in ("digixros", "release") else [])
        self.item = (HeroSprite(show.item_name, show.item_frames)
                     if self.kind in ("digimental", "item") else None)
        #: A golden DigiMental's crest, drawn huge behind the Digimon.
        self.crest = (HeroSprite(show.item_name, show.item_frames)
                      if self.item is not None and show.style == "holy" else None)
        self.souls = ([HeroSprite(name, [frame]) for name, frame in zip(show.digisoul, show.digisoul_frames)
                       if frame is not None] if show.style == "digisoul" else [])
        #: The new form's own DigiSoul, faint behind it.
        self.own_soul = (HeroSprite(show.digisoul_own, [show.digisoul_own_frame])
                         if show.style == "digisoul" and show.digisoul_own_frame is not None else None)
        #: The old form fallen (a death evolution's flash and bones).
        self.pose = HeroSprite(show.from_name, show.pose_frames) if show.pose_frames else None
        #: A death's prelude: the dying form at a pet's size on the main
        #: screen, fallen, and its tomb; *world* is that screen, live (set by
        #: the scene: scenes.scene_evolution.MainScreen).
        dying = show.style == "death"
        self.dying = HeroSprite(show.from_name, show.from_frames) if dying else None
        self.dying_pose = HeroSprite(show.from_name, show.pose_frames) if dying and show.pose_frames else None
        tomb = tomb_frame(show) if dying else None
        self.tomb = HeroSprite("", [tomb]) if tomb is not None else None
        self.world = None
        #: The game's last frame, broken up as the cutscene starts.
        self.snapshot = snapshot
        self.seed = random.randrange(1 << 30) if seed is None else seed
        #: Seconds the scene has been animating: what moves continuously
        #: (rows, rain, rings, idle frames) follows it, so a skip or a hold
        #: never makes the backdrop jump.
        self.clock = 0.0
        self._last_ms = None
        #: The sounds it played that may still be going (`_silence`).
        self._played = set()
        self.restart()

    def restart(self, tier=None):
        """Play again from the start; an evolution can change *tier* (1-4,
        wrapping)."""
        if tier is not None:
            self.show.tier = (int(tier) - 1) % len(TIERS) + 1
        # A replay (the demo's card) starts in silence.
        self._silence(100)
        self.tier, self.board = storyboard(self.show)
        # One colour for the whole scene: the new form's (HeroSprite.colour),
        # the item's for an armor or item evolution (the DigiMental's
        # crest), golden at the ultimate tier. A jogress's partners keep
        # their own colours for their effects and orbs, the second one's at
        # least 50 degrees of hue from the first's.
        # A style may set the colour (a death's blood red); a dud's is
        # drained toward grey.
        colour = self.board.theme or (self.item or self.new).colour()
        if self.board.style == "dud":
            colour = mix(colour, (140, 140, 140), 0.7)
        self.palette = Palette(colour, gold=self.board.gold)
        # A Super Ultimate's prism, nova, halo and cells: the rainbow, or a
        # dark scene's own shades (a Demon Lord's, BlackSeraphimon's).
        shades = self.palette
        self.spectrum = RAINBOW if not self.board.dark else (
            shades.light, shades.theme, mix(shades.theme, (150, 0, 40), 0.5), shades.dark,
            shades.light, mix(shades.theme, WHITE, 0.2), shades.dark)
        self.fx_old = self.fx_new = self.palette
        self.fx_partner = None
        if self.partner is not None:
            self.fx_old = Palette(self.old.colour())
            self.fx_partner = Palette(self.partner.colour(avoid=self.fx_old.theme))
        self.fx_extras = [Palette(hero.colour()) for hero in self.extras]
        self.fx_item = self.palette if self.item is not None else None
        self.fx_souls = [Palette(soul.colour()) for soul in self.souls]
        self.mood_old, self.mood_new = moods(self.show)
        self.lengths = dict(self.board.beats)
        self.starts = {}
        start = 0.0
        for name, length in self.board.beats:
            self.starts[name] = start
            start += length
        self.total = start
        cues = list(self.board.cues)
        music = self.board.music and audio.evolution_music_on()
        if self.board.music and not music and not any(sound == "evolution" for _, _, sound in cues):
            # Music off (settings): the device's evolution jingle on the card.
            cues.append(("name", 0.0, "evolution"))
        self.cues = sorted((max(0.0, self.starts[beat] + offset), sound)
                           for beat, offset, sound in cues if beat in self.starts)
        audio.preload({sound for _, sound in self.cues})
        self._next_cue = 0
        # The module's song, else the style's default (songs.json defaults,
        # none yet), else the kind's; its hit (songs.json) falls on the
        # white-out: the song starts that far in, or waits.
        self.song = (self.show.music or audio.default_song(self.board.style)
                     or audio.default_song(self.board.music)) if music else ""
        # A storyboard may start its music on a later beat (a death's, with
        # the flash), or so long before the white-out (a longer armor
        # evolution's, on its song's peak), and fade it out before the exit
        # (a dud's, as it fizzles).
        begin = self.starts.get(self.board.music_from, 0.0)
        # (a `_kun` form change has no white-out: its burst is the moment)
        white = self.starts.get("white", self.starts.get("burst"))
        if self.board.music_lead and white is not None:
            begin = max(0.0, white - self.board.music_lead)
        offset = audio.song_offset(self.song, None if white is None else white - begin, self.show.module)
        self._music_from = max(0.0, offset)
        self._music_at = begin + max(0.0, -offset)
        self._music = not self.song
        self._music_faded = False
        if self.board.music_until in self.starts:
            self._fade_at, self._fade_ms = self.starts[self.board.music_until], 400
        else:
            self._fade_at, self._fade_ms = self.starts["exit"], 1000 * (self.lengths["exit"] + 0.25)
        #: Seconds into the storyboard.
        self.t = 0.0
        self.finished = False
        self.holding = False
        self.layout_size = None
        #: XWM's DigiXros and its release draw themselves
        #: (ui.evolution.xros_mini), at 1x; a `_kun` form change its egg of
        #: light (ui.evolution.kun_egg).
        self.mini = None
        if self.kind == "digixros":
            from ui.evolution.xros_mini import MiniXros
            self.mini = MiniXros(self)
        elif self.kind == "release":
            from ui.evolution.xros_mini import MiniRelease
            self.mini = MiniRelease(self)
        elif self.kind == "farewell":
            from ui.evolution.chi_farewell import ChiFarewell
            self.mini = ChiFarewell(self)
        elif self.kind == "chi":
            from ui.evolution.chi_evolution import ChiEvolution
            self.mini = ChiEvolution(self)
        elif self.kind == "kun":
            if self.show.style == "burst":
                from ui.evolution.kun_burst import KunBurst
                self.mini = KunBurst(self)
            else:
                from ui.evolution.kun_egg import KunEgg
                self.mini = KunEgg(self)

    # ------------------------------------------------------------------
    # Time and sound
    # ------------------------------------------------------------------

    def update(self):
        if self.finished:
            return
        now = pygame.time.get_ticks()
        rate = max(1, constants.FRAME_RATE)
        dt = 1.0 / rate if self._last_ms is None else (now - self._last_ms) / 1000.0
        self._last_ms = now
        dt = min(max(dt, 0.0), 2.0 / rate)
        if not self._music and self.t >= self._music_at:
            self._music = True
            audio.start_music(self.song, self._music_from, self.show.module)
        self.clock += dt
        if not self.holding:
            self.t += dt
        if self.world is not None and self.t < self.prelude_end:
            self.world.update()
        if self.show.demo and self.t >= self.starts["exit"]:
            # The stand-in pair holds on its card until a press.
            self.t = self.starts["exit"]
            self.holding = True
        while self._next_cue < len(self.cues) and self.cues[self._next_cue][0] <= self.t:
            self._cue(self.cues[self._next_cue][1])
            self._next_cue += 1
        if not self._music_faded and self.t >= self._fade_at:
            self._music_faded = True
            audio.fade_music(self._fade_ms)
        if self.t >= self.total:
            self.finished = True
            self._silence()

    def _cue(self, sound):
        """Play *sound*; "!name" stops one played before (the death sound
        cut by the flash)."""
        if sound.startswith("!"):
            audio.stop(sound[1:], 120)
            self._played.discard(sound[1:])
        else:
            audio.play(sound)
            self._played.add(sound)

    def _silence(self, fade_ms=250):
        """Fade out every sound this cutscene played that may still be going:
        none outlasts it (the device's death sound runs 58 s)."""
        for sound in self._played:
            audio.stop(sound, fade_ms)
        self._played = set()

    @property
    def prelude_end(self):
        """Seconds a death's prelude on the main screen lasts (0: none); a
        Tamagotchi's farewell, form change and hatching are on the main
        screen to their end."""
        if self.kind in ("farewell", "chi"):
            return self.total
        return self.starts.get("flash", 0.0) if "omen" in self.starts else 0.0

    def beat(self):
        """(name, progress 0-1) of the beat being played."""
        for name, length in self.board.beats:
            if self.t < self.starts[name] + length:
                return name, clamp01((self.t - self.starts[name]) / length)
        return self.board.beats[-1][0], 1.0

    def skip(self):
        """Jump to the name card (the skipped sounds stay unplayed); on the
        card, leave (a demo holds there)."""
        name_start = self.starts["name"]
        if self.t < name_start:
            self.t = name_start
            # The skipped beats' sounds stop with them.
            self._silence(150)
            while self._next_cue < len(self.cues) and self.cues[self._next_cue][0] < name_start:
                self._next_cue += 1
            if not self._music:
                # A song still waiting for its hit comes in where it would be.
                self._music = True
                audio.start_music(self.song, self._music_from + name_start - self._music_at, self.show.module)
        elif self.show.demo:
            self.t = self.starts["exit"]
        else:
            self.t = max(self.t, self.starts["exit"])

    def stop(self):
        """End now (the music and the sounds fade quickly)."""
        audio.fade_music(250)
        self._silence()
        self.finished = True

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _stand(self, hero, x):
        """The top-left that stands *hero* on the floor centred on *x*."""
        return (int(x) - hero.size[0] // 2, self.floor_y - hero.size[1])

    @staticmethod
    def _centre(hero, pos):
        return (pos[0] + hero.size[0] // 2, pos[1] + hero.size[1] // 2)

    def _layout(self, size):
        """Place and pre-render everything for a render size."""
        w, h = size
        self.layout_size = size
        unit = min(w, h) / 240.0
        short = min(w, h)
        self.unit = unit
        self.line = max(1, int(round(unit)))
        rng = random.Random(self.seed)
        board = self.board

        # The forms: about a third of the screen (a little less for the two
        # partners of a jogress), whole pixels per dot.
        def build(hero, share):
            hero.build(max(1, round(share * short / max(hero.grid))))

        build(self.old, 0.3 if self.partner else 0.36)
        build(self.new, 0.36)
        self.cx, self.floor_y = w // 2, int(h * 0.6)
        self.extra_pos, self.extra_centre = [], []
        if self.extras:
            # A DigiXros of three or more: in a row, the leader on the left.
            row = [self.old, self.partner] + self.extras
            for hero in row:
                build(hero, min(0.3, 0.8 / len(row)))
            spots = [self._stand(hero, w * (i + 0.5) / len(row)) for i, hero in enumerate(row)]
            self.old_pos, self.partner_pos, self.extra_pos = spots[0], spots[1], spots[2:]
            self.partner_centre = self._centre(self.partner, self.partner_pos)
            self.extra_centre = [self._centre(hero, pos) for hero, pos in zip(self.extras, self.extra_pos)]
        elif self.partner is not None:
            build(self.partner, 0.3)
            widest = max(self.old.size[0], self.partner.size[0])
            apart = min(max(0.24 * w, 0.62 * widest), w / 2 - widest / 2 - 2 * unit)
            self.old_pos = self._stand(self.old, self.cx - apart)
            self.partner_pos = self._stand(self.partner, self.cx + apart)
            self.partner_centre = self._centre(self.partner, self.partner_pos)
        else:
            self.old_pos = self._stand(self.old, self.cx)
        if self.pose is not None:
            build(self.pose, 0.36)
            self.pose_pos = self._stand(self.pose, self.cx)
        self.new_pos = self._stand(self.new, self.cx)
        self.old_centre = self._centre(self.old, self.old_pos)
        self.new_centre = self._centre(self.new, self.new_pos)
        if self.partner is not None:
            heights = [self.old_centre[1], self.partner_centre[1]] + [c[1] for c in self.extra_centre]
            self.meet = (self.cx, sum(heights) // len(heights))
        else:
            self.meet = self.new_centre
        cx, cy = self.new_centre
        self.flash_reach = math.hypot(max(cx, w - cx), max(cy, h - cy)) + 2
        self.streak_reach = 0.7 * max(w, h)
        self.shard_reach = 0.45 * max(w, h)

        palette = self.palette
        # The world: the names before the white-out (both partners' for a
        # jogress) and after it.
        before = [self.old.name] + ([self.partner.name] if self.partner else [])
        self.rows_old = (NameRows(size, unit, [(name, palette) for name in before], rng)
                         if board.rows else None)
        self.rows_new = NameRows(size, unit, [(self.new.name, palette)], rng) if board.rows else None
        self.rain = CodeRain(size, unit, palette, rng) if board.rain else None
        self.rings = FloorRings((self.cx, self.floor_y), 0.56 * w, unit, palette)
        self.streaks = Streaks(18, rng)
        self.sparkles = Sparkles(8, rng)
        self.wipe = BlockWipe(size, unit, self.meet if self.partner else self.old_centre, rng)

        widest = max(self.old.size[0], self.new.size[0])
        self.pillar = (Pillar(self.cx, self.floor_y, 0.55 * widest, unit, palette, dark=board.dark)
                       if board.pillar else None)
        # The floor ring is golden, or in a dark scene's colour (a death's,
        # a Demon Lord's).
        own = palette if board.ring_text or board.dark else Palette(GOLD)
        self.ring = (GlyphRing((self.cx, self.floor_y), 0.85 * widest, unit,
                               own, text=board.ring_text or None)
                     if board.ring else None)
        # A Super Ultimate's crown: a second ring over the head, turning the
        # other way, in the floor ring's colours.
        self.crown = (GlyphRing((self.cx, max(int(0.1 * h), self.new_pos[1] - int(0.05 * h))),
                                0.45 * widest, unit, own, spin=-1.3)
                      if board.crown else None)
        self.burst = Starburst(self.new_centre, 0.8 * max(w, h), palette) if board.burst else None
        style = board.style
        self.night = NightSky(size, unit, palette, rng) if self.show.style == "night" else None
        self.day = DaySky(size, unit, palette, rng) if self.show.style == "day" else None
        self.rays = Rays(self.cx, self.floor_y, w, palette) if style == "holy" else None
        self.flames = Flames(self.cx, self.floor_y, 0.9 * w, unit, palette, rng) if style == "demon" else None
        self.static = Static(size, unit, palette) if board.flash == "static" else None
        # A dud's puff of smoke.
        self.puffs = [(rng.uniform(-0.4, 0.4), rng.uniform(-0.3, 0.3), rng.uniform(0.25, 0.42))
                      for _ in range(7)]
        # The DigiSoul fed, swirling in; the call on a band at the top; the
        # new form's own DigiSoul, large and faint behind.
        for soul in self.souls:
            build(soul, 0.1)
        lead = self.fx_souls[0] if self.fx_souls else palette
        self.soul_banner = Banner(w, int(0.05 * h), unit, lead, "DigiSoul", "Charge!") if self.souls else None
        if self.own_soul is not None:
            # Fullscreen (owner, 2026-11-03): covering the screen, centred.
            soul = self.own_soul
            soul.build(max(1, -(-max(w, h) // max(soul.grid))))
            self.own_soul_pos = ((w - soul.size[0]) // 2, (h - soul.size[1]) // 2)
        # The X-Antibody's orb, behind the Digimon.
        self.x_orb = self._build_x_orb(int(0.68 * short)) if "xorb" in self.lengths else None
        # A golden DigiMental's crest, towering behind the Digimon: its drawn
        # part (an item fills only the middle of its picture) 0.7 of the
        # screen tall, centred a little above the Digimon's head.
        if self.crest is not None:
            dots = self.crest.pixels[0] or {(0, 0): None}
            xs, ys = [x for x, _y in dots], [y for _x, y in dots]
            self.crest.build(max(1, round(0.7 * short / (max(ys) - min(ys) + 1))))
            scale = self.crest.scale
            mid_x, mid_y = (min(xs) + max(xs) + 1) * scale / 2, (min(ys) + max(ys) + 1) * scale / 2
            self.crest_pos = (int(self.cx - mid_x), int(self.old_pos[1] + 0.1 * h - mid_y))
        if "omen" in self.lengths:
            self._layout_prelude()
        if self.item is not None:
            # A sixth of the screen: item art is drawn 1x or 3x.
            build(self.item, 0.17)
            iw, ih = self.item.size
            hover_y = max(int(0.1 * h), self.old_pos[1] - ih - int(0.05 * h))
            self.item_hover = (self.cx - iw // 2, hover_y)
            self.item_centre = (self.cx, hover_y + ih // 2)
            self.item_burst = Starburst(self.item_centre, 0.45 * short, self.fx_item)
            # The Darkness DigiMental's tendrils: to cells on the form's edge,
            # (target, when it shoots out, its wave's phase).
            edges = [cell for cell in self.old.cells if cell[3]] or self.old.cells
            self.tendrils = [(self.old.cell_rect(col, row, self.old_pos).center, 0.06 * i, rng.random() * 6.3)
                             for i, (col, row, _rgb, _edge) in enumerate(rng.sample(edges, min(6, len(edges))))]

        banner_top = self.floor_y + int(0.07 * h)
        self.banner = Banner(w, banner_top, unit, palette, board.label, self.new.name)
        if banner_top + self.banner.height > h:
            self.banner = Banner(w, max(0, h - self.banner.height), unit, palette,
                                 board.label, self.new.name)
        self.snapshot_fits = self.snapshot is not None and self.snapshot.get_size() == size
        self._plan_cells(rng, size)

    def _layout_prelude(self):
        """A death's prelude: the dying form and its tomb at a pet's size,
        standing on the main screen's ground in the middle (the live
        screen's spot; else where the cutscene would stand it)."""
        spot = self.world.spot if self.world is not None else None
        self.spot = spot or pygame.Rect(self.old_pos, self.old.size)
        self.dying_at = {}
        for hero in (self.dying, self.dying_pose, self.tomb):
            if hero is not None:
                hero.build(max(1, round(self.spot.h / max(hero.grid))))
                self.dying_at[id(hero)] = (self.spot.centerx - hero.size[0] // 2, self.spot.bottom - hero.size[1])

    def _build_x_orb(self, height):
        """The X-Antibody's orb (X_ORB_PATH) *height* pixels tall over the
        scene's void, its outside colour-keyed: {"dim", "lit", "bright":
        pictures, "orbs": [(lit patch, its rect, centre), ...] in the order
        they light up, "pos"}; None when the picture is missing."""
        try:
            source = image_load(X_ORB_PATH).convert_alpha()
        except Exception as error:
            runtime_globals.game_console.log(f"[Evolution] {X_ORB_PATH}: {error}")
            return None
        sw, sh = source.get_size()
        size = (max(1, round(sw * height / sh)), height)
        art = pygame.transform.smoothscale(source, size)
        lit = display_format(pygame.Surface(size))
        lit.fill(self.palette.void)
        lit.blit(art, (0, 0))
        bright = lit.copy()
        bright.fill((70, 60, 70), special_flags=pygame.BLEND_RGB_ADD)
        dim = lit.copy()
        radius = max(2, int(X_ORB_RADIUS * size[0]))
        # Unlit, an orb is a dull violet: its lit pixels multiplied down.
        shade = pygame.Surface((2 * radius, 2 * radius))
        shade.fill(WHITE)
        pygame.draw.circle(shade, (75, 55, 110), (radius, radius), radius)
        orbs = []
        for fx, fy in X_ORBS:
            centre = (int(fx * size[0]), int(fy * size[1]))
            rect = pygame.Rect(centre[0] - radius, centre[1] - radius, 2 * radius, 2 * radius)
            dim.blit(shade, rect, special_flags=pygame.BLEND_MULT)
            orbs.append((lit.subsurface(rect).copy(), rect, centre))
        # Outside the glass: the scene shows through.
        outside = pygame.mask.from_surface(art, 40)
        outside.invert()
        key = (255, 0, 254)
        for picture in (dim, lit, bright):
            outside.to_surface(picture, setcolor=key, unsetcolor=None)
            picture.set_colorkey(key, pygame.RLEACCEL)
        cx, cy = self.old_centre
        return {"dim": dim, "lit": lit, "bright": bright, "orbs": orbs, "radius": radius,
                "pos": (cx - size[0] // 2, cy - size[1] // 2)}

    def _plan_cells(self, rng, size):
        """Where each cell flies: the old form's off (shatter; a death's
        fallen body's flesh), an egg's shell, the partners' into their orbs,
        and the new form's in."""
        body, body_pos = self._body()
        cells = list(body.cells)
        rng.shuffle(cells)
        last = max(1, len(cells) - 1)
        cx, cy = self._centre(body, body_pos)
        self.shards = []
        for i, (col, row, rgb, _edge) in enumerate(cells):
            rect = body.cell_rect(col, row, body_pos)
            angle = math.atan2(rect.centery - cy, rect.centerx - cx) + rng.uniform(-0.4, 0.4)
            leave = SHATTER_FIRST + SHATTER_SPREAD * math.sqrt(i / last)
            self.shards.append((rect, leave, math.cos(angle), math.sin(angle),
                                rng.uniform(0.5, 1.0), i % 3 == 0, rgb))
        self.shards.sort(key=lambda shard: shard[1])

        # G-Cells: each cell is eroded when the spread from a few seeds
        # reaches it (with some noise).
        self.infection = []
        if self.board.style == "gcell" and cells:
            seeds = rng.sample(cells, min(3, len(cells)))
            reach = [min(math.hypot(col - s[0], row - s[1]) for s in seeds) for col, row, _r, _e in cells]
            far = max(reach) or 1
            for (col, row, _rgb, _edge), d in zip(cells, reach):
                self.infection.append((self.old.cell_rect(col, row, self.old_pos),
                                       0.65 * d / far + 0.2 * rng.random()))

        # Darkness: it spreads through each form from its edges inward.
        self.corruption = []
        if "corrupt" in self.lengths:
            for hero, pos, _centre, _palette in self._actors():
                edges = [(col, row) for col, row, _r, edge in hero.cells if edge] or [(0, 0)]
                depth = [min(abs(col - ec) + abs(row - er) for ec, er in edges) for col, row, _r, _e in hero.cells]
                deepest = max(depth, default=0) or 1
                self.corruption += [(hero.cell_rect(col, row, pos), 0.7 * d / deepest + 0.15 * rng.random())
                                    for (col, row, _r, _e), d in zip(hero.cells, depth)]

        # An egg's shell: its upper cells, thrown up and out to fall.
        unit = self.unit
        self.shells = []
        rows = max(1, max((row for _c, row, _r, _e in self.old.cells), default=0))
        for col, row, rgb, _edge in self.old.cells:
            if row > 0.6 * rows:
                continue
            rect = self.old.cell_rect(col, row, self.old_pos)
            side = (rect.centerx - cx) / max(1, self.old.size[0] / 2)
            self.shells.append((rect, rgb, side * unit * rng.uniform(60, 120),
                                -unit * rng.uniform(90, 160)))

        # The jogress partners' cells, gathering into their orbs.
        self.gathering = []
        if self.partner is not None:
            for hero, pos in ((self.old, self.old_pos), (self.partner, self.partner_pos)):
                self.gathering.append([hero.cell_rect(col, row, pos) for col, row, _r, _e in hero.cells])

        far = 0.75 * max(size)
        self.pieces = []
        for col, row, _rgb, edge in self.new.cells:
            rect = self.new.cell_rect(col, row, self.new_pos)
            colour = self.fx_new.theme
            if self.partner is not None:
                # From each partner's side, in its colour.
                left = rect.centerx < self.cx
                angle = rng.uniform(math.pi - 0.7, math.pi + 0.7) if left else rng.uniform(-0.7, 0.7)
                colour = (self.fx_old if left else self.fx_partner).light
            elif self.board.pieces == "above":
                angle = -math.pi / 2 + rng.uniform(-0.6, 0.6)       # down from the light
            elif self.board.pieces == "below":
                angle = math.pi / 2 + rng.uniform(-0.6, 0.6)        # up out of the dark
            else:
                angle = rng.uniform(0, 2 * math.pi)
                if self.board.crown:
                    colour = self.spectrum[len(self.pieces) % len(self.spectrum)]   # a Super Ultimate's
            if self.board.fly:
                start = (rect.x + math.cos(angle) * far, rect.y + math.sin(angle) * far)
                arrive = rng.uniform(0.05, 1 - PIECE_FLIGHT - 0.05)
            else:
                start, arrive = None, rng.uniform(0.1, 0.8)
            self.pieces.append((rect, arrive, start, edge, colour))

    # ------------------------------------------------------------------
    # Draw
    # ------------------------------------------------------------------

    def draw(self, surface):
        if self.mini is not None:
            self.mini.draw(surface, self)
            return
        if surface.get_size() != self.layout_size:
            self._layout(surface.get_size())
        beat, p = self.beat()
        getattr(self, "_draw_" + beat)(surface, p)

    def _seconds(self, beat, p):
        return p * self.lengths.get(beat, 0)

    def _body(self):
        """The old form as the cutscene first shows it, and where: fallen
        in a death evolution, else standing."""
        if self.pose is not None:
            return self.pose, self.pose_pos
        return self.old, self.old_pos

    def _actors(self, arrived=True):
        """The evolving form(s): (hero, top-left, centre, effect colours). A
        DigiXros's material only once it has *arrived*."""
        actors = [(self.old, self.old_pos, self.old_centre, self.fx_old)]
        if self.partner is not None and (arrived or self.kind != "digixros"):
            actors.append((self.partner, self.partner_pos, self.partner_centre, self.fx_partner))
            actors += list(zip(self.extras, self.extra_pos, self.extra_centre, self.fx_extras))
        return actors

    def _backdrop(self, surface, new=False, burst=0.0):
        """The world, with the old names before the white-out or the new
        one after it (*new*), and the starbursts behind the new form; a
        style's sky, fire or light."""
        surface.fill(self.palette.void)
        if self.night is not None:
            self.night.draw(surface, self.clock)
        if self.day is not None:
            self.day.draw(surface, self.clock)
        if self.own_soul is not None:
            # Barely visible (owner, 2026-11-03); a little brighter as it charges.
            charging = "soul" in self.starts and 0 <= self.t - self.starts["soul"] < self.lengths["soul"]
            surface.blit(self.own_soul.shaded(0.7 if charging and int(self.clock * 4) % 2 else 0.8),
                         self.own_soul_pos)
        if self.x_orb is not None and not new and self.t >= self.starts["xorb"] + self.lengths["xorb"]:
            surface.blit(self.x_orb["lit"], self.x_orb["pos"])     # lit from its beat on
        if self.burst is not None:
            self.burst.draw(surface, self.clock, burst)
        rows = self.rows_new if new else self.rows_old
        if rows is not None:
            rows.draw(surface, self.clock)
        if self.rain is not None:
            self.rain.draw(surface, self.clock)
        if self.rays is not None and new:
            self.rays.draw(surface, self.clock, 1.0)
        if self.flames is not None:
            self.flames.draw(surface, self.clock, 1.0)
        self.rings.draw(surface, self.clock, 0.0)

    def _ring(self, surface, shown, front):
        if self.ring is not None:
            self.ring.draw(surface, self.clock, shown, front)
        if self.crown is not None:
            self.crown.draw(surface, self.clock, shown, front)

    @property
    def _glow(self):
        """What lights up white, or in a dark scene its colour."""
        return self.palette.light if self.board.dark else WHITE

    def _storm_colour(self):
        """The glow balls' colour now: flickering grey, or a style's."""
        tick = int(self.clock * 15)
        board = self.board
        if board.dark:
            return (self.palette.theme, self.palette.dark, BLACK)[tick % 3]
        if board.style == "gcell":
            return (self.palette.theme, FLASHES["atomic"], WHITE)[tick % 3]
        if board.style == "virus":
            return (self.palette.light, (255, 60, 220), BLACK)[tick % 3]
        if board.crown:
            return self.palette.flicker[tick % len(self.palette.flicker)]
        grey = 200 + (tick * 37) % 56
        return (grey, grey, grey)

    def _idle(self, hero):
        """The form's idle animation frame (frames 0 and 1, half a second each)."""
        return hero.frames[int(self.clock * 2) % min(2, len(hero.frames))]

    def _acting(self, hero, mood):
        """The form's animation for *mood* (MOOD_FRAMES): that frame and idle
        frame 0 in turn, half a second each, as the main screen plays happy
        and angry (models.animation.Animation); idle with no mood, or when
        the form has no such frame (an egg's frame 2 is its hatching)."""
        index = MOOD_FRAMES.get(mood)
        if index is None or len(hero.frames) <= index:
            return self._idle(hero)
        return hero.frames[index if int(self.clock * 2) % 2 == 0 else 0]

    def _scanned(self, surface, hero, pos, split, palette):
        """*hero* in colour above a scanline *split* pixels from its top and
        as its wireframe below it (DW3 draws two clipped layers)."""
        w, h = hero.size
        x, y = pos
        if split > 0:
            surface.blit(self._idle(hero), (x, y), (0, 0, w, split))
        if split < h:
            surface.blit(hero.wire(palette.theme, palette.light), (x, y + split),
                         (0, split, w, h - split))
        pad = self.line * 3
        surface.fill(palette.light, (x - pad, y + split - self.line, w + 2 * pad, self.line * 3))
        surface.fill(WHITE, (x - pad, y + split, w + 2 * pad, self.line))

    def _storm(self, surface, p, centre, colour, forms):
        """DW1's glow balls: a new one every other frame at 30 fps, in turn
        in front of and behind *forms* ((picture, top-left), ...), growing
        until even the smallest fills the screen (white at their core, or
        black in a dark scene)."""
        tick = int(self.clock * 15)
        radius = self.flash_reach * ease_in(p) * 1.25 * (0.8 + 0.2 * ((tick * 5) % 7) / 6)
        core = BLACK if self.board.dark else WHITE

        def ball():
            iris_close(surface, centre, radius, colour)
            iris_close(surface, centre, radius * 0.6, core)

        if tick % 2:
            ball()
        for picture, pos in forms:
            surface.blit(picture, pos)
        if not tick % 2:
            ball()

    # --- the beats -----------------------------------------------------

    def _draw_enter(self, surface, p):
        self._backdrop(surface)
        if self.pose is not None:
            surface.blit(self.pose.frames[0], self.pose_pos)
        else:
            for hero, pos, _centre, _palette in self._actors(arrived=False):
                surface.blit(self._idle(hero), pos)
        if self.snapshot_fits:
            self.wipe.keep(surface, self.snapshot, p)
        else:
            self.wipe.cover(surface, BLACK, 1 - p)

    def _draw_focus(self, surface, p):
        self._backdrop(surface)
        self._ring(surface, ease_out(p), False)
        for hero, pos, _centre, _palette in self._actors(arrived=False):
            surface.blit(self._acting(hero, self.mood_old), pos)
        self._ring(surface, ease_out(p), True)

    def _draw_charge(self, surface, p):
        self._backdrop(surface)
        if self.pillar is not None:
            self.pillar.draw(surface, self.clock, ease_out(p / 0.6))
        self._ring(surface, 1, False)
        # Flashes from 1.5 to 7.5 a second: the phase is the rate's integral.
        s, length = self._seconds("charge", p), self.lengths["charge"]
        flash = (1.5 * s + 3.0 * s * s / length) % 1.0 < 0.4
        for hero, pos, centre, palette in self._actors():
            self.streaks.draw(surface, centre, self.streak_reach, self.clock, palette.light, self.line)
            if flash:
                # Inside the white pillar a white flash would vanish: a shadow.
                picture = hero.silhouette(palette.deep if self.pillar else WHITE)
            else:
                picture = self._acting(hero, self.mood_old)
            surface.blit(picture, pos)
        self._ring(surface, 1, True)

    def _draw_scan(self, surface, p):
        self._backdrop(surface)
        if self.pillar is not None:
            self.pillar.draw(surface, self.clock, 1)
        self._ring(surface, 1, False)
        for hero, pos, _centre, palette in self._actors():
            self._scanned(surface, hero, pos, int(hero.size[1] * (1 - p)), palette)
        self._ring(surface, 1, True)

    def _draw_shatter(self, surface, p):
        palette, void = self.fx_old, self.palette.void
        self._backdrop(surface)
        if self.pillar is not None:
            self.pillar.draw(surface, self.clock, 1)
        self._ring(surface, 1, False)
        flicker = palette.flicker[int(self.clock * 20) % len(palette.flicker)]
        tint = mix(flicker, WHITE, 0.7 * p)
        hero = self.old
        flying = []
        for shard in self.shards:
            age = (p - shard[1]) / SHARD_FLIGHT
            if age < 0:
                hero.draw_wire_cell(surface, shard[0], tint)
            elif age < 1:
                flying.append((shard, age))
        cx, cy = self.old_centre
        for (rect, _leave, ux, uy, speed, flare, _rgb), age in flying:
            # A streak from the body and a ring where the cell was: on every
            # third cell, or the end (dozens leaving at once) is a tangle.
            if flare and age < 0.15:
                pygame.draw.line(surface, palette.light, (cx, cy), rect.center, self.line)
            if flare and age < 0.3:
                radius = rect.w * (0.6 + 2 * age / 0.3)
                pygame.draw.circle(surface, mix(palette.light, void, age / 0.3),
                                   rect.center, int(radius), self.line)
            dist = speed * self.shard_reach * ease_out(age)
            side = max(1, int(rect.w * (1 - age)))
            surface.fill(tint, (int(rect.centerx + ux * dist) - side // 2,
                                int(rect.centery + uy * dist) - side // 2, side, side))
        self._ring(surface, 1, True)

    def _morph_form(self, p, switches):
        """Which form a morph shows at *p*: they trade places faster and
        faster, and it ends on the new one."""
        return self.new if p > 0.9 or int(switches * p * p) % 2 else self.old

    def _draw_morph(self, surface, p):
        self._backdrop(surface)
        self._ring(surface, 1, False)
        self.streaks.draw(surface, self.old_centre, self.streak_reach, self.clock,
                          self.fx_old.light, self.line)
        hero = self._morph_form(p, MORPH_SWITCHES)
        surface.blit(hero.silhouette(WHITE), self.new_pos if hero is self.new else self.old_pos)
        self._ring(surface, 1, True)

    def _draw_storm(self, surface, p):
        self._backdrop(surface)
        if self.pillar is not None:
            self.pillar.draw(surface, self.clock, 1 - p)
        if "morph" in self.lengths:
            hero = self.new                     # the morph came before
        else:
            hero = self._morph_form(p, MORPH_SWITCHES // 2)
        pos = self.new_pos if hero is self.new else self.old_pos
        self._storm(surface, p, self.new_centre, self._storm_colour(), ((hero.silhouette(self._glow), pos),))

    def _draw_white(self, surface, p):
        """The white-out; a dark scene's black-out (a ring of its colour
        racing out), a virus's static, G-Cells' atomic blue."""
        flash = self.board.flash
        surface.fill(FLASHES.get(flash, WHITE))
        if flash == "black":
            radius = int(self.flash_reach * ease_out(p))
            if radius > self.line * 2:
                pygame.draw.circle(surface, self.palette.theme, self.new_centre, radius, self.line * 2)
        elif flash == "static" and self.static is not None:
            self.static.draw(surface, self.clock, 3.0)

    def _draw_build(self, surface, p):
        palette = self.fx_new
        self._backdrop(surface, new=True)
        hero = self.new
        flying = []
        if "fill" not in self.lengths:
            # The first stages and a hatchling simply appear, blinking white.
            blink = p < 0.3 and int(self.clock * 20) % 2
            surface.blit(hero.silhouette(WHITE) if blink else self._idle(hero), self.new_pos)
        else:
            for rect, arrive, start, edge, colour in self.pieces:
                if start is None:
                    landed = p >= arrive
                else:
                    q = (p - arrive) / PIECE_FLIGHT
                    landed = q >= 1
                    if 0 <= q < 1:
                        flying.append((rect, start, q, colour))
                if landed:
                    hero.draw_wire_cell(surface, rect, palette.light if edge else palette.theme)
        iris_open(surface, self.new_centre, self.flash_reach * ease_out(p / 0.45),
                  FLASHES.get(self.board.flash, WHITE))
        # Flying cells over the light: data converging through it.
        for rect, (sx, sy), q, colour in flying:
            k = ease_out(q)
            surface.fill(colour, (int(sx + (rect.x - sx) * k), int(sy + (rect.y - sy) * k),
                                  rect.w, rect.h))

    def _draw_fill(self, surface, p):
        self._backdrop(surface, new=True, burst=p)
        self._scanned(surface, self.new, self.new_pos, int(self.new.size[1] * p), self.fx_new)

    def _draw_name(self, surface, p):
        self._backdrop(surface, new=True, burst=1.0)
        s = self._seconds("name", p)
        self._ring(surface, ease_out(s / 0.4), False)
        if self.board.crown:
            # A Super Ultimate's halo: one ring, breathing, going through the
            # rainbow.
            r = ease_out(s / 0.6) * self.new.size[0] * (0.62 + 0.03 * math.sin(self.clock * 3))
            if r > self.line:
                colour = self.spectrum[int(self.clock * 4) % len(self.spectrum)]
                pygame.draw.circle(surface, colour, self.new_centre, int(r), self.line)
        hop = int(abs(math.sin(clamp01(s / 0.5) * math.pi)) * 8 * self.unit)
        x, y = self.new_pos
        surface.blit(self._acting(self.new, self.mood_new), (x, y - hop))
        self._ring(surface, ease_out(s / 0.4), True)
        self.sparkles.draw(surface, self.new_centre,
                           (self.new.size[0] * 0.75, self.new.size[1] * 0.75),
                           self.clock, self.unit, self.line)
        self.banner.draw(surface, s / NAME_TYPING)

    def _draw_exit(self, surface, p):
        self._draw_name(surface, 1.0)
        self.wipe.cover(surface, BLACK, p)

    # --- Super Ultimate (tier 5) ----------------------------------------

    def _draw_prism(self, surface, p):
        """The wireframe splits into the seven colours of the rainbow: copies
        fan out round it, turning, and close back in on it, white."""
        self._backdrop(surface)
        if self.pillar is not None:
            self.pillar.draw(surface, self.clock, 1)
        self._ring(surface, 1, False)
        hero, (x, y) = self.old, self.old_pos
        spread = math.sin(clamp01(p) * math.pi) * 0.3 * hero.size[0]
        for i, colour in enumerate(self.spectrum):
            a = self.clock * 2.5 + i * 2 * math.pi / len(self.spectrum)
            surface.blit(hero.wire(colour, mix(colour, WHITE, 0.5)),
                         (int(x + math.cos(a) * spread), int(y + math.sin(a) * spread * 0.5)))
        blink = p > 0.85 and int(self.clock * 16) % 2
        surface.blit(hero.silhouette(WHITE) if blink else hero.wire(self.fx_old.theme, self.fx_old.light), (x, y))
        self._ring(surface, 1, True)

    def _draw_implode(self, surface, p):
        """Everything is drawn into one point: the world goes black, the
        scattered cells fly back in rainbow colours, rainbow rings and
        streaks close in, and the light at the heart shrinks to a point."""
        cx, cy = self.old_centre
        if p < 0.3:
            self._backdrop(surface)
        else:
            surface.fill(mix(self.palette.void, BLACK, clamp01((p - 0.3) / 0.4)))
        reach, close = self.flash_reach, ease_in(p)
        for i, colour in enumerate(self.spectrum[::3]):
            r = reach * (1 - i / 4) * (1 - close)
            if r > self.line * 2:
                pygame.draw.circle(surface, colour, (cx, cy), int(r), self.line * 2)
        for j in range(10):
            a = j * math.pi / 5 + self.clock * 0.5
            f = (self.clock * 2.5 + j / 10) % 1.0
            outer = reach * (1.1 - f)
            inner = outer * 0.7
            pygame.draw.line(surface, self.palette.light if j % 2 else WHITE,
                             (cx + math.cos(a) * outer, cy + math.sin(a) * outer),
                             (cx + math.cos(a) * inner, cy + math.sin(a) * inner), self.line)
        for i, (rect, _leave, ux, uy, speed, _flare, _rgb) in enumerate(self.shards):
            q = ease_in(clamp01(p / 0.7 - (i % 7) * 0.03))
            dist = speed * self.shard_reach * (1 - q)
            side = max(self.line, int(rect.w * (1 - 0.6 * q)))
            sx, sy = rect.centerx + ux * dist, rect.centery + uy * dist
            surface.fill(self.spectrum[i % len(self.spectrum)], (int(sx + (cx - rect.centerx) * q) - side // 2,
                                                     int(sy + (cy - rect.centery) * q) - side // 2, side, side))
        core = self.old.size[0] * 0.35 * (1 - ease_in(clamp01((p - 0.4) / 0.6))) * clamp01(p / 0.4)
        rim = self.spectrum[int(self.clock * 20) % len(self.spectrum)]
        iris_close(surface, (cx, cy), max(self.line * 2, core * 1.25), rim)
        iris_close(surface, (cx, cy), max(self.line, core), self._glow)

    def _draw_nova(self, surface, p):
        """The point bursts: rays of the rainbow turn round it, its rings
        race out one after another, the crown and the floor ring appear,
        the new form shows at the heart, and the light takes the screen (a
        dark scene's darkness: its shades over its deep colour)."""
        surface.fill(self.palette.deep if self.board.dark else BLACK)
        cx, cy = self.new_centre
        reach = self.flash_reach
        length = reach * ease_out(p / 0.5)
        spin = self.clock * 0.9
        for i in range(8):
            a = spin + i * 2 * math.pi / 8
            b = a + 0.07
            pygame.draw.polygon(surface, self.spectrum[i % len(self.spectrum)], (
                (cx, cy), (cx + math.cos(a) * length, cy + math.sin(a) * length),
                (cx + math.cos(b) * length, cy + math.sin(b) * length)))
        for k, colour in enumerate(self.spectrum[::3]):
            r = reach * ease_out(clamp01((p - k * 0.1) / 0.6))
            if r > self.line * 2:
                pygame.draw.circle(surface, colour, (cx, cy), int(r), self.line * 2)
        shown = ease_out(clamp01((p - 0.2) / 0.4))
        self._ring(surface, shown, False)
        if p > 0.3 and int(self.clock * 12) % 2:
            surface.blit(self.new.silhouette(self._glow), self.new_pos)
        self._ring(surface, shown, True)
        iris_close(surface, (cx, cy), self.line * 3 * (1 - p) + reach * 1.05 * ease_in(clamp01((p - 0.55) / 0.45)),
                   FLASHES.get(self.board.flash, WHITE))

    # --- hatching ------------------------------------------------------

    def _draw_shake(self, surface, p):
        """The egg rocks one dot left and right in bursts, closer together
        and faster toward the crack (the iC before it hatches). Only frame
        0 is used: an old egg sheet's frame 3 (sparkles) belonged to traited
        eggs, no longer used."""
        self._backdrop(surface)
        egg = self.old
        picture, offset = egg.frames[0], 0
        length = self.lengths["shake"]
        for start, end in ((0.0, 0.22), (0.34, 0.58), (0.68, 1.0)):
            if start <= p < end:
                swings = (p - start) * length * (6 + 10 * p)
                offset = egg.scale * (1 if int(swings) % 2 == 0 else -1)
                break
        else:
            if 0.61 <= p < 0.65:
                picture = egg.silhouette(WHITE)   # a white blink before the last burst
        surface.blit(picture, (self.old_pos[0] + offset, self.old_pos[1]))

    def _draw_crack(self, surface, p):
        """The hatching frame, a flash from the crack, the shell flying off."""
        self._backdrop(surface)
        egg = self.old
        surface.blit(egg.frames[2] if len(egg.frames) > 2 else egg.silhouette(WHITE), self.old_pos)
        cx, cy = self.old_centre
        for k in (0, 1):
            r = p * 1.6 - k * 0.3
            if 0 < r < 1:
                pygame.draw.circle(surface, mix(WHITE, self.palette.void, r), (cx, cy),
                                   int(r * 0.45 * min(self.layout_size)), self.line)
        s = self._seconds("crack", p)
        fall = 420 * self.unit
        for rect, rgb, vx, vy in self.shells:
            surface.fill(rgb, (int(rect.x + vx * s), int(rect.y + vy * s + 0.5 * fall * s * s),
                               rect.w, rect.h))

    # --- item ----------------------------------------------------------

    def _draw_descend(self, surface, p):
        """The item comes down over the Digimon and glints; the Darkness
        DigiMental rises out of the floor instead, and a golden one comes
        down slowly in the light."""
        self._backdrop(surface)
        item = self.item
        hx, hy = self.item_hover
        land = clamp01(p / 0.7)
        if land < 1 and self.board.dark:
            h = self.layout_size[1]
            y = h + (hy - h) * ease_out(land)
        elif land < 1:
            y = -item.size[1] + (hy + item.size[1]) * ease_out(land)
        else:
            y = hy + math.sin(self.clock * 4) * 2 * self.unit
        if self.rays is not None:
            self.rays.draw(surface, self.clock, ease_out(p))
        self.item_burst.draw(surface, self.clock, ease_out((p - 0.5) / 0.5))
        surface.blit(self._idle(self.old), self.old_pos)
        glint = int(self.clock * 6) % 4 == 0
        surface.blit(item.silhouette(self._glow) if glint else item.frames[0], (hx, int(y)))
        if land >= 1:
            self.sparkles.draw(surface, self.item_centre, (item.size[0], item.size[1]),
                               self.clock, self.unit, self.line)

    def _draw_merge(self, surface, p):
        """The item sinks into the Digimon; a pillar of its colour rises."""
        palette = self.fx_item
        self._backdrop(surface)
        if self.pillar is not None:
            self.pillar.draw(surface, self.clock, ease_out((p - 0.3) / 0.5))
        self.item_burst.draw(surface, self.clock, 1 - ease_in(p))
        flash = p > 0.6 and int(self.clock * 12) % 2
        surface.blit(self.old.silhouette(palette.theme) if flash else self._idle(self.old), self.old_pos)
        item = self.item
        if p < 0.6:
            q = ease_in(p / 0.6)
            hx, hy = self.item_hover
            tx, ty = self.old_centre[0] - item.size[0] // 2, self.old_centre[1] - item.size[1] // 2
            surface.blit(item.frames[0], (int(hx + (tx - hx) * q), int(hy + (ty - hy) * q)))
        else:
            for k in (0, 1):
                r = (p - 0.6) / 0.4 * 1.4 - k * 0.4
                if 0 < r < 1:
                    pygame.draw.circle(surface, mix(palette.light, self.palette.void, r), self.old_centre,
                                       int(r * 0.5 * min(self.layout_size)), self.line * 2)

    def _draw_bind(self, surface, p):
        """The Darkness DigiMental binds the Digimon: dark tendrils shoot
        from it, wavering, to the form's edges; rings of darkness tighten
        round it as it struggles, flickering dark, the DigiMental pulsing
        black faster and faster."""
        self._backdrop(surface)
        palette, item = self.palette, self.item
        hx, hy = self.item_hover
        ix, iy = self.item_centre
        self.item_burst.draw(surface, self.clock, 1 - ease_in(p))
        shake = int(math.sin(self.clock * 40) * 2 * self.unit) if p > 0.35 else 0
        x, y = self.old_pos
        w, h = self.old.size
        dark = p > 0.5 and int(self.clock * 10) % 3 == 0
        surface.blit(self.old.silhouette(palette.dark) if dark else self._acting(self.old, "angry"), (x + shake, y))
        for (tx, ty), delay, phase in self.tendrils:
            reach = ease_out(clamp01((p - delay) / 0.35))
            if reach <= 0:
                continue
            tx += shake
            nx, ny = iy - ty, tx - ix
            norm = math.hypot(nx, ny) or 1
            points = []
            for i in range(11):
                f = i / 10 * reach
                wave = math.sin(f * math.pi * 3 + self.clock * 8 + phase) * 4 * self.unit * math.sin(math.pi * i / 10)
                points.append((ix + (tx - ix) * f + nx / norm * wave, iy + (ty - iy) * f + ny / norm * wave))
            # Violet, with a black core: black alone vanishes in the dark.
            pygame.draw.lines(surface, palette.theme, False, points, self.line * 3)
            pygame.draw.lines(surface, BLACK, False, points, self.line)
        if p > 0.45:
            tighten = ease_out((p - 0.45) / 0.55)
            for f in (0.3, 0.58, 0.85):
                half = w * (0.9 - 0.32 * tighten)
                ring = pygame.Rect(0, 0, int(2 * half), max(2, int(half * 0.35)))
                ring.center = (x + w // 2 + shake, y + int(h * f))
                pygame.draw.ellipse(surface, BLACK, ring, self.line * 3)
                pygame.draw.ellipse(surface, palette.light, ring, self.line)
        blink = int(self.clock * (6 + 12 * p)) % 2
        bob = math.sin(self.clock * 4) * 2 * self.unit
        surface.blit(item.silhouette(BLACK) if blink else item.frames[0], (hx, int(hy + bob)))

    def _draw_crest(self, surface, p):
        """The golden DigiMental's crest blazes huge behind the Digimon as
        light comes down: its projection, in gold lines, rises into view and
        pulses; golden rings rise round the Digimon; the DigiMental shines
        over its head; at the end everything flashes gold."""
        self._backdrop(surface)
        palette, item = self.palette, self.item
        if self.rays is not None:
            self.rays.draw(surface, self.clock, 1.0)
        crest, (cx, cy) = self.crest, self.crest_pos
        if p > 0.45 and int(self.clock * 6) % 3 == 0:
            surface.blit(crest.silhouette(palette.light), (cx, cy))
        else:
            # Rising into view from its base (clipped blits: nothing blended),
            # a dark gold body under its lines, to stand out of the light.
            shown = int(crest.size[1] * ease_out(p / 0.4))
            top = crest.size[1] - shown
            area = (0, top, crest.size[0], shown)
            surface.blit(crest.silhouette(palette.dark), (cx, cy + top), area)
            surface.blit(crest.wire(palette.theme, palette.light), (cx, cy + top), area)
        x, y = self.old_pos
        w, h = self.old.size
        rings = []
        for k in range(4):
            f = (self.clock * 0.9 + k / 4) % 1.0
            half = w * 0.8 * (1 - 0.35 * f)
            ring = pygame.Rect(0, 0, int(2 * half), max(2, int(half * 0.3)))
            ring.center = (self.cx, int(self.floor_y - f * h * 1.3))
            rings.append((ring, mix(GOLD, palette.void, f)))
        for ring, colour in rings:          # their back halves behind the form
            pygame.draw.arc(surface, colour, ring, 0, math.pi, self.line * 2)
        flash = p > 0.85 and int(self.clock * 12) % 2
        surface.blit(self.old.silhouette(GOLD) if flash else self._idle(self.old), (x, y))
        for ring, colour in rings:
            pygame.draw.arc(surface, colour, ring, math.pi, 2 * math.pi, self.line * 2)
        hx, hy = self.item_hover
        lift = int(4 * self.unit * ease_out(p / 0.5))
        glint = int(self.clock * 6) % 3 == 0
        surface.blit(item.silhouette(WHITE) if glint else item.frames[0], (hx, hy - lift))
        self.sparkles.draw(surface, self.item_centre, (item.size[0], item.size[1]), self.clock, self.unit, self.line)

    # --- jogress -------------------------------------------------------

    def _orb_at(self, home, angle0, p):
        """Where a partner's orb is at *p* of the orbs beat: at the partner
        for the first fifth, then spiralling into the meeting point, faster
        and faster (DW3's two orbs; DW2's partners counter-spinning)."""
        q = ease_in(clamp01((p - 0.2) / 0.8))
        mx, my = self.meet
        reach = abs(home[0] - mx) * (1 - q)
        angle = angle0 + ORB_TURNS * 2 * math.pi * q
        return (mx + math.cos(angle) * reach,
                my + math.sin(angle) * reach * 0.45 + (home[1] - my) * (1 - q))

    def _draw_orbs(self, surface, p):
        self._backdrop(surface)
        self._ring(surface, 1, False)
        gather = ease_in(clamp01(p / 0.3))
        size = max(self.old.size[0], self.partner.size[0])
        radius = size * 0.2 * clamp01(p / 0.3) * (1 + 0.1 * math.sin(self.clock * 30))
        for (hero, _pos, centre, palette), rects, angle0 in zip(self._actors(), self.gathering,
                                                                (math.pi, 0.0)):
            ox, oy = self._orb_at(centre, angle0, p)
            if gather < 1:
                side = max(self.line, int(hero.cell_px * (1 - 0.7 * gather)))
                for rect in rects:
                    x = rect.centerx + (ox - rect.centerx) * gather
                    y = rect.centery + (oy - rect.centery) * gather
                    surface.fill(palette.light, (int(x) - side // 2, int(y) - side // 2, side, side))
            if radius < 1:
                continue
            for k in range(4, 0, -1):
                trail = self._orb_at(centre, angle0, p - 0.025 * k)
                iris_close(surface, (int(trail[0]), int(trail[1])), radius * (1 - 0.18 * k), palette.dark)
            orb = (int(ox), int(oy))
            iris_close(surface, orb, radius, palette.theme)
            iris_close(surface, orb, radius * 0.65, palette.light)
            iris_close(surface, orb, radius * 0.35, WHITE)
        self._ring(surface, 1, True)

    def _draw_fuse(self, surface, p):
        """The orbs met: the storm in both partners' colours, and the new
        form's silhouette glimpsed in it."""
        self._backdrop(surface)
        tick = int(self.clock * 15)
        colour = (self.fx_old.light, self.fx_partner.light, WHITE)[tick % 3]
        forms = ((self.new.silhouette(WHITE), self.new_pos),) if p > 0.3 and tick % 3 == 0 else ()
        self._storm(surface, p, self.meet, colour, forms)

    # --- death (style "death") ------------------------------------------

    def _world(self, surface):
        """The main screen behind the prelude: live (the scene's), else the
        game's last frame, else the cutscene's world."""
        if self.world is not None:
            self.world.draw(surface)
        elif self.snapshot_fits:
            surface.blit(self.snapshot, (0, 0))
        else:
            self._backdrop(surface)

    def _haunting(self, t):
        """How hard the dying form glitches at *t* seconds (0-1): rising from
        HAUNT_FROM to the flash; full while a tone of the death sound
        sounds, a jolt as each starts, a flicker in the gaps between."""
        end = DEATH_TONES[-1][1]
        ramp = clamp01((t - HAUNT_FROM) / (end - HAUNT_FROM))
        if ramp <= 0:
            return 0.0
        for start, stop in DEATH_TONES:
            if start <= t < stop:
                return min(1.0, (0.35 + 0.65 * ramp) * (1.5 if t - start < 0.3 else 1.0))
        return 0.15 * ramp

    def _haunted(self, surface, t, shade=0.0):
        """The dying form where its pet stands, glitching with its tomb
        (owner, 2026-11-03): on each tick (faster as it worsens) a glitch
        is as likely as it haunts hard: the tomb torn into sliding bands,
        the form and the tomb mixed band by band, or the form flashing
        red. Between glitches the form in its lose pose (sick without one),
        as the main screen shows a dying pet (owner, 2026-11-03). On the
        last tone the whole screen tears. *shade* darkens it toward black
        (the fade)."""
        level = self._haunting(t)
        rate = 5 + 15 * clamp01((t - HAUNT_FROM) / (DEATH_TONES[-1][1] - HAUNT_FROM))
        tick = int(self.clock * rate)
        roll = (tick * 7919 % 101) / 101.0
        form = self.dying_pose or self.dying

        def picture(hero):
            if shade > 0:
                return hero.shaded(shade)
            return hero.frames[0] if hero is not self.dying else self._idle(hero)

        if level <= 0 or roll >= level * 0.85 or self.tomb is None:
            surface.blit(picture(form), self.dying_at[id(form)])
            return
        mode = tick * 31 % 3
        w, h = form.size
        band = max(self.line, form.cell_px)
        for top in range(0, h, band):
            seed = (tick * 131 + top * 7) % 97
            shift = int(((seed % 9) - 4) / 4 * level * 0.35 * w) if seed % 3 else 0
            if mode == 0 or (mode == 1 and seed % 2):
                hero = self.tomb
            else:
                hero = form
            source = hero.silhouette(self.palette.theme) if mode == 2 and seed % 4 == 0 else picture(hero)
            x, y = self.dying_at[id(hero)]
            surface.blit(source, (x + shift, y + top), (0, top, hero.size[0], min(band, h - top)))
        if level > 0.6 and t >= DEATH_TONES[-1][0]:
            self._tear(surface, level, tick)

    def _tear(self, surface, level, tick):
        """Strips of the whole screen jerked sideways (Surface.scroll keeps
        to the clip), and a line of the scene's red across it."""
        w, h = self.layout_size
        clip = surface.get_clip()
        for k in range(1 + int(level * 2)):
            seed = (tick * 131 + k * 977) % 1009
            y = seed % h
            tall = max(self.line * 2, int((4 + seed % 12) * self.unit))
            surface.set_clip(pygame.Rect(0, y, w, tall))
            surface.scroll(int(((seed % 7) - 3) * 3 * self.unit * level), 0)
        surface.set_clip(clip)
        surface.fill(self.palette.theme, (0, (tick * 53) % h, w, self.line))

    def _draw_omen(self, surface, p):
        """The main screen as it was, the death sound starting: nothing
        changes yet."""
        self._world(surface)
        self._haunted(surface, self.t)

    def _draw_haunt(self, surface, p):
        """The dying form glitches with its tomb on the death sound's tones,
        harder and harder."""
        self._world(surface)
        self._haunted(surface, self.t)

    def _draw_fade(self, surface, p):
        """The screen fades to black as the last tone ends (in steps: a
        multiply, nothing blended per pixel), the dying form last."""
        self._world(surface)
        steps = 8
        world = min(steps, int(clamp01(p / 0.75) * (steps + 1)))
        if world:
            level = int(255 * (steps - world) / steps)
            surface.fill((level, level, level), special_flags=pygame.BLEND_MULT)
        shade = clamp01((p - 0.3) / 0.7)
        if shade < 1:
            self._haunted(surface, self.t, shade)

    def _draw_flash(self, surface, p):
        """A flash in the dark: white, burning down through the scene's red,
        the fallen Digimon a black shadow in it."""
        colours = (WHITE, self.palette.light, self.palette.theme, self.palette.dark)
        surface.fill(colours[min(len(colours) - 1, int(p * len(colours)))])
        if p < 0.5:
            body, pos = self._body()
            surface.blit(body.silhouette(BLACK), pos)

    def _draw_bones(self, surface, p):
        """After the flash the fallen body's flesh falls away cell by cell
        and the bones stay: its wireframe in bone white, flaring red."""
        self._backdrop(surface)
        self._ring(surface, ease_out(p), False)
        hero, pos = self._body()
        flare = p > 0.6 and int(self.clock * 12) % 2
        surface.blit(hero.wire(BONE, self.palette.light if flare else BONE), pos)
        fall, length = 520 * self.unit, self.lengths["bones"]
        for rect, leave, _ux, _uy, _speed, _flare, rgb in self.shards:
            flesh = mix(rgb, DEAD, 0.65)
            age = (p - leave) * length              # seconds since it let go
            if age < 0:
                surface.fill(flesh, rect)
            elif age < 1.5:
                surface.fill(flesh, (rect.x, int(rect.y + 0.5 * fall * age * age), rect.w, rect.h))
        self._ring(surface, ease_out(p), True)

    # --- X-Antibody (style "x") -----------------------------------------

    def _crossed(self, surface, hero, pos, p, palette, to_wire):
        """*hero* crossed by an X: two scanlines from its top corners meeting
        at the bottom, turning it into its wireframe (*to_wire*) or colouring
        it back; block by block, so nothing is blended."""
        x0, y0 = pos
        w, h = hero.size
        surface.blit(hero.wire(palette.theme, palette.light), pos)
        frame, side = self._idle(hero), max(1, hero.cell_px)
        for top in range(0, h, side):
            for left in range(0, w, side):
                u, v = (left + side / 2) / w, (top + side / 2) / h
                swept = min(u + v, 1 - u + v) / 2 < p
                if swept != to_wire:
                    surface.blit(frame, (x0 + left, y0 + top), (left, top, side, side))
        pad = self.line * 6
        clip = surface.get_clip()
        surface.set_clip(pygame.Rect(x0 - pad, y0 - pad, w + 2 * pad, h + 2 * pad))
        reach = 2 * p
        for a, b in (((x0 + reach * w, y0), (x0, y0 + reach * h)),
                     ((x0 + w - reach * w, y0), (x0 + w, y0 + reach * h))):
            pygame.draw.line(surface, palette.light, a, b, self.line * 4)
            pygame.draw.line(surface, WHITE, a, b, self.line * 2)
        surface.set_clip(clip)

    def _draw_xscan(self, surface, p):
        self._backdrop(surface)
        if self.pillar is not None:
            self.pillar.draw(surface, self.clock, 1)
        self._ring(surface, 1, False)
        for hero, pos, _centre, palette in self._actors():
            self._crossed(surface, hero, pos, p, palette, True)
        self._ring(surface, 1, True)

    def _draw_xfill(self, surface, p):
        self._backdrop(surface, new=True, burst=p)
        self._crossed(surface, self.new, self.new_pos, p, self.fx_new, False)

    def _x_lit(self, s):
        """How many of the X's orbs are lit *s* seconds into the xorb beat."""
        return max(0, min(len(X_ORBS), int((s - XORB_FIRST) / XORB_EACH) + 1))

    def _draw_xorb(self, surface, p):
        """The X-Antibody wakes (owner, 2026-11-03: a fixed X, its orbs
        lighting up): the orb blinks in over the Digimon, the X's seven orbs
        light one by one, each with a ring, then all of them pulse. From the
        next beat it stays lit behind the Digimon."""
        self._backdrop(surface)
        self._ring(surface, 1, False)
        s = self._seconds("xorb", p)
        orb = self.x_orb
        lit = self._x_lit(s)
        shown = orb is not None and (s >= XORB_FIRST or int(s * 15) % 2)
        if not shown:
            # The Digimon until the orb is over it; without the picture, it
            # flashes pink as each orb would light.
            since = s - XORB_FIRST - (lit - 1) * XORB_EACH
            flash = orb is None and lit and (since < 0.1 or s >= XORB_GLOW and int(self.clock * 12) % 2)
            for hero, pos, _centre, _palette in self._actors():
                surface.blit(hero.silhouette(X_PINK) if flash else self._idle(hero), pos)
        else:
            ox, oy = orb["pos"]
            if s >= XORB_GLOW:
                surface.blit(orb["bright"] if int(self.clock * 12) % 2 else orb["lit"], (ox, oy))
            else:
                surface.blit(orb["dim"], (ox, oy))
                for patch, rect, _centre in orb["orbs"][:lit]:
                    surface.blit(patch, (ox + rect.x, oy + rect.y))
            for i, (_patch, _rect, (cx, cy)) in enumerate(orb["orbs"][:lit]):
                age = (s - XORB_FIRST - i * XORB_EACH) / 0.3
                if 0 <= age < 1:
                    r = int(orb["radius"] * (1 + 2.5 * age))
                    pygame.draw.circle(surface, mix(X_PINK, WHITE, age), (ox + cx, oy + cy), r, self.line * 2)
        self._ring(surface, 1, True)

    # --- G-Cells (style "gcell") ----------------------------------------

    def _draw_erode(self, surface, p):
        """G-Cells eroding the form: from a few seeds the cells turn dark red,
        burning bright as they go, and the form throbs red at the end."""
        palette = self.palette
        self._backdrop(surface)
        self._ring(surface, 1, False)
        for hero, pos, _centre, _palette in self._actors():
            surface.blit(self._idle(hero), pos)
        for rect, at in self.infection:
            if p >= at:
                surface.fill(palette.light if p - at < 0.1 else palette.dark, rect)
                self.old.draw_wire_cell(surface, rect, palette.theme)
        if p > 0.75 and int(self.clock * 14) % 2:
            surface.blit(self.old.silhouette(palette.theme), self.old_pos)
        self._ring(surface, 1, True)

    # --- darkness (style "dark") ----------------------------------------

    def _draw_corrupt(self, surface, p):
        """The darkness spreads through the form from its edges inward: its
        cells turn black, edged in the scene's violet, burning bright as they
        go; at the end it flickers dark."""
        palette = self.palette
        self._backdrop(surface)
        if self.pillar is not None:
            self.pillar.draw(surface, self.clock, 1)
        self._ring(surface, 1, False)
        actors = self._actors()
        for hero, pos, _centre, _palette in actors:
            surface.blit(self._acting(hero, "angry"), pos)
        for rect, at in self.corruption:
            if p >= at:
                surface.fill(palette.light if p - at < 0.08 else BLACK, rect)
                pygame.draw.rect(surface, palette.theme, rect, max(1, rect.w // 5))
        if p > 0.8 and int(self.clock * 14) % 2:
            for hero, pos, _centre, _palette in actors:
                surface.blit(hero.silhouette(palette.light), pos)
        self._ring(surface, 1, True)

    # --- DigiSoul (style "digisoul") ------------------------------------

    def _draw_soul(self, surface, p):
        """DigiSoul Charge (Digimon Savers), the charge of an iC evolution:
        the DigiSoul fed swirls in, each icon streaming its own colour into
        the Digimon, which glows in the leading one's; the call is typed on a
        band at the top."""
        self._backdrop(surface)
        if self.pillar is not None:
            self.pillar.draw(surface, self.clock, ease_out(p / 0.6))
        self._ring(surface, 1, False)
        hero, pos, centre = self.old, self.old_pos, self.old_centre
        souls, palettes = self.souls, self.fx_souls or [self.palette]
        for i, palette in enumerate(palettes):
            self.streaks.draw(surface, centre, self.streak_reach, self.clock + i * 0.3, palette.light, self.line)
        lead = palettes[0]
        for k in range(3):
            r = (self.clock * 1.5 + k / 3) % 1.0
            radius = int(hero.size[0] * (0.5 + 0.7 * r))
            pygame.draw.circle(surface, mix(lead.light, self.palette.void, r), centre, radius, self.line)
        s, length = self._seconds("soul", p), self.lengths["soul"]
        flash = (1.5 * s + 3.0 * s * s / length) % 1.0 < 0.4
        surface.blit(hero.silhouette(lead.light) if flash else self._idle(hero), pos)
        reach = (1 - ease_in(p)) * 0.4 * min(self.layout_size) + hero.size[0] * 0.25
        for i, soul in enumerate(souls):
            angle = self.clock * 2.4 + i * 2 * math.pi / len(souls)
            x = centre[0] + math.cos(angle) * reach - soul.size[0] // 2
            y = centre[1] + math.sin(angle) * reach * 0.6 - soul.size[1] // 2
            surface.blit(soul.frames[0], (int(x), int(y)))
        self._ring(surface, 1, True)
        if self.soul_banner is not None:
            self.soul_banner.draw(surface, s / max(0.1, 0.8 * length))

    # --- virus (style "virus") ------------------------------------------

    def _draw_glitch(self, surface, p):
        """A virus (Digimon World's Sukamon): the form tears into bands that
        slide apart, some turning its sick colour, under spreading static."""
        self._backdrop(surface)
        hero, (x0, y0) = self.old, self.old_pos
        frame, sick = self._idle(hero), hero.silhouette(self.palette.theme)
        w, h = hero.size
        band = max(self.line, hero.cell_px)
        tick = int(self.clock * 20)
        for top in range(0, h, band):
            seed = (tick * 131 + top * 7) % 97
            shift = int(((seed % 9) - 4) / 4 * p * 0.5 * w) if seed % 3 else 0
            source = sick if seed % 5 == 0 and p > 0.3 else frame
            surface.blit(source, (x0 + shift, y0 + top), (0, top, w, min(band, h - top)))
        if self.static is not None:
            self.static.draw(surface, self.clock, ease_in(p))

    # --- a dud (style "dud") --------------------------------------------

    def _draw_fizzle(self, surface, p):
        """The charge gives out: the streaks shrink away, the flashes come
        slower and grey, sparks drop off."""
        self._backdrop(surface)
        hero, pos, centre = self.old, self.old_pos, self.old_centre
        if p < 0.4:
            self.streaks.draw(surface, centre, self.streak_reach * (1 - p / 0.4), self.clock,
                              self.palette.light, self.line)
        s = self._seconds("fizzle", p)
        flash = p < 0.6 and (2.5 * s) % 1.0 < 0.3 * (1 - p)
        surface.blit(hero.silhouette(DEAD) if flash else self._idle(hero), pos)
        for i in range(6):
            q = (p * 2 + i / 6) % 1.0
            x = centre[0] + (i - 2.5) * hero.size[0] * 0.15
            y = centre[1] + q * q * 0.4 * self.layout_size[1]
            side = max(self.line, int(3 * self.unit * (1 - q)))
            surface.fill(self.palette.light, (int(x), int(y), side, side))

    def _draw_smoke(self, surface, p):
        """A puff of grey smoke swallows the form and thins away: it is gone."""
        self._backdrop(surface)
        if p < 0.3:
            surface.blit(self._idle(self.old), self.old_pos)
        cx, cy = self.old_centre
        size = self.old.size[0]
        grow = ease_out(p / 0.35) if p < 0.35 else 1 - ease_in((p - 0.35) / 0.65)
        for i, (ox, oy, r) in enumerate(self.puffs):
            radius = int(size * r * grow * (1 + 0.1 * math.sin(self.clock * 6 + i)))
            if radius >= 1:
                pygame.draw.circle(surface, (150, 150, 150) if i % 2 else (190, 190, 190),
                                   (int(cx + ox * size * (1 + p)), int(cy + oy * size - p * size * 0.4)),
                                   radius)

    def _draw_drop(self, surface, p):
        """The new form drops in from above and bounces as it lands."""
        self._backdrop(surface, new=True)
        hero, (x, y) = self.new, self.new_pos
        fall = clamp01(p / 0.45)
        if fall < 1:
            surface.blit(self._idle(hero), (x, int(-hero.size[1] + (y + hero.size[1]) * ease_in(fall))))
            return
        q = (p - 0.45) / 0.55
        bounce = int(abs(math.sin(q * math.pi * 2)) * (1 - q) * 10 * self.unit)
        surface.blit(self._idle(hero), (x, y - bounce))
        if q < 0.4:
            for side in (-1, 1):
                radius = max(1, int(4 * self.unit * (1 - q / 0.4)))
                pygame.draw.circle(surface, (170, 170, 170),
                                   (int(self.cx + side * hero.size[0] * (0.3 + q)), self.floor_y - radius), radius)
