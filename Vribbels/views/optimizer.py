"""What the Optimizer tab shows: the Results rows and their order, the
Stats Comparison rows, the Selected Build rows, the stat contributions
text, and the run's status lines; the words and choices of its settings
panels; and what its settings do that is not drawing: the level
stepper's snap, the Flex Slots floor, the Potential 7 fill, the Exclude
roster and Order Mode's marks, the settings every captured combatant is
given.

Both tabs (`ui/tabs/optimizer_tab.py`, `ui_qt/optimizer_tab.py`) read
their widgets' values, call these, and put what they return on screen.
"""

import math

from game_data import (ATTRIBUTE_COLORS, CHARACTERS, SETS,
                       get_character_by_name, set_bonus)
from game_data.constants import DISPLAY_NAMES
from game_data.potential_7 import (potential_7_minimums,
                                   potential_7_switch_ons, priced_in_full)
# The Selected Build's GS column is read under the selected combatant's
# ASSIGNED preset, which may differ from the active one the fragments'
# cached .gear_score / .potential_low/high were computed under.
from models.memory_fragment import (
    bounds_for_fragment, compute_fragment_gs, compute_fragment_potential,
)

# How many of a run's results the Results list shows.
RESULTS_SHOWN = 100

# A Stats Comparison row a conditional set moves carries this on its
# label while the set's effect is in (the tab swaps the two).
COND_MARK = "*"

# The Selected Build row tag for a fragment the selected combatant
# already wears. Every other row is tagged `r<rarity>`.
OWN_FRAGMENT_TAG = "own"

# The Stats Comparison, top to bottom: (stat key, decimals, label).
# Decimals None is a header, or with an empty key a blank separator;
# label None shows the key. Every row shows, at zero as well.
#
# Below the separator, the Potential 7 values: inner ATK/DEF/HP
# (Partner flat counts; Partner passives and Equipment don't), the crit
# values without conditional sets or partner passive contributions, and
# Extra%/DoT%/Ego without partner passive contributions -- as the
# contributions text's "Potential 7" rows and the Have-at-least check.
STATS_COMPARE_ROWS = [
    ("- Totals -", None, None),
    ("ATK", 0, None),
    ("DEF", 0, None),
    ("HP", 0, None),
    ("CRate", 1, "Crit%"),
    ("CDmg", 1, "CDMG%"),
    ("Element%", 1, None),
    ("Extra DMG%", 1, "Extra%"),
    ("DoT%", 1, None),
    ("Ego", 0, None),
    ("", None, None),
    ("_inner_atk", 0, "Pot7 ATK"),
    ("_inner_def", 0, "Pot7 DEF"),
    ("_inner_hp",  0, "Pot7 HP"),
    ("_hal_crate", 1, "Pot7 Crit%"),
    ("_hal_cdmg",  1, "Pot7 CDMG"),
    ("_hal_extra", 1, "Pot7 Extra%"),
    ("_hal_dot",   1, "Pot7 DoT%"),
    ("_hal_ego",   0, "Pot7 Ego"),
]


def compare_row(label, decimals, key, current, new):
    """One Stats Comparison row, as (values, tags): the stat's value in
    `current`, in `new` and the difference, coloured by its sign. With
    no `new`, its two cells read `-`."""
    curr = current.get(key, 0)
    curr_fmt = f"{curr:.{decimals}f}"
    if new is None:
        return (label, curr_fmt, "-", "-"), ()
    value = new.get(key, 0)
    diff = value - curr
    sign = "+" if diff > 0 else ""
    tag = "pos" if diff > 0.1 else "neg" if diff < -0.1 else ""
    return ((label, curr_fmt, f"{value:.{decimals}f}",
             f"{sign}{diff:.{decimals}f}"), (tag,))


def stats_compare(current_stats, new_stats, current_cond=None,
                  new_cond=None):
    """The Stats Comparison's rows, top to bottom, as (plain, cond):
    `plain` the (values, tags) without any conditional set's effect,
    `cond` with each one's share of it, or None where the two agree and
    the row holds still. A header row's tags are ("header",)."""
    current_cond = current_cond or current_stats
    if new_stats is not None and new_cond is None:
        new_cond = new_stats
    rows = []
    for stat_key, decimals, display in STATS_COMPARE_ROWS:
        if decimals is None:
            rows.append((((stat_key, "", "", ""), ("header",)), None))
            continue
        label = display if display is not None else stat_key
        plain = compare_row(label, decimals, stat_key, current_stats,
                            new_stats)
        cond = compare_row(label + COND_MARK, decimals, stat_key,
                           current_cond, new_cond)
        # The label always differs by the mark; the numbers decide.
        rows.append((plain, cond if cond[0][1:] != plain[0][1:] else None))
    return rows


