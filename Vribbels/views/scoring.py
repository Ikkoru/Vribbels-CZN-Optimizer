"""What the Scoring tab shows, decided without a toolkit: the stat rows'
labels, the name of the weights in effect, the Gear Score and Potential
those weights give every fragment, the preset list's rows and the
status and question texts. `ui/tabs/scoring_tab.py` draws them.
"""

from game_data.constants import DISPLAY_NAMES
from models.memory_fragment import compute_gs_bounds


# Display order: (stat_key used internally, label shown to the user)
STAT_DISPLAY_NAMES = [
    ("Flat ATK", "Flat ATK"), ("ATK%", "ATK%"),
    ("Flat DEF", "Flat DEF"), ("DEF%", "DEF%"),
    ("Flat HP",  "Flat HP"),  ("HP%",  "HP%"),
    ("CRate",    "Crit Rate"),("CDmg", "Crit Damage"),
    ("Ego",      "Ego"),      ("Extra DMG%", "Extra DMG%"),
    ("DoT%",     "DoT%"),
]

# Glyph shown in the icon column for presets currently assigned to >=1
# character (via CharacterPresetManager). A dedicated Treeview column
# holds this so it always renders in a fixed-width gutter on the left,
# keeping the preset names themselves vertically aligned regardless of
# which rows are linked. Unlinked rows get an empty string in the same
# column. Everything else flows from here.
#
# **Keep it inside the Basic Multilingual Plane.** The link emoji
# (U+1F517) draws the same shape, but no font's character map claims a
# code point past U+FFFF, so Tk's first draw of one loads the ranges of
# EVERY installed font looking for it -- most of this tab's first open,
# and more on a machine with more fonts. `\u221E` draws as a link at
# this size and costs no more than a letter. `check_bmp_glyphs` holds
# the whole UI to this.
ASSIGNED_ICON = "\u221E"   # infinity, drawn as a chain link

# The left half's text, "How Gear Score Works". Its two aligned lists
# (the rolls, and Potential's Low and High) line up on tab stops each
# tab sets from its own labels.
EXPLANATION = """GEAR SCORE (GS) EXPLANATION

The Gear Score measures how well a Memory Fragment (MF) rolled.
0 is the worst possible outcome. 100 is the best.
These measurements are calculated based on the weights to the right →.
Change the values based on how important each stat is to your build, then press "Apply Current Weights".
This program comes with presets for each character, but you may also create and save your own.
These weights affect the Memory Fragments and Combatants tabs. The Optimizer tab is not affected (almost).

GS:
Gear Score is normalized to between 0 and 100. Negative weights are allowed (mark a stat as harmful), but normalization will clamp to 0 if the score goes below the theoretical floor.

PRESETS:
Save weight configurations as presets and switch between them with double-click, or by pressing the "Apply Selected Preset" button.
In the Combatants tab, set a default preset for each character. This affects the Combatants tab, Memory Fragment tab's "Highest GS/Potential: Assigned Presets Only" option, Capture tab's Upgrade Log Settings, and which MFs are filtered out by the Optimizer.
Creating presets for each character is useful for finding and dismantling MFs that no character wants.
Use the "Highest GS" and "Highest Pot." columns in the Memory Fragments tab for this. These columns use all the presets, so an MF with a low "Highest Pot." would be mediocre for all currently existing characters.

POTENTIAL:
The possible Gear Score that an MF can get after being fully upgraded.
 - Low:	every remaining upgrade rolls minimum on the worst-weighted stat
 - High:	every remaining upgrade rolls maximum on the best-weighted stat
  
Notes:
 - The Optimizer does not consider bad MFs (to speed up calculations). It uses assigned Presets to know which MFs are bad.
 - In the Combatants tab, total character GS is the sum of equipped MF scores — the max is 600.
 - GS is calculated from substats only — the main stat itself doesn't add to the score. An MF not being able to have a substat that is the same as the main stat is accounted for by the normalization system.
 - Rare MFs cap below 100 (fewer upgrade rolls than that of Legendary MFs).

STAT MIN - MAX ROLLS:
 - Flat ATK:	5 - 8
 - Flat DEF:	3 - 5
 - Flat HP:	10 - 12
 - ATK%/DEF%/HP%:	0.8 - 1.3%
 - CRate:	1.2 - 2.0%
 - CDMG:	2.4 - 4.0%
 - Extra DMG%/DoT%:	2.7 - 3.4%
 - Ego:	2 - 5"""

