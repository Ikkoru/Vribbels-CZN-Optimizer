"""What the tab shows, without a toolkit.
"""

from game_data.constants import DISPLAY_NAMES, MAX_LEVEL
from models.memory_fragment import (compute_fragment_gs,
                                    compute_fragment_potential,
                                    compute_fragment_potential_band,
                                    compute_gs_bounds)


# Where the Upgrade Log Settings checkbox's state is kept. Its own
# key rather than one of the `upgrade_log_*` four: those say what
# the FILTERS do, and this says who reads them.
INV_USE_LOG_FILTERS_KEY = "inventory_use_upgrade_log_filters"
# The words after each figure. The first sentence's end is its own
# label, in the colour of the `Rare` rarity.
UNITS_NEEDED_WORDS = "Units needed to level all to Lv3 + use up all "
UNITS_CORE_WORDS = "Core of Memory"
UNITS_CORE_RARITY = 3
UNITS_SPARE_WORDS = "Units to spare"
UNITS_SHORT_WORDS = "Units needed."
UNITS_RUNS_WORDS = ("Units needed. Equal to %s x6 runs of "
                    "Growth - Unit - Difficulty 10.")

# The Level filter: one level, or every level. The levels run from 0 to
# the highest any rarity reaches, so a rarity capped lower simply has no
# fragments at the top ones.
LEVEL_ALL = "All"
LEVEL_CHOICES = [LEVEL_ALL] + [str(n) for n in range(MAX_LEVEL + 1)]

# `best_potential`'s answer while a band it needs is not worked out, and
# what the Potential columns show for it meanwhile.
PENDING = object()
PENDING_CELL = "…"


def rank_presets(fragment, preset_data, allowed, bounds_cache):
    """(highest GS, its preset's name, ranked) for one fragment over
    `preset_data`'s (name, weights): the GS -inf and the name None when
    `allowed` (None, or a fragment -> names test) lets no preset through.
    `ranked` is `best_potential`'s.

    Bounds are per (preset, the fragment's main stat), so they cannot be
    worked out once a preset: `bounds_cache`, keyed (preset index, main
    stat name), keeps them across the fragments of a refresh.
    """
    main_name = fragment.main_stat.name if fragment.main_stat else None
    best_gs = float("-inf")
    best_gs_name = None
    ranked = []
    for pi, (pname, weights) in enumerate(preset_data):
        if allowed is not None and pname not in allowed(fragment):
            continue
        key = (pi, main_name)
        if key not in bounds_cache:
            bounds_cache[key] = compute_gs_bounds(
                weights, exclude_stat=main_name)
        bounds = bounds_cache[key]
        gs = compute_fragment_gs(fragment, weights, bounds)
        if gs > best_gs:
            best_gs = gs
            best_gs_name = pname
        low, high = compute_fragment_potential(fragment, weights, bounds)
        ranked.append((high, low, pi, pname, weights, bounds))
    return best_gs, best_gs_name, ranked


def best_potential(fragment, ranked, likely,
                   band=compute_fragment_potential_band):
    """(low, high, preset name) for the preset whose Potential reaches
    highest, or None for no presets. `ranked` holds (ceiling, floor,
    preset index, name, weights, bounds) per preset, in list order.

    With `likely`, highest by the middle 80%'s top, found without
    working out every preset's band, which is the slow part: a band's
    top never passes its ceiling, so presets are tried ceiling first and
    the search stops at the first whose ceiling cannot beat the best top
    so far. A tie goes to the higher ceiling, then to the preset listed
    first -- without `likely`, straight to the one listed first.

    `band(fragment, weights, bounds)` gives a band, or None for one not
    worked out yet, which makes the answer PENDING.
    """
    best = None
    if not likely:
        for high, low, _index, name, _weights, _bounds in ranked:
            if best is None or high > best[1]:
                best = (low, high, name)
        return best
    for high, _low, _index, name, weights, bounds in sorted(
            ranked, key=lambda entry: (-entry[0], entry[2])):
        if best is not None and high <= best[1]:
            break
        got = band(fragment, weights, bounds)
        if got is None:
            return PENDING
        low, top = got
        if best is None or top > best[1]:
            best = (low, top, name)
    return best