def set_summary(gear, selected_set_ids=None) -> str:
    """The Results 'Sets' column for one build.

    Ordering: 4-piece active sets first, then 2-piece active sets, then
    a single "N Flex" token if any wildcard slots remain. Alphabetical
    (ascending) within each category.

    Only sets whose equipped count actually MEETS their piece
    requirement are named (an inactive 3-of-a-4pc set contributes its
    pieces to the flex count, not a name). Overflow pieces of an active
    set (e.g. a 6th piece of a 4-piece set) also count as flex.

    Name shortening: names <= 15 chars are kept as-is; longer names are
    collapsed to their first word.

    `selected_set_ids` is the set of set IDs the user marked as
    desirable in the Optimizer tab's Set Configuration. When a build's
    gear contains an active set that ISN'T in this list (i.e. the
    optimizer's flex slots happened to roll a complete set), the name
    is tagged "(F)" so the user can tell an intentionally chosen set
    from an accidental one. The bonus is active either way -- the tag
    is purely informational. None or empty tags every set.
    """
    selected_set_ids = set(selected_set_ids or ())

    set_counts: dict = {}
    for p in gear:
        set_counts[p.set_id] = set_counts.get(p.set_id, 0) + 1

    four_active = []
    two_active = []
    flex_count = 0
    for sid, count in set_counts.items():
        sinfo = SETS.get(sid)
        if sinfo is None:
            # Unknown set id -- treat every piece as a wildcard.
            flex_count += count
            continue
        pieces = sinfo.get("pieces", 2)
        if count >= pieces:
            name = sinfo["name"]
            short = name if len(name) <= 15 else name.split()[0]
            if sid not in selected_set_ids:
                short = f"{short} (F)"
            if pieces == 4:
                four_active.append(short)
            else:
                two_active.append(short)
            # Pieces beyond the bonus threshold are wildcards.
            flex_count += (count - pieces)
        else:
            # Not enough pieces to trigger the bonus -- all wildcards.
            flex_count += count

    four_active.sort()
    two_active.sort()
    parts = four_active + two_active
    if flex_count > 0:
        parts.append(f"{flex_count} Flex")
    return " + ".join(parts)


def element_pct(gear, attribute) -> float:
    """The slot-5 Element DMG% main stats matching `attribute` (e.g.
    'Passion DMG%' for a Passion combatant), summed. 0 with no
    attribute. Mirrors the optimizer's Element-DMG pickup in
    _compute_optimizer_score."""
    if not attribute:
        return 0.0
    target = f"{attribute} DMG%"
    elem = 0.0
    for p in gear:
        if p.main_stat and p.main_stat.name == target:
            elem += p.main_stat.value
    return elem


def augment_stats(stats: dict, gear, attribute) -> dict:
    """A copy of `stats` with 'Element%' added, which
    `calculate_build_stats` does not produce."""
    out = dict(stats)
    out["Element%"] = element_pct(gear, attribute)
    return out


def result_values(gear, score, stats, selected_set_ids=(),
                  equipped_ids=frozenset()):
    """One Results row's values, in column order: score, sets, ATK, HP,
    DEF, crit rate, crit damage, element, extra, DoT, Ego. `stats` has
    been through `augment_stats`. The build that is exactly the
    combatant's equipped one (`equipped_ids`, its fragment ids, empty
    for less than a full build) reads "(E)" after its score."""
    score_str = f"{score:.1f}"
    if equipped_ids and frozenset(
            getattr(p, "id", None) for p in gear) == equipped_ids:
        score_str = f"{score_str} (E)"
    return (
        score_str, set_summary(gear, selected_set_ids),
        f"{stats.get('ATK', 0):.0f}",
        f"{stats.get('HP', 0):.0f}",
        f"{stats.get('DEF', 0):.0f}",
        f"{stats.get('CRate', 0):.1f}",
        f"{stats.get('CDmg', 0):.1f}",
        f"{stats.get('Element%', 0):.1f}",
        f"{stats.get('Extra DMG%', 0):.1f}",
        f"{stats.get('DoT%', 0):.1f}",
        f"{stats.get('Ego', 0):.0f}",
    )


def sorted_results(results, col, reverse, attribute):
    """`results` ((gear, score, stats) each) ordered by the Results
    column `col`, ascending when `reverse` is True -- the tab's flag
    flips the sort's own default of highest first. An unknown column
    sorts by score.

    Ties fall back to score, highest first: Python's sort is stable, so
    sorting by score and then by the column leaves equal values in
    score order. The Sets column orders by score alone."""
    keys = {
        "score": lambda e: e[1],
        "sets":  lambda e: "",
        "atk":   lambda e: e[2].get("ATK", 0),
        "hp":    lambda e: e[2].get("HP", 0),
        "def":   lambda e: e[2].get("DEF", 0),
        "crate": lambda e: e[2].get("CRate", 0),
        "cdmg":  lambda e: e[2].get("CDmg", 0),
        # Element% isn't in the stored stats; worked out from the gear.
        "element": lambda e: element_pct(e[0], attribute),
        "extra": lambda e: e[2].get("Extra DMG%", 0),
        "dot":   lambda e: e[2].get("DoT%", 0),
        "ego":   lambda e: e[2].get("Ego", 0),
    }
    if col == "score":
        return sorted(results, key=keys["score"], reverse=not reverse)
    by_score = sorted(results, key=keys["score"], reverse=True)
    return sorted(by_score, key=keys.get(col, keys["score"]),
                  reverse=not reverse)


