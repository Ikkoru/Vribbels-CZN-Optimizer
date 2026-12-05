"""What the Optimizer tab shows: the Results rows and their order, the
Stats Comparison rows, the Selected Build rows, the stat contributions
text, and the run's status lines.

The tab (`ui/tabs/optimizer_tab.py`) reads its widgets' values, calls
these, and puts what they return on screen.
"""

from game_data import SETS
from game_data.constants import DISPLAY_NAMES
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
