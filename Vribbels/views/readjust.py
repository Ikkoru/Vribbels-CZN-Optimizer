"""What the Substat Readjustment tab shows, decided without a toolkit: the
list's rows and their sort, the Details and Before / After rows and
lines, the verdict, the progress lines, the filters, and every word the
tab says. `ui/tabs/readjust_tab.py` draws them.

`readjust` reads and weighs; this words it.
"""

import readjust as rj
from game_data import EQUIPMENT_SLOTS

# The dropdowns' words, each beside what it stands for.
MEASURES = (("Gear Score", rj.GEAR), ("Build Score", rj.BUILD))
MODES = (("One combatant", "one"), ("Several, weighted", "weighted"))
OWNERS = (("All", "all"), ("Worn by them", "theirs"),
          ("Unequipped", "unequipped"))

# The settings each control is kept under (`settings_manager.LAYOUT`);
# the rest, which the work reads too, are `readjust_work`'s.
OWNER_KEY = "readjust_owner"
# The Weights list's sort: [column, descending].
WEIGHTS_SORT_KEY = "readjust_weights_sort"

# A combatant's weight runs 0 (left out) to this.
WEIGHT_MAX = 10
# Shown with several combatants only.
WEIGHTED_ONLY = ("for",)

# The note beside the filters: how to use the tab. Its first line is
# words and the colour each takes (None the note's own), naming the two
# dropdowns in the regular text colour.
NOTE_FIRST = (("1. Pick a ", None), ("Score", "fg"),
              (" and who it is ", None), ("For", "fg"), (".", None))
NOTE = ("2. With several, give each a weight.\n"
        "3. Narrow the list with Slots, Sets and MFs (optional).\n"
        "4. Pick an MF to see who it helps or hurts (in Details).\n"
        "5. With a capture running, readjust the MF in game (as Use says).\n"
        "6. Before / After says which to keep.\n\n"
        "Hover a heading to see what its column means.")
LOADING = "Loading..."
NO_BUILD = "The Optimizer finds no build for %s under their settings."
NO_DATA = "No capture loaded: log in with the capture running."
NOBODY = "Give a combatant a weight above 0."
NO_PRESET = "%s has no Gear Score preset: assign one on the Combatants tab."
FAILED = "Could not work it out: %s"
HELD = "%d Shuffling Quartz"
COUNT = "%d MFs"
# The Quartz count's colour by how many readjustments it pays for: the
# palette's, red at none up to green past an exclusion's two.
HELD_COLOURS = ((0, "red"), (1, "orange"), (2, "yellow"))
HELD_PLENTY = "green"

# The progress under the counts (`progress_lines`).
WORKING = "Loading..."
SPEEDS = {rj.BACKGROUND: "(background)", rj.FULL: "(full speed)"}
DONE = "Done"
GROUPS = (("one", "For one:"), ("weighted", "For weighted:"),
          ("all", "For all:"))
OUT_OF = "%d out of %d"
COMPLETE = "Complete %d"
NONE_WEIGHTED = "None weighted"
# For one, with several weighted.
NOT_ONE = "N/A"
NO_PROGRESS = "No data"


def _words(pairs, value):
    return next((word for word, v in pairs if v == value), pairs[0][0])


def _value(pairs, word):
    return next((v for w, v in pairs if w == word), pairs[0][1])


def held_colour(count):
    """The palette key the Quartz count is drawn in."""
    for most, colour in HELD_COLOURS:
        if count <= most:
            return colour
    return HELD_PLENTY


def substat_words(fragment):
    """`CDmg 12.4 (+3)  DoT% 3.2`: each substat, its upgrades counted."""
    out = []
    for sub in fragment.substats:
        ups = len(sub.upgrade_values)
        out.append("%s %s%s" % (sub.name, sub.format_value(),
                                " (+%d)" % ups if ups else ""))
    return "  ".join(out)


def figures(measure):
    """(gain, now) formats for `measure`: GS points, or per cent."""
    if measure == rj.BUILD:
        return "+%.2f%%", "%+.2f%%"
    return "+%.1f", "%.1f"