def detail_rows(gear, weights, current_ids, char_name):
    """The Selected Build's rows, by slot, as (values, tag).

    GS and Potential are computed with `weights`, the selected
    combatant's assigned preset, not read off the fragments. A fragment
    whose id is not in `current_ids` (the snapshot's fragments) is a
    cached build's MF the snapshot no longer holds: it keeps its
    last-known values and its Owner reads "(deleted)". A fragment the
    combatant already wears is tagged OWN_FRAGMENT_TAG in place of its
    rarity's tag -- one tag a row, so no tag priority decides which
    colour shows."""
    # Bounds depend on the main stat alone, so build at most one per
    # distinct main: the bounds work is the costly part.
    bounds_cache: dict = {}

    def _bounds(frag):
        key = frag.main_stat.name if frag.main_stat else None
        cached = bounds_cache.get(key)
        if cached is None:
            cached = bounds_for_fragment(frag, weights)
            bounds_cache[key] = cached
        return cached

    rows = []
    for p in sorted(gear, key=lambda x: x.slot_num):
        b = _bounds(p)
        gs = compute_fragment_gs(p, weights, bounds=b)
        pot_low, pot_high = compute_fragment_potential(p, weights, bounds=b)
        subs = [f"{DISPLAY_NAMES.get(s.name, s.name)} {s.format_value()}"
                for s in p.substats[:4]]
        subs += ["-"] * (4 - len(subs))
        if p.main_stat:
            main_label = DISPLAY_NAMES.get(p.main_stat.name, p.main_stat.name)
            main_str = f"{main_label} {p.main_stat.format_value()}"
        else:
            main_str = "-"
        # The current GS at max level (no headroom: low == high), the
        # Potential range while it can still be levelled.
        if pot_low == pot_high:
            gs_cell = f"{gs:.0f}"
        else:
            gs_cell = f"{pot_low:.0f}-{pot_high:.0f}"
        if getattr(p, "id", None) not in current_ids:
            owner = "(deleted)"
        else:
            owner = p.equipped_to or ""
        mine = bool(char_name) and owner == char_name
        rows.append(((p.slot_name, p.set_name, main_str, f"{p.level}", *subs,
                      gs_cell, owner),
                     OWN_FRAGMENT_TAG if mine else f"r{p.rarity_num}"))
    return rows


def breakdown_text(char: str, is_proposed: bool, bd: dict) -> str:
    """The stat contributions popup's text, from
    `compute_build_breakdown`'s dict. Column widths:

      ATK/DEF/HP:  Base 3, Partner 3, MF% 4, Pot 3, MF Flat 2,
                     Affinity 2, Partner% 4, Set Effect Sum 4,
                     Equip (apx.) 2, Other = `Y` / `-` (width 1)
      CRate/CDmg:  Base 5, MF Main 4, MF Sub Sum 4, Set Effect Sum 4,
                     Other 4 (or a bare `-` when zero)
      Element%, ExtrDMG%, Dot DMG%, Ego:
                   MF Main / MF Sub Sum 4 each, Set Effect Sum 4,
                     Other 4 (or a bare `-` when zero)
      xDMG% / +DMG%:  4 (set-effect contributions only; the user's
                     Avg Multi Buff% / Avg Add Buff% fields are
                     deliberately excluded)

    The "0 is a dash" rule for Other: a zero renders as one dash
    rather than a 4-wide padded zero, so it reads as "nothing here"
    at a glance rather than as a small contribution.

    **ASCII only, and the popup depends on it.** This block is set
    in Consolas and sized from it, so a character that face has no
    glyph for is drawn from another at another width
    (`checks/check_tabs_build.py` holds it).
    """
    def _int(v, w):
        return f"{v:>{w}.0f}"

    def _dec(v, w):
        return f"{v:>{w}.1f}"

    def _other(v, w):
        # 4-wide decimal when non-zero; a bare dash when zero.
        return f"{v:>{w}.1f}" if abs(v) > 0.05 else "-"

    def _other_int(v, w):
        # Integer variant of _other (Ego is integer-valued in game
        # data, so its rows render without decimal points).
        return f"{v:>{w}.0f}" if abs(v) > 0.05 else "-"

    def _flag(present):
        return "Y" if present else "-"

    which = "optimizer-proposed" if is_proposed else "currently equipped"
    lines = [f"{char}  ({which} build)", ""]

    for stat in ("ATK", "DEF", "HP"):
        d = bd[stat]
        lines.append(
            f"{stat:<3}: {d['sum']:>4.0f} <= "
            f"Base {_int(d['base'], 3)}, "
            f"Partner {_int(d['partner_flat'], 3)}, "
            f"MF% {_dec(d['mf_pct'], 4)}, "
            f"Pot {_int(d['pot_pct'], 3)}, "
            f"MF Flat {_int(d['mf_flat'], 2)}, "
            f"Affinity {_int(d['affection'], 2)}, "
            f"Partner% {_dec(d['partner_pct'], 4)}, "
            f"Set Effect Sum {_dec(d['set_effect'], 4)}, "
            f"Equip (apx.) {_int(d['equip_flat'], 2)}, "
            f"Other {_flag(d['other_present'])}"
        )
    lines.append("")

    # The stats below lead with their total followed by " <= "
    # (matching the ATK/DEF/HP format). Totals are padded to width 5.
    # The total is the sum of the named components, which reconciles
    # with calculate_build_stats' value for that stat.
    cr = bd["CRate"]
    cr_total = cr["base"] + cr["mf_main"] + cr["mf_sub"] + cr["set_effect"] + cr["other"]
    lines.append(
        f"CritRate: {cr_total:>5.1f} <= Base {_dec(cr['base'], 5)}"
        f" + MF Main {_dec(cr['mf_main'], 4)}"
        f" + MF Sub Sum {_dec(cr['mf_sub'], 4)}"
        f" + Set Effect Sum {_dec(cr['set_effect'], 4)}"
        f" + Other {_other(cr['other'], 4)}"
    )
    cd = bd["CDmg"]
    cd_total = cd["base"] + cd["mf_main"] + cd["mf_sub"] + cd["set_effect"] + cd["other"]
    lines.append(
        f"CritDMG%: {cd_total:>5.1f} <= Base {_dec(cd['base'], 5)}"
        f" + MF Main {_dec(cd['mf_main'], 4)}"
        f" + MF Sub Sum {_dec(cd['mf_sub'], 4)}"
        f" + Set Effect Sum {_dec(cd['set_effect'], 4)}"
        f" + Other {_other(cd['other'], 4)}"
    )
    el = bd["Element%"]
    el_total = el["mf_main"] + el["set_effect"] + el["other"]
    lines.append(
        f"Element%: {el_total:>5.1f} <= MF Main {_dec(el['mf_main'], 4)}"
        f" + Set Effect Sum {_dec(el['set_effect'], 4)}"
        f" + Other {_other(el['other'], 4)}"
    )
    ex = bd["Extra DMG%"]
    ex_total = ex["mf_sub"] + ex["set_effect"] + ex["other"]
    lines.append(
        f"ExtrDMG%: {ex_total:>5.1f} <= MF Sub Sum {_dec(ex['mf_sub'], 4)}"
        f" + Set Effect Sum {_dec(ex['set_effect'], 4)}"
        f" + Other {_other(ex['other'], 4)}"
    )
    dt = bd["DoT%"]
    dt_total = dt["mf_sub"] + dt["set_effect"] + dt["other"]
    lines.append(
        f"DoT DMG%: {dt_total:>5.1f} <= MF Sub Sum {_dec(dt['mf_sub'], 4)}"
        f" + Set Effect Sum {_dec(dt['set_effect'], 4)}"
        f" + Other {_other(dt['other'], 4)}"
    )
    lines.append("")  # blank line before Ego
    eg = bd["Ego"]
    eg_total = eg["mf_main"] + eg["mf_sub"] + eg["set_effect"] + eg["other"]
    lines.append(
        f"Ego: {eg_total:>4.0f} <= MF Main {_int(eg['mf_main'], 3)}"
        f" + MF Sub Sum {_int(eg['mf_sub'], 3)}"
        f" + Set Effect Sum {_int(eg['set_effect'], 3)}"
        f" + Other {_other_int(eg['other'], 3)}"
    )
    lines.append("")
    lines.append(f"xDMG%: {_dec(bd['xDMG%'], 4)}")
    lines.append(f"+DMG%: {_dec(bd['+DMG%'], 4)}")
    # Node 7's bonus, already inside Pot / Other above: this says
    # how much of those it is.
    p7 = bd.get("Potential 7") or {}
    if p7:
        lines.append("")
        lines.append("Potential 7: " + ", ".join(
            f"{DISPLAY_NAMES.get(grants, grants)} +{amount:.1f}"
            for grants, amount in p7.items()))
    # "Potential 7" ATK/DEF/HP -- the inner values used by the
    # Have-at-least minimum check: Partner flat class stats count,
    # Partner passives and Equipment don't. No blank lines between
    # the three rows, and an explanatory note directly below. "HP "
    # gets a trailing space so its colon lines up with ATK:/DEF:.
    lines.append("")
    lines.append("")
    lines.append(
        "Note: For Potential 7, stats are calculated without "
        "Partner passives, Equipment, and Conditional Sets "
        "(Partner flat stats still count)."
    )
    lines.append("")
    lines.append(f"Pot7 ATK: {bd['ATK']['inner']:>4.0f}")
    lines.append(f"Pot7 DEF: {bd['DEF']['inner']:>4.0f}")
    lines.append(f"Pot7 HP : {bd['HP']['inner']:>4.0f}")
    lines.append("")
    # Potential 7 CRate/CDMG: the final value minus everything the
    # in-game Potential 7 checks can't see -- conditional set
    # contributions and ALL partner contributions (unconditional
    # set bonuses stay in). Mirrors the Have-at-least gate's
    # _hal_crate/_hal_cdmg. "CDMG " gets a trailing space so its
    # colon lines up with CRate's.
    lines.append(
        f"Pot7 CritRate: {cr_total - cr.get('pot7_excluded', 0.0):>5.1f}"
    )
    lines.append(
        f"Pot7 CritDMG%: {cd_total - cd.get('pot7_excluded', 0.0):>5.1f}"
    )
    # Potential 7 Extra DMG% / DoT% / Ego: the final value minus
    # partner passive contributions (no conditional-set path feeds
    # these stats). Same Totals ordering and label style as the
    # rows above; labels padded so the colons align within the trio.
    ex_p7 = ex_total - ex.get("pot7_excluded", 0.0)
    dt_p7 = dt_total - dt.get("pot7_excluded", 0.0)
    eg_p7 = eg_total - eg.get("pot7_excluded", 0.0)
    lines.append(f"Pot7 ExtrDMG%: {ex_p7:>5.1f}")
    lines.append(f"Pot7 DoT DMG%: {dt_p7:>5.1f}")
    lines.append("")
    lines.append(f"Pot7 Ego: {eg_p7:>4.0f}")
    return "\n".join(lines)


