"""The Capture Log's `Upgraded` line: its Highest Potential suffix, and
the presets whose ceiling beats what their combatant wears.

The capture prints `[LIVE] Upgraded ... [pid=N]`; the window holds the
line until the reload after it, so the fragment is in
`optimizer.fragments` at its new level, then hands it to `augment`.

No toolkit here: both shells call these with themselves as `host`, an
object carrying `optimizer`, `preset_manager`, `settings_manager`,
`character_preset_manager`, `optimizer_settings_manager` and
`log_presets_manager` (any may be None but the first two).
"""

import re

from models.memory_fragment import (compute_fragment_potential,
                                    compute_fragment_potential_band,
                                    compute_fragment_potential_mean,
                                    compute_gs_bounds)
from upgrade_log_filters import (filter_flags, presets_for_fragment,
                                 selected_log_presets)

# The level an upgraded fragment has to reach before an Upgraded line
# weighs it against what its preset's combatant already wears. See
# `beats_equipped`.
MYTHIC_FROM_LEVEL = 3

# The fragment's id, which the capture appends for the window and the
# window strips before showing the line.
PID_MARKER = re.compile(r"\s*\[pid=(\d+)\]\s*$")


def potentials_phrase(scored, averages=None) -> str:
    """`Highest Potential: 21-80 Name, ...`, or the singular form;
    with `averages` ({name: mean}), the mean between the ends:
    `21-41-80 Name`.

    A fragment with no upgrades left scores the same at both ends of
    its range, so a `21-21` would be reporting a range that cannot
    move. The phrase says `Highest GS` and prints one number instead.

    The test is the RANGE, not the level: the cap is per rarity --
    Legendary 5, Epic 4, Rare 3 -- so a level would need the rarity
    beside it to mean anything, where a collapsed range is the same
    fact already computed.

    The preset name carries no brackets. It is the only text in the
    part, so nothing needed separating from anything.
    """
    singular = all(low == high for low, high, _ in scored)
    parts = []
    for low, high, name in scored:
        if singular:
            value = f"{high:.0f}"
        # An average says something only inside a range.
        elif averages and name in averages:
            value = f"{low:.0f}-{averages[name]:.0f}-{high:.0f}"
        else:
            value = f"{low:.0f}-{high:.0f}"
        parts.append(f"{value} {name}".rstrip())
    label = "Highest GS" if singular else "Highest Potential"
    return f"{label}: " + ", ".join(parts)


def potentials_suffix(host, fragment):
    """(suffix, beats): the ". Highest Potential: ..." suffix for an
    Upgraded log line, and the presets in it whose ceiling beats what
    their combatant wears -- see `beats_equipped`.

    The suffix is the top 5 presets by max high across the SELECTED
    assigned presets (`upgrade_log_filters.selected_log_presets`), each
    with ITS OWN (low, high) pair -- never a synthetic min/max combined
    across presets, whose ends could come from different presets and
    mislead. Philosophy B: the fragment's main stat is excluded from
    each preset's bounds (mirrors the Memory Fragments tab).

    A preset is dropped when the Capture tab's mismatch filters are on
    and NONE of its selected combatants accepts the fragment's main
    stat in its slot (`upgrade_log_filters.combatant_accepts_main`).
    ANY rather than ALL: a preset shared by combatants of different
    elements or scaling stays as long as one of them wants the
    fragment.

    With `upgrade_log_likely_potential` on, every range -- and so the
    ranking and what beats the equipped -- is the likely band rather
    than the bounds.

    The suffix is "" when presets exist but none survives selection
    and filtering. When NO user presets exist at all, it falls back
    to the default-weight range so there's still something useful to
    display."""
    pm = host.preset_manager
    main_name = fragment.main_stat.name if fragment.main_stat else None
    sm = getattr(host, "settings_manager", None)
    show_average = bool(sm.get("upgrade_log_show_average", False)) \
        if sm is not None else False
    ends = compute_fragment_potential_band if (
        sm is not None and sm.get("upgrade_log_likely_potential", False)
    ) else compute_fragment_potential
    all_names = list(pm.get_preset_names()) if pm is not None else []
    if not all_names:
        weights = {}
        bounds = compute_gs_bounds(weights, exclude_stat=main_name)
        low, high = ends(fragment, weights, bounds)
        averages = {"": compute_fragment_potential_mean(
            fragment, weights, bounds)} if show_average else None
        return (". " + potentials_phrase([(low, high, "")], averages),
                set())

    selected = selected_log_presets(
        getattr(host, "character_preset_manager", None), pm,
        getattr(host, "log_presets_manager", None))
    if not selected:
        return "", set()

    names = presets_for_fragment(
        fragment, selected, filter_flags(sm),
        getattr(host, "optimizer_settings_manager", None))
    if not names:
        return "", set()

    scored = []
    for name in sorted(names):
        weights = pm.get_preset(name) or {}
        bounds = compute_gs_bounds(weights, exclude_stat=main_name)
        low, high = ends(fragment, weights, bounds)
        scored.append((low, high, name))
    # Sort by high desc -- ties broken by low desc (a tighter high-end
    # with a higher floor is preferable when ceilings tie). Top 5.
    scored.sort(key=lambda t: (-t[1], -t[0]))
    shown = scored[:5]
    averages = None
    if show_average:
        averages = {}
        for _low, _high, name in shown:
            weights = pm.get_preset(name) or {}
            averages[name] = compute_fragment_potential_mean(
                fragment, weights,
                compute_gs_bounds(weights, exclude_stat=main_name))
    return (". " + potentials_phrase(shown, averages),
            beats_equipped(host, fragment, shown))