def highest_potential_cell(low, high, potential_name, gs_name):
    """The Highest Potential cell: the range and the preset it came from,
    then the preset behind the Highest GS column's value where that is a
    different one.

    A fully leveled fragment has no range, so the cell is a dash and the
    Highest GS preset: the Highest GS column already shows the value.
    """
    if low == high:
        return f"- [{gs_name}]" if gs_name else "-"
    cell = f"{low:.0f}-{high:.0f}"
    if potential_name:
        cell += f" [{potential_name}]"
    if gs_name and gs_name != potential_name:
        cell += f", GS [{gs_name}]"
    return cell


def _stat_order(stat):
    """A stat cell's sort key: grouped by the stat's name as the cell
    shows it, the highest value first within one, and no stat last."""
    if stat is None:
        return (1, "", 0.0)
    return (0, DISPLAY_NAMES.get(stat.name, stat.name), -stat.value)


def _sub_order(index):
    return lambda f: _stat_order(
        f.substats[index] if index < len(f.substats) else None)


# Each column's sort key, by the id its heading hands `sort_inventory`.
# A column missing here sorts by GS, with nothing on screen to say so --
# `check_tabs_build` holds every column of the list to a key.
SORT_KEYS = {
    "slot": lambda f: f.slot_num,
    "set": lambda f: f.set_name,
    "main": lambda f: _stat_order(f.main_stat),
    "lvl": lambda f: f.level,
    "sub1": _sub_order(0),
    "sub2": _sub_order(1),
    "sub3": _sub_order(2),
    "sub4": _sub_order(3),
    "gs": lambda f: f.gear_score,
    "potential": lambda f: f.shown_potential[1],
    "equipped": lambda f: f.equipped_to or "",
    "highest_gs": lambda f: f.highest_preset_gs,
    # By the top, as the Potential column sorts. At max level the top is
    # the GS under the same preset, so this falls back to Highest GS.
    "highest_potential": lambda f: f.highest_preset_potential_high,
}


MAIN_STAT_DISPLAY = [
    ("ATK%",      "ATK%"),
    ("DEF%",      "DEF%"),
    ("HP%",       "HP%"),
    ("Crit%",     "CRate"),
    ("CritDMG%",  "CDmg"),
    ("Passion%",  "Passion DMG%"),
    ("Justice%",  "Justice DMG%"),
    ("Order%",    "Order DMG%"),
    ("Void%",     "Void DMG%"),
    ("Instinct%", "Instinct DMG%"),
    ("Ego",       "Ego"),
]

# Layout grid for the Main Stats filter — fixed positions so checkboxes never
# jump around when slot selections change. Format: list of rows, each row is
# a list of display labels.
MAIN_STAT_LAYOUT = [
    ["ATK%", "DEF%", "HP%", "Ego"],
    ["Crit%", "CritDMG%"],
    ["Passion%", "Justice%", "Order%"],
    ["Void%", "Instinct%"],
]


# The caption naming the scoring weights in effect.
PRESET_CAPTION = "Preset: %s"
# Rows the list shows at most; the rest are left out, past the sort.
SHOWN_ROWS = 500
# A Highest cell where no preset is eligible: none at all, or none
# assigned with Assigned Presets Only on.
NO_PRESET_CELL = "—"


def units_lines(read):
    """(needed, spare, the spare's colour name, the words after it) of a
    `fragment_costs.reading`."""
    return (f"{read.needed:,}", f"{read.spare:,}",
            "red" if read.spare < 0 else "green",
            UNITS_SPARE_WORDS if read.spare >= 0
            else UNITS_SHORT_WORDS if read.runs is None
            else UNITS_RUNS_WORDS % f"{read.runs:,}")