# ---------------------------------------------------------------- a run

def progress_text(checked, total):
    """The status line while a run searches.

    Progress through the search space only. The optimizer trims its
    in-flight results to the top max_results now and then, so a running
    "Found N" would swing between max_results and ten times that; the
    accurate build count comes with the done line."""
    pct = (checked / total * 100) if total > 0 else 0
    return f"Checked {checked:,} ({pct:.1f}%)"


def _time_note(duration):
    if duration >= 60:
        return f" in {int(duration // 60)}m {duration % 60:.0f}s"
    if duration > 0:
        return f" in {duration:.1f}s"
    return ""


def _slots_in_order(slot_counts):
    return [str(slot_counts[s]) for s in sorted(slot_counts)]


def done_text(results, stats):
    """The status line when a run ends, from its stats dict.

    The per-slot candidate counts follow the build count: the compared
    total is their PRODUCT, which the Top filter's 10-fragment floor
    and 20% cut often make very round (six floored slots = exactly
    1,000,000) and insensitive to filter changes. The breakdown is what
    moves when a filter starts biting a slot.

    With no results the line stays as short as the counted one, whatever
    the cause: the reasons run long enough to clip it, and
    `no_builds_message` gives them."""
    time_note = _time_note(stats.get("duration_seconds", 0.0))
    if results:
        slot_counts = stats.get("slot_candidates") or {}
        slots_note = (" (slots " + "×".join(_slots_in_order(slot_counts))
                      + ")") if slot_counts else ""
        return (f"Done{time_note}! "
                f"{stats.get('total_combinations', 0):,} "
                f"builds compared{slots_note}")
    passed_sets = stats.get("passed_set_reqs", 0)
    if passed_sets > 0:
        return f"Done{time_note}! 0 builds (filtered from {passed_sets})"
    return f"Done{time_note}! 0 builds (no candidates)"


