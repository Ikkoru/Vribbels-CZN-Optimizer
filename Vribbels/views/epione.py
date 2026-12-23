"""What the Epione tab shows, decided without a toolkit: the list's rows
and their colours, the heading's status line, which openers are marked
offered, and each card's lines and tags. `ui/tabs/epione_tab.py` draws
them.

`epione.combatants` and `epione.advice` read and weigh; this words it.
"""

import epione

# **Two lists side by side**, the names and the counts, scrolled and
# selected together: a Treeview colours a whole row, never a cell, and a
# name takes its Element's colour as on the Combatants tab while its
# count takes its state's.
#
# A count's colour, by what it says: broken down and counseled next, a
# reward waiting to be claimed, every option picked. One tag a row, the
# first that applies.
ROW_AWAITING = "awaiting"
ROW_UNCLAIMED = "unclaimed"
ROW_FINISHED = "finished"
ROW_COLOURS = {ROW_AWAITING: "red", ROW_UNCLAIMED: "orange",
               ROW_FINISHED: "green"}
# What the Completed column says for a combatant the client gives no
# counseling.
NO_COUNSELING = "-"
# The list's sort at first, and the column that sorts by the share
# picked rather than by name.
FIRST_SORT = ("name", False)
DONE_COLUMN = "done"
# The breakdown gauge's two columns, right of Completed: the stress a
# combatant may still take before a run's close breaks it down, and the
# successful runs that comes to at its own average run
# (`epione.runs_left`). `NO_GAUGE` where there is nothing to go by: no
# gauge on the roster row, or no filed run of the combatant's that
# records its stress.
LEFT_COLUMN = "left"
RUNS_COLUMN = "runs"
NUMBER_COLUMNS = (DONE_COLUMN, LEFT_COLUMN, RUNS_COLUMN)
NO_GAUGE = "-"
RUNS_TIP = ("Assuming combatant's average stress, and all Chaos runs are "
            "successful.\nNightmare Mode makes no difference. Only Stress "
            "and Breakdowns do.\nA combatant can only break once per day.")

# One tag per line for its `spacing1`, as on the Checklist: two tags
# setting one option resolve by priority, not sum. An option's words
# take the line under its label, at the font's own line spacing: the
# two are one block.
FIRST_TAG = "first"
OPTION_TAG = "option"
WORDS_TAG = "words"
CENTRED_TAG = "centred"
# A follow-up's label wraps under itself, past its cure result, and its
# words take the line under it there too.
HANGING_TAG = "hanging"
INDENT_TAG = "indent"
# The opener's words, in the bold that set the opener apart.
BOLD_TAG = "bold"
# A follow-up's cure and label, a point over its words.
CURE_TAG = "cure"
FOLLOW_UP_TAG = "follow_up"
# A cure result's colour by its tier, the best first, as the client's
# tiers are ordered (`epione.tier`): what Affinity the cure pays.
TIER_COLOURS = ("green", "yellow", "red", "fg_dim")
TIER_TAG = "tier%d"
# What an option's words are drawn as: its state, then the advice over
# it. Created in this order, so a later one wins where two set a colour.
NEW_TAG = "new"
PICKED_TAG = "picked"
UNCLAIMED_TAG = "unclaimed"
ADVISED_TAG = "advised"
OPENER_TAG = "opener"
WHIFF_TAG = "whiffs"
STATE_COLOURS = {NEW_TAG: "fg", PICKED_TAG: "fg_dim",
                 UNCLAIMED_TAG: "orange", ADVISED_TAG: "green"}
# A card's fill, and an offered card's: the app's selected row.
CARD_FILL = "bg_light"
OFFERED_FILL = "select"

# What a card's last line says once the game's offer is marked, or
# unasked where the scenario has only the two openers it always offers:
# that one has no whiffs to count (`epione.only_pair`).
PICK_THIS = "Pick this"
WHIFFS = "%.2f whiffs to come"
WHIFFS_ADVISED = "Pick this: %.2f whiffs to come"
NOTHING_NEW = "Nothing new here"
NOTHING_NEW_ADVISED = "Nothing new: best cure %d%%"
WHIFFS_TIP = ("Whiffs: counselings of this scenario expected to offer "
              "only options already picked, before every one in it is, "
              "if this opener is picked now and the best one after it "
              "every time.")
RESULT = "%d%%"
WIDEST_RESULT = "100%"

# What the counseling column says around the scenarios.
NOTE = ("Click the two openers the game offers, one from the left pair, one "
        "from the right, to see which to pick.")
NOTE_ANY_TWO = ("Click the two openers the game offers to see which to "
                "pick.")
NOTE_ONLY_PAIR = ("The game always offers the same two openers: the ones to "
                  "pick are in green.")
AWAITING = "Awaiting counseling"
LEFT_TO_EARN = "%s left to earn"
TO_CLAIM = "%s to claim in the Counseling Records"
NO_CAPTURE = "No capture loaded: log in with the capture running."
NOT_KNOWN = "The game client gives %s no counseling."