def level_test(chosen):
    """The test the Level filter puts a fragment to: None for every
    level, else one that holds only at the level chosen."""
    if chosen == LEVEL_ALL:
        return None
    level = int(chosen)
    return lambda f: f.level == level


def passing(fragments, min_rarity, slot_nums, set_names, unequipped_only,
            at_level, mains):
    """The fragments the filters let through. `set_names` None for every
    set; `at_level` None for every level; `mains` the main stats
    checked, None for every one. Slots I to III always pass the main
    stat filter: their mains are not on it."""
    out = [f for f in fragments if f.rarity_num >= min_rarity]
    out = [f for f in out if f.slot_num in slot_nums]
    if set_names:
        out = [f for f in out if f.set_name in set_names]
    if unequipped_only:
        out = [f for f in out if not f.equipped_to]
    if at_level is not None:
        out = [f for f in out if at_level(f)]
    if mains is not None:
        out = [f for f in out if f.slot_num in (1, 2, 3)
               or (f.main_stat.name if f.main_stat else None) in mains]
    return out


def sorted_rows(fragments, column, reverse):
    """The fragments in the list's order, as many as it shows."""
    key = SORT_KEYS.get(column, SORT_KEYS["gs"])
    return sorted(fragments, key=key, reverse=reverse)[:SHOWN_ROWS]


def first_reverse(column):
    """A column's first click: Highest GS ascending, low scores at the
    top, so bad fragments surface at once; the other numeric columns
    descending."""
    return column in ["gs", "lvl", "potential"]


def row_values(f, no_presets):
    """One fragment's cells, from what the scoring left on it."""
    # Translate stat names through DISPLAY_NAMES. A stat and its
    # value are separated by a space alone: the cell is nothing but
    # labels and values (matches the Optimizer tab).
    subs = []
    for s in f.substats[:4]:
        subs.append(f"{DISPLAY_NAMES.get(s.name, s.name)} {s.format_value()}")
    while len(subs) < 4:
        subs.append("-")
    if f.main_stat:
        main_label = DISPLAY_NAMES.get(f.main_stat.name, f.main_stat.name)
        main_str = f"{main_label} {f.main_stat.format_value()}"
    else:
        main_str = "-"
    pending = getattr(f, "band_pending", False)
    low, high = f.shown_potential
    if pending:
        pot = PENDING_CELL
    else:
        pot = f"{low:.0f}-{high:.0f}" if low != high else "-"
    set_display = f"{f.set_name} ({f.get_set_pieces()})"
    # Both Highest columns share the same eligibility.
    hgs_str = NO_PRESET_CELL if no_presets else f"{f.highest_preset_gs:.0f}"
    if no_presets:
        hpot_str = NO_PRESET_CELL
    elif pending:
        hpot_str = PENDING_CELL
    else:
        hpot_str = highest_potential_cell(
            f.highest_preset_potential_low,
            f.highest_preset_potential_high,
            getattr(f, "highest_preset_potential_name", None),
            getattr(f, "highest_preset_gs_name", None))
    return (f.slot_name, set_display, main_str, f"{f.level}", *subs,
            f"{f.gear_score:.0f}", pot, f.equipped_to or "", hgs_str,
            hpot_str)


def row_tag(f):
    return f"r{f.rarity_num}"


# ------------------------------------------------ the Highest columns

def presets_for_highest(preset_manager, character_preset_manager,
                        assigned_only):
    """(name, weights) of every preset the Highest columns choose among:
    every stored one, or with `assigned_only` those a combatant is
    assigned. Empty where there are none."""
    pm = preset_manager
    if pm is None:
        return []
    names = list(pm.get_preset_names())
    if names and assigned_only:
        cpm = character_preset_manager
        if cpm is None:
            return []
        assigned = {p for p in cpm.assignments.values() if p}
        names = [n for n in names if n in assigned]
    return [(name, pm.get_preset(name) or {}) for name in names]