NO_BUILDS_TITLE = "No builds match"


def no_builds_message(stats, min_level_active, offelement_active):
    """What the box after a run with no results says.

    Candidates that met the set requirements and were all filtered out
    by Have-at-least get the hint to lower a minimum. Otherwise no
    combination met the Set Configuration at all (a 4-piece set with no
    4 candidates in some slot, or sets that need more than 6 slots), and
    the box names the filters that were on and the per-slot counts."""
    if stats.get("passed_set_reqs", 0) > 0:
        return ("0 builds matched the 'Have at least' minimums. "
                "Try lowering one or more thresholds in the right panel.")
    active = []
    if min_level_active:
        active.append("'Ignore MFs below level'")
    if offelement_active:
        active.append("'Ignore off-Element MFs'")
    reasons = [
        "No combination of your Memory Fragments "
        "satisfied the Set Configuration.",
        "",
        "Either a set you picked has too few fragments in a "
        "slot, or the sets together need more than 6 slots. "
        "Raising Maximum Flex Slots is usually the fix.",
    ]
    if active:
        reasons += ["", "Also active: " + " and ".join(active) + "."]
    slot_counts = stats.get("slot_candidates") or {}
    if slot_counts:
        reasons += ["", "Candidates per slot: "
                    + ", ".join(_slots_in_order(slot_counts))]
    return "\n".join(reasons)


# ------------------------------------------------- the settings panels

HELP_TEXT = (
    "The Optimizer finds the six Memory Fragments (MFs) that give the selected "
    "combatant the most damage, healing, and shielding.\nTell Important Settings "
    "how the combatant fights, pick Sets, exclude anyone you don't want stripped, "
    "then press Start. Click a result to see its pieces and stat changes.\nA full "
    "search is slow: raise 'Ignore MFs below level', choose Sets, lower Max Flex "
    "Slots, exclude characters' MFs. Doesn't account for unleveled MFs' potential."
)

# Important Settings, top to bottom. One slider covers Fracture AND
# Scorched: the two are mechanically identical, so a share each would
# score the same. The caption names both (docs/game_formulas.md §3.4).
DMG_CAPTION = "What percent of DMG is Extra, Agony, or Fracture/Scorched?"
# (settings key, name). `dot_pct` is the AGONY share: the key predates
# the game naming its DoT types.
DMG_SLIDERS = (("extra_pct", "Extra"), ("dot_pct", "Agony"),
               ("fracture_pct", "Fracture"))
AD_CAPTION = "What percent of damage scales off DEF?"
SH_CAPTION = "How much value should be given to Shielding & Healing?"
FORCE_CAPTION = "Force on a Slot:"
# (settings key, label, slot, main stat): the force-main checkboxes.
FORCE_MAIN_DEFS = [
    ("slot4_hp",  "IV: HP",   4, "HP%"),
    ("slot5_hp",  "V: HP",    5, "HP%"),
    ("slot6_hp",  "VI: HP",   6, "HP%"),
    ("slot6_ego", "VI: Ego",  6, "Ego"),
]

# Have at Least, column by column, each top to bottom.
HAL_COLUMN_1 = ["ATK", "DEF", "HP"]
HAL_COLUMN_2 = ["CRate", "CDmg"]
HAL_COLUMN_3 = ["Extra DMG%", "DoT%", "Ego"]
HAL_COLUMNS = (HAL_COLUMN_1, HAL_COLUMN_2, HAL_COLUMN_3)
# Shown and stored to one decimal, with a "%" in the field.
HAL_STATS_WITH_PCT = {"CRate", "CDmg", "Extra DMG%", "DoT%"}
# Of those four, the only one a value above 100 is meaningless for.
# CDmg, Extra DMG% and DoT% all run well past it in game.
HAL_STATS_CAPPED_AT_100 = {"CRate"}
HAL_ALL_STATS = HAL_COLUMN_1 + HAL_COLUMN_2 + HAL_COLUMN_3
HAL_TITLE = "Have at least this much of a stat"
HAL_NOTE = ("Input stats as you expect them to be in the Combatants menu. "
            "Partner passive, Equipment, and conditional set effects are "
            "ignored.")


def hal_range(stat):
    """(lowest, highest) a Have-at-least field takes."""
    if stat in HAL_STATS_WITH_PCT:
        return 0.0, 100.0 if stat in HAL_STATS_CAPPED_AT_100 else 999.9
    return 0, 99999


P7_FILL_CAPTION = "Fill in Potential 7 values:"
# For a combatant whose Potential 7 the score prices in full: the
# caption says the score already handles it, and the two buttons' words
# are struck through. They stay pressable -- a minimum is still the
# user's to set -- so the strike is a look rather than a disabled state.
P7_AUTO_SUFFIX = " Auto"
_P7_NOTE = ("\n\nNote: You don't need to manually set stats for Combatants "
            "with a Pot 7 that increases stats. The Optimizer calculates "
            "them automatically.")
P7_MINIMUM_TOOLTIP = ("Sets the stats this Combatant's Potential 7 checks "
                      "to where it switches on. Other stats stay as they "
                      "are." + _P7_NOTE)
