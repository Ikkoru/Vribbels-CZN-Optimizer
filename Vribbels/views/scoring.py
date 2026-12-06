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