def log_filter(core):
    """A fragment -> preset names test: the presets the Upgrade Log
    Settings let through for it (`upgrade_log_filters`).

    **One answer per main stat and slot, kept for the test's life.** The
    filters read nothing of a fragment but those two, and the list asks
    once per fragment per preset, which ran them over a million times a
    refresh: most of what a capture's reload cost.
    `check_upgrade_log_filters` hands the filters a fragment carrying
    nothing else, so one that starts reading more fails there before it
    can make this cache wrong."""
    from upgrade_log_filters import (filter_flags, presets_for_fragment,
                                     selected_log_presets)
    selected = selected_log_presets(
        getattr(core, "character_preset_manager", None),
        getattr(core, "preset_manager", None),
        getattr(core, "log_presets_manager", None))
    flags = filter_flags(getattr(core, "settings_manager", None))
    osm = getattr(core, "optimizer_settings_manager", None)
    answers = {}

    def allowed(fragment):
        main = fragment.main_stat.name if fragment.main_stat else None
        key = (main, fragment.slot_num)
        if key not in answers:
            answers[key] = frozenset(
                presets_for_fragment(fragment, selected, flags, osm))
        return answers[key]
    return allowed


def highest_scope(log_settings, assigned_only):
    """The presets the Highest columns choose among, for their tips."""
    if log_settings:
        return "the presets the Upgrade Log would show"
    if assigned_only:
        return "assigned Custom Presets"
    return "all Custom Presets"


def column_tip(column, scope):
    """A heading's tip, or None: the two Highest columns'."""
    if column == "highest_gs":
        return (f"Shows the highest Gear Score out of {scope}.\n"
                "Useful for finding bad MFs.")
    if column == "highest_potential":
        return (f"Shows the highest Potential Gear Score out of {scope}, "
                "and the preset it comes from.\n"
                "\"GS [preset]\" names the preset behind Highest GS where "
                "that is a different one; a maxed MF shows \"- [preset]\" "
                "with that preset.\n"
                "Useful for finding bad MFs.")
    return None


def score_rows(fragments, preset_data, allowed, likely, applied, band):
    """Work out what the Potential, Highest GS and Highest Potential
    columns show, onto each fragment, and return those left pending as
    (fragment, ranked, bounds) for `finish_band`.

    `band(fragment, weights, bounds)` is a middle-80% band, or None for
    one not worked out yet (a refresh's time budget is spent): such a
    fragment shows its plain range and `PENDING_CELL` meanwhile. With
    `likely` off no band is asked for. `applied` is the applied weights,
    whose band the Potential column shows."""
    applied_bounds = {}
    bounds_cache = {}
    pending = []
    for f in fragments:
        main_name = f.main_stat.name if f.main_stat else None
        shown = (f.potential_low, f.potential_high)
        if likely:
            if main_name not in applied_bounds:
                applied_bounds[main_name] = compute_gs_bounds(
                    applied, exclude_stat=main_name)
            shown = band(f, applied, applied_bounds[main_name])
        best_gs, best_gs_name, ranked = rank_presets(
            f, preset_data, allowed, bounds_cache)
        best = best_potential(f, ranked, likely, band)
        f.band_pending = shown is None or best is PENDING
        if f.band_pending:
            pending.append((f, ranked, applied_bounds[main_name]))
            shown = (f.potential_low, f.potential_high)
            best = best_potential(f, ranked, False)
        f.shown_potential = shown
        f.highest_preset_gs = best_gs if best_gs > float("-inf") else 0.0
        f.highest_preset_gs_name = best_gs_name
        _set_best(f, best)
    return pending


def _set_best(f, best):
    f.highest_preset_potential_low = best[0] if best else 0.0
    f.highest_preset_potential_high = best[1] if best else 0.0
    f.highest_preset_potential_name = best[2] if best else None


def finish_band(entry, applied):
    """One pending fragment's bands worked out, onto it."""
    f, ranked, bounds = entry
    f.shown_potential = compute_fragment_potential_band(f, applied, bounds)
    _set_best(f, best_potential(f, ranked, True))
    f.band_pending = False