P7_FULL_TOOLTIP = ("Sets the stats this Combatant's Potential 7 checks "
                   "to where it reaches its full effect. Other stats stay "
                   "as they are." + _P7_NOTE)

# Set Configuration.
AVG_FIELDS = (("Avg Card DMG%", "avg_card_dmg_pct", 100),
              ("Avg Mult Buff%", "avg_mult_buff_pct", 0),
              ("Avg Add Buff%", "avg_add_buff_pct", 0))
SETS_NOTE = ("All selected Set and Flex combinations are tried.\n"
             "Number = percent of combatant's damage the effect helps; "
             "0 = only the stats count:")

# Element choices for an Unknown-attribute combatant's override.
ELEMENT_CHOICES = ["", "Passion", "Order", "Justice", "Void", "Instinct"]
ELEMENT_OVERRIDE_TITLE = "Element override"
ELEMENT_OVERRIDE_CAPTION = "Treat this character's damage as element:"

# What the "Optimize for LVL" stepper offers, in the order it steps.
# **AUTO is first, so stepping BELOW 60 lands on it** -- the only way
# into it from the buttons, there being no level under 60 to type. It
# stores as None; every level under it stores as itself. The band is
# 60..62 because that is what the stat tables cover, and a combatant
# below 60 is read at 60 either way.
LEVEL_AUTO = "Auto"
LEVEL_CHOICES = (LEVEL_AUTO, "60", "61", "62")
LEVEL_TOOLTIP = ("Characters below level 60 are optimized as though "
                 "they were level 60")

OFFELEMENT_LABEL = "Ignore off-Element MFs"
OFFELEMENT_TOOLTIP = ("Drops Slot V MFs whose Element is not the same as the "
                      "character's. ATK% and HP% main stats always pass.\n"
                      "No effect on a Combatant whose Element is unknown.")
MIN_LEVEL_LABEL = "Ignore MFs below level:"

# A Stats Comparison row a conditional set moves swaps between its
# values without and with the effect every COND_SWAP_MS.
COND_SWAP_MS = 1200

# Exclude Combatant's MFs in Order Mode: the names stand in an order,
# and each combatant's MFs are kept from everyone after it.
EXCLUDE_TITLE = "Exclude Combatant's MFs"
ORDER_MODE_LABEL = "Order Mode"
ORDER_MODE_NOTE = ("Earlier names can take the MFs from later ones. "
                   "Drag a name to move it.")
RESET_ORDER_LABEL = "Reset Sort Order"
RESET_ORDER_WARNING = ("Sort the combatants in alphabetical order?\n\n"
                       "The order you arranged will be lost.")

# The three tables: (key, title, alignment), alignment "w", "e" or "c".
STATS_COLUMNS = (("stat", "Stat", "w"), ("current", "Now", "e"),
                 ("new", "New", "e"), ("diff", "+/-", "e"))
RESULT_COLUMNS = (("score", "Score", "e"), ("sets", "Sets", "w"),
                  ("atk", "ATK", "e"), ("hp", "HP", "e"), ("def", "DEF", "e"),
                  ("crate", "Crit%", "e"), ("cdmg", "CDMG%", "e"),
                  ("element", "Elem%", "e"), ("extra", "Extra%", "e"),
                  ("dot", "DoT%", "e"), ("ego", "Ego", "e"))
# LVL sits between Main and the substats, as on the Memory Fragments
# tab: Main and the four Sub cells share one "Name value" shape, so a
# break between them stops the eye reading Main as a fifth substat.
DETAIL_COLUMNS = (("slot", "Slot", "w"), ("set", "Set", "w"),
                  ("main", "Main", "w"), ("lvl", "LVL", "c"),
                  ("sub1", "Sub1", "w"), ("sub2", "Sub2", "w"),
                  ("sub3", "Sub3", "w"), ("sub4", "Sub4", "w"),
                  ("gs", "GS", "c"), ("owner", "Owner", "w"))

READY_TEXT = "Ready to optimize"
STARTING_TEXT = "Starting..."
CANCELLING_TEXT = "Cancelling..."
NO_DATA_TEXT = "No data loaded"


def loaded_text(count):
    return f"Loaded {count} fragments"


def preset_text(assigned):
    return f"Preset: {assigned}" if assigned else "Preset: (default)"


def flex_bumped_text(value):
    return (f"Max Flex Slots was too low for the chosen sets — "
            f"increased it to {value}.")


FLEX_BUMPED_TITLE = "Not Enough Flex Slots"


def snap_level(text, good):
    """What the level stepper holds once `text` is committed, `good`
    being what it held before: a choice as it is, a number snapped into
    the band and one below it to Auto -- where a step below 60 already
    goes -- and anything else back to `good`, there being nothing to
    snap it toward. Typed text reaches the field unchecked; this is
    what keeps a level nobody offered from the optimizer."""
    text = str(text).strip()
    if text in LEVEL_CHOICES:
        return text
    if text.lower() == LEVEL_AUTO.lower():
        return LEVEL_AUTO
    try:
        level = int(float(text))
    except ValueError:
        return good
    if level < int(LEVEL_CHOICES[1]):
        return LEVEL_AUTO
    return str(min(level, int(LEVEL_CHOICES[-1])))


def level_setting(text):
    """The stepper's text as the settings store it: None for Auto, an
    int for a level, or no answer (`...`) for text that is neither."""
    text = str(text).strip()
    if text == LEVEL_AUTO:
        return None
    try:
        return int(text)
    except ValueError:
        return ...


def level_text(stored):
    """A stored level as the stepper shows it: None is Auto."""
    return LEVEL_AUTO if stored is None else str(stored)