def row_values(reading, measure):
    """The list's cells for one Reading, in `COLUMNS` order."""
    gain, now = figures(measure)
    f = reading.fragment
    plain, exclude, best = reading.plain, reading.exclude, reading.best
    per = best.per_quartz
    return (
        EQUIPMENT_SLOTS.get(f.slot_num, str(f.slot_num)).split()[0],
        f.set_name,
        f.main_stat.name if f.main_stat else "",
        f.equipped_to or "",
        substat_words(f),
        reading.combatant,
        "" if reading.now is None else now % reading.now,
        "" if plain.avg is None else now % plain.avg,
        gain % plain.mean,
        "%d%%" % round(plain.chance * 100),
        exclude.excluded or "",
        gain % exclude.mean,
        "%d%%" % round(exclude.chance * 100),
        gain % max(plain.best, exclude.best),
        "Exclude" if best is exclude else "Reroll",
        (gain % per)[1:],
    )


def progress_lines(groups, statuses, speed):
    """The progress under the counts, a line each: Loading... and the
    speed under it, or Done; then, for each group of combatants `groups` names
    (`ReadjustWork.groups`, "one" None with several weighted), its title
    and how many of its readings are in, counted over its combatants'
    `statuses` -- or Complete and how many; For one reads N/A with
    several weighted."""
    lines = []
    for key, title in GROUPS:
        names = groups.get(key)
        if names is None:
            lines += [title, NOT_ONE]
            continue
        got = [statuses[n] for n in names if n in statuses]
        done = sum(s.done for s in got)
        total = sum(s.total for s in got) if len(got) == len(names) \
            else None
        lines.append(title)
        if not names and key == "weighted":
            lines.append(NONE_WEIGHTED)
        elif total is not None and done >= total:
            lines.append(COMPLETE % total)
        else:
            lines.append(OUT_OF % (done, total if total is not None
                                   else done))
    every = groups.get("all") or []
    finished = every and all(n in statuses and statuses[n].complete
                             for n in every)
    return ([DONE] if finished else [WORKING, SPEEDS[speed]]) + lines


# The Before / After panel: a readjustment the game has dealt, read for
# every combatant (`readjust_work.ReadjustWork.set_deal`). Each column's
# figure is per cent of the combatant's Top build.
DEAL_TITLE = "Before / After"
NO_DEAL = ("No readjustment waiting. With a capture running, one shows "
           "here as the game deals it, its Before and After read for "
           "every combatant.")
DEAL_WORKING = "Working out Before and After: %d of %d combatants"
# A change smaller than this, in per cent of a Top build, is none.
DEAL_EPS = 0.005

# The Details panel: the picked MF's readjustment, by the option the
# list says to use, read for every combatant worked out under the
# shared choice (`readjust.details`).
DETAIL_TITLE = "Details"
NO_DETAIL = "Pick an MF in the list."

# What each heading means, on hover, by list.
HEAD_TIPS = {
    "for": "The combatant this MF's readjustment helps most (weighted).",
    "now": "The MF's current score.\n"
           "Gear Score: its GS using the combatant's preset.\n"
           "Build Score: the best build wearing it, in percent "
           "over the combatant's current Top build.\n"
           "With several: For's GS or BS (Build Score).",
    "avg": "Now's average GS/BS after a Reroll.\n"
           "With several: For's average GS/BS.",
    "gain": "A Reroll’s average improvement (Build Score: past the Top build).\n"
            "With several: each result’s changes averaged by weight, "
            "counted only when above 0.",
    "chance": "The chance a Reroll results in an improvement.",
    "excl": "Excluding this substat results in the greatest expected "
            "improvement to GS/BS.",
    "xgain": "An Exclude's average improvement.",
    "xchance": "The chance that Exclude results in an improvement.",
    "best": "The most either option can improve it: all 4 upgrades "
            "max rolls on one substat.",
    "use": "The option that improves it more per Quartz.",
    "per": "That option's average improvement per Quartz.",
}
DETAIL_TIPS = {
    "gain": "The combatant's average change from readjusting this MF "
            "as Use says.\n"
            "Below 0 when After is kept for others and hurts them.",
    "loss": "The chance After is kept and hurts them.",
    "weighted": "Gain times the combatant's weight.",
}
DEAL_TIPS = {
    "change": "How much the combatant's best build changes if you keep "
              "After.\n"
              "0 when neither version is in it.",
    "weighted": "Top Δ times the combatant's weight.",
    "gap_before": "The best build wearing Before, in percent over the "
                  "Top build.\n"
                  "The closer to 0, the closer it is to being worn.",
    "gap_after": "The best build wearing After, in percent over the "
                 "Top build.",
    "gs_before": "Before's GS using the combatant's preset.",
    "gs_after": "After's GS using the combatant's preset.",
    "in_top": "Which versions the combatant's best build wears.",
}