def beats_equipped(host, fragment, scored):
    """The preset names in `scored` whose ceiling for `fragment` is
    above what the preset's combatant wears in its slot now.

    Only a preset assigned to exactly ONE combatant: with two, there
    is no one wearer to compare against. Only a fragment upgraded to
    `MYTHIC_FROM_LEVEL` or past it, whose range has closed enough to
    be worth weighing against a fragment already in use.

    What the combatant wears is scored as the Memory Fragments tab
    scores it -- under the same preset, with ITS OWN main stat left
    out of the bounds -- and its ceiling taken: a fragment with no
    upgrades left has a ceiling that is its Potential. **An empty
    slot marks nothing**: a combatant with nothing on is one not in
    use, and counting an empty slot as beaten would light up every
    line for every such combatant. A combatant wearing this very
    fragment compares it with itself, equal, and is never beaten.
    Compared as the line prints them, whole numbers, so a ceiling
    coloured as higher never reads the same as the one it beat.
    """
    if (getattr(fragment, "level", 0) or 0) < MYTHIC_FROM_LEVEL:
        return set()
    cpm = getattr(host, "character_preset_manager", None)
    pm = host.preset_manager
    if cpm is None or pm is None:
        return set()
    wearers = {}
    for rid, preset in cpm.assignments_by_id.items():
        if preset:
            wearers.setdefault(preset, []).append(rid)
    beats = set()
    for _low, high, name in scored:
        rids = wearers.get(name, [])
        if len(rids) != 1:
            continue
        try:
            owner = int(rids[0])
        except (TypeError, ValueError):
            continue
        worn = next((f for f in host.optimizer.fragments
                     if f.equipped_char_id == owner
                     and f.slot_num == fragment.slot_num), None)
        if worn is None:
            continue
        weights = pm.get_preset(name) or {}
        bounds = compute_gs_bounds(
            weights, exclude_stat=(worn.main_stat.name
                                   if worn.main_stat else None))
        ceiling = compute_fragment_potential(worn, weights, bounds)[1]
        if round(high) > round(ceiling):
            beats.add(name)
    return beats


def augment(host, line):
    """(line, beats, kept) for a capture's `Upgraded ... [pid=N]` line.

    The marker stripped and the fragment's Highest Potential under the
    selected assigned presets appended (`potentials_suffix`); `beats`
    the presets in it whose ceiling beats what their combatant wears.
    `kept` is (fragment, base line) for the window to hold, so a later
    Log Presets toggle can re-render the line in place with the stats
    as of this upgrade (`potentials_suffix` on the held fragment); None
    where nothing was found.

    On any failure (marker missing, fragment not found) the line comes
    back marker-stripped WITHOUT Highest Potential -- never leaking the
    [pid=N] token to the user -- and beats nothing.
    """
    found = PID_MARKER.search(line)
    if not found:
        return line, set(), None
    base = line[: found.start()].rstrip()
    try:
        pid = int(found.group(1))
    except ValueError:
        return base, set(), None
    fragment = next(
        (f for f in host.optimizer.fragments
         if getattr(f, "id", None) == pid), None)
    if fragment is None:
        return base, set(), None
    suffix, beats = potentials_suffix(host, fragment)
    return f"{base}{suffix}", beats, (fragment, base)