def max_lockable_slots(sets_selected) -> int:
    """The most slots the chosen sets can lock into satisfied bonuses:
    one 4pc and one 2pc, or three 2pc, lock 6; one 4pc or two 2pc lock
    4; one 2pc locks 2. Mirrors the optimizer's locked-count taxonomy;
    `6 - this` is the least Maximum Flex Slots that admits a build."""
    num_4pc = sum(1 for sid in sets_selected
                  if SETS.get(sid, {}).get("pieces") == 4)
    num_2pc = sum(1 for sid in sets_selected
                  if SETS.get(sid, {}).get("pieces") == 2)
    if (num_4pc >= 1 and num_2pc >= 1) or num_2pc >= 3:
        return 6
    if num_4pc >= 1 or num_2pc >= 2:
        return 4
    if num_2pc >= 1:
        return 2
    return 0


def flex_floor(sets_selected, max_flex):
    """The Maximum Flex Slots a run must take for any build to meet the
    chosen sets, where `max_flex` is below it; else None. One 2-piece
    set under Max Flex 2 locks at most 2 slots and needs 4 flex."""
    least = 6 - max_lockable_slots(sets_selected)
    return least if int(max_flex) < least else None


def set_rows():
    """The Set Configuration's sets, 4-piece first then 2-piece, each
    alphabetical, as dicts: id, pieces, the piece count's words and
    colour, the name and its colour, whether it is conditional (it then
    takes an effect share), and its bonus for a tooltip. A two-Element
    set colours its count by the first Element and its name by the
    second; a colour of None is the ordinary foreground."""
    ordered = sorted(SETS.items(),
                     key=lambda kv: (-kv[1]["pieces"], kv[1]["name"].lower()))
    rows = []
    for sid, info in ordered:
        elements = info.get("elements", []) or []
        if len(elements) >= 2:
            count_colour = ATTRIBUTE_COLORS.get(elements[0])
            name_colour = ATTRIBUTE_COLORS.get(elements[1])
        elif elements:
            count_colour = name_colour = ATTRIBUTE_COLORS.get(elements[0])
        else:
            count_colour = name_colour = None
        rows.append({
            "id": sid, "pieces": info["pieces"],
            "count": f"{info['pieces']}pc", "count_colour": count_colour,
            "name": info["name"], "name_colour": name_colour,
            "conditional": info.get("type") == "conditional",
            "tooltip": set_bonus(sid),
        })
    return rows


def potential_7_fill(res_id, full):
    """{Have-at-least stat: its value} where `res_id`'s Potential 7
    switches on, or with `full` reaches its full effect: only the stats
    its checks read, a whole-number stat rounded UP so a top between two
    values is still reached, a percentage to one decimal. Empty for a
    combatant the game data does not know. Whether node 7 is taken does
    not matter: a minimum is a goal."""
    if res_id is None:
        return {}
    values = (potential_7_minimums(res_id) if full
              else potential_7_switch_ons(res_id))
    return {stat: (round(float(v), 1) if stat in HAL_STATS_WITH_PCT
                   else math.ceil(v))
            for stat, v in values.items()}


def potential_7_state(res_id):
    """(pressable, priced): whether the fill buttons have anything to
    fill, and whether the score already prices this combatant's
    Potential 7 in full -- the caption then reads `P7_AUTO_SUFFIX` and
    the buttons' words are struck through."""
    if res_id is None:
        return False, False
    return bool(potential_7_minimums(res_id)), bool(priced_in_full(res_id))


def attribute_of(name, override=""):
    """`name`'s Element: its game-data attribute, or for an Unknown one
    the user's override ("" for none)."""
    attribute = get_character_by_name(name).get("attribute", "Unknown")
    return (override or "") if attribute == "Unknown" else attribute


def is_unknown_attribute(name):
    """Whether `name`'s Element is Unknown, so the Element override is
    shown for it."""
    return get_character_by_name(name).get("attribute",
                                           "Unknown") == "Unknown"


def name_colour(name):
    """`name`'s Element colour, or None for the ordinary foreground."""
    return ATTRIBUTE_COLORS.get(
        get_character_by_name(name).get("attribute", "Unknown"))


def captured(optimizer):
    """Every combatant the capture knows, sorted: those wearing MFs and
    those who wear none (`characters` holds only the first)."""
    return sorted(set(optimizer.characters) | set(optimizer.character_info))


def hero_choices(optimizer, show_missing):
    """The Combatant list: every captured combatant, and with the
    Combatants tab's `Show missing characters` on, every one the game
    has -- one not obtained is optimized with the partner, Potential and
    Affinity `optimizer.UNOWNED_AFFINITY` describes."""
    names = set(captured(optimizer))
    if show_missing:
        names |= {c["name"] for c in CHARACTERS.values()
                  if isinstance(c, dict) and c.get("name")}
    return sorted(names)


def order_marks(order, current):
    """Order Mode's mark for each name of `order`: "kept" for every one
    before the selected combatant -- its MFs kept from that search --
    "selected" for it, "plain" for the rest. With none selected, every
    name is plain; with one the order does not hold, every name is
    kept."""
    cut = (order.index(current) if current in order
           else len(order) if current else 0)
    return ["kept" if i < cut else "selected" if name == current
            else "plain" for i, name in enumerate(order)]


def moved_in_order(order, name, index):
    """`order` with `name` moved to `index`, counted in the order as it
    stands (a drop after itself lands one earlier, the name having left
    its place)."""
    order = list(order)
    if name not in order:
        return order
    old = order.index(name)
    order.pop(old)
    order.insert(index - 1 if index > old else index, name)
    return order


def saved_order(order, res_id_of, saved):
    """The res_id strings to save for `order`: its combatants', then
    every one `saved` holds that is not on screen, after the rest."""
    ids = [str(rid) for rid in map(res_id_of, order) if rid is not None]
    return ids + [r for r in saved if r not in ids]