# What the status line says after an apply.
APPLIED = "Applied %s"
APPLIED_CUSTOM = "Applied custom weights"
APPLIED_DEFAULT = "Applied default weights (all 1.0)"


def stat_label(stat_key, display_name):
    """A stat row's label: the app's own name for the stat
    (`DISPLAY_NAMES`), else the row's."""
    return DISPLAY_NAMES.get(stat_key, display_name)


def stat_labels(column):
    """The labels of the stat rows in grid column `column`, 0 or 1: the
    rows run left to right, two to a row."""
    return [stat_label(k, d) for i, (k, d) in enumerate(STAT_DISPLAY_NAMES)
            if i % 2 == column]


def weights_name(preset_name, weights):
    """The name of the weights in effect: the applied preset's, else
    "Default" when every weight is 1.0, else "Custom"."""
    if preset_name:
        return preset_name
    try:
        all_default = all(abs(float(w) - 1.0) < 1e-9
                          for w in weights.values())
    except (TypeError, ValueError):
        return "Custom"
    return "Default" if all_default else "Custom"


def score(fragments, weights):
    """Work out every fragment's Gear Score and Potential with
    `weights`, each on a 0-100 scale between the weights' bounds with
    the fragment's own main stat left out of them, so 100 is reachable
    whatever its main stat. The bounds are kept per main stat: there are
    few, and fragments many."""
    bounds_cache = {}  # main_stat name -> (min_raw, max_raw)
    for fragment in fragments:
        main_name = fragment.main_stat.name if fragment.main_stat else None
        if main_name not in bounds_cache:
            bounds_cache[main_name] = compute_gs_bounds(
                weights, exclude_stat=main_name
            )
        bounds = bounds_cache[main_name]
        fragment.calculate_base_score(weights=weights, bounds=bounds)
        fragment.calculate_potential(weights=weights, bounds=bounds)


def preset_rows(names, assignments):
    """The preset list's rows, (name, marker): the marker
    `ASSIGNED_ICON` where a combatant is assigned the preset
    (`assignments` is {combatant: preset name}, or None)."""
    assigned = {name for name in (assignments or {}).values() if name}
    return [(name, ASSIGNED_ICON if name in assigned else "")
            for name in names]


def delete_question(names):
    """The question a delete asks, naming every preset it removes."""
    listing = "\n".join(f"  \u2022 {n}" for n in names)
    return (
        f"Are you sure you want to delete the following preset"
        f"{'s' if len(names) > 1 else ''}?\n\n{listing}\n\n"
        f"This cannot be undone."
    )


def default_weights():
    """Every stat row's weight at 1.0: the default preset."""
    return {stat: 1.0 for stat, _label in STAT_DISPLAY_NAMES}


def padded(weights):
    """`weights` with a 1.0 for every stat row it leaves out, as the
    fields show a preset."""
    return {stat: float((weights or {}).get(stat, 1.0))
            for stat, _label in STAT_DISPLAY_NAMES}


class AppliedWeights:
    """The weights every fragment's Gear Score and Potential are worked
    out with, and the preset they came from: what the Gear Score tab
    applied, which the Memory Fragments tab names and scores by.

    Held apart from any tab, so a snapshot is scored before the Gear
    Score tab is built: a launch starts on the preset selected in the
    settings, or on the default weights where none is (or the presets
    file would not read)."""

    def __init__(self, preset_manager=None):
        self.preset = None
        self.weights = default_weights()
        pm = preset_manager
        if pm is None or pm.is_corrupted():
            return
        chosen = pm.selected_preset
        if chosen and pm.has_preset(chosen):
            self.preset = chosen
            self.weights = padded(pm.get_preset(chosen))

    def apply(self, weights, preset=None):
        """Take `weights` as the ones in effect, from `preset` or none."""
        self.weights = padded(weights)
        self.preset = preset

    def name(self):
        """The applied preset's name, else Default or Custom."""
        return weights_name(self.preset, self.weights)

    def status(self):
        """What the Gear Score tab's status line says before anything
        is applied: the preset's name, else the default weights. After
        an apply it says what that button did (`APPLIED_CUSTOM` for
        Apply Current Weights, whatever the weights)."""
        return APPLIED % self.preset if self.preset else APPLIED_DEFAULT

    def score(self, fragments):
        """Every fragment of `fragments` scored with these weights."""
        score(fragments, self.weights)