def deal_verdict(rows, scope, total):
    """The Before / After panel's verdict. `rows` {combatant:
    `read_deal`'s answer} in so far, `scope` {combatant: weight} the
    list is read for, `total` how many combatants there are.

    Keep After where the weighted Top Δ of `scope` comes to more than
    0, Before where to less; where it comes to none, whichever version
    stands closer to their Top builds. A Top Δ outside `scope` is named
    after it."""
    if len(rows) < total:
        return DEAL_WORKING % (len(rows), total)
    read = {n: r for n, r in rows.items() if r is not None}
    mine = {n: (w, read[n]) for n, w in scope.items() if n in read}
    total_change = sum(w * r["change"] for w, r in mine.values())
    if total_change > DEAL_EPS:
        words = "Keep After: " + ", ".join(
            "%+.2f%% for %s" % (r["change"], n)
            for n, (_w, r) in sorted(mine.items(),
                                     key=lambda i: -i[1][1]["change"])
            if r["change"] > DEAL_EPS)
    elif total_change < -DEAL_EPS:
        words = "Keep Before: After costs " + ", ".join(
            "%+.2f%% for %s" % (r["change"], n)
            for n, (_w, r) in sorted(mine.items(),
                                     key=lambda i: i[1][1]["change"])
            if r["change"] < -DEAL_EPS)
    else:
        closer = sum(w * (r["after"] - r["before"]) for w, r in mine.values()
                     if r["after"] is not None and r["before"] is not None)
        if closer > DEAL_EPS:
            words = "Keep After: no Top build changes, and After stands closer to it"
        elif closer < -DEAL_EPS:
            words = "Keep Before: no Top build changes, and After stands further from it"
        else:
            words = "Either: no Top build changes, and neither stands closer"
    elsewhere = sorted(((n, r["change"]) for n, r in read.items()
                        if n not in scope and abs(r["change"]) > DEAL_EPS),
                       key=lambda i: -abs(i[1]))
    if elsewhere:
        words += ". Elsewhere: " + ", ".join(
            "%s %+.2f%%" % (n, c) for n, c in elsewhere[:3])
    return words


# The colour of the version a verdict keeps.
VERDICT_COLOURS = {"After": "green", "Before": "orange"}


def verdict_parts(words):
    """(lead, version, rest) of a verdict, `version` the one it keeps
    and "" where it keeps neither."""
    for version in VERDICT_COLOURS:
        lead = "Keep " + version
        if words.startswith(lead):
            return "Keep ", version, words[len(lead):]
    return words, "", ""


def shared_readings(fragments, mixes, readings):
    """[Reading], best first: each fragment under the shared choice of
    several weighted, `mixes` {id: `readjust.mixed`'s}, with its For's
    own Now and Avg from `readings` {combatant: {id: (now, plain,
    exclude, ...)}}, and none where nobody gains."""
    from dataclasses import replace
    out = []
    for fragment in fragments:
        got = mixes.get(fragment.id)
        if got is None:
            continue
        plain, exclude, lead = got
        own = readings.get(lead, {}).get(fragment.id) if lead else None
        plain = replace(plain, avg=own[1].avg if own else None)
        out.append(rj.Reading(fragment, lead, own[0] if own else None,
                              plain, exclude))
    out.sort(key=lambda r: (-r.value, r.fragment.id))
    return out


def best_readings(fragments, readings, weights):
    """[Reading], best first: each fragment read for the combatant whose
    weighted gain per Quartz is highest. `readings` {combatant: {id:
    (now, plain, exclude)}}, `weights` {combatant: weight}."""
    out = []
    for fragment in fragments:
        best = None
        for name, weight in weights.items():
            got = readings.get(name, {}).get(fragment.id)
            if got is None:
                continue
            now, plain, exclude = got[:3]
            reading = rj.Reading(fragment, name, now, plain, exclude,
                                 weight=weight)
            if best is None or reading.value > best.value:
                best = reading
        if best is not None:
            out.append(best)
    out.sort(key=lambda r: (-r.value, r.fragment.id))
    return out


# ------------------------------------------------------------- the list

# The list's numeric columns, sorted by their figure rather than their
# words; an unknown figure sorts lowest.
_LOW = float("-inf")
NUMBERS = {
    "per": lambda r: r.best.per_quartz,
    "now": lambda r: _LOW if r.now is None else r.now,
    "avg": lambda r: _LOW if r.plain.avg is None else r.plain.avg,
    "gain": lambda r: r.plain.mean,
    "chance": lambda r: r.plain.chance,
    "xgain": lambda r: r.exclude.mean,
    "xchance": lambda r: r.exclude.chance,
    "best": lambda r: max(r.plain.best, r.exclude.best)}