def excluded_after_toggle(checks, res_id_of, saved):
    """The excluded res_id strings to save, from `checks` ({name:
    ticked}) on screen. Exclusions of combatants with no checkbox are
    KEPT: the list is seeded with every known combatant, and dropping
    the not-yet-captured ones on a toggle would bring them in
    un-excluded when first captured -- the auto-exclude fires only for
    res_ids never seen."""
    shown, ticked = set(), []
    for name, on in checks.items():
        rid = res_id_of(name)
        if rid is None:
            continue
        shown.add(str(rid))
        if on:
            ticked.append(str(rid))
    return [rid for rid in saved if rid not in shown] + ticked


def sync_optimize_level(optimizer, opt_settings, res_id, name):
    """Keep an EXPLICIT "Optimize for LVL" in step with the real level,
    without overriding a deliberate choice.

    **An entry on Auto is left alone.** Following the combatant's level
    is the whole of what Auto does, so writing a number over it would
    turn the default into a choice nobody made, on every new entry's
    first load.

    For a numbered entry: when a combatant is levelled past the highest
    level the program has seen for them, the setting follows -- ONCE.
    The highest observed level lives in the top-level
    `optimize_level_seen` map, so a user who dials the level back down
    keeps it on later loads. A numbered entry with nothing recorded yet
    is initialised from the actual level. Clamped to 60..62, the band
    the stat tables cover. Mutates the entry in place; the caller's
    write persists it."""
    if opt_settings is None:
        return
    info = optimizer.character_info.get(name)
    actual = int(getattr(info, "level", 0) or 0) if info is not None else 0
    if actual <= 0:
        return
    rid_str = str(res_id)
    entry = opt_settings.data.get("characters", {}).get(rid_str)
    if not isinstance(entry, dict) or entry.get("optimize_for_level") is None:
        return
    seen_map = opt_settings.data.setdefault("optimize_level_seen", {})
    prev_seen = seen_map.get(rid_str)
    if prev_seen is not None and actual <= int(prev_seen):
        return
    seen_map[rid_str] = actual
    try:
        current = int(entry.get("optimize_for_level", 60) or 60)
    except (TypeError, ValueError):
        current = 60
    target = max(60, min(62, actual))
    if prev_seen is None or target > current:
        entry["optimize_for_level"] = target


def _seen_rids(opt_settings):
    val = opt_settings.data.get("exclude_seen_rids", [])
    return [str(x) for x in val] if isinstance(val, list) else []


def _set_seen_rids(opt_settings, rids):
    opt_settings.data["exclude_seen_rids"] = sorted({str(x) for x in rids})


def ensure_captured_settings(optimizer, opt_settings, res_id_of):
    """Every captured combatant gets a settings entry and its level
    synced (`sync_optimize_level`); one the Exclude list has never seen
    starts excluded.

    The startup bootstrap covers the combatants the game data knows;
    this covers captured-but-unknown res_ids too. Which ones the
    Exclude list has seen is the persisted `exclude_seen_rids`, not
    "has a settings entry": the bootstrap gives every KNOWN combatant
    an entry, so a newly added one would never look new. A user's
    uncheck removes the res_id from the excluded list but leaves it
    seen, so it is never re-added.

    First run (no `excluded_default_initialized`): the excluded list is
    seeded with every known res_id -- only where it is empty, so an
    upgrade keeps what was configured -- and all of them marked seen.
    An older file with the flag and no seen list has every known res_id
    grandfathered as seen, exclusions untouched.

    **A NEGATIVE res_id is a placeholder** (`game_data/characters.py`'s
    half-entered rows), never written."""
    if opt_settings is None:
        return
    known = list(opt_settings.data.get("characters", {}).keys())
    for name in optimizer.character_info:
        rid = res_id_of(name)
        if rid is not None and str(rid) not in known:
            known.append(str(rid))
    if not opt_settings.data.get("excluded_default_initialized", False):
        if not list(opt_settings.get_excluded_gear_chars()):
            opt_settings.set_excluded_gear_chars(known)
        _set_seen_rids(opt_settings, known)
        opt_settings.data["excluded_default_initialized"] = True
    elif "exclude_seen_rids" not in opt_settings.data:
        _set_seen_rids(opt_settings, known)

    seen = set(_seen_rids(opt_settings))
    newly_seen = False
    for name in optimizer.character_info:
        rid = res_id_of(name)
        if rid is None or rid < 0:
            continue
        rid_str = str(rid)
        opt_settings.ensure_character(rid, name=name)
        sync_optimize_level(optimizer, opt_settings, rid, name)
        if rid_str not in seen:
            excluded = list(opt_settings.get_excluded_gear_chars())
            if rid_str not in excluded:
                excluded.append(rid_str)
                opt_settings.set_excluded_gear_chars(excluded)
            seen.add(rid_str)
            newly_seen = True
    if newly_seen:
        _set_seen_rids(opt_settings, seen)
    # `ensure_character` does not persist; one write for the lot.
    if opt_settings.data["characters"]:
        opt_settings._write()


def remap_results(results, fragments):
    """`results` with each build's MFs swapped for the freshly loaded
    fragment of the same id, in the same order. A fragment the snapshot
    no longer holds keeps its old object, so the row still shows what it
    was and Selected Build marks its Owner "(deleted)". Index identity
    is kept: the selected row is selected again by index."""
    by_id = {getattr(f, "id", None): f for f in fragments}
    by_id.pop(None, None)
    return [([by_id.get(getattr(old, "id", None), old) for old in gear],
             score, stats) for gear, score, stats in results]