def _reward_words(rewards):
    """`{item: count}` as the game's words, `480 Crystals`."""
    from game_data.constants import item_names
    names = item_names()
    return ", ".join("%d %s" % (count, names.get(item, "item %s" % item))
                     for item, count in sorted(rewards.items()) if count)


# ------------------------------------------------------------- the list

def row_tag(person):
    """The tag `person`'s count takes (`ROW_COLOURS`), or None: the
    first of its states that applies. None for no person, a combatant
    the client gives no counseling."""
    if person is None:
        return None
    if person.awaiting:
        return ROW_AWAITING
    if person.unclaimed:
        return ROW_UNCLAIMED
    if person.done >= person.total:
        return ROW_FINISHED
    return None


def list_rows(people, bare, sort, gauges=None, averages=None):
    """The list, a row each: (res_id, name, done, total, tag, stress
    left, runs left).

    `people` is {res_id: `epione.combatants` row}, `bare` {res_id: name}
    for the combatants held that the client gives no counseling, whose
    done and total are None. `gauges` is `epione.gauges`, `averages`
    `epione.average_gains`; stress left is None without a gauge, runs
    left None without either. `sort` is (column, reversed): the done
    column by the share picked, a bare combatant last; the gauge's
    columns by their number, the nearest a breakdown first and a
    combatant with none last; any other by name."""
    key, reverse = sort
    gauges, averages = gauges or {}, averages or {}

    def gauge_of(res_id):
        gauge = gauges.get(res_id)
        if gauge is None:
            return None, None
        awaiting = bool(getattr(people.get(res_id), "awaiting", False))
        return (epione.stress_left(gauge, awaiting),
                epione.runs_left(gauge, averages.get(res_id), awaiting))

    rows = [(res_id, c.name, c.done, c.total) + gauge_of(res_id)
            for res_id, c in people.items()]
    rows += [(res_id, name, None, None) + gauge_of(res_id)
             for res_id, name in bare.items()]
    if key == DONE_COLUMN:
        rows.sort(key=lambda r: (r[3] is None,
                                 (r[2] or 0) / (r[3] or 1), r[1]),
                  reverse=reverse)
    elif key in (LEFT_COLUMN, RUNS_COLUMN):
        at = 4 if key == LEFT_COLUMN else 5
        rows.sort(key=lambda r: (r[at] is None, r[at] or 0, r[1].lower()),
                  reverse=reverse)
    else:
        rows.sort(key=lambda r: r[1].lower(), reverse=reverse)
    return tuple((r[0], r[1], r[2], r[3], row_tag(people.get(r[0])), r[4],
                  r[5]) for r in rows)


def done_words(done, total):
    """The Completed column's `done/total`, or `NO_COUNSELING`."""
    return NO_COUNSELING if total is None else "%d/%d" % (done, total)


def number_words(value):
    """A gauge column's number, or `NO_GAUGE`."""
    return NO_GAUGE if value is None else "%d" % value


def next_sort(sort, key):
    """The sort after a click on column `key`: the same column again
    reverses it; another starts on it, the done column fullest first and
    the gauge's columns the nearest a breakdown first."""
    same = sort[0] == key
    return (key, not sort[1] if same else key == DONE_COLUMN)


# --------------------------------------------------- the offered openers
#
# `offered` is {"scenario": index, then per `epione.PAIRING` either
# "picks": [option number, ...] or "L"/"R": option number}, and
# `marked_at` the person's done count when it was last marked: a
# counseling since then unmarks it.

# The cards a scenario's row has, two a side, and those its openers take:
# two openers stand on the first card of each side.
CARDS = 4
ONLY_PAIR_CARDS = (0, 2)


def carded(scenario):
    """[Opener or None] a card, left to right: None for a card this
    scenario has no opener for."""
    if epione.only_pair(scenario) is None:
        return list(scenario.openers)
    out = [None] * CARDS
    for slot, opener in zip(ONLY_PAIR_CARDS, scenario.openers, strict=True):
        out[slot] = opener
    return out


def markable(scenario, slot):
    """The option a click on card `slot` marks offered, or None: a card
    with no opener, or a scenario whose two openers are always the
    offer."""
    opener = carded(scenario)[slot]
    if opener is None or epione.only_pair(scenario) is not None:
        return None
    return opener.option


def mark(offered, scenario, option):
    """`offered` once the card showing opener `option` of `scenario` is
    clicked: marked, or unmarked if it was. Under `ONE_PER_SIDE` it
    takes its side's mark; under `ANY_TWO` the last two clicked stand.
    A new dict where the scenario changed; else `offered` itself."""
    if offered.get("scenario") != scenario:
        offered = {"scenario": scenario}
    if epione.PAIRING == epione.ANY_TWO:
        picks = list(offered.get("picks", ()))
        if option.number in picks:
            picks.remove(option.number)
        else:
            picks = (picks + [option.number])[-2:]
        offered["picks"] = picks
    elif offered.get(option.side) == option.number:
        del offered[option.side]
    else:
        offered[option.side] = option.number
    return offered