def sorted_rows(readings, measure, sort, ids):
    """[(reading, its row's values)], sorted as `sort`, (column,
    descending), says: a numeric column by its figure, any other by its
    words, A to Z when not descending. `ids` are the list's column ids
    in order."""
    key, down = sort
    rows = [(reading, row_values(reading, measure))
            for reading in readings or []]
    if key in NUMBERS:
        rows.sort(key=lambda r: NUMBERS[key](r[0]), reverse=down)
    else:
        at = ids.index(key)
        rows.sort(key=lambda r: str(r[1][at]), reverse=not down)
    return rows


def passing(fragments, slot_on, set_on, owner, theirs):
    """The fragments the Slots, Sets and MFs filters let through.
    `slot_on(slot)` and `set_on(set name)` say whether a box is ticked,
    `set_on` None for a set with no box; `owner` is the MFs filter's
    value and `theirs` the combatants read for."""
    out = []
    for f in fragments:
        if not slot_on(f.slot_num):
            continue
        ticked = set_on(f.set_name)
        if ticked is not None and not ticked:
            continue
        if owner == "unequipped" and f.equipped_to:
            continue
        if owner == "theirs" and f.equipped_to not in theirs:
            continue
        out.append(f)
    return out


# ---------------------------------------------------------- the Details

def detail_rows(spreads, still, scope, weights, key):
    """The Details rows, (combatant, weight, gain, loss), the worst
    weighted first: `spreads` {combatant: Spread} of the option `key`,
    `still` the combatants it changes nothing for, After kept as the
    combatants of `scope` {combatant: weight} would keep it."""
    keep = rj.kept([(w, spreads[n]) for n, w in scope.items()
                    if n in spreads], key) \
        if any(n in spreads for n in scope) else []
    found = rj.details(spreads, key, keep) if keep \
        else dict.fromkeys(spreads, (0.0, 0.0))
    found.update(dict.fromkeys(still, (0.0, 0.0)))
    return sorted(((n, weights.get(n, 0), gain, loss)
                   for n, (gain, loss) in found.items()),
                  key=lambda r: (r[2] * r[1], r[2], r[0]))


def detail_values(rows, measure):
    """The Details list's values for `detail_rows`."""
    gain_words = figures(measure)[1]
    return [(name, weight, gain_words % gain,
             # + 0.0: a weight of 0 times a loss is -0.0, shown as such.
             "%d%%" % round(loss * 100), gain_words % (gain * weight + 0.0))
            for name, weight, gain, loss in rows]


def detail_words(reading):
    """The Details line's four columns for the MF `reading` reads: its
    slot, its set, the combatant, the option to use."""
    fragment = reading.fragment
    use = reading.best
    slot = EQUIPMENT_SLOTS.get(fragment.slot_num,
                               str(fragment.slot_num)).split()[0]
    option = "Exclude " + use.excluded if use.excluded else "Reroll"
    return slot, fragment.set_name, reading.combatant, option


def detail_samples(names):
    """What each Details column can hold, to size it to the widest:
    every slot, every set, every combatant of `names`, every option."""
    from game_data.constants import STATS
    from game_data.sets import named_sets
    from game_data.sets import set_name as set_name_of
    return (
        [w.split()[0] for w in EQUIPMENT_SLOTS.values()],
        [set_name_of(i) for i in named_sets()],
        list(names),
        ["Reroll"] + ["Exclude " + info[0] for info in STATS.values()])


# ------------------------------------------------------ the Before / After

def deal_values(deal_rows, weights, gear_scores):
    """The Before / After list's values, the rows changing most first:
    `deal_rows` {combatant: row or None} as the work reads the deal,
    `gear_scores(combatant)` (Before's, After's) Gear Score."""
    rows = [(n, r) for n, r in deal_rows.items() if r is not None]

    def gap(r):
        if r["before"] is None or r["after"] is None:
            return 0.0
        return r["after"] - r["before"]

    rows.sort(key=lambda i: (-abs(i[1]["change"]), -gap(i[1]), i[0]))
    out = []
    for name, r in rows:
        weight = weights.get(name, 0)
        gs = gear_scores(name)
        out.append((
            name, weight, "%+.2f%%" % r["change"],
            "%+.2f%%" % (r["change"] * weight),
            "" if r["before"] is None else "%+.2f%%" % r["before"],
            "" if r["after"] is None else "%+.2f%%" % r["after"],
            "%.1f" % gs[0], "%.1f" % gs[1], r["in_top"]))
    return out