def offered_pair(offered, marked_at, person):
    """((scenario index, (number, number)) once two openers are
    marked, else None; and whether the marks still stand, which they do
    not once `person` has been counseled since they were made."""
    if not offered or marked_at != person.done:
        return None, False
    picks = (offered.get("picks") if epione.PAIRING == epione.ANY_TWO
             else [offered[s] for s in "LR" if s in offered])
    if len(picks or ()) != 2:
        return None, True
    return (offered["scenario"], tuple(picks)), True


def is_marked(offered, marked_at, person, opener):
    """Whether `opener` is marked offered while its pair is not yet
    whole: one mark shows as soon as it is made."""
    if not offered or marked_at != person.done:
        return False
    scenario = offered.get("scenario")
    if scenario is None or scenario >= len(person.scenarios) \
            or opener not in person.scenarios[scenario].openers:
        return False
    number = opener.option.number
    return number in (offered.get("picks") or ()) \
        or offered.get(opener.option.side) == number


# ------------------------------------------------------------ the heading

def bare_note(name, listed):
    """The note where no counseling is shown: `name`'s want of one, or
    no capture when the list is empty."""
    return NOT_KNOWN % name if name else NO_CAPTURE if not listed else ""


def count_colour(person):
    """The combatant's count's colour: a reward to claim, every option's
    reward earned, or neither."""
    return ("orange" if person.unclaimed
            else "green" if not person.left else "fg")


def status(person):
    """(the line beside the count, its colour)."""
    said = [AWAITING] if person.awaiting else []
    if person.left:
        said.append(LEFT_TO_EARN % _reward_words(person.left))
    if person.unclaimed:
        said.append(TO_CLAIM % _reward_words(person.unclaimed))
    return ". ".join(said), "red" if person.awaiting else "fg_dim"


def note(person):
    """How to mark the offer, as `epione.PAIRING` has it, or that there
    is none to mark in any of `person`'s scenarios."""
    if all(epione.only_pair(s) is not None for s in person.scenarios):
        return NOTE_ONLY_PAIR
    return NOTE if epione.PAIRING == epione.ONE_PER_SIDE else NOTE_ANY_TWO


# -------------------------------------------------------------- the cards

def option_state(option, advised):
    """The tag an option's words take (`STATE_COLOURS`)."""
    if advised:
        return ADVISED_TAG
    if option.picked and not option.claimed:
        return UNCLAIMED_TAG
    return PICKED_TAG if option.picked else NEW_TAG


def advice_for(scenario, index, pair):
    """`epione.advice` for the `index`-th scenario: for its only pair, or
    for `pair` (`offered_pair`'s) where that is this scenario's; else
    None."""
    offer = epione.only_pair(scenario)
    if offer is None and pair is not None and pair[0] == index:
        offer = pair[1]
    return None if offer is None else epione.advice(scenario, offer)


def _last_words(opener, advice, advised, only):
    """The line an offered card ends on, or None: `only` for a scenario's
    only pair, whose whiffs are none while an option is left."""
    whiffs = advice.whiffs[opener.option.number]
    if advice.whiff:
        best = max(k.result for k in opener.follow_ups)
        return NOTHING_NEW_ADVISED % min(best, 100) if advised \
            else NOTHING_NEW
    if whiffs is None:
        return NOTHING_NEW
    if only:
        return PICK_THIS if advised else None
    return (WHIFFS_ADVISED if advised else WHIFFS) % whiffs


def card_lines(person, opener, advice, only=False):
    """(lines, offered) for one card: each line its runs as (words,
    tags) and the line's own tags, and whether the opener is marked
    offered. `advice` is `advice_for`'s, or None; an offered card ends
    on its whiff line. `only` for a scenario's only pair, whose cards
    are advised on without being marked."""
    number = opener.option.number
    offered = advice is not None and number in advice.whiffs
    advised = offered and advice.opener == number
    state = option_state(opener.option, advised)
    lines = [(((opener.option.label, (state,)),),
              (FIRST_TAG, CENTRED_TAG, OPENER_TAG)),
             (((opener.option.words, (state,)),),
              (WORDS_TAG, CENTRED_TAG, BOLD_TAG))]
    for kid in opener.follow_ups:
        state = option_state(kid,
                             advised and advice.follow_up == kid.number)
        band = epione.tier(kid.result, person.tiers)
        cure = (state, CURE_TAG) if band is None else \
            (state, CURE_TAG, TIER_TAG % min(band, len(TIER_COLOURS) - 1))
        lines.append((((RESULT % min(kid.result, 100), cure),
                       ("\t" + kid.label, (state, FOLLOW_UP_TAG))),
                      (OPTION_TAG, HANGING_TAG)))
        lines.append((((kid.words, (state,)),),
                      (WORDS_TAG, INDENT_TAG)))
    words = _last_words(opener, advice, advised, only) if offered else None
    if words is not None:
        # The whiffs' tip explains a count the only pair never shows.
        tags = (ADVISED_TAG if advised else PICKED_TAG,)
        lines.append((((words, tags if only else tags + (WHIFF_TAG,)),),
                      (OPTION_TAG,)))
    return lines, offered and not only
