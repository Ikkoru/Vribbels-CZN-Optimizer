"""Checklist tab: what resets, and how often.

Four headed columns, one per reset period, each listing the things that
come back on it, with what is left to do beside it. Green is nothing
left, red is something, and a dash is a question the snapshot cannot
answer -- which is a THIRD state and not a zero.

**The Events block is its own subject**, and `docs/events.md` is the
write-up: what kinds of event there are, how to tell them apart, and
what each kind's row is allowed to claim.

Each row reads its own field, and they have almost nothing in common:
a claim stamp, a currency balance, a daily counter, a login streak, a
set of puzzle pieces. `_readings` is where every one of them is, keyed
by the row's own key rather than by its words -- two rows share the
words `Delegation Module` and differ only in the deadline they count
to. `docs/wire_hunt.md` records what each field means and which
readings are exact.

**An event's total is the game client's.** The wire never states one,
and the client lists every event's rewards (`event_totals_onto`), so
an event row counts its claims against that and goes green when all
are taken.

**An event the client does not hold reads off the wire alone**, and
a reading that can only be a FLOOR says so and does not go green on
its own. The game issues a mission row when it issues the mission, so
counting the rows in hand understates an event still handing them out
-- and a checklist saying done when it is not is worse than one saying
nothing. Such a row prints `UNKNOWN_MORE` after its total and turns
green only where the game itself says the event is over. Its family's
instalments in the client stand in for a total where they agree.

**A number worked out rather than read carries `EXPECTED_VALUE`.**
Two rows do: a weekly allowance the game has not topped up yet is the
week's own rule applied to last week's leftover, not a reading, and
the mark comes off as soon as a capture sees the real figure.

**A shop's rows are read off the wire, not written here.**
`shop_res_data` carries every product's item, cap, period, price and
display order, so a column's shop rows are rebuilt from the snapshot
whenever the set changes -- a product the game adds appears with no
edit. `shop_stock` is what reads it.

**A shop's own heading reads what clearing it costs**, the currency on
hand over the bill for the ticked products still on its shelves. That
one sits at a stop of its own, off the heading's words rather than in
the column of readings, because it answers for the shop rather than
for a row, and it is inked a shade apart for the same reason. See
`_add_shop_totals`.

**Hovering a shop says what its currency EARNS**, and what a full
period of it costs. Both rates are per ROTATION of that shop and
differ only in how far back they look; they come off a ledger the
manager keeps, since a snapshot holds only the present and a rate is a
fact about the past. `ChecklistManager` is the write-up, `shop_rates`
and `shop_full_cost` the wording.

**Deadlines line up in a column of their own**, and there are two of
them: the rows above the Sortie shop and the Events block below it,
each measured against its own members so a long reading in one does
not push the other's across. A shop heading is in neither -- its line
hangs off its own words. See `countdown_group`.

**And the Events block asks the one question the wire cannot answer.**
A row at its own ceiling that the game has not called finished is
either finished or waiting for more, so the tab offers a `Finished?`
checkbox at the end of it and remembers the answer against the reading
it was given for: another reward claimed, or another one to claim,
retires the answer and asks again. See `_mark_finished`.

**Under the columns, Expiring Items lists what the game will delete**:
every item held on a clock, soonest first, each line blinking orange
inside a week and red inside two days. It starts under the tallest
column and fills the room down to the window's foot, a column at a
time, left to right. Hovering a Core's name says what it does. See
`EXPIRING_HEADING`.

The columns are built the way the Materials tab's are: content in the
EVEN grid columns with an empty expanding one between each pair, so the
block spans the window and the gaps across it stay equal. A row is one
Text per column rather than a Label per line -- a tab switch re-runs
the geometry managers over every widget on the page, and forty labels
is forty of them.
"""

import collections
import functools
import json
import math
import time
from datetime import datetime, UTC
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

import chaos_estimate
import chaos_store
import checklist_manager
import excursions
import game_client
import item_amounts
import period_items
import schedules
import shop_stock
import weekly_reset
from capture.constants import OUTPUT_DIR
from game_data.constants import item_names

from ..base_tab import BaseTab
from ..utils.checkbox import make_checkbox
from ..utils.spinbox_clamp import CLAMP_ALERT
from ..utils.tab_header import HEADING_FONT, make_heading
from ..utils.tooltip import Tooltip
from ui.scaling import WINDOW_H, WINDOW_W, px
import itertools


# Each column's heading and its rows, left to right. Read off the
# game: the wording is the game's own where it has one, and `Shop`
# marks a shop tab rather than a currency.
#
# A row is `(key, label, widest)`. The KEY is what `_readings` answers
# to and is unique across the tab -- `Delegation Module` appears twice
# and `Nono's Shop` in two columns, so the words cannot serve, and a
# shop's heading carries its PERIOD for the same reason. `widest` is
# the longest reading that row can show, which is what the column
# reserves room for; `None` is a row that shows none.
#
# **A column's rows are its own.** `Arkhianon Supply` appears under
# three headings because it resets three ways -- a daily set of
# missions, a weekly set, and the pass itself -- and they are three
# different things to check rather than one row repeated.
#
# The three constants below come first because `_shop_products` builds
# part of that table and reads them.

# What a shop sub-row's key is built from: the prefix, then the product
# id. The id has to be recoverable from the key, since that is what
# `_readings` looks the product up by. A shop's own heading row takes
# the second prefix, so the two cannot collide.
#
# A row standing for SEVERAL products carries all of their ids, joined
# -- see `shop_display_rows`. The separator is a character no product
# id uses, so splitting a key always gives back what built it.
SHOP_KEY_PREFIX = "shop:"
SHOP_HEAD_PREFIX = "shophead:"
SHOP_KEY_JOIN = "+"

# What a shop heading's own reading answers to. A shop is on the tab
# under as many PERIODS as it sells caps for -- Nono's is both a weekly
# and a monthly shelf -- so the period is part of the heading's key,
# and without it one shop's two rows would read each other's totals.
SHOP_TOTAL_PREFIX = "shoptotal:"

# The widest a shop heading's total can render, PER SHOP. The reserve
# is what the heading's second tab stop sits at, so one figure too few
# pushes a long total out of alignment and one too many leaves the
# whole column that much wider than its content -- and the column with
# only shops in it is as wide as this and nothing else.
#
# Sized from the shop's own catalogue, which does not move within a
# period, so the reserve stays STATIC: a total gaining a digit as the
# shelves empty cannot outrun a block that is rebuilt only when the
# row SET changes. Six figures where a shop can present them (the
# Galactic Disaster's runs past 700,000), four where it cannot.
SHOP_TOTAL_FALLBACK = "999999/999999"
SHOP_TOTAL_MIN_DIGITS = 4

# Heading key -> its reserve, filled as the rows are built and read
# when they are laid out. The two happen in different scopes and the
# row tuple is three fields wide everywhere it is consumed.
SHOP_TOTAL_RESERVE = {}

# Column title -> rows the column is measured by and does not draw,
# filled by `columns_for` the same way. **A shut seasonal shop keeps its
# shelves' width**: the column would otherwise shrink to the one line
# standing in for them, every gap between the five columns grow to
# match, and the whole tab shift at each season's end and back when
# the next shop opens.
COLUMN_RESERVE = {}


def shop_total_widest(shop, period, raw, season=None):
    """The widest `held/bill` one shop's heading can render."""
    bill = 0
    for _product_id, define in shop_products(shop, period, raw, season):
        cap, price = define.get("limit_count"), define.get("price_count")
        if _is_count(cap) and _is_count(price):
            bill += cap * price
    digits = max(len(str(bill)), SHOP_TOTAL_MIN_DIGITS)
    return "%s/%s" % ("9" * digits, "9" * digits)

# What a shop heading's hover is tagged with, plus its key. Covers the
# shop's NAME and its total and nothing else on the line -- the Sortie
# shop's heading also carries a countdown, which the rates say nothing
# about.
SHOP_TIP_PREFIX = "shoptip:"

# How long each shop period runs and what to call one, as
# `(the word, days)`. The LENGTH is read off the wire where the wire
# states it -- `month_start`/`month_end` bound a month, and the Sortie
# season is a schedule of its own -- so these are the fallback for a
# snapshot carrying neither, and the word is what the tip says.
SHOP_PERIODS = {"weekly": ("week", 7), "monthly": ("month", 30),
                "account": ("season", 21)}

# **Both lines answer in the shop's own period** -- what a rotation is
# worth -- and differ only in how far back the daily rate behind them
# was measured. That is the whole point of showing two: the same
# question asked of recent play and of the long run, so a gap between
# them says something happened rather than being arithmetic.
#
# How many of the shop's own periods the SHORT one rolls over. One is
# a single observation rather than an average -- a week's income swings
# with what content ran that week -- so this trades that noise for lag.
SHOP_RATE_ROLL = 4

# And how far back the LONG one reaches, in days. Capped at the
# ledger's own span: an account younger than that is measured over its
# whole life, which is what makes this an answer on the first capture
# rather than in a year's time.
SHOP_RATE_YEAR = 365

# The least a ledger may span before a rate off it is shown at all.
# A WEEK, which is the shortest cycle the game runs on: under that,
# what the window holds is which content happened to fall in it.
#
# The currencies the wire keeps a lifetime total for clear this on the
# first capture, their ledger reaching back to the account's creation.
# The two that are ordinary items have to earn it a day at a time.
SHOP_RATE_FLOOR = 7

# What each line says. `%s` is the shop's period -- `week`, `month`,
# `season` -- so a monthly shop does not claim a weekly rate. Both
# lines answer in that same unit and name only which window they came
# from, not how many days that was.
#
# **A `recent` line can be measured over fewer days than it asked
# for**, where the ledger does not reach back that far, and says
# nothing about it. What stops that reading as a four-week figure on a
# ledger three days old is `SHOP_RATE_FLOOR`, plus the rule that two
# windows landing on the same days print once.
RATE_RECENT_LABEL = "Average per %s, recent:"
RATE_LONG_LABEL = "Average per %s, long run:"

# **The seasonal shop answers a different question**, and has to: its
# currency is wiped at the end of every season, so an average off the
# ledger spans several wipes and last season's says nothing about this
# one. What a player wants to know is whether the season pays for the
# shelf, so the line is a WHOLE SEASON's income, at the runs a day that
# `chaos_runs_per_day` in settings.json names.
#
# **One line.** A second at another rate of play read as a range the
# numbers could not support: every term but the runs is fixed, so the
# two moved together and said nothing the one does not.
SEASON_ESTIMATE_LABEL = "%s lvl 8+ Chaos %s/day, all rewards (apx.):"


def season_estimate_label(runs_a_day):
    """The estimate's label at a rate of play: `1 ... run/day`, `2 ...
    runs/day`."""
    return SEASON_ESTIMATE_LABEL % (runs_a_day,
                                    "run" if runs_a_day == 1 else "runs")

# And what the season has actually paid out so far, which is the line
# the estimate is there to be read against. Held plus every one of it
# ever spent -- and for THIS shop that really is the season's own
# total, the currency and the products both being per season.
SEASON_EARNED_LABEL = "You have earned this Season:"

# What one Galactic Disaster season pays out in its own currency,
# claiming everything: the weekly content, and every achievement the
# season offers.
#
# **The wire cannot supply this.** Every achievement payload the login
# sends -- `disaster_achievement_entities`, `achievements`,
# `mission_accumulate` and the rest -- carries an id, a score and a
# claim time, and no reward; the season's currency appears nowhere
# else on the wire but in payouts already made and in the shop's own
# prices. **The game client lists every reward**, and
# `python docs/client_tables.py --season <season>` prints each term
# below off it. The client lists a part's story and achievements with
# the patch that opens the part, so a season's entry is re-read after
# each of its patches.
#
# **The weekly Chaos progress is what its five score tiers pay**, 1,000
# each. The week's top score, 8,000, is in points and pays nothing
# itself.
#
# **Keyed by SEASON, so a table left behind says nothing rather than
# something wrong.** A season this does not name gets no estimate,
# which is the truth about it: the counts are per season and reusing
# one season's for the next would present a guess as a reading.
SEASON_ESTIMATE = {
    "disaster_s04": {
        # How many days of the season pay a Chaos run, where the wire
        # cannot date its parts -- see `_season_parts`. What a run pays
        # is `chaos_estimate`'s.
        #
        # **Not the length of the season's SCHEDULE.** `DISASTER_SEASON`
        # opens three weeks before the event does, and neither the shop
        # nor the currency exists in that preseason -- so the window on
        # the wire runs 84 days where the content runs 63. Season 3's
        # ran 70: the parts are three rotations long and one of them
        # was four.
        "days": 63,
        # Everything that does not depend on how often it is played.
        "fixed": (
            9 * 5 * 1000,                           # Chaos weekly progress
            (4 + 4) * 4000,                         # Great Rift weekly
            (10 + 10) * 500,                        # Great Rift records, both halves
            12 * 100 + 200 + 300 + 400 + 30 * 200,  # Mission Records
            9 * 100 + 52 * 200 + 2 * 2000,          # Chaos Investigation
            4 * 500 + 4 * 1000 + 2 * 2000,          # Battle Report
            4 * 3 * (200 + 6 * 100 + 3 * 50),       # Annihilation Reward
            11 * 1000,                              # Seasonal Chaos first clear
            (30 + 18) * 300,                        # Story nodes and star tiers
        ),
    },
    # The terms between the markers are written by `docs/client_tables.py
    # --ship` off the client (`season_lines`); the weeks and `days` are
    # hand-counted.
    "disaster_s05": {
        "days": 63,
        "fixed": (
            9 * 5 * 1000,                           # Chaos weekly progress
            (4 + 4) * 4000,                         # Great Rift weekly
            # client-season block start disaster_s05
            9400,                                   # Great Rift records
            10400,                                  # Mission Records
            18700,                                  # Chaos Investigation
            13300,                                  # Battle Report
            11550,                                  # Annihilation Reward
            11000,                                  # Seasonal Chaos first clear
            14400,                                  # Story
            # client-season block end disaster_s05
        ),
    },
}


def season_estimate(season, raw=None, now=None,
                    runs_a_day=chaos_estimate.DEFAULT_RUNS_PER_DAY,
                    runs=None):
    """What a season pays at `runs_a_day` Chaos runs a day, or None.

    None for a season `SEASON_ESTIMATE` does not name, which is a
    reading: nothing has been counted for it yet. The Chaos share is
    `chaos_estimate.season_chaos`, over the recorded `runs`.
    """
    terms = SEASON_ESTIMATE.get(season)
    if not terms:
        return None
    starts, part_days = _season_parts(season, terms, raw, now)
    chaos = chaos_estimate.season_chaos(season, runs, part_days, runs_a_day,
                                        starts)
    if chaos is None:
        return None
    return round(sum(terms["fixed"]) + chaos)


def _season_parts(season, terms, raw, now):
    """(when each of the season's parts opened, the days each runs).

    Off the wire where it dates them, the way the shop's pages are: a
    part runs from one page's opening to the next, and the last to the
    season's end. Otherwise no dates, and the written `days` shared
    evenly among the parts the shipped figures know.
    """
    if raw and now is not None:
        name, window = schedules.live(
            shop_stock.season_group_of(SEASONAL_SHOP_CATEGORY), raw, now)
        starts = _page_openings(raw, name, window) if name == season else None
        end = window.get("end_time") if isinstance(window, dict) else None
        if starts and _is_count(end) and end > starts[-1]:
            edges = list(starts) + [end]
            return list(starts), [round((later - earlier) / 86400.0)
                                  for earlier, later in itertools.pairwise(edges)]
    parts = chaos_estimate.parts_shipped(season) or 1
    return None, [terms["days"] / parts] * parts

# And what a full period of the shop costs, which is the figure those
# two are worth comparing against.
#
# **The whole cap, not what is left of it.** The heading's own reading
# already says what finishing THIS period costs; this one says what the
# period costs from empty, so it does not move as the shelves are
# bought out and can be read against a rate.
FULL_COST_LABEL = "Full cost of selected items:"

# What a rate reads as with a value and a name beside it.
RATE_VALUE = "%s %s"

# A compact `tk.Checkbutton` costs its indicator and the gap Tk puts
# between that and its words; the column reserves it so a checkbox
# row's words stop where a plain row's do. `_checkbox_overhead` measures
# it off a probe: the indicator grows with the display scale and the
# gap with the face.
#
# **To where the words START, not the widget's whole width**, which is
# this much more at 100% -- trailing padding past the end of the text,
# read off the screen. Taking the whole width pushes the reading column
# that far right of where the words need it.
CHECKBOX_TRAIL = 2

# What a value says about the row it sits on. GREEN is nothing left to
# do, RED is something left, and a row whose source a snapshot cannot
# answer for is neither.
DONE, TODO, UNKNOWN = "done", "todo", None

# The same two answers, drawn a little darker and a little stronger,
# for a SHOP HEADING's total. It answers for every product beneath it
# rather than for a row of its own, and the shade is what keeps the
# two apart without a second colour to learn.
#
# Mapped at drawing time rather than carried in the reading: a total
# says DONE or TODO like anything else on the tab, and only the ink
# differs.
HEAD_STATE_TAGS = {DONE: "headdone", TODO: "headtodo"}

# A reading that CANNOT SAY whether its work is finished, because its
# denominator is only what the game has handed out so far. It draws red
# like any other unfinished row -- until it has stood at its own
# ceiling long enough to be evidence, and then orange.
#
# **The row still is not green.** Orange says "this looks finished and
# nothing here can prove it", which is a third answer and the honest
# one for an event whose true total the wire never states.
FLOOR = "floor"
STALE_FLOOR = "floor_stale"

# An event the client does not hold, every reward claimed that its
# family's instalments in the client agree it holds, with no final
# reward among them (`family_total`, `family_final`). Orange at once,
# where a floor waits two days for it: two instalments saying the same
# total is better evidence than a row standing still. **Still not
# green, and still asking `Finished?`**: other instalments are
# speaking for this one, and the person who can see the game settles
# it. A step track never reads this way -- its `reward_step` reaches
# the top of its ladder under either reading of the field
# (`_client_steps`).
LIKELY_DONE = "likely_done"

# An event whose every mission row is claimed and whose FINAL reward --
# the one that unlocks after all the others -- is not. Red, because a
# reward is waiting; and it never settles orange, because waiting is
# not evidence of anything.
#
# **Known from the game client**, the wire saying nothing about a final
# reward until its claim. For an event the client does not hold it is
# known only from the family's past, so that row also asks `Finished?`,
# for the instalment that turns out not to have one. See
# `event_totals_onto` and `_mark_finished`.
FINAL_WAITING = "final_waiting"

# A seasonal shop row whose whole remainder sits on a page that has
# not opened yet: everything the shop is currently selling of it has
# been bought. Orange rather than green, because the row is not
# finished -- more of it arrives when the next page does -- and
# rather than red, because there is nothing to do about it today.
# See `shop_pages_open`.
LOCKED_PAGES = "locked_pages"

# A FORCED DAILY event's day is finished -- today's doubled runs taken.
# Orange rather than green, and not because anything is unproven: the
# rewards refresh tomorrow and today's are gone, so claiming them all
# does not finish the event and a green row would read as one less
# thing to think about for the rest of its run.
# See `EVENT_CATEGORIES`.
CYCLE_DONE = "cycle_done"

# A weekly currency held, with room under its cap for the coming
# Sunday grant. Orange rather than red: it is still there to spend,
# but holding it costs nothing yet. Above that line the grant would
# overflow the cap, and the row is red. See `_spend_state`.
GRANT_FITS = "grant_fits"

# The Great Rift's weekly score at its threshold with the week's reward
# not yet claimed. Orange: the score is done, the claim is not.
REWARD_UNCLAIMED = "reward_unclaimed"

# What an EVENT row must read on every segment before it sorts to
# the bottom of the Events block. See `_event_settled`.
EVENT_SETTLED_STATES = frozenset({DONE, CYCLE_DONE})

# How long a floor must stand at its ceiling before it goes orange, and
# what it takes to reset that. Two days: an event that hands out more
# does so daily, so a tally unmoved across two of them has either
# finished or stopped.
FLOOR_SETTLES_AFTER = 48 * 3600

# A countdown's last day. Every countdown on the tab that is red then
# takes `red_last`, a shade deeper: a heading is red for the last
# quarter of its period, which is days, and the last of them has to
# stand out of the rest.
LAST_DAY_HOURS = 24

# A countdown's own colours, by how long is left. Nothing to do with
# whether the row's work is done -- a finished content still runs out.
# (hours under which it applies, the state). Read top down.
SOON, WARN, LATER = "soon", "warn", "later"
COUNTDOWN_STATES = ((LAST_DAY_HOURS, SOON), (72, WARN), (None, LATER))

# **SOON blinks**, as do the Delegation Module rows with a copy close
# to expiring (`MODULE_WINDOWS`): both are something that is gone if
# left. Two exceptions hold still in `red_last`. The Daily heading is
# ALWAYS in its last day, so blinking there would say nothing; and an
# event with nothing left to claim has nothing to hurry for, so its
# countdown takes SOON_SETTLED instead.
#
# The blink is a recolour of one tag per column, and of the period
# heading labels in their last day -- no row is redrawn. Its two inks:
# the last day's own red, and the dark red a clamped spinbox flashes.
#
# WARN_BLINK is the same blink in oranges, for a copy with a day more to
# run: gentler, the two inks nearer each other than the reds are.
SOON_SETTLED = "soon_settled"
BLINK_COLOURS = ("red_last", CLAMP_ALERT)
WARN_BLINK = "warn_blink"
WARN_BLINK_COLOURS = ("orange", "#b36200")
BLINKING = {SOON: BLINK_COLOURS, WARN_BLINK: WARN_BLINK_COLOURS}
# The states a deadline's own segment takes and no reading does: an
# event row all of whose segments take one has nothing read but when it
# ends. See `_mark_finished`.
DEADLINE_STATES = frozenset({SOON, WARN, LATER, SOON_SETTLED})
BLINK_MS = 1200
STILL_HEADINGS = frozenset({"Daily"})

# What a countdown segment says after its time, `9d left`: the word the
# period headings use beside their own (`HEADING_LEFT`). And what one
# says once its time has run out.
COUNTDOWN_LEFT = " left"
COUNTDOWN_OVER = "Over"

# Two spaces between a row's value and its countdown, so the two read
# as separate answers rather than one sentence.
SEGMENT_GAP = "  "

# The widest a countdown can render, for the columns that reserve room
# for one. BUILT from the words it is made of rather than typed out, so
# a change to either cannot leave the reserve behind.
WIDEST_COUNTDOWN = "99d" + COUNTDOWN_LEFT


def countdown_words(seconds):
    """`9d left`, `23h left`, `44m left`, or `Over`; None with no time.

    Rounded DOWN, as `schedules.countdown` rounds: nothing is promised
    time it does not have."""
    if seconds is None:
        return None
    if seconds <= 0:
        return COUNTDOWN_OVER
    for size, unit in ((24 * 3600, "d"), (3600, "h")):
        if seconds >= size:
            return "%d%s%s" % (int(seconds // size), unit, COUNTDOWN_LEFT)
    return "%dm%s" % (max(1, int(seconds // 60)), COUNTDOWN_LEFT)


def is_countdown(words):
    """Whether a segment's words are a countdown (`countdown_words`)."""
    words = str(words)
    return words.endswith(COUNTDOWN_LEFT) or words == COUNTDOWN_OVER


def with_countdown(widest):
    """A reserve wide enough for `widest` and a countdown beside it."""
    return widest + SEGMENT_GAP + WIDEST_COUNTDOWN

# What an UNTRACKED shop product's reading is drawn in: the dim colour
# explanation text uses. Red and green say what is left to do, and a
# product the user is not tracking has nothing to say either way.
MUTED = "muted"

# A shop heading's own colour, so the shops can be told apart at a
# glance down a column of otherwise identical rows. Matched on the
# words, longest first, and the FIRST match wins -- `Traveler` is also
# a `Shop`, and it takes its own colour.
#
# (what the heading contains, the palette key). These colour the
# LABEL; a row's reading keeps the red/green that says what is left.
SHOP_LABEL_COLOURS = (
    ("Traveler", "yellow"),
    ("Nono's Shop", "blue_light"),
    ("Shop", "purple"),
)

# How long each column's own period runs, and what its heading counts
# down to. The Monthly one is None because a month is not a fixed
# length -- the wire's `month_start` and `month_end` bound it, and the
# quarters are quarters of THAT.
PERIOD_LENGTHS = {"Daily": 24 * 3600, "Weekly": 7 * 24 * 3600,
                  "Monthly": None}

# A heading countdown's colour, by how much of its period is left. The
# period splits into four equal parts: the first quarter spent is
# green, the last is red.
#
# (share of the period still to run, the state). Read top down.
HEADING_BANDS = ((0.75, "period_full"), (0.5, "period_most"),
                 (0.25, "period_some"), (0.0, "period_last"))

# What each band is drawn in, as a palette key. Most of the period
# still to run is green; the last quarter is red.
PERIOD_COLOURS = {"period_full": "green", "period_most": "yellow",
                  "period_some": "orange", "period_last": "red"}

# What a heading countdown says: `18h left`, `5d left`, as a row's.
HEADING_LEFT = COUNTDOWN_LEFT

# And what the Galactic Disaster's heading says under it in season, and
# what stands where the shop stood until the next one opens. Spelled
# out where the period columns above abbreviate, because this one
# counts a season rather than a reset and reads in the same words as
# the deadlines on the rows. It is the SHOP that is coming: the next
# season is already running its preseason by then.
#
# **The second is approximate and says so.** The game has only ever
# announced a season's dates with the previous one still running, so
# what the wire gives is a date that has moved by a day before now.
DISASTER_LEFT = "%s left"
DISASTER_NEXT = "Shop coming in ~%s"

# The key of the row those words go on. It carries no reading, so
# `_readings` never answers to it -- the words ARE the row.
NEXT_DISASTER_ROW = "next_disaster"

# The countdown's own face and where it sits against the heading. The
# subtext face, so it reads as a note on the heading rather than as
# part of it.
#
# **The drop seats it on the heading's own baseline**, and it is a
# BOTTOM pad under `anchor=S`, so it lifts: a 14pt box is taller than
# the subtext's and the difference is what has to come back. At 9pt
# that was three; a point larger it is none, and the lever is at its
# floor -- a pad cannot go negative, so a subtext that ever sat too
# LOW would need the heading padded instead.
HEADING_COUNTDOWN_FONT = ("Segoe UI", 10)
HEADING_COUNTDOWN_GAP = 6   # spacing: heading ↔ element -- heading, label ↔
HEADING_COUNTDOWN_DROP = 0  # spacing: heading ↔ element -- heading, label ↕


# Which `event_schedules` group dates each row, and so what its
# countdown counts down to. **The wire carries the real window for
# every one of them**, so no row's length is written down here.
COUNTDOWNS = {
    "basin": "HYPER_SPACE_SEASON",
    "matrix": "ZERO_REWARD_LIST",
    "offensive": "REMNANTS_BOSS_PENALTY",
    "supply_season": "SEASON_PASS",
    "shophead:shop_assault/none/account": "ASSAULT_SCHEDULE",
    # **The Galactic Disaster's shop carries none.** Its column
    # heading counts the same season down, two rows above it, and the
    # Sortie shop needs its own only because it sits among rows that
    # answer to other clocks.
}

# Shops whose products are kept PER SEASON, and where the live season
# comes from. Every season the account has played keeps its products in
# the table, so one screen offering one Tear of God reads as three.
SEASONAL_SHOP_CATEGORY = "shop_disaster"

# The window that bridges one Galactic Disaster season to the next.
# It opens when a season's content ends and closes when the next
# one's opens, which makes its END the one date on the wire for when
# the next shop appears -- nothing states that date by name.
DISASTER_TAIL_GROUP = "DISASTER_SEASON_END"

# How long the game leaves between one Galactic Disaster's content
# ending and the next one's shop opening. Three weeks at every
# handover the account has seen -- 2026-01-14 to 02-04, 04-08 to
# 04-29, 07-08 to 07-29 -- and the same three the next season spends
# in preseason.
#
# **Only a fallback.** The wire states the date once the next
# season's schedule arrives, which is what the tail window and the
# rotations give; this stands in for the hours after a season ends
# and before the login burst carries its successor, and is why the
# words it feeds say `~`.
DISASTER_HANDOVER = 21 * 24 * 3600

# How far a season's first Sortie rotation may open from the season
# itself and still be its preseason. The two open in the same
# maintenance; a first rotation weeks into the window is only the
# oldest one a snapshot still lists, and says nothing about the start.
PRESEASON_SAME_START = 24 * 3600

# What the Galactic Disaster's weekly rows read while no season's
# content is running: between seasons, and through a new season's
# preseason. There is no weekly Chaos and no Great Rift to do then, so
# neither red nor green would be true. See `disaster_off_season`.
DISASTER_NOT_OPEN = "Not open"

# When each Supply Store round of a Galactic Disaster season opens -- its
# shop pages, first to last. **The game client states it**: page `n`
# opens `unlock_disaster_shop_<n>` days after the season's schedule
# does (`disaster_constant_meta`: 21, 42 and 63), which is what the
# game's own `[2nd Supply] arrives after 20d.` counts down to
# (`_client_rounds`). The wire names no round.
#
# Where the client is not read, the season's first update notice
# ("1st Supply: 07/29/2026 after the maintenance") stands in, and a
# season it does not name has its pages dated off the Sortie seasons,
# which opened with the rounds through season 5. Dates only, in UTC: a
# round opens when that day's maintenance ends, and every schedule
# starting that day starts then, so the hour is read off the wire
# (`_supply_rounds`). `limit_mismatches` says where a notice and the
# client part.
CLIENT_ROUND = "unlock_disaster_shop_%d"
SUPPLY_ROUNDS = {
    "disaster_s04": ("2026-07-29", "2026-08-19", "2026-09-09"),
}

# Shop products the tab does not list, by the id the wire gives them.
# The shop rows are built from `shop_res_data` whole, so this is the
# only way to leave one out -- untracking a product mutes it and keeps
# the row, which is a different thing.
#
# Each entry says what it is, since the id alone says nothing.
HIDDEN_PRODUCTS = {
    "card_factor_4",        # Prism Module - Nominate, item 5210000
}


def shop_head_key(shop, period):
    """The key of one shop's own heading row. See `SHOP_TOTAL_PREFIX`."""
    return SHOP_HEAD_PREFIX + "/".join(shop + (period,))


def shop_products(shop, period, raw, season=None):
    """[(product id, definition)] the tab lists for one shop and period.

    `shop_stock.products` minus the ones this tab does not show: the
    hidden ones, and every season but the live one where the shop
    keeps its shelves per season -- or `season`'s, where given.
    """
    prefix = ((season or _live_season(raw))
              if shop[0] == SEASONAL_SHOP_CATEGORY else None)
    if shop[0] == SEASONAL_SHOP_CATEGORY and not prefix:
        # Without a live season every season's products would show.
        return ()
    return tuple((product_id, define)
                 for product_id, define
                 in shop_stock.products(shop, period, raw, prefix)
                 if product_id not in HIDDEN_PRODUCTS)


# Shops whose screens are one shelf, so whose rows merge by the item
# they give. The Galactic Disaster's three pages sell the same
# material two or three times over, and a player asking how many are
# left means all of them.
#
# **The BILL never merges.** Two of the season's materials are priced
# 30 on two pages and 120 on a third, so one price times a summed cap
# understates what clearing the row costs. Everything that adds money
# up reads `shop_products`; only what draws rows reads the other.
MERGED_SHOPS = frozenset([SEASONAL_SHOP_CATEGORY])

# What tells two rows of ONE item apart, where a shop sells it at more
# than one price. Bare digits: the shop deals in a single currency and
# its heading names it, so a unit here would repeat what the block
# already says on every row that needs it.
PRICE_APART = " (%d)"

# What the settings file stores a SEASONAL product's tick under, its
# own id being renamed every season. Built from `_merged_as`, which is
# what the row is merged on, so the token names the offer rather than
# the season's spelling of it. See `ChecklistTab._tracking_id`.
SEASONAL_TRACKING = "disaster:%s:%s:%s"


def shop_shut_for_now(shop, period, raw, now):
    """Whether a shop has no shelves to show at all right now.

    Only a SEASONAL one ever does. Two ways: the season has ended,
    which is the state of it for as long as the game leaves between
    one and the next; and its preseason, three weeks in which the
    schedule is open and the shop is not.

    **The shelves survive the season on the wire**, and the standings
    keep naming it the live one, so nothing else here notices that it
    is over -- the block went on offering a bought-out catalogue and
    billing it in a currency the game had already wiped.
    """
    if shop[0] != SEASONAL_SHOP_CATEGORY:
        return False
    if disaster_off_season(raw, now):
        return True
    return shop_pages_open(shop, period, raw, now) == set()


def disaster_off_season(raw, now):
    """Whether no Galactic Disaster season content is running at `now`:
    no season live, or the live one still in its preseason. No weekly
    Chaos, no Great Rift and no seasonal shop then.

    The preseason is read two ways, either enough. The ended season's
    tail window (`DISASTER_TAIL_GROUP`) is still open: it runs from that
    season's end to the next one's shop opening. Or `now` falls in the
    live season's first Sortie rotation, as `shop_pages_open` and the
    capture's `_disaster_part` count it.

    **The page dates alone cannot tell.** The wire lists a Sortie
    rotation only once it has begun, so a preseason holds one rotation
    and dates no page, and an undated page reads as open. The weekly
    rows would read the ended season's records, stale from the first
    weekly reset and red.

    False on a snapshot carrying no season table: that says nothing
    about whether a season is running.
    """
    group = shop_stock.season_group_of(SEASONAL_SHOP_CATEGORY)
    if not schedules.groups(raw).get(group):
        return False
    _name, season = schedules.live(group, raw, now)
    if not isinstance(season, dict):
        return True
    _tail, tail = schedules.live(DISASTER_TAIL_GROUP, raw, now)
    if isinstance(tail, dict):
        return True
    ends = _preseason_end(raw, season)
    return ends is not None and now < ends


def disaster_subtext(raw, now):
    """`(what the Galactic Disaster heading says, the share of the
    season still to run, the seconds still to run)`, or
    `(None, None, None)` out of season.

    Only a live season has anything to count down. The wait for the
    next one is a ROW rather than a subtext -- see
    `next_disaster_words` -- because it is a sentence where this is a
    reading, and because it stands where the shop it replaces stood.
    """
    shop = (SEASONAL_SHOP_CATEGORY, shop_stock.ALL_SCREENS)
    _name, season = schedules.live(
        shop_stock.season_group_of(SEASONAL_SHOP_CATEGORY), raw, now)
    if not isinstance(season, dict) or shop_shut_for_now(
            shop, "account", raw, now):
        return None, None, None
    left = max(0, (season.get("end_time") or now) - now)
    span = (season.get("end_time") or now) - (season.get("start_time") or now)
    return DISASTER_LEFT % schedules.countdown(left), (
        left / float(span) if span > 0 else None), left


def next_disaster_words(raw, now):
    """What stands where the seasonal shop stood, or None.

    Neither source names the date the next season's shop opens: the
    tail window in `DISASTER_SEASON_END` ENDS on it, and where the
    next season's schedule is already running, its first page opens
    one Sortie rotation in. A date already past is the fallback having
    run out rather than a season about to start, and `over` is not a
    thing to promise.
    """
    name, season = schedules.live(
        shop_stock.season_group_of(SEASONAL_SHOP_CATEGORY), raw, now)
    opens = _next_disaster(raw, name, season, now)
    if opens is None or opens <= now:
        return None
    return DISASTER_NEXT % schedules.countdown(opens - now)


def _next_disaster(raw, name, season, now):
    """When the next Galactic Disaster's shop opens, or None."""
    _name, tail = schedules.live(DISASTER_TAIL_GROUP, raw, now)
    if isinstance(tail, dict) and _is_count(tail.get("end_time")):
        return tail["end_time"]
    # No tail window: the next season's own schedule may already be
    # running, and its first Supply round is when its shop opens.
    starts = _page_openings(raw, name, season)
    if starts:
        return starts[0]
    # In its preseason the schedule lists that one rotation and no page
    # date, and the shop opens as the rotation closes.
    ends = _preseason_end(raw, season)
    if ends is not None:
        return ends
    # And where the wire carries no future season at all -- the hours
    # after one ends -- the handover is what the last three were.
    _name, last = schedules.current(
        shop_stock.season_group_of(SEASONAL_SHOP_CATEGORY), raw, now)
    if isinstance(last, dict) and _is_count(last.get("end_time")):
        return last["end_time"] + DISASTER_HANDOVER
    return None


def _season_rotations(raw, season):
    """When each Sortie rotation inside `season` starts, oldest first.

    None where the snapshot cannot say -- no season running, or no
    rotation table to read. The FIRST is the season's preseason and
    each one after it opens a shop page; that is what dates the pages
    and what dates the next season's opening. See `shop_pages_open`.

    **The rotations not begun yet are projected**, the wire listing one
    only once it has: the next opens as the last listed one closes, as
    long after its end as that one opened after the one before it --
    the maintenance -- and each after it one rotation later, while it
    opens inside the season. A season of Sortie-length parts so has
    every page dated from the first.
    """
    if not isinstance(season, dict) or not season.get("start_time"):
        return None
    windows = sorted(
        (window for window in (schedules.groups(raw).get(
            shop_stock.ACCOUNT_SEASON_GROUP) or {}).values()
         if isinstance(window, dict) and _is_count(window.get("start_time"))
         and season["start_time"] <= window["start_time"]
         < season.get("end_time", 0)),
        key=lambda window: window["start_time"])
    starts = [window["start_time"] for window in windows]
    last = windows[-1] if windows else None
    ends = season.get("end_time")
    if last is None or not _is_count(last.get("end_time")) \
            or not _is_count(ends):
        return starts
    before = windows[-2].get("end_time") if len(windows) > 1 else None
    gap = max(0, last["start_time"] - before) if _is_count(before) else 0
    step = last["end_time"] - last["start_time"] + gap
    upcoming = last["end_time"] + gap
    while step > 0 and upcoming < ends:
        starts.append(upcoming)
        upcoming += step
    return starts


def _preseason_end(raw, season):
    """When `season`'s preseason -- its first Sortie rotation -- ends,
    or None where the snapshot cannot say: the second rotation's start,
    else the first one's own end, since the next opens as it closes.

    None too where the first rotation listed did not open with the
    season (`PRESEASON_SAME_START`): the older ones have dropped off the
    table, and the one left is not the preseason.
    """
    if not isinstance(season, dict) or not season.get("start_time"):
        return None
    windows = sorted(
        (window for window in (schedules.groups(raw).get(
            shop_stock.ACCOUNT_SEASON_GROUP) or {}).values()
         if isinstance(window, dict)
         and _is_count(window.get("start_time"))
         and season["start_time"] <= window["start_time"]
         < season.get("end_time", 0)),
        key=lambda window: window["start_time"])
    if (not windows or windows[0]["start_time"]
            >= season["start_time"] + PRESEASON_SAME_START):
        return None
    if len(windows) > 1:
        return windows[1]["start_time"]
    end = windows[0].get("end_time")
    return end if _is_count(end) else None


def _client_rounds(raw, name):
    """When each of season `name`'s Supply rounds opens by the game
    client's offsets (`CLIENT_ROUND`), counted from the season's own
    schedule opening, or None where the client states none or the
    snapshot holds no window for the season."""
    windows = schedules.groups(raw).get(
        shop_stock.season_group_of(SEASONAL_SHOP_CATEGORY)) or {}
    window = windows.get(name) if isinstance(windows, dict) else None
    start = window.get("start_time") if isinstance(window, dict) else None
    if not _is_count(start):
        return None
    out, page = [], 1
    while _limit("disaster_constants", CLIENT_ROUND % page) is not None:
        out.append(start + _limit("disaster_constants",
                                  CLIENT_ROUND % page) * 86400)
        page += 1
    return out or None


def _supply_rounds(raw, name):
    """When each of season `name`'s Supply rounds opens, from
    `SUPPLY_ROUNDS`, or None where the table does not name the season.

    A round's day is the notice's; its moment is the earliest schedule
    on the wire starting that day, which is the maintenance ending, and
    the day's start where the wire has none.
    """
    days = SUPPLY_ROUNDS.get(name)
    if not days:
        return None
    starts = sorted(window["start_time"]
                    for group in schedules.groups(raw).values()
                    for window in (group.values()
                                   if isinstance(group, dict) else ())
                    if isinstance(window, dict)
                    and _is_count(window.get("start_time")))
    out = []
    for day in days:
        midnight = int(datetime.strptime(day, "%Y-%m-%d").replace(
            tzinfo=UTC).timestamp())
        out.append(next((s for s in starts
                         if midnight <= s < midnight + 86400), midnight))
    return out


def _page_openings(raw, name, season):
    """When each of a season's shop pages opens, first to last, or None:
    the game client's offsets (`_client_rounds`), else the notice's
    Supply rounds where `SUPPLY_ROUNDS` has them, else the Sortie seasons
    after the preseason."""
    for rounds in (_client_rounds(raw, name), _supply_rounds(raw, name)):
        if rounds is not None:
            return rounds
    starts = _season_rotations(raw, season)
    return None if starts is None else starts[1:]


def shop_pages_open(shop, period, raw, now):
    """Which of a seasonal shop's pages are open, as a set, or None.

    None where the question does not arise -- a shop that is not kept
    per season, or a season whose pages nothing dates. Every page counts
    as open then, which is what the shop looked like before anything
    asked.

    **Nothing on the wire says a page is open.** No schedule names
    one, and `shop_res_data` sends all three from the season's first
    login. The game client does -- each page is a Supply round, opening
    a stated number of days after the season's schedule (`SUPPLY_ROUNDS`
    says where) -- and so do the update notices, whose dates
    `SUPPLY_ROUNDS` holds where they have been copied in.
    Past those, the pages are read off the SORTIE seasons falling
    inside the season: the first of them is the preseason -- a Galactic
    Disaster season's schedule opens three weeks before its content
    does, with no shop and no currency in between -- and each one after
    it opens the next page, the ones not begun yet projected from the
    live one (`_season_rotations`).

    The Sortie reading was checked against the purchase record, which
    stamps every buy: this account's first purchase on each page lands
    on a Sortie season's start (nine more inside ten minutes of the
    second page's, ten of the third's), which is somebody shopping the
    hour a page opened. **A season whose parts are not one Sortie
    season long is misdated by it** -- season three ran 28 days and
    then two of 21 -- which costs the colour of a row until its rounds
    are in the table.
    """
    if shop[0] != SEASONAL_SHOP_CATEGORY:
        return None
    name, season = schedules.live(
        shop_stock.season_group_of(shop[0]), raw, now)
    starts = _page_openings(raw, name, season)
    if starts is None:
        return None
    pages = sorted({define.get("link_shop_sub_category_id")
                    for _pid, define in shop_products(shop, period, raw)}
                   - {None})
    # A season with fewer dates than pages leaves the ones it cannot
    # date open.
    opens = dict(zip(pages, starts, strict=False))
    return {page for page in pages if opens.get(page, 0) <= now}


def shop_display_rows(shop, period, raw, season=None):
    """[(row key, ((product id, its definition), ...))] for one shop.

    One entry per row the tab draws: per product for most shops, per
    OFFER for a `MERGED_SHOPS` one -- see `_merged_as` for what makes
    two products one row and `_merged_order` for where the row goes.
    """
    rows = shop_products(shop, period, raw, season)
    if shop[0] not in MERGED_SHOPS:
        return tuple((SHOP_KEY_PREFIX + product_id, ((product_id, define),))
                     for product_id, define in rows)
    groups, pages = {}, {}
    for product_id, define in rows:
        offer = _merged_as(define)
        groups.setdefault(offer, []).append((product_id, define))
        pages.setdefault(define.get("link_shop_sub_category_id"),
                         []).append(offer)
    return tuple(
        (SHOP_KEY_PREFIX + SHOP_KEY_JOIN.join(
            pid for pid, _d in groups[offer]), tuple(groups[offer]))
        for offer in _merged_order(pages))


def _merged_as(define):
    """What makes two of a merging shop's products ONE row.

    The item, how many of it a purchase gives, and the PRICE. A screen
    offering five of something and a screen offering one are two rows
    in the game as well; so are two screens asking different money for
    the same thing, which is what the last of the Galactic Disaster's
    pages does with the two Advanced materials.
    """
    return (define.get("product_link_item_id"),
            define.get("product_count"), define.get("price_count"))


def _merged_order(pages):
    """The merged rows, in the order the shop's own pages imply.

    `pages` is {page: [what each of its rows is, in the shop's order]}.
    A shop's pages are near-copies of one another, so they are folded
    together rather than concatenated: every row a page shares stays
    where it was, and every row it ADDS goes immediately before
    whatever follows that row on ITS page. A new row then lands beside
    the rows it sits beside in the game, instead of at the top of the
    list or the foot of it.

    **A row one page skipped stays above the rows added below it.**
    Page two of the Galactic Disaster drops the Signal Amplification
    Anchor and adds the Striker manuals; anchoring each new row to its
    own SUCCESSOR is what leaves the Anchor where page one had it and
    puts the manuals under page one's, rather than sinking the one or
    lifting the other past it.
    """
    order = []
    for _page, sequence in sorted(pages.items()):
        for at, offer in enumerate(sequence):
            if offer in order:
                continue
            follows = [order.index(later) for later in sequence[at + 1:]
                       if later in order]
            order.insert(min(follows) if follows else len(order), offer)
    return order


def shop_currency(shop, period, raw):
    """The res_id one shop sells for, or None where it has no one.

    **The currency most of its products are priced in**, which is the
    one its screen shows at the top: the game client's
    `currency_1_link_item_id` for every shop the tab lists. A shop of
    one currency is the plain case; the Prism Module shop also sells a
    Lumina Lens for Prism Lens, a product of its own, and that one is
    left out of the heading's bill (`_add_shop_totals`), its row saying
    its price instead (`shop_prices_apart`).

    None where nothing is priced -- the seasonal supplies are free --
    or where two currencies price as many products each, leaving no
    one holding to compare against.
    """
    money = collections.Counter(
        define.get("price_link_item_id")
        for _pid, define in shop_products(shop, period, raw)
        if _is_count(define.get("price_link_item_id")))
    ranked = money.most_common(2)
    if not ranked or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
        return None
    return ranked[0][0]


def shop_prices_apart(shop, period, raw):
    """{row key: `<price> <currency>`} for each of one shop's rows priced
    in another currency than the shop's own (`shop_currency`): what the
    row's middle column says (`PRICE_APART_WORDS`). Empty for a shop of
    one currency, and for one with no currency to set them apart from."""
    currency = shop_currency(shop, period, raw)
    out = {}
    for key, group in shop_display_rows(shop, period, raw) \
            if currency is not None else ():
        define = group[0][1]
        money = define.get("price_link_item_id")
        price = define.get("price_count")
        if _is_count(money) and money != currency and _is_count(price):
            out[key] = PRICE_APART_WORDS % (price, item_name(money) or money)
    return out


def shop_period(period, raw, now, group=shop_stock.ACCOUNT_SEASON_GROUP):
    """`(what to call one of this shop's periods, how many days it is)`.

    Off the wire where the wire states it: a month is however long
    `month_start` to `month_end` runs, and an `account` shelf refreshes
    with a SEASON rather than on any calendar -- `group` says which,
    since the seasons the tab's shops keep are not one length. The
    written lengths stand in where a snapshot carries neither.
    """
    word, days = SHOP_PERIODS.get(period, (period, 0))
    if period == "monthly":
        start, end = (raw or {}).get("month_start"), (raw or {}).get("month_end")
        if _is_count(start) and _is_count(end) and end > start:
            days = round((end - start) / 86400.0)
    elif period == "account":
        _name, window = schedules.current(group, raw, now)
        if isinstance(window, dict):
            span = (window.get("end_time") or 0) - (window.get("start_time") or 0)
            if span > 0:
                days = round(span / 86400.0)
    return word, max(1, days)


def shop_rows(shop, period, raw, season=None):
    """The sub-rows for one shop's products in one period.

    `(key, label, widest)` per row, straight off the wire: the shop's
    own `sort` gives the order, `limit_count` the reserve, and the item
    the product gives its name. Nothing is hand-written -- a
    product the game adds appears the next time the login burst is
    captured.

    A merged row reserves for the SUM of its caps, which is what it
    counts down from. See `shop_display_rows`.
    """
    out = []
    display = shop_display_rows(shop, period, raw, season)
    twice = _sold_at_more_than_one_price(display)
    for key, group in display:
        define = group[0][1]
        limit = sum(one.get("limit_count") or 0 for _pid, one in group)
        label = product_label(define)
        if define.get("product_link_item_id") in twice:
            label += PRICE_APART % (define.get("price_count") or 0)
        out.append((key, label, "%d/%d" % (limit, limit)))
    return tuple(out)


def _sold_at_more_than_one_price(display):
    """The items a shop draws more than one row for.

    Only those rows need their price saying: everywhere else the
    item's own name is already what tells one row from another.
    """
    seen = {}
    for _key, group in display:
        item = group[0][1].get("product_link_item_id")
        seen[item] = seen.get(item, 0) + 1
    return {item for item, drawn in seen.items() if drawn > 1}


def _event_settled(raw, name, group, window, now):
    """Whether an event's row has nothing outstanding on it.

    Every segment its reader produces has to say so, and only the two
    states that mean "nothing to do" count: finished, and a Forced
    Daily whose day is taken.

    **A settled FLOOR does not.** Orange there means the row looks
    finished and nothing can prove it, so it belongs with the work
    rather than with the events that are over. An event nobody has
    mapped does not either: it shows a deadline and no reading, which
    is a question rather than an answer.
    """
    reader = EVENT_READERS.get(group)
    segments = list(reader(raw, name, window, now)) if reader else []
    return _segments_settled(raw, name, segments)


def _event_rank(raw, name, group, window, now):
    """Where an event's row sorts in the Events block: 0 with something
    outstanding, 1 done for the day (`CYCLE_DONE`, orange), 2 finished
    or answered `Finished?`. A day done comes back tomorrow, so it sits
    above the rows that will not."""
    reader = EVENT_READERS.get(group)
    segments = list(reader(raw, name, window, now)) if reader else []
    if not _segments_settled(raw, name, segments):
        return 0
    if str(name) in ((raw or {}).get(EVENT_FINISHED_FIELD) or ()):
        return 2
    return 1 if any(state is CYCLE_DONE for _words, state in segments) else 2


def _segments_settled(raw, name, segments):
    """`_event_settled`, over the segments its reader already gave."""
    # The user's own answer settles a row as surely as the game's:
    # see `EVENT_FINISHED_FIELD`. Checked first, because the reader
    # knows nothing about it.
    if str(name) in ((raw or {}).get(EVENT_FINISHED_FIELD) or ()):
        return True
    return bool(segments) and all(state in EVENT_SETTLED_STATES
                                  for _words, state in segments)


def event_rows(raw, now=None):
    """`(key, id, widest)` for every event running now.

    Read straight off `event_schedules`: an event the game adds turns
    up with no edit, and one that ends drops out.

    **Anything still owed comes first**, and within each half the order
    is by deadline, which is what a checklist is about. Same shape as
    an untracked shop product sinking to the bottom of its shop: the
    rows that need a decision are the ones at the top. Above them all,
    a payment event stalled short of its last tier (`_stalled`); among
    the rows with nothing owed, those done for the day come before the
    finished (`_event_rank`).

    A schedule that only opens part of another event in a gated group
    is no row of its own: see `GATED_GROUPS`.
    """
    now = time.time() if now is None else now
    found = []
    for group in EVENT_GROUPS:
        # EVERY instance, not one per group: three events overlapped
        # under `EVENT_SCHEDULE` in one capture.
        live = _live_in(group, raw, now)
        names = {name for name, _window in live}
        for name, window in live:
            if group in GATED_GROUPS and any(
                    name.startswith(other + "_") for other in names):
                continue
            found.append((not _stalled(raw, name, window, now),
                          _event_rank(raw, name, group, window, now),
                          window["end_time"], name))
    return tuple((EVENT_KEY_PREFIX + name, event_label(name),
                  with_countdown(EVENT_WIDEST))
                 for _stuck, _rank, _end, name in sorted(found))


def _live_in(group, raw, now):
    """[(id, window)] for every event of `group` running now: its
    schedules, or for `STORY_STARS_GROUP`, which has none, the chapters
    open (`_open_chapters`)."""
    if group == STORY_STARS_GROUP:
        return _open_chapters(raw, now)
    return list(schedules.all_live(group, raw, now))


def _open_chapters(raw, now):
    """[(chapter id, window)] for the story chapters with stars that
    have opened: the live Galactic Disaster season's, and a live Node
    List's.

    **A chapter has no schedule of its own**: it opens a set number of
    days into its owner's -- the season's, the Node List's -- and its
    star battles go with the owner, so the window is built from those
    two (`game_client.known_story_stars`). A chapter not open yet has
    no row, there being nothing to do on it.
    """
    live = {}
    out = []
    for chapter, (owner, group, days, _stars, _total) in sorted(
            game_client.known_story_stars().items()):
        if group not in live:
            live[group] = dict(schedules.all_live(group, raw, now))
        window = live[group].get(owner)
        if not isinstance(window, dict) or days is None:
            continue
        opens = window["start_time"] + days * 24 * 3600
        if opens <= now:
            out.append((chapter, {"start_time": opens,
                                  "end_time": window["end_time"]}))
    return out


def _stalled(raw, name, window, now):
    """Whether a payment event has gone `STALLS_AFTER` without a tier
    claimed, with tiers still to claim: since its last claim, or since
    it opened where none is claimed. Dated by the claims' own stamps,
    so a restart of the program does not restart the clock; a claim
    kept apart (`PAYMENT_CLAIM_FIELD`) is one of them."""
    event = game_client.known_payment_events().get(name)
    records = (raw or {}).get(PAYMENT_CLAIMS_FIELD)
    if event is None or not isinstance(records, dict):
        return False
    define, _item, tiers = event
    filed = records.get(define)
    stamps = [record.get("complete_time")
              for record in (filed.values() if isinstance(filed, dict)
                             else ()) if isinstance(record, dict)]
    latest = (raw or {}).get(PAYMENT_CLAIM_FIELD)
    if isinstance(latest, dict) and latest.get("define_id") == define:
        stamps.append(latest.get("complete_time"))
    stamps = [s for s in stamps if _is_count(s) and s]
    claimed = _filed_claims(raw, PAYMENT_CLAIMS_FIELD, define,
                            PAYMENT_CLAIM_FIELD) or set()
    if all(tier in claimed for tier, _tokens in tiers):
        return False
    since = max(stamps + [(window or {}).get("start_time") or 0])
    return _is_count(since) and since > 0 and now - since >= STALLS_AFTER


@functools.cache
def _event_key(name):
    """An event or mission id with the differences between the two
    normalised away. See `EVENT_NOISE_WORDS`.

    Cached: every event's rows are found by normalising every mission
    id the account holds, so one refresh asks for the same few hundred
    ids once per event."""
    parts = [part for part in str(name).split("_")
             if part not in EVENT_NOISE_WORDS]
    return "_".join(part.lstrip("0") or "0" if part.isdigit() else part
                    for part in parts)


def _under(mission, event):
    """Whether a normalised mission id belongs to a normalised event.

    On a SEGMENT boundary, so `event_daily_1` does not swallow
    `event_daily_12`'s missions -- the ids differ by a digit and
    a plain prefix test cannot tell them apart.
    """
    return mission == event or mission.startswith(event + "_")


def _stem(key):
    """A normalised event key without its own index.

    `event_devil_1` -> `event_devil`. Unchanged where the key does not
    end in a number, which is what stops a stem being taken off an id
    that never had one.
    """
    parts = key.split("_")
    return "_".join(parts[:-1]) if parts and parts[-1].isdigit() else key


def _event_window(raw, name):
    """An event's `{start_time, end_time}` off `event_schedules`, or {}."""
    for group in ((raw or {}).get("event_schedules") or {}).values():
        if isinstance(group, dict) and isinstance(group.get(name), dict):
            return group[name]
    return {}


def _event_roots(raw, name):
    """The normalised ids an event's mission rows and records sit under.

    Its own key, and for a family in `EVENT_ROW_FAMILIES` the mission
    instalment the event's window saw issued first: `event_nodelist_007`
    adds `event_node_30115`. An instalment's rows are all issued inside
    its window, so the FIRST of them is what places it -- later rows of
    the same instalment are issued days in and prove nothing about
    which schedule they came from.

    **Time is the only link, so it has to be exclusive.** An instalment
    first issued outside the window is some other schedule's, however
    much of it arrived later; and a schedule with no window takes
    nothing, rather than every instalment ever issued.
    """
    want = _event_key(name)
    family = EVENT_ROW_FAMILIES.get(_stem(want))
    if family is None:
        return [want]
    window = _event_window(raw, name)
    start, end = window.get("start_time"), window.get("end_time")
    if not (_is_count(start) and _is_count(end)):
        return [want]
    missions = (raw or {}).get(PASS_MISSION_FIELD)
    depth = family.count("_") + 2
    first = {}
    for res_id, row in (missions.items() if isinstance(missions, dict)
                        else ()):
        key = _event_key(res_id)
        if not _under(key, family) or not isinstance(row, dict):
            continue
        root = "_".join(key.split("_")[:depth])
        stamp = row.get("issued_time")
        if _is_count(stamp) and stamp:
            first[root] = min(first.get(root, stamp), stamp)
    return [want] + sorted(root for root, stamp in first.items()
                           if start <= stamp < end)


def _event_rows(raw, name):
    """The mission ids belonging to one event, as a sorted list.

    **An event's index does not always appear in its missions' ids.**
    Most families repeat it -- `event_summer_01` owns
    `event_summer_mission_01_*`, `event_bartender_01` owns
    `event_bartender_1_*` -- so a prefix match on the normalised key
    finds them. `event_devil_*` does not: its schedule is
    `event_schedule_devil_001` and its missions are
    `event_devil_<day>_<task>`, where that `01` is DAY one. Matching on
    the key alone took day one and silently dropped days two to seven,
    which is how a 21-reward event read `3/3` for a week.

    So where the key matches something, the STEM is tried as well --
    the key without its own index -- and the extra rows are taken
    unless some other event's key claims them. That exclusion is what
    keeps `event_schedule_policy_005` off `event_policy_4_*`: a past
    instalment shares the stem and is still in `event_schedules`.

    **The key must match first.** A stem on its own is far too greedy:
    `event_2` stems to `event` and would take every event mission the
    account holds, and `event_schedule_chaos_mission_5` stems to
    `event_chaos` and would take the Sortie's. Requiring one row under
    the full key rules both out, because neither has any.

    **A Node List shares no word with its missions at all**, and is
    paired by when its rows were issued instead -- see `_event_roots`.
    """
    missions = (raw or {}).get(PASS_MISSION_FIELD)
    missions = missions if isinstance(missions, dict) else {}
    want = _event_key(name)
    roots = _event_roots(raw, name)
    keyed = {res_id for res_id in missions
             if any(_under(_event_key(res_id), root) for root in roots)}
    if not keyed:
        return sorted(keyed)
    root = _stem(want)
    if root == want:
        return sorted(keyed)
    others = {_event_key(other)
              for group in ((raw or {}).get("event_schedules") or {}).values()
              if isinstance(group, dict) for other in group}
    others.discard(want)
    since = _first_issued(missions, keyed)
    for res_id in missions:
        if res_id in keyed:
            continue
        key = _event_key(res_id)
        if not _under(key, root):
            continue
        if any(_under(key, other) for other in others):
            continue
        # **A row issued before every row of the event's own is an
        # EARLIER instalment's**, whose schedule has gone while its
        # rows have not been purged yet: `event_arena_1_*` outlived
        # its schedule and the stem took all 23 into arena_2's count.
        # A later day of the same event is issued with or after the
        # first -- the devil's grid arrives as a batch on day one.
        stamp = (missions.get(res_id) or {}).get("issued_time")
        if since is not None and _is_count(stamp) and stamp and stamp < since:
            continue
        keyed.add(res_id)
    return sorted(keyed)


def _first_issued(missions, res_ids):
    """The earliest `issued_time` among `res_ids`, or None."""
    stamps = [(missions.get(res_id) or {}).get("issued_time")
              for res_id in res_ids]
    stamps = [stamp for stamp in stamps if _is_count(stamp) and stamp]
    return min(stamps) if stamps else None


def event_label(name):
    """What an event row is called: the game's own name for it.

    Read off the game client (`game_client.event_name`), since the wire
    names an event by its id alone. An event nothing names reads as its
    id without the common prefix: every id starts `event_`, so the word
    says nothing and costs a column's width.
    """
    found = game_client.event_name(name)
    if found:
        return found
    return name.removeprefix(EVENT_ID_PREFIX)


def cut_to_fit(font, name, room):
    """`name` as drawn in `font` within `room` pixels: whole where it
    fits, otherwise cut and marked with `CUT_MARK`.

    The cut falls before the name's last `NAME_TAIL`, keeping what
    follows it -- a trial's combatant, which is what tells two trials
    apart -- unless that alone takes half the room.
    """
    if font.measure(name) <= room:
        return name
    head, tail = name, ""
    if NAME_TAIL in name:
        before, after = name.rsplit(NAME_TAIL, 1)
        if font.measure(NAME_TAIL + after) * 2 <= room:
            head, tail = before, NAME_TAIL + after
    left = room - font.measure(CUT_MARK + tail)
    words = head
    while words and font.measure(words) > left:
        words = words[:-1]
    return words.rstrip(CUT_TRIM) + CUT_MARK + tail


def _event_attendance(raw, name, window, now):
    """[(words, state)] for a login-streak event's rewards taken.

    **A reward is waiting when `current_days` is ahead of
    `received_days`** -- days shown up for against days claimed. Not
    `last_dayid`, which looks like a claim stamp and is not: the
    record read `2/1/1348` and then `2/2/1348` across a claim, so the
    stamp moves on the LOGIN.

    **And never by more than one.** A claim advances the streak by
    exactly one -- `received_days_before` 6 to `received_days_after` 7
    -- and the record has never been caught more than one apart. So
    `current_days` says only whether a day is waiting: on the launch
    login event it says fifty-six against seven claimed, its rewards
    being finite and its day count not, and a row reading `7/56` would
    be a tally of nothing.

    **The total is the client's days** (`EVENT_CLIENT_FIELD`), and the
    row is red with a day to claim, ORANGE with today's claimed and
    days still to come -- the answer a Forced Daily's finished day
    gets -- and green once every day is claimed, or where the game has
    said the streak is over (`ATTENDANCE_OVER`).

    For a streak the client does not hold, the ceiling is one past what
    is claimed, floored at `ATTENDANCE_FLOOR` and marked unknown.
    """
    rows = (raw or {}).get(ATTENDANCE_FIELD)
    if not isinstance(rows, list) or not isinstance(window, dict):
        return []
    began = window.get("start_time")
    mine = [row for row in rows
            if isinstance(row, dict) and _is_count(row.get("start_time"))
            and _is_count(began) and row["start_time"] >= began]
    if not mine:
        return []
    row = min(mine, key=lambda r: r["start_time"])
    taken, shown = row.get(ATTENDANCE_TAKEN), row.get(ATTENDANCE_SHOWN)
    if not _is_count(taken):
        return []
    if row.get(ATTENDANCE_OVER):
        return [("%d/%d" % (taken, taken), DONE)]
    waiting = _is_count(shown) and shown > taken
    days = _client_total(raw, name)
    if days is not None and taken <= days[0]:
        return [("%d/%d" % (taken, days[0]),
                 DONE if taken >= days[0] else
                 TODO if waiting else CYCLE_DONE)]
    # **A total written down here beats the streak's own reading**,
    # while the record has not disproved it. See `WRITTEN_TOTALS`: the
    # launch event's seven are all it ever had, and counting its days
    # instead reports a reward waiting that cannot be claimed.
    written = written_total(name, taken)
    if written is not None:
        return [("%d/%d" % (taken, written),
                 DONE if taken >= written else TODO)]
    # **The length the family's streaks in the client agree on**, while
    # nothing claimed has gone past it: a family of login events that
    # all ran one length is a shape, where a guess at seven is only a
    # floor. Every day of it claimed reads `LIKELY_DONE`, other streaks
    # speaking for this one; the claim that ends a streak says so for
    # certain (`ATTENDANCE_OVER`).
    family = ((raw or {}).get(EVENT_TOTALS_FIELD) or {}).get(name)
    if _is_count(family) and taken <= family:
        return [("%s%d/%d" % (EXPECTED_VALUE, taken, family),
                 LIKELY_DONE if taken >= family else
                 TODO if waiting else CYCLE_DONE)]
    return [("%d/%d%s" % (taken,
                          max(taken + (1 if waiting else 0),
                              ATTENDANCE_FLOOR),
                          UNKNOWN_MORE),
             TODO if waiting else CYCLE_DONE)]


def _event_countdown(raw, name, window, now):
    """[(words, state)] for a countdown check-in's days claimed.

    **Its days claim themselves at login**, so the row is a tally that
    goes green rather than work to do: days claimed against the
    countdown's days, the client's (`EVENT_CLIENT_FIELD`), else one a
    day of its window, marked as worked out. Red with a day reached and
    not claimed, ORANGE with today's claimed and days still to come,
    green once every day is claimed -- which comes before the window
    closes, the last day's reward being the countdown's end.

    The record is the `ISSUED_LIMITS_FIELD` row on the countdown's own
    window; none such, no reading.
    """
    if not isinstance(window, dict):
        return []
    span = (window.get("start_time"), window.get("end_time"))
    rows = (raw or {}).get(ISSUED_LIMITS_FIELD)
    record = next((row for row in (rows.values() if isinstance(rows, dict)
                                   else ())
                   if isinstance(row, dict) and _is_count(span[0])
                   and (row.get("usable_time"), row.get("expire_time"))
                   == span), None)
    claimed = _day_offsets(record.get(COUNTDOWN_CLAIMED)) if record else None
    if claimed is None:
        return []
    reached = _day_offsets(record.get(COUNTDOWN_REACHED)) or claimed
    total = _client_total(raw, name)
    if total is not None:
        days, mark = total[0], ""
    elif _is_count(span[1]) and span[1] > span[0]:
        days, mark = round((span[1] - span[0]) / 86400.0), EXPECTED_VALUE
    else:
        return []
    taken = len(claimed)
    return [("%s%d/%d" % (mark, taken, days),
             DONE if taken >= days else
             TODO if len(reached) > taken else CYCLE_DONE)]


def _day_offsets(value):
    """A countdown record's day list -- a JSON list of day offsets, as
    the wire writes it -- as a set, or None where it is not one."""
    try:
        days = json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return None
    if not isinstance(days, list) or not all(_is_count(d) for d in days):
        return None
    return set(days)


def _overclock_cap(rows, name):
    """How many doubled runs one Overclock event's day holds, for an
    event the game client does not hold (`_event_overclock` reads its
    `limit_count` first).

    **The wire does not state the cap.** What it does state is the SET
    of caps the game uses: `overclock_entities` keeps every Overclock
    event the account has ever played, and a row's `count` is that
    event's own daily tally. Two shapes across thirteen events, six a
    day and two, and the current one is a two.

    So the cap is a shape that still fits what the event has taken: the
    smallest that fits once its own days rule the smaller out, else the
    last event's. A six-shape event's third run then reads `3/6`, where
    a written-down two would have clamped it to `2/2` and called the day
    finished with three runs still on offer.

    A shape counts only if it recurs. A row is left where its event
    ended mid-day, so a final `count` can be a part-day that was never
    the cap -- and a part-day is one account's accident where a shape
    is the game's, showing up across events. `OVERCLOCK_USES` is the
    floor for an account with no history at all.
    """
    seen = {}
    for key, row in rows.items():
        if key == name or not isinstance(row, dict):
            continue
        if _is_count(row.get("count")) and row["count"] > 0:
            seen[row["count"]] = seen.get(row["count"], 0) + 1
    return sorted(shape for shape, times in seen.items()
                  if times >= OVERCLOCK_SHAPE_SIGHTINGS)


def _overclock_days_before(row, window, now, used):
    """The fewest runs a day of this event must hold, going by the days
    before today: its lifetime tally less today's, spread over the
    days it has been open. 0 where it has no earlier day.

    A tally above two a day on average proves the six-shape before a
    run is taken today -- a day can hold no more than its cap.
    """
    if not isinstance(row, dict) or not _is_count(row.get("total_count")):
        return 0
    opened = (window or {}).get("start_time")
    if not _is_count(opened):
        return 0
    days = math.ceil((weekly_reset.last_daily_reset(now) - opened)
                     / weekly_reset.DAY)
    if days <= 0:
        return 0
    return math.ceil(max(row["total_count"] - used, 0) / days)


def _latest_overclock_shape(rows, name, shapes):
    """The shape the most recently played ended event ran at, or None.

    Its last `count` is read through the recurring shapes, so a final
    day the event ended part-way through still names the shape it was
    part of.
    """
    ended = [row for key, row in rows.items()
             if key != name and isinstance(row, dict)
             and _is_count(row.get("count")) and row["count"] > 0]
    if not ended:
        return None
    last = max(ended, key=lambda row: (row.get("reset_time") or 0,
                                       str(row.get("res_id") or "")))
    return next((shape for shape in shapes if shape >= last["count"]),
                None)


def _event_overclock(raw, name, window, now):
    """[(words, state)] for an Overclock event's doubled runs TAKEN.

    **Taken, not left**, because every other row on the tab counts what
    is done out of what there is -- and a row that counted the other
    way read `2/2` on a day nothing had been used, which is exactly
    what a finished row looks like everywhere else.

    FORCED DAILY, so a finished day is orange rather than green: the
    two come back tomorrow and today's are gone. **Its cap is the game
    client's** (`event_overclock`'s `limit_count`); where the client
    does not hold the event, the event being GENERIC answers it from
    the shapes the game has used before. See `EVENT_CATEGORIES`.

    **On the LAST day it goes green.** Orange says the row will be
    back tomorrow, and on the final day there is no tomorrow -- taking
    the day's runs finishes the event outright, which is what green is
    for. The event's own window says which day that is.
    """
    rows = (raw or {}).get(OVERCLOCK_FIELD)
    rows = rows if isinstance(rows, dict) else {}
    row = rows.get(name)
    used = 0
    if isinstance(row, dict) and _is_count(row.get("count")):
        touched = row.get("reset_time")
        # Daily, and reset lazily: a count stamped before today's
        # reset is yesterday's and today has taken none.
        if not (_is_count(touched)
                and touched < weekly_reset.last_daily_reset(now)):
            used = max(row["count"], 0)
    stated = _limit("overclocks", name)
    if stated is not None:
        cap = max(stated, used)
    else:
        shapes = _overclock_cap(rows, name)
        needed = max(used, _overclock_days_before(row, window, now, used))
        cap = next((shape for shape in shapes if shape >= needed),
                   max(OVERCLOCK_USES, needed))
        # Where nothing on the live event's own record settles the
        # shape, it reads as the last event's: a day that opens on
        # `0/2` would otherwise stay a two until a third run proves
        # the six.
        latest = _latest_overclock_shape(rows, name, shapes)
        if latest is not None and latest >= needed:
            cap = latest
    if used < cap:
        return [("%d/%d" % (used, cap), TODO)]
    return [("%d/%d" % (used, cap),
             DONE if _last_cycle(window, now) else CYCLE_DONE)]


def _last_cycle(window, now):
    """Whether the event ends before its rewards would come back.

    A Forced Daily event's rewards refresh at the daily reset, so the
    day that reaches the event's end is its last -- nothing comes back
    after it and a full row is genuinely finished.

    Unknown where the window is missing, and the answer is then NO: a
    row that goes green a day early costs the user the last day's
    rewards, where one that stays orange costs nothing.
    """
    ends = (window or {}).get("end_time")
    if not _is_count(ends):
        return False
    return ends <= weekly_reset.last_daily_reset(now) + weekly_reset.DAY


def _trial_banners(raw, window):
    """The combatant ids whose banner runs on exactly this window.

    **A trial event and a banner are the same period.** Every one of
    the eight in a capture matched a `gacha_pickup_combatant_*` window
    to the second, which is what pairs the two without either naming
    the other -- and where two banners share a window they share the
    trial event, which is then twice the size.
    """
    if not isinstance(window, dict):
        return []
    span = (window.get("start_time"), window.get("end_time"))
    out = []
    for name, banner in schedules.groups(raw).get(BANNER_GROUP, {}).items():
        if not isinstance(banner, dict) or not name.startswith(BANNER_PREFIX):
            continue
        if (banner.get("start_time"), banner.get("end_time")) == span:
            out.append(name[len(BANNER_PREFIX):].split("_")[0])
    return out


def _trial_count(raw, window):
    """How many trials a Combatant Trial event offers."""
    return TRIAL_PER_BANNER * max(1, len(_trial_banners(raw, window)))


def _trial_claims(raw, name, window, now):
    """How many of a live trial event's rewards have been taken.

    **Derived, where nothing states it.** Which three slots an event
    offers is in the client's own data and on no message but the claim
    -- so the count comes from the stamps instead: a slot claimed
    inside this event's window was claimed for this event.

    Two events overlap for the last week of each, and a claim then
    falls inside both windows. What separates them is that each event's
    window names a banner, and a slot named for the OTHER event's
    banner combatant is that event's; the rest is capped at this
    event's own size so an overlap cannot read as more than a full one.
    """
    mine = {TRIAL_SLOT_PREFIX + c for c in _trial_banners(raw, window)}
    others = set()
    for other, window_of in schedules.all_live(TRIAL_GROUP, raw, now):
        if other != name:
            others |= {TRIAL_SLOT_PREFIX + c
                       for c in _trial_banners(raw, window_of)}
    began, ends = window.get("start_time"), window.get("end_time")
    claimed = 0
    for row in (raw or {}).get(TRIAL_FIELD) or []:
        if not isinstance(row, dict):
            continue
        slot = row.get("event_combatant_trial_slot_id")
        when = row.get("complete_time")
        if not _is_count(when) or not (began <= when <= ends):
            continue
        if slot in others - mine:
            continue
        claimed += 1
    return claimed


def _event_trials(raw, name, window, now):
    """[(words, state)] for a Combatant Trial event's rewards claimed.

    Claimed THIS CYCLE. A slot's stamp is rewritten every time its
    trial comes round again, so a claim counts only where it falls
    inside this event's own window -- and an older window cannot be
    reconstructed at all, the stamps that were in it having moved on.

    **The game client's slot list comes first** (`game_client.trial_
    slots`): it names every slot, so it is the total as well -- three
    where one trial holds a banner's ★5 and its two ★4s, two and one
    where they are split. Then the slots a capture has seen claimed
    (`TRIAL_SLOTS_FIELD`), a floor under the banners' count. Without
    either the count is derived -- see `_trial_claims` -- which needs
    no history and is right except during the week two events overlap.
    """
    if not isinstance(window, dict) or not _is_count(window.get("start_time")):
        return []
    raw = raw or {}
    slots = game_client.known_trial_slots().get(name)
    most = len(slots) if slots else _trial_count(raw, window)
    if not slots:
        pairs = raw.get(TRIAL_SLOTS_FIELD)
        slots = pairs.get(name) if isinstance(pairs, dict) else None
        most = max(most, len(slots or ()))
    if slots:
        began, ends = window["start_time"], window.get("end_time")
        stamps = {row.get("event_combatant_trial_slot_id"):
                  row.get("complete_time")
                  for row in ((raw or {}).get(TRIAL_FIELD) or [])
                  if isinstance(row, dict)}
        claimed = sum(1 for slot in slots
                      if _is_count(stamps.get(slot))
                      and began <= stamps[slot] <= ends)
    else:
        claimed = min(_trial_claims(raw, name, window, now), most)
    return [("%d/%d" % (claimed, most), _done(claimed >= most))]


def _event_finished(raw, name):
    """Whether the game itself says this event is finished.

    **`event_mission_reward_entities` is the only place it does.** One
    row per event the account has a completion record for, and
    `event_achieve_state` is 1 once the event's own final reward --
    the one that unlocks after every other -- has been taken.
    `event_bartender_1`'s is the worked example.

    Everything else about an event is a count of what has been handed
    out, which is a floor and can never prove completion. This can,
    which is what takes `UNKNOWN_MORE` off the row and lets it
    go green.

    The record's id is the event's own rather than the schedule's, so
    it goes through `_event_key` like every other pairing here -- see
    `_event_records` for which records an event owns. Every one of them
    has to say finished.
    """
    records = _event_records(raw, name)
    return bool(records) and all(
        row.get(EVENT_DONE_FLAG) == EVENT_DONE_VALUE for row in records)


def _event_records(raw, name):
    """The completion records belonging to one event.

    A record sits at one of the event's roots or UNDER it: most Node
    Lists keep theirs on the achievement page, so
    `event_node_30115_achievement` is `event_nodelist_007`'s. On a
    segment boundary, like every pairing here.
    """
    rows = (raw or {}).get(EVENT_DONE_FIELD)
    roots = _event_roots(raw, name)
    return [row for row in (rows if isinstance(rows, list) else ())
            if isinstance(row, dict) and any(
                _under(_event_key(row.get("res_id")), root)
                for root in roots)]


def _step_records(raw, name):
    """An event's STEP-TRACK records: those with steps on them.

    **A step-track event has one mission row and a ladder of rewards on
    it.** The row accumulates a score and is never itself claimed --
    `event_love_04_01` stood at 2190 with no `complete_time` long after
    its event ended -- and the rewards are thresholds on that score,
    counted on the completion record instead. So the row in hand says
    nothing about rewards and the record says everything the wire does.
    See `STEP_FIELD`.
    """
    return [row for row in _event_records(raw, name)
            if _is_count(row.get(STEP_FIELD)) and row[STEP_FIELD] > 0]


def _final_reward(raw, name):
    """(does the event pay a final reward, has it been taken).

    Taken where the game has said so -- its record flagged and not a
    step track, which flags on its own ladder. Known to exist beyond
    that from the game client, or for an event it does not hold from
    the family's past: see `event_totals_onto`, which writes
    `EVENT_FINALS_FIELD`.
    """
    records = _event_records(raw, name)
    taken = bool(records) and all(
        row.get(EVENT_DONE_FLAG) == EVENT_DONE_VALUE
        and not row.get(STEP_FIELD) for row in records)
    known = name in ((raw or {}).get(EVENT_FINALS_FIELD) or ())
    return taken or known, taken


def _event_missions(raw, name, _window, _now):
    """[(words, state)] for an event scored by its own missions, by its
    story chapter's episodes where it is one (`_story_progress`), by
    its tiers where it is a payment event (`_payment_progress`), by its
    gifts where it hands them out at once (`_gift_progress`), or by its
    pulls where it gives free Rescues (`_free_pull_progress`)."""
    return (_payment_progress(raw, name) or _gift_progress(raw, name)
            or _free_pull_progress(raw, name) or _story_progress(raw, name)
            or _event_progress(raw, name))


def _filed_claims(raw, field, define, single=None):
    """The ids claimed under one define in a table filed `{define id:
    {reward id: record}}`, a record claimed where it has a
    `complete_time`; None where the snapshot holds no such table.

    `single` names where a snapshot written before the capture folded
    a claim in kept the session's latest claim alone, one record naming
    its define and reward."""
    records = (raw or {}).get(field)
    if not isinstance(records, dict):
        return None
    filed = records.get(define)
    claimed = {reward for reward, record in (filed.items() if isinstance(
        filed, dict) else ()) if isinstance(record, dict)
        and record.get("complete_time")}
    latest = (raw or {}).get(single) if single else None
    if (isinstance(latest, dict) and latest.get("define_id") == define
            and latest.get("complete_time")):
        claimed.add(latest.get("reward_id"))
    return claimed


def _gift_progress(raw, name):
    """[(words, state)] for a page of gifts handed out at once, or []
    for any other event or where the snapshot holds no record of them.

    **Gifts claimed against the client's gifts**
    (`game_client.known_login_rewards`): the Nightmare Carnival's three,
    all claimable from the first day, so the row is red until every one
    is claimed and then green."""
    page = game_client.known_login_rewards().get(name)
    if page is None:
        return []
    define, rewards = page
    claimed = _filed_claims(raw, GIFT_CLAIMS_FIELD, define, GIFT_CLAIM_FIELD)
    if claimed is None:
        return []
    taken = sum(1 for reward in rewards if reward in claimed)
    return [("%d/%d" % (taken, len(rewards)), _done(taken >= len(rewards)))]


def _free_pull_progress(raw, name):
    """[(words, state)] for a free-Rescue event, or [] for any other or
    where the snapshot holds no record of its pulls.

    **Pulls taken against every pull it issues**, the client's pulls a
    day times its days (`game_client.known_free_gachas`). The record
    counts the pulls issued so far and the pulls taken, which the
    banner shows as `taken/issued`: red with pulls issued and not
    taken, ORANGE with every issued pull taken and days still to come,
    a finished day's answer, and green once every pull is taken."""
    event = game_client.known_free_gachas().get(name)
    rows = (raw or {}).get(FREE_PULLS_FIELD)
    if event is None or not isinstance(rows, list):
        return []
    row_id, pulls = event
    row = next((r for r in rows if isinstance(r, dict)
                and r.get("res_id") == row_id), None)
    taken = row.get(FREE_PULLS_TAKEN) if row else 0
    issued = row.get(FREE_PULLS_ISSUED) if row else 0
    if not (_is_count(taken) and _is_count(issued)):
        return []
    return [("%d/%d" % (taken, pulls),
             DONE if taken >= pulls else
             TODO if issued > taken else CYCLE_DONE)]


def _event_trauma(raw, name, window, now):
    """[(words, state)] for a Trauma Code's event, or [] for a schedule
    the client does not list as one or where the snapshot holds no
    record of its claims.

    **Rewards claimed against the client's rewards**, plus its sticker,
    the final reward, where it pays one
    (`game_client.known_trauma_codes`). The claims are filed under the
    event's id, the sticker on the code's own row as its
    `event_achieve_state`. Red with a reward to take, ORANGE where every
    reward left is a battle not open yet -- the battles open a day
    apart, each behind a schedule of its own (`_gate_open`) -- red
    waiting on the sticker once every reward is claimed
    (`FINAL_WAITING`), and green with it taken.
    """
    code = game_client.known_trauma_codes().get(name)
    if code is None:
        return []
    event, code_id, rewards, final = code
    claimed = _filed_claims(raw, TRAUMA_CLAIMS_FIELD, event)
    if claimed is None:
        return []
    row = next((r for r in (raw or {}).get(TRAUMA_CODES_FIELD) or ()
                if isinstance(r, dict) and r.get("res_id") == code_id), None)
    sticker = int(bool(final and row
                       and row.get(EVENT_DONE_FLAG) == EVENT_DONE_VALUE))
    taken = sum(1 for reward, _gate in rewards if reward in claimed)
    words = "%d/%d" % (taken + sticker, len(rewards) + final)
    if taken >= len(rewards):
        return [(words, FINAL_WAITING if final and not sticker else DONE)]
    ready = any(reward not in claimed and _gate_open(raw, gate, now)
                for reward, gate in rewards)
    return [(words, TODO if ready else CYCLE_DONE)]


def _gate_open(raw, gate, now):
    """Whether the schedule a reward waits behind has opened: open
    where there is none, and where `event_schedules` does not date it,
    the honest answer for a reward nothing says is locked."""
    if gate is None:
        return True
    start = _event_window(raw, gate).get("start_time")
    return not _is_count(start) or start <= now


def _event_stars(raw, name, _window, _now):
    """[(words, state)] for a story chapter's stars: a Galactic
    Disaster season's or a Node List's.

    **Stars earned against the chapter's stars**, the client's top
    reward step, `STORY_STARS_FALLBACK` where it states none. Red until
    every reward is claimed, so `30/30` in red is rewards left to claim
    rather than battles left to play: the claimed figure is the stars
    the last reward claimed took, and only that says the chapter is
    done. The rewards are not the Node List's own `Clear all missions`
    ones, which its row counts.

    The stars earned are the battles' conditions met (the owner's in
    `STARS_EARNED_FIELDS`, and `STARS_MOVED_FIELD` for a clear in the
    session). A chapter the client lists no conditions for reads what
    is claimed, which is the most the wire can then say.
    """
    entry = game_client.known_story_stars().get(name)
    if entry is None:
        return []
    owner, group, _days, stars, total = entry
    total = total or STORY_STARS_FALLBACK
    claimed = max([row.get("count") for field in STARS_CLAIMED_FIELDS
                   for row in (raw or {}).get(field) or ()
                   if isinstance(row, dict) and row.get("res_id") == name
                   and _is_count(row.get("count"))] or [0])
    earned_field = STARS_EARNED_FIELDS.get(group)
    tables = (((raw or {}).get(earned_field) or {}).get(owner) or {},
              (raw or {}).get(STARS_MOVED_FIELD) or {})
    earned = sum(1 for star in stars if any(
        (table.get(star) or {}).get("score") for table in tables))
    return [("%d/%d" % (max(earned, claimed), total),
             _done(claimed >= total))]


def _payment_progress(raw, name):
    """[(words, state)] for a payment event, or [] for any other or
    where the snapshot holds no record of its claims.

    **Tiers claimed against the client's tiers**
    (`game_client.known_payment_events`), the Nightmare Carnival
    Exchange's seven. A tier unlocks at a number of tokens, which are
    earned only by buying, so the row is red while the tokens held
    reach a tier still unclaimed, and otherwise ORANGE: nothing to do
    until more is bought, which is a finished day's answer too. Green
    with every tier claimed.

    The login files the claims under the define's id
    (`PAYMENT_CLAIMS_FIELD`), and the capture folds a claim in the
    session in beside them; a snapshot written before it did kept that
    claim alone (`PAYMENT_CLAIM_FIELD`), so both are read.

    **Two days without a tier claimed, short of the last, sorts the row
    to the top of the Events** (`_stalled`): orange, it would otherwise
    sit down with the finished.
    """
    event = game_client.known_payment_events().get(name)
    if event is None:
        return []
    define, item, tiers = event
    claimed = _filed_claims(raw, PAYMENT_CLAIMS_FIELD, define,
                            PAYMENT_CLAIM_FIELD)
    if claimed is None:
        return []
    taken = sum(1 for tier, _tokens in tiers if tier in claimed)
    words = "%d/%d" % (taken, len(tiers))
    if taken >= len(tiers):
        return [(words, DONE)]
    held = item_amounts.held(raw).get(item)
    ready = _is_count(held) and any(
        held >= tokens for tier, tokens in tiers if tier not in claimed)
    return [(words, TODO if ready else CYCLE_DONE)]


def _story_progress(raw, name):
    """[(words, state)] for a story-chapter event, or [] for any other
    or where the snapshot has no episode list.

    **The game's Progress, as a percentage**: the chapter's episodes
    cleared against all of them, both from `EVENT_STORY_FIELD` and
    `EPISODES_FIELD`. Rounded down, so it reads 100% only once every
    episode is cleared. Exact either way -- the client lists the
    chapter whole -- so the row goes green at 100%.
    """
    episodes = ((raw or {}).get(EVENT_STORY_FIELD) or {}).get(name)
    cleared = (raw or {}).get(EPISODES_FIELD)
    if not episodes or not isinstance(cleared, list):
        return []
    cleared = set(cleared)
    done = sum(1 for episode in episodes if episode in cleared)
    return [("%d%%" % (100 * done // len(episodes)),
             _done(done >= len(episodes)))]


# What a schedule group IS. **A group can be several of these at
# once**, so the value is a SET -- an Overclock event is both Generic
# and Forced Daily, and the two say different things about it.
# `docs/events.md` holds the table: how to classify one, and what each
# costs.
#
#   TALLIED       its total is knowable, so its row can go green.
#   GENERIC       a TALLIED event that comes back later largely
#                 unchanged. What cannot be derived about one may be
#                 written down, because next time it will be the same
#                 number -- the only kind of hardcoding that does not
#                 go stale. Watch for the game changing it anyway.
#   FORCED_DAILY  its rewards refresh each day of its run and are gone
#                 if not taken that day. Claiming them all does not
#                 finish it, so a full row is ORANGE rather than green.
#   OPEN_ENDED    only a floor is knowable. Red, and orange once the
#                 floor has stopped moving -- see `FLOOR`.
#
# A group with no entry has no reader either and shows its deadline
# alone, which is the honest reading for an event nobody has mapped.
TALLIED = "tallied"
GENERIC = "generic"
FORCED_DAILY = "forced-daily"
OPEN_ENDED = "open-ended"

EVENT_CATEGORIES = {
    # Generic: the same event returns every few weeks in one of two
    # shapes, and the ended rows of both are still on the wire -- which
    # is what lets `_overclock_cap` read a cap nothing states. Forced
    # Daily: the day's runs come back tomorrow and yesterday's are
    # gone, so a finished day is not a finished event.
    "EVENT_OVERCLOCK": frozenset({GENERIC, FORCED_DAILY}),
    "EVENT_DAILY_CHECK": frozenset({TALLIED}),
    "LOBBY_COUNTDOWN": frozenset({TALLIED}),
    "EVENT_COMBATANT_TRIAL": frozenset({TALLIED, GENERIC}),
    "EVENT_SCHEDULE": frozenset({OPEN_ENDED}),
    "EVENT_NODELIST_PAGE": frozenset({OPEN_ENDED}),
    # The client lists every reward and the sticker that follows them.
    "EVENT_TRAUMA_CODE": frozenset({TALLIED}),
    # The client lists a chapter's stars.
    "STORY_STARS": frozenset({TALLIED}),
}


# Kinds that imply another: {kind: what being it also makes you}.
# GENERIC is a TALLIED event that comes back, so anything generic is
# tallied whether or not the table says so twice.
EVENT_IMPLIES = {GENERIC: TALLIED}


# **A total nothing states, written down anyway** -- and written down
# so that the wire can take it back. An event here reads as TALLIED
# against the number below, and reverts to whatever its group really
# is the moment a reward past that number turns up. See
# `written_total`.
#
# `event_daily_1`, the launch login event, is the one that needs it:
# its seven rewards are a new account's first week, nothing has moved
# since, and no field separates it from a streak genuinely a day
# behind. Its `current_days` climbs for ever, so what the row would
# otherwise show is a reward waiting that nobody can claim.
#
# `event_nodelist_8`, Guardian Angel's Vacation, issues a row as each
# node is played, and nothing on the wire lists the nodes or the days
# ahead of them; the Node Lists before it held 25, a shape this one is
# not. The update notice's reward table gives its 13: three days of
# three tasks and a day's clear, and one for the lot.
#
# Keyed by the NORMALISED event key, so an instalment's spelling does
# not matter. The value is REWARDS, not days.
WRITTEN_DOWN = "written-down"
WRITTEN_TOTALS = {"event_daily_1": 7, "event_nodelist_8": 13}


def written_total(name, taken):
    """The total written down for an event, while it still holds.

    `taken` is what the account has actually had out of it. **A reward
    past the write-down disproves it**, and the answer is then None:
    the row goes back to reading the way its group reads, floor and
    all. A number typed into the program is only a claim about what
    the wire has not said yet.
    """
    total = WRITTEN_TOTALS.get(_event_key(name))
    if total is None or not _is_count(taken) or taken > total:
        return None
    return total


def event_is(group, category):
    """Whether a schedule group is of a kind. See `EVENT_CATEGORIES`."""
    kinds = set(EVENT_CATEGORIES.get(group, ()))
    for kind in tuple(kinds):
        implied = EVENT_IMPLIES.get(kind)
        if implied is not None:
            kinds.add(implied)
    return category in kinds


# Which reader answers for each schedule group. A group with no entry
# shows its deadline and no tally.
EVENT_READERS = {
    "EVENT_SCHEDULE": _event_missions,
    "EVENT_NODELIST_PAGE": _event_missions,
    "EVENT_DAILY_CHECK": _event_attendance,
    "EVENT_OVERCLOCK": _event_overclock,
    "EVENT_COMBATANT_TRIAL": _event_trials,
    "LOBBY_COUNTDOWN": _event_countdown,
    "EVENT_TRAUMA_CODE": _event_trauma,
    "STORY_STARS": _event_stars,
}


def _event_progress(raw, name):
    """[(words, state)] for one event's rewards, or [] where unmapped.

    `complete_time` on a mission means its reward was TAKEN, and the
    total is the game client's (`EVENT_CLIENT_FIELD`): claimed against
    it, green once every reward is claimed.

    **An event the client does not hold** has only the rows the account
    HOLDS to go on, and that is a floor: the game issues a mission row
    when it issues the mission, so an event dripping three tasks a day
    for a week reads three of three on its first afternoon. So the
    total carries `UNKNOWN_MORE` after it, and the reading is marked
    `FLOOR`, which the tab colours orange once it has stood still long
    enough to mean something. Twice a bare tally called an event
    finished that was not -- a summer event with a wave unissued, and
    a daily one on its first day -- and a checklist that says done when
    it is not is worse than one that says nothing. The rest of the
    chain below tries to do better than the floor.

    An event the game itself calls finished reads green either way.
    See `_event_finished`.

    **A final reward is one more reward**, counted in both figures once
    it is known to exist -- so the bartender's 24 mission rows and its
    Special Reward read `25/25`, which is what the game's own screens
    add up to. While it waits behind a full set of rows the reading is
    `FINAL_WAITING`. See `_final_reward`.

    A step-track event is read off its record instead: see
    `_step_progress`.
    """
    rows = _event_mission_rows(raw, name)
    if not rows:
        return []
    client = _client_total(raw, name)
    steps = _step_records(raw, name)
    if client is not None and client[2]:
        return _client_steps(steps, client)
    if steps:
        return _step_progress(raw, name, steps)
    claimed = sum(1 for row in rows if row.get("complete_time"))
    final, taken = _final_reward(raw, name)
    final, taken = int(final), int(taken)

    def _state(mission_total, usual):
        """`usual`, unless all that is left is a known final reward."""
        if final and not taken and claimed >= mission_total:
            return FINAL_WAITING
        return usual

    if claimed >= len(rows) and _event_finished(raw, name):
        return [("%d/%d" % (claimed + taken, len(rows) + final), DONE)]
    # **The client's total**, unless the rows in hand already outnumber
    # it: then the rows were paired wrongly or the event grew since the
    # client was read, and the readings below are the honest ones.
    if client is not None and len(rows) <= client[0]:
        return [("%d/%d" % (claimed + taken, client[0] + final),
                 _state(client[0], DONE if claimed >= client[0]
                        else TODO))]
    # A total written down for this event, while the rows in hand have
    # not gone past it. See `WRITTEN_TOTALS`.
    written = written_total(name, len(rows))
    if written is not None:
        return [("%d/%d" % (claimed, written),
                 DONE if claimed >= written else TODO)]
    # **What the family's instalments in the client held**, where two
    # of them agree -- see `family_total` -- marked `EXPECTED_VALUE`
    # wherever it is the reading, other instalments speaking for this
    # one. It also CORROBORATES: a total this instalment's own rows
    # state that the family agrees on is two sources saying one thing,
    # and reached with no final reward to come it reads `LIKELY_DONE`.
    family = ((raw or {}).get(EVENT_TOTALS_FIELD) or {}).get(name)
    family = family if _is_count(family) else None

    def _settled(total, usual):
        """`_state`, or `LIKELY_DONE` where `total` is the family's own
        and every reward of it is claimed with no final to come."""
        if total == family and not final and claimed >= total:
            return LIKELY_DONE
        return _state(total, usual)

    # **A rectangular family states its own size**, from the ids and
    # their issue stamps and nothing else -- see `_grid_total`. Above
    # the family's total because it is THIS instalment speaking.
    grid = _grid_total(rows)
    if grid is not None:
        return [("%d/%d" % (claimed + taken, grid + final),
                 _settled(grid, FLOOR))]
    # The family's total where it is BIGGER than the rows known, so the
    # reading can only ever say more work is coming, never less.
    known = _rows_known(rows)
    if family is not None and family > known:
        return [("%s%d/%d" % (EXPECTED_VALUE, claimed + taken,
                              family + final), TODO)]
    # **Every page issued WHOLE makes the denominator a statement**,
    # so the floor mark comes off -- see `_page_totals`. The row is
    # still not green on it: a page nobody has been issued yet is
    # invisible here, and an event can pay outside its mission rows
    # (`event_summer_01`'s puzzles and stories are not rows).
    # `_event_finished` is what ends an event.
    whole, trickling = _page_totals(rows)
    if whole and not trickling:
        return [("%d/%d" % (claimed + taken, whole + final),
                 _settled(whole, FLOOR))]
    # The family's total where the rows known have reached it: every
    # row it says the event holds is in hand.
    if family is not None and family == known:
        return [("%s%d/%d" % (EXPECTED_VALUE, claimed + taken,
                              family + final), _settled(family, TODO))]
    # The floor counts the rows a page's numbering says exist as well
    # as those in hand: `_4` held beside `_2` is a `_3` not issued yet.
    return [("%d/%d%s" % (claimed + taken, known + final, UNKNOWN_MORE),
             _state(known, FLOOR))]


def _step_progress(raw, name, steps):
    """[(words, state)] for a step-track event the client does not
    hold. See `_step_records`, and `_client_steps` for one it does.

    **`reward_step` is read as the steps CLAIMED**, so a step track is
    a floor like any other: the claimed count over itself, `+?`. Its
    total comes from the family's instalments in the client where two
    agree, exactly as a mission family's does (`family_total`). Green
    only on the game's own flag, which a finished track carries.
    """
    claimed = max(row[STEP_FIELD] for row in steps)
    if all(row.get(EVENT_DONE_FLAG) == EVENT_DONE_VALUE for row in steps):
        return [("%d/%d" % (claimed, claimed), DONE)]
    total = ((raw or {}).get(EVENT_TOTALS_FIELD) or {}).get(name)
    if _is_count(total) and total > claimed:
        return [("%s%d/%d" % (EXPECTED_VALUE, claimed, total), TODO)]
    return [("%d/%d%s" % (claimed, claimed, UNKNOWN_MORE), FLOOR)]


def _client_steps(steps, client):
    """[(words, state)] for a step track the client holds: the steps
    claimed (`STEP_FIELD`) against the ladder's size, plus a final
    reward where it has one.

    **Before the first claim there is no record**, and the reading is
    0 of the ladder.

    **A track at the top of its ladder stays at `FLOOR`**, short of
    green: the record's `reward_step` is read as the steps claimed,
    and until a live track settles that (`docs/events.md`, *`reward_step`
    and `version`*), the other reading -- the track's size -- would put
    every track there from its first claim. The game's own flag, which
    a finished track carries, is what makes it green.
    """
    total, final, _steps = client
    claimed = max([row[STEP_FIELD] for row in steps] or [0])
    if steps and all(row.get(EVENT_DONE_FLAG) == EVENT_DONE_VALUE
                     for row in steps):
        return [("%d/%d" % (total + final, total + final), DONE)]
    if claimed >= total:
        return [("%d/%d" % (claimed, total + final),
                 FINAL_WAITING if final else FLOOR)]
    return [("%d/%d" % (claimed, total + final), TODO)]


def _client_total(raw, name):
    """The client's (rewards, final, steps) for one live event, or None.
    See `EVENT_CLIENT_FIELD`."""
    return ((raw or {}).get(EVENT_CLIENT_FIELD) or {}).get(name)


def _known_by_key(known):
    """`known`'s entries by normalised key, so a schedule the game names
    twice finds the one the client holds: `event_schedule_arena_2` is
    `event_arena_2`. See `_event_key`."""
    out = {}
    for key, value in sorted(known.items()):
        out.setdefault(_event_key(key), value)
    return out


def family_total(name, known):
    """The rewards every instalment of `name`'s family in the client
    agrees on, where two or more do; None otherwise.

    For an event the client does not hold -- one a patch added while
    the archive could not be read. `known` is
    `game_client.known_event_totals()`. Each instalment votes once,
    however many ids the client gives it, and `name` itself not at all.

    **Two, and agreeing**: one instalment is a number rather than a
    pattern -- login streaks of 7, 10, 14 and 21 days share one table,
    and a family has to repeat itself before any of this is believed.
    """
    live = _event_key(name)
    family = _stem(live)
    votes = {}
    for key, (total, _final, _steps) in _known_by_key(known).items():
        if key != live and key != _stem(key) and _stem(key) == family:
            votes[key] = total
    past = set(votes.values())
    return past.pop() if len(votes) >= 2 and len(past) == 1 else None


def family_final(name, known):
    """Whether any instalment of `name`'s family in the client pays a
    final reward. **One is enough**, where a total wants two agreeing:
    being wrong costs a row asking `Finished?` over a reward that is
    not there, where missing it costs the reward."""
    live = _event_key(name)
    family = _stem(live)
    return any(final for key, (_total, final, _steps)
               in _known_by_key(known).items()
               if key != live and key != _stem(key)
               and _stem(key) == family)


def event_totals_onto(raw, now, known=None, stories=None):
    """Put what the game client says each live event holds onto `raw`.

    `EVENT_CLIENT_FIELD` for every live event the client holds, by its
    id or by the id the game also gives it; `EVENT_TOTALS_FIELD` for
    one it does not, its family's agreed total; `EVENT_FINALS_FIELD`
    for the ones paying a final reward, by the same two routes;
    `EVENT_STORY_FIELD` for the story-chapter events, their episodes.
    The readers take all four off `raw`.

    `known` defaults to `game_client.known_event_totals()` and
    `stories` to `game_client.known_story_chapters()`: this machine's
    client over the copy the program ships.
    """
    if not isinstance(raw, dict):
        return
    known = game_client.known_event_totals() if known is None else known
    stories = (game_client.known_story_chapters() if stories is None
               else stories)
    by_key = _known_by_key(known)
    client, totals, finals, chapters = {}, {}, set(), {}
    for group in EVENT_GROUPS:
        for name, _window in schedules.all_live(group, raw, now):
            if stories.get(name):
                chapters[name] = tuple(stories[name])
            held = known.get(name) or by_key.get(_event_key(name))
            if held is not None:
                client[name] = tuple(held)
                if held[1]:
                    finals.add(name)
                continue
            total = family_total(name, known)
            if total is not None:
                totals[name] = total
            if family_final(name, known):
                finals.add(name)
    raw[EVENT_CLIENT_FIELD] = client
    raw[EVENT_TOTALS_FIELD] = totals
    raw[EVENT_FINALS_FIELD] = frozenset(finals)
    raw[EVENT_STORY_FIELD] = chapters


def _grid_total(rows):
    """What a RECTANGULAR family holds, or None.

    **Some events are a grid**: the same few tasks repeating per day,
    ids `event_devil_<day>_<task>`. The game issues such a family a
    ROW AT A TIME along one axis and all of the other at once -- so a
    same-second batch that varies the DAY while holding the task says
    both how many days the event has and that the shape is a grid.
    Total is then the two axes multiplied.

    `docs/events.md` has the measurement: over the eleven families in
    the account's mission table it finds two grids and leaves nine
    ragged, with no crossing either way. The two it answers --
    `event_schedule_devil_001`'s 21 and the node list's 25 -- are the
    numbers the game's own screens state.

    **It answers on the event's first afternoon**, which is the only
    time an answer is worth anything: on `event_schedule_devil_001`'s
    opening day, with 12 of its 21 rows in hand, the batch already
    spanned all seven days.

    None where the rows do not look rectangular, or where there are
    already more of them than the shape allows -- a grid that has been
    outgrown was never one.
    """
    pairs = []
    for row in rows:
        parts = str(row.get("res_id") or "").split("_")
        if len(parts) < 3:
            return None
        pairs.append((parts[-2], parts[-1], row.get("issued_time")))
    # **A numbering with holes is still being issued** (`_numbering`):
    # tasks `_2` and `_4` of every day are a grid of at least four, not
    # two -- a Node List read `0/9` of its 26 that way. The days need
    # no `_1`, a Node List's pages starting at 2, only no hole.
    if not _numbering({i for _p, i, _s in pairs}) \
            or not _numbering({p for p, _i, _s in pairs}, start=None):
        return None
    batches = {}
    for page, index, stamp in pairs:
        batches.setdefault(stamp, []).append((page, index))
    spanning = False
    for stamp, rows_in in batches.items():
        if not stamp or len(rows_in) < 2:
            continue
        if len({p for p, _i in rows_in}) > 1 and len({i for _p, i in rows_in}) == 1:
            spanning = True
    if not spanning:
        return None
    total = len({p for p, _i, _s in pairs}) * len({i for _p, i, _s in pairs})
    return total if total >= len(pairs) else None


def _page_totals(rows):
    """(rewards a page KNOWS it holds, rewards only issued so far).

    **A mission id's middle segment is its PAGE**, and a page is one
    kind of task -- `event_bartender_1_02_*` is the guestbook ladder,
    `_01_*` one reward per day of the event. `docs/events.md` has the
    write-up.

    A page whose rows all carry ONE `issued_time` was issued in a
    single act, so its row count is what that page holds and not what
    has been handed out so far. A page whose rows trickle in is a
    floor, and stays one.

    In the account's whole mission table the two sort perfectly: every
    page issued whole is a ladder of strictly increasing thresholds
    (three of them), and not one of the twenty-four pages that trickle
    is. **What this cannot see is a page that has not been issued at
    all** -- an event that opens a fourth page in its second week is
    an event whose pages all read whole in its first.
    """
    pages = {}
    for row in rows:
        res_id = str(row.get("res_id") or "")
        parts = res_id.split("_")
        page = "_".join(parts[:-1]) if len(parts) > 1 else res_id
        pages.setdefault(page, []).append(row.get("issued_time"))
    # How many rows each second issued, across every page.
    batches = {}
    for row in rows:
        batches[row.get("issued_time")] = batches.get(
            row.get("issued_time"), 0) + 1
    numbers = _numbered_pages(rows)
    whole = trickling = 0
    for page, stamps in pages.items():
        seen = set(stamps)
        # **One row alone is no batch.** A page issuing its tasks one at
        # a time holds a single row on its first day, and a stamp no
        # other row shares says nothing about whether more are coming:
        # Guardian Angel's Vacation and Sereniel's Memoirs both read
        # `1/1` as whole. One row issued with other pages' rows was.
        #
        # **Nor is a page whole whose numbering has holes**: the
        # bartender's first batch was `_03_02` and `_03_03`, and read
        # `0/2` of 25 as a page issued whole. See `_numbering`.
        if (len(seen) == 1 and all(seen)
                and (len(stamps) > 1 or batches[stamps[0]] > 1)
                and _numbering(numbers.get(page, ()))):
            whole += len(stamps)
        else:
            trickling += len(stamps)
    return whole, trickling


def _numbering(values, start=1):
    """Whether a set of row numbers can be complete: `start` to its
    highest with none missing, or with `start` None, no hole between
    its lowest and highest. A value that is not a number answers yes.

    **Every page of every event in the client is numbered from 1 with
    no hole** (the rhythm game's song unlocks, which nothing here
    reads, are the one exception) -- so a page that is not was caught
    part-way through being issued, and more of it is coming.
    """
    numbers = {int(v) for v in values if str(v).isdigit()}
    if not numbers or len(numbers) < len(set(values)):
        return True
    low = min(numbers) if start is None else start
    return numbers == set(range(low, max(numbers) + 1))


def _numbered_pages(rows):
    """{page: the numbers its rows end in}, a page being a row's id
    without its last segment."""
    out = {}
    for row in rows:
        parts = str(row.get("res_id") or "").split("_")
        if len(parts) > 1:
            out.setdefault("_".join(parts[:-1]), set()).add(parts[-1])
    return out


def _rows_known(rows):
    """How many rows the event is known to hold: those in hand, and
    the holes inside each page's numbering -- `_2` and `_4` say a `_3`
    exists. Never what is missing BELOW a page's lowest number, which
    is not certain to exist (`_numbering`)."""
    known = 0
    for values in _numbered_pages(rows).values():
        numbers = {int(v) for v in values if v.isdigit()}
        holes = (max(numbers) - min(numbers) + 1 - len(numbers)
                 if numbers and len(numbers) == len(values) else 0)
        known += len(values) + holes
    return known


def _event_mission_rows(raw, name):
    """One event's mission rows, live or long over.

    The same route `_event_progress` scores an event by, so what a
    finished instalment is recorded as holding and what a live one is
    measured against are counted the same way.
    """
    missions = (raw or {}).get(PASS_MISSION_FIELD)
    if not isinstance(missions, dict):
        return []
    override = EVENT_MISSIONS.get(name)
    if override:
        return [row for res_id, row in missions.items()
                if str(res_id).startswith(override) and isinstance(row, dict)]
    return [missions[res_id] for res_id in _event_rows(raw, name)
            if isinstance(missions.get(res_id), dict)]


# Items whose name is longer than a Checklist column wants to be, and
# what this tab calls them instead. **The full name is on the row's own
# tooltip**, so the words are still there to read -- see `_checkbox`.
#
# Keyed by res_id rather than by the words, so the pair is tied to the
# product and survives a rename in `item_names`. The shortening is this
# tab's alone: everywhere else the item keeps its name.
SHORT_NAMES = {
    3210002: "Multidimensional...",      # Multidimensional Alignment Material
}


def product_label(define):
    """What to call a product: the item it gives, and how many.

    `x1` is left off, being the common case and no information. An item
    no table names falls back to its id, which is the same marking the
    Capture Log uses -- a number on screen is an invitation to identify
    it, where a blank is a bug nobody can see.

    A name in `SHORT_NAMES` is cut down to fit the column.
    """
    res_id = define.get("product_link_item_id")
    return _product_words(define, SHORT_NAMES.get(res_id))


def product_tip(define):
    """A product's FULL label, or None where its row already shows it.

    What the checkbox's tooltip says, and only the shortened rows get
    one: a tip repeating the words under the pointer is noise.
    """
    if define.get("product_link_item_id") not in SHORT_NAMES:
        return None
    return _product_words(define, None)


def _product_words(define, name):
    """A product's label built on `name`, or on the item's own."""
    res_id = define.get("product_link_item_id")
    name = name or item_name(res_id) or str(res_id)
    count = define.get("product_count")
    return name if count in (1, None) else "%s x%s" % (name, count)


# Every id the build can name, as (the client facts' generation it was
# built at, the table). A shaped row's name is SPELLED OUT there --
# reading `row[0]` off a table gives the group (`Combatant`, `Passion`),
# not a name.
_item_names = (None, {})


def item_name(res_id):
    """An item's name, or None where nothing names it.

    **The table is built again whenever the client's facts change**
    (`game_client.generation`), not once at import: on the first launch
    after a patch the client is read on a worker, and lands after this
    module has loaded. A table built at import kept every item the
    patch added under its id -- the new season's shop among them.
    """
    global _item_names
    built_at, names = _item_names
    if built_at != game_client.generation():
        _item_names = built_at, names = game_client.generation(), item_names()
    return names.get(res_id)


# What the Other column's trailing block of live events is headed, and
# where its rows come from. **The wire names an event by its ID and
# nothing else** -- `event_summer_01`, `event_schedule_policy_005` --
# so the names are the client's (`event_label`). The column is as wide
# as its widest name, and `check_event_names` holds the widest the
# game has used to the default window.
EVENTS_HEADING = "Events"
# `LOBBY_COUNTDOWN` is a login event of its own group, the Nightmare
# Carnival's countdown check-in. Its days claim themselves at login, so
# its row is a tally that goes green on the last (`_event_countdown`,
# docs/events.md, *Members so far*).
EVENT_GROUPS = ("EVENT_SCHEDULE", "EVENT_COMBATANT_TRIAL",
                "EVENT_NODELIST_PAGE", "EVENT_DAILY_CHECK",
                "EVENT_RHYTHM_GAME", "EVENT_ARENA", "EVENT_OVERCLOCK",
                "EVENT_TRAUMA_CODE", "EVENT_DISASTER_MARBLE",
                "EVENT_OPERATION", "LOBBY_COUNTDOWN", "STORY_STARS")

# What an event row's key is built from.
EVENT_KEY_PREFIX = "event:"

# What every event id starts with, and what the ROW LABEL drops. The
# key keeps the whole id -- that is what the readers look the event up
# by -- so only the words on screen lose it.
EVENT_ID_PREFIX = "event_"

# **An event's name may draw as wide as the tab has room for**: the
# tab's width, less every other column, the Other column's own readings
# beside the names, and the least two columns may sit apart. A wider
# name is cut to fit, the whole of it in the row's tooltip: the Other
# column is as wide as its widest row and the grid cannot shrink it, so
# a name drawn whole would push the last column off the window. See
# `ChecklistTab._name_room`; `check_event_names` holds the widest name
# the client has to the default window.
#
# The columns frame's own inset from the tab's edges, each side, and
# above and below it (`setup_ui`), and that least distance between two
# columns. **The gap is NOT TRACKED**: it is whatever the tab has spare,
# shared out evenly, and only a name cut to the room brings it down to
# this floor.
COLUMNS_PADX = 4
COLUMNS_PADY = (0, 2)
COLUMN_GAP_FLOOR = 4    # spacing: content frame -> content frame -- frame, frame ↔
# How long the tab's width has to hold still before the names are
# fitted to it again: a window being dragged wider sends a stream.
WIDTH_SETTLE_MS = 250
# What ends the cut part of a name, as `SHORT_NAMES` marks a product's,
# and what the cut part never ends on: a separator or a space before
# the mark reads as a word missing. The last is an em dash.
CUT_MARK = "..."
CUT_TRIM = " -,.:;" + chr(0x2014)
# What comes after a name's last separator is the particular part -- a
# trial's combatant -- and a cut leaves it whole.
NAME_TAIL = " - "
# What a cut name's hover is tagged with, plus its row key.
EVENT_TIP_PREFIX = "eventtip:"

# An event's id and its missions' ids differ, but only in ways that can
# be normalised away -- so the pairing is DERIVED rather than listed.
# Two differences, and no others across every pair read off a capture:
#
#   `event_schedule_policy_005` -> `event_policy_5_*`      a spare word
#   `event_summer_01`           -> `event_summer_mission_01_*`   ditto
#   `event_schedule_love_4`     -> `event_love_04_*`     zero padding
#   `event_schedule_devil_001`  -> `event_devil_01_*`         ditto
#   `event_stock_01`            -> `event_stock_1_01_*`        ditto
#
# Dropping the spare words and the padding makes each pair identical up
# to the mission's own numbering. **This is what keeps the numbers
# following the game**: an event that returns as `..._006` finds
# `..._6_*` with no edit here.
EVENT_NOISE_WORDS = ("schedule", "mission", "season")

# What marks a number the snapshot can only put a FLOOR under: "this
# much, and an unknown amount more". An event's total reads `16/20+?`,
# where the twenty is what the account has been handed and not what
# the event holds -- a bare `16/20` would read as four left when it
# may be eight.
#
# It comes off where the game client states the event's total
# (`EVENT_CLIENT_FIELD`), and where `_event_finished` can say the event
# is over: the only two ways an event row goes green.
UNKNOWN_MORE = "+?"

# What marks a number WORKED OUT from a rule rather than read off the
# wire: `~4`, `~8/9`. A different claim from the one above -- not "at
# least this" but "this, unless something the snapshot cannot see has
# happened". The weekly allowances are the only rows that use it, and
# only until a capture has seen the week's real figure.
EXPECTED_VALUE = "~"

# The field the wire stamps the week on. Not universal -- a disaster
# season's standings spell it `score_week_id` -- so the readers that
# need the other one pass it. See `_this_week`.
WEEK_STAMP = "week_id"

# Where the game states that an event is FINISHED, and what saying so
# looks like. One row per event, `res_id` naming the event and
# `event_achieve_state` flipping to 1 once its final reward is taken.
#
# The same row carries `reward_step` and `version`, which on a STEP
# TRACK are read as the steps claimed and the claims made -- see
# `STEP_FIELD` -- and are 0 and 0 on a row holding only a final reward.
EVENT_DONE_FIELD = "event_mission_reward_entities"
EVENT_DONE_FLAG = "event_achieve_state"
EVENT_DONE_VALUE = 1

# Events the rule cannot reach, as {event id: mission id prefix}. Empty
# because nothing has needed one; an event whose missions are named
# unlike its schedule goes here, and one that is simply unmapped shows
# its deadline and no tally.
EVENT_MISSIONS = {}

# Schedule families whose instalments name their missions after
# something the schedule id does not carry, as {schedule family:
# mission family}. **A Node List is scheduled by its own number and
# its missions carry the combatant's**: `event_nodelist_007` owns
# `event_node_30115_*`, and nothing on the wire links the two numbers.
# What does is the ISSUE time -- an instalment's rows are first handed
# out inside its own window -- so a mission-family instalment belongs
# to the schedule whose window saw its first row. See `_event_roots`.
EVENT_ROW_FAMILIES = {"event_nodelist": "event_node"}

# Where `event_totals_onto` leaves what the game client says each live
# event holds, as {event id: (rewards, final, steps)} -- see
# `game_client.event_totals`. **This program's own key, not the
# wire's**: it is written onto the loaded snapshot in memory so the
# readers can take it off `raw` like anything else, the way a recalled
# streak is written back onto its row. Nothing saves it.
EVENT_CLIENT_FIELD = "_checklist_event_client"

# Where `event_totals_onto` leaves what a live event the client does
# NOT hold is expected to hold, as {event id: rewards}: the total its
# family's instalments in the client agree on (`family_total`). Same
# arrangement as the field above.
EVENT_TOTALS_FIELD = "_checklist_event_totals"

# Where `event_totals_onto` leaves the live events that pay a final
# reward, as a set of event ids: the client's word, or for an event it
# does not hold, whether its family has paid one. Same arrangement.
EVENT_FINALS_FIELD = "_checklist_event_finals"

# Where `event_totals_onto` leaves the live events that are a chapter
# of the story map, as {event id: (episode ids)}: the chapter's
# episodes, from the game client (`game_client.story_chapters`). Same
# arrangement.
EVENT_STORY_FIELD = "_checklist_event_story"

# The story-map episodes the account has cleared, a list the capture
# keeps (`capture/addon.py`, `EPISODES_FIELD`). A story-chapter event
# has no rewards to claim -- each episode pays as it is cleared -- so
# its progress is its episodes cleared, which the game shows as a
# percentage. Absent from a snapshot taken before the capture kept it,
# and then the row shows its deadline alone: a missing list is not
# nothing cleared.
EPISODES_FIELD = "completed_episode_ids"

# The two fields of a completion record that make it a STEP TRACK: an
# event whose rewards are thresholds on one accumulating mission row
# rather than rows of their own. `reward_step` is read as the steps
# CLAIMED; `docs/events.md`, *`reward_step` and `version`*, has why,
# and the one observation that would make it the track's size instead.
STEP_FIELD = "reward_step"

# **Progress is read per GROUP, not per event.** Each kind of event
# keeps its state somewhere else entirely -- missions, a login streak,
# a daily counter -- so what an event row can say is decided by which
# group it came from, and a new event in a known group needs no edit.
# `EVENT_READERS` below maps the group to the function that reads it.

# A login-streak event: `attendance_entities` counts the days shown up
# and the days whose reward was taken. Its rows are numbered nothing
# like the schedule's, so the row is the FIRST one started after the
# event was -- the streak begins on the first login into it.
#
# **A streak's LENGTH is per event, and only the game client states
# it** (`EVENT_CLIENT_FIELD`): 7, 10, 14, 15 or 21 days. What the row
# states exactly is how many days have been shown up for and how many
# claimed, and the gap between those is whether there is a reward
# waiting right now.
ATTENDANCE_FIELD = "attendance_entities"

# Days shown up for, days claimed, and whether the streak is OVER.
#
# **The last is not in the record.** A finished streak and one claimed
# for today are written identically -- shown-up equal to claimed in
# both -- and the game says which only on the claim that ends it, in
# the reply's own `completed`. The capture keeps that on the row; see
# the login-streak events in `capture/addon.py`.
ATTENDANCE_SHOWN = "current_days"
ATTENDANCE_TAKEN = "received_days"
ATTENDANCE_OVER = "completed"

# A payment event's claims: the login's, `{define id: {tier id:
# record}}`, and a claim's own reply, one record naming its define and
# tier. See `_payment_progress`.
PAYMENT_CLAIMS_FIELD = "event_payment_reward_entities"
PAYMENT_CLAIM_FIELD = "event_payment_reward_entity"

# How long a payment event may go without a tier claimed, short of its
# last, before its row sorts to the top of the Events (`_stalled`).
STALLS_AFTER = 48 * 3600

# A page of gifts handed out at once, filed the same way: the login's
# `{define id: {reward id: record}}`, and the session's latest claim
# alone in a snapshot written before the capture folded it in.
GIFT_CLAIMS_FIELD = "event_login_reward_entities"
GIFT_CLAIM_FIELD = "event_login_reward_entity"

# The free Rescues: a row per event, the pulls taken and the pulls
# issued so far. See `_free_pull_progress`.
FREE_PULLS_FIELD = "gacha_free_entities"
FREE_PULLS_TAKEN = "gacha_count"
FREE_PULLS_ISSUED = "issued_count"

# A Trauma Code's event: its rewards claimed, `{event id: {achievement
# id: record}}`, and each code's own row, whose `event_achieve_state`
# is its sticker taken. See `_event_trauma`.
TRAUMA_CLAIMS_FIELD = "mission_trauma_code_event_entities"
TRAUMA_CODES_FIELD = "trauma_code_entities"
# A Trauma Code's battles open a day apart, each behind a schedule of
# the code's own, `<its schedule>_e_<n>`, in the code's group. They are
# not events, and `event_rows` lists none of them.
GATED_GROUPS = frozenset({"EVENT_TRAUMA_CODE"})

# A story chapter's stars, a Galactic Disaster season's or a Node
# List's. **The group is this program's own**, no `event_schedules`
# group naming a chapter: see `_open_chapters`. The stars earned are
# `{owner: {condition id: row}}` at login, in a table per owner's group,
# and `{condition id: row}` for what a clear reported since; the stars
# claimed a `{res_id, count}` row by the chapter's id, the login's in
# `chapter_reward_entities` and a claim's in `reward_entities`, where
# the capture keeps `reward_doc`. `count` is the stars the last step claimed took.
# The fallback is every Disaster chapter's total so far, for a chapter
# the client lists no ladder for.
STORY_STARS_GROUP = "STORY_STARS"
STARS_EARNED_FIELDS = {
    "DISASTER_SEASON": "story_node_mission_disaster_entities",
    "EVENT_NODELIST_PAGE": "mission_event_node_list_story_node_entities"}
STARS_MOVED_FIELD = "story_map_condition"
STARS_CLAIMED_FIELDS = ("chapter_reward_entities", "reward_entities")
STORY_STARS_FALLBACK = 30

# A countdown check-in's record: an `issued_limit_entities` row whose
# `usable_time` and `expire_time` are the countdown's own window, with
# the days reached (`vs1`) and the days claimed (`vs2`) as JSON lists of
# day offsets. See `_event_countdown`.
ISSUED_LIMITS_FIELD = "issued_limit_entities"
COUNTDOWN_REACHED = "vs1"
COUNTDOWN_CLAIMED = "vs2"

# The lowest ceiling a login event's row is drawn with where the client
# does not hold the event. **Nothing on the wire states how many
# rewards one holds** -- not the schedule, not the row, not even the
# claim, whose reply carries the reward and a `completed` flag and no
# total -- so the row counts what it has and marks the rest unknown.
# Counting from what is CLAIMED alone read `1/1+?` a day into a new
# event, which says finished; no login event has run under seven days.
ATTENDANCE_FLOOR = 7


# An Overclock event doubles the day's first Simulation rewards.
# `overclock_entities` keeps one row per event, ended ones included:
# `count` is what today took, `total_count` the event's lifetime tally,
# and `reset_time` when the day's tally was last written. A row exists
# only once a run has been taken.
#
# **The cap is not on the wire, but the shapes are** -- every ended
# row's `count` is that event's own, and `_overclock_cap` reads the
# live one's out of them. Two shapes so far, six a day and two.
OVERCLOCK_FIELD = "overclock_entities"

# What to fall back on where no shape has been seen often enough: the
# smaller of the two the game uses, so a fresh account reads a two-shape
# event right and a six-shape one grows into its own count.
OVERCLOCK_USES = 2

# How many events must share a `count` before it counts as a shape
# rather than as one account's part-day. Two: a shape recurs across
# events, an interrupted final day does not.
OVERCLOCK_SHAPE_SIGHTINGS = 2

# A Combatant Trial event offers a trial per slot, and what matters is
# the REWARD: a slot's `complete_time` is when its reward was last
# claimed, rewritten each time the trial comes round again.
#
# **Which slots an event offers is not on the wire**, but the game
# client lists them (`game_client.known_trial_slots`). Two trial events
# run at once and their windows overlap, so a claim cannot be assigned
# to one by its date. Where the client does not answer, the pairing is
# learned from the claim itself -- `reward_combatant_trial` names both
# ids -- and the capture keeps it under `combatant_trial_slots`.
TRIAL_SLOTS_FIELD = "combatant_trial_slots"
TRIAL_FIELD = "combat_trial_entities"

# Where the client lists no slots: three trials PER COMBATANT BANNER
# running, the event offering the banner combatants, so a second banner
# doubles the trials. Counted off the live pickup banners rather than
# stated, which is what keeps it right when a second one opens.
TRIAL_PER_BANNER = 3
BANNER_GROUP = "GACHA"
BANNER_PREFIX = "gacha_pickup_combatant_"
TRIAL_SLOT_PREFIX = "combatant_trial_"
TRIAL_GROUP = "EVENT_COMBATANT_TRIAL"

# The widest reading an event row can produce, which `event_rows`
# reserves where no reading is to hand. The tab reserves each live
# row's own reading instead (`size_event_readings`): the Events'
# deadlines then sit just past the widest reading actually drawn,
# where a worst case left most of a reading's width empty on every
# row.
EVENT_WIDEST = "99/99" + UNKNOWN_MORE
# **A reading reserves its SHAPE, every digit a nine.** Digits share
# one advance width in the rows' face, so `3/21` and `4/21` take the
# same room, and only a digit more or a mark more changes the reserve
# -- which is what rebuilds the column (`_rebuild_columns`).
DIGITS_AS_NINE = str.maketrans("012345678", "999999999")


def size_event_readings(built, readings):
    """`columns_for`'s columns with each event row reserving room for
    its own reading's shape, and a row with no reading for its deadline
    alone. See `DIGITS_AS_NINE`."""
    out = []
    for title, rows in built:
        sized = []
        for key, label, widest in rows:
            if key.startswith(EVENT_KEY_PREFIX) and key != EVENT_KEY_PREFIX:
                words = next((str(w) for w, _state in readings.get(key) or ()
                              if not is_countdown(w)), "")
                widest = (with_countdown(words.translate(DIGITS_AS_NINE))
                          if words else WIDEST_COUNTDOWN)
            sized.append((key, label, widest))
        out.append((title, tuple(sized)))
    return tuple(out)


# The columns, as a skeleton. Each is `(heading, rows, shops, events)`:
# `rows` are the fixed ones, `shops` names the shop screens whose
# products are folded in under a heading each, and `events` is a
# trailing heading of every live event (or None for no such block).
#
# A row is `(key, label, widest)`. The KEY is what `_readings` answers
# to and is unique across the tab -- `Delegation Module` appears twice
# and `Nono's Shop` in two columns, so the words cannot serve, and a
# shop's heading carries its PERIOD for the same reason. `widest` is
# the longest reading that row can show, which is what the column
# reserves room for; `None` is a row that shows none.
#
# **A column's rows are its own.** `Arkhianon Supply` appears under
# three headings because it resets three ways -- a daily set of
# missions, a weekly set, and the pass itself -- and they are three
# different things to check rather than one row repeated.
# The Galactic Disaster's own column. A season's shop is a season's
# worth of rows, and a column of its own is the only place they fit
# without pushing something else off the tab.
#
# **Its heading outlives its shop.** Between seasons the shelves go
# and the heading stays, saying when the next one opens -- a column
# that vanished entirely would read as a tab that had lost a feature.
SEASONAL_COLUMN = "Galactic Disaster"

COLUMNS = (
    ("Daily", (
        ("coffee", "Coffee", "Go drink!"),
        ("activity", "Activity (Dailies)", "100/100"),
        ("supply_daily", "Arkhianon Supply", "3/3"),
        ("excursions", "Excursions", "5/5"),
        ("chaos_delegation", "Chaos Delegation", "Go run!"),
    ), (), None),
    ("Weekly", (
        ("activity_weekly", "Activity (Weeklies)", "1000/1000"),
        ("supply_weekly", "Arkhianon Supply", "10000/10000"),
        ("simulation", "Simulation Challenges", "3/3"),
        ("chaos_currency", "Chaos Currency",
         EXPECTED_VALUE + "99/4"),
        ("modules_soon", "Delegation Module", "99"),
        ("modules_week", "Delegation Module", "99"),
        ("sortie_currency", "Sortie Currency",
         EXPECTED_VALUE + "99/9"),
        ("core_break", "Joint Operation: Core Break", "5000/5000"),
        ("chaos_progress", "Galactic Disaster - Chaos", "8000/8000"),
        ("seasonal_score", "Seasonal Accumulated Score", "600000/600000"),
    ), (("shop_town", "none"),
        ("shop_gacha_dup", "shop_gacha_dup_legend"),
        ("shop_disaster", "shop_disaster_1")), None),
    ("Monthly", (), (("shop_town", "none"),
                     ("shop_gacha_dup", "shop_gacha_dup_legend"),
                     ("shop_contents", "shop_weekly"),
                     ("shop_contents", "shop_hyperspace"),
                     ("shop_contents", "shop_chaos"),
                     ("shop_exchange_product", "shop_card_factor")), None),
    ("Other", (
        ("basin", "Basin of Hyperspace", with_countdown("99/99")),
        ("matrix", "Zero System Chaos Matrix",
         with_countdown("100/100")),
        ("offensive", "Full-Scale Offensive", with_countdown("9/9")),
        ("supply_season", "Arkhianon Supply", with_countdown("70/70")),
    ), (("shop_assault", "none"),), EVENTS_HEADING),
    # Its own heading carries the season's deadline, which is why no
    # row in `Other` says it.
    (SEASONAL_COLUMN, (), (("shop_disaster", shop_stock.ALL_SCREENS),),
     None),
)

# Which period each column's shop products are taken from.
PERIOD_BY_COLUMN = {"Weekly": "weekly", "Monthly": "monthly",
                    "Other": "account", SEASONAL_COLUMN: "account"}


# **Countdowns line up in a column of their own**, and there are TWO
# of them: the rows above the Sortie shop and the Events block below
# it. Each is measured against its own members, so a long reading in
# one does not push the other's deadlines across.
#
# The groups are taken from the reserves in `COLUMNS` rather than
# listed: a row that reserves room for a countdown is a row that has
# one, and a row added there joins its group with no edit here.
# **The one answer the wire cannot give**, offered to the person who
# can see the game. A row sitting at its own ceiling is either finished
# or waiting for the game to hand out more, and almost no event ever
# says which -- so the tab asks, on a checkbox at the end of the row,
# and remembers the answer against the reading it was given for. See
# `ChecklistManager.called_finished`.
#
# Written onto the loaded snapshot for the readers to find, the way a
# recalled streak is. This program's own key, not the wire's.
EVENT_FINISHED_FIELD = "_checklist_finished"
FINISHED_LABEL = "Finished?"
# The event groups the question is never put to. An Overclock's runs
# refresh every day and its window says when it ends, so a full day is
# never in doubt.
NOT_ASKED_GROUPS = ("EVENT_OVERCLOCK",)
# The pair an answer is kept against on a row with no reading at all,
# which never moves: ticked, it stands until the event ends.
NOTHING_READ = (0, 0)

COUNTDOWN_STOP_PREFIX = "endsat:"
COUNTDOWN_FIXED, COUNTDOWN_EVENTS = "fixed", "events"
COUNTDOWN_ROWS = frozenset(
    key for _title, fixed, _shops, _events in COLUMNS
    for key, _label, widest in fixed
    if widest and widest.endswith(WIDEST_COUNTDOWN))

# **A column whose readings line up block by block** rather than down
# its whole length: the rows above its first shop, each shop, and the
# Events list each take a stop off their own words, and their deadlines
# one off their own readings -- so a long event name pushes nothing
# above it across, and nothing above it leaves the names a gap to
# clear. See `_value_blocks`.
SPLIT_COLUMNS = frozenset({"Other"})
# What a shop block's stop is tagged with, plus its heading's key.
VALUE_STOP_PREFIX = "valuestop:"

# **Rows whose first segment sits in a column of its own**, between the
# label and the values: the module rows' windows, `24h!` and `6d!`, with
# the count at the column's value stop. RIGHT-aligned, centred in the
# room between the rows' labels and the values, which `MIDDLE_WIDEST`
# guarantees is there. See `_column_geometry`.
MIDDLE_ROWS = frozenset({"modules_soon", "modules_week"})
MIDDLE_WIDEST = "24h!"
MIDDLE_STOP_TAG = "middlestop"

# **A shop product priced in another currency than its shop's says its
# price in such a column too**: `3 Prism Lens` beside the Prism Module
# shop's Lumina Lens, which the heading's total does not bill
# (`shop_currency`). In the shop heading's own colour, the price being
# the shop's (`SHOP_LABEL_COLOURS`), and at a stop of the shop's own --
# a tag per heading -- its widest price centred between its rows'
# labels and the values the same way. See `shop_prices_apart`.
PRICE_APART_WORDS = "%d %s"
MIDDLE_STOP_PREFIX = "middlestop:"

# Row key -> its price's words, for each product row priced apart from
# its shop. Filled as the rows are built and read when they are laid
# out, as `SHOP_TOTAL_RESERVE` is.
SHOP_PRICE_APART = {}


def countdown_group(key):
    """Which column of deadlines a row's countdown belongs in, or None.

    An event row is in the Events group whatever it reserves; every
    other row that reserves a countdown is in the one above the shops.
    A shop heading is in NEITHER -- its countdown hangs off its own
    words, at a stop of its own, and it is the boundary the two groups
    sit either side of.
    """
    if str(key).startswith(EVENT_KEY_PREFIX):
        return COUNTDOWN_EVENTS
    return COUNTDOWN_FIXED if key in COUNTDOWN_ROWS else None


def countdown_reserve(widest):
    """What a row reserves for its reading ALONE, countdown aside."""
    if not widest:
        return ""
    if widest == WIDEST_COUNTDOWN:
        return ""
    if widest.endswith(SEGMENT_GAP + WIDEST_COUNTDOWN):
        return widest[:-len(SEGMENT_GAP + WIDEST_COUNTDOWN)]
    return widest


def columns_for(raw, tracked=None, now=None, definitions=None):
    """The four columns' rows for one snapshot.

    The shop rows are rebuilt from the wire every time, so a product
    the game adds or a cap it changes reaches the tab with no edit.

    `tracked` is a predicate on a product id. **An untracked product
    sinks to the bottom of its own shop** rather than leaving the tab:
    the shop still sells it, and a row that vanished would read as a
    bug. Ticking it puts it back where the shop keeps it.

    `definitions` stands in for `shop_res_data` where the snapshot
    carries none. **A session's FIRST snapshot has none**: the capture
    saves as soon as the inventory arrives -- dozens of frames before
    the shops do -- so the row set would collapse the moment a capture
    started and come back on the next save. What is remembered is which
    rows EXIST; every reading still comes from the snapshot, so a row
    whose source has not arrived reads its dash.
    """
    if definitions and not shop_stock.definitions(raw):
        raw = dict(raw or {})
        raw[shop_stock.DEFINITIONS_FIELD] = definitions
    out = []
    for title, fixed, shops, events in COLUMNS:
        rows = list(fixed)
        reserve = []
        period = PERIOD_BY_COLUMN.get(title)
        # **The shop's own heading goes in whether or not its products
        # do.** A snapshot from before `shop_res_data` was captured
        # knows no products, and a column that emptied itself would
        # read as a broken tab rather than as data not yet arrived.
        for shop in shops if period else ():
            if shop_shut_for_now(shop, period, raw, now):
                # **The shop's place is kept, not its shelves.** What
                # stands where its heading stood is when the next
                # season opens -- a sentence, so it is the row's WORDS
                # and the row shows no reading of its own.
                waiting = next_disaster_words(raw, now)
                if waiting:
                    rows.append((NEXT_DISASTER_ROW, waiting, None))
                # Its width is kept too, off the newest season whose
                # shelves the wire still lists. See `COLUMN_RESERVE`.
                shelf = _shelf_season(raw)
                if shelf:
                    head = shop_head_key(shop, period)
                    SHOP_TOTAL_RESERVE[head] = shop_total_widest(
                        shop, period, raw, shelf)
                    reserve.append((head, shop_stock.SHOPS[shop],
                                    WIDEST_COUNTDOWN if head in COUNTDOWNS
                                    else None))
                    reserve.extend(shop_rows(shop, period, raw, shelf))
                continue
            head = shop_head_key(shop, period)
            SHOP_TOTAL_RESERVE[head] = shop_total_widest(shop, period, raw)
            rows.append((head, shop_stock.SHOPS[shop],
                         WIDEST_COUNTDOWN if head in COUNTDOWNS else None))
            products = shop_rows(shop, period, raw)
            apart = shop_prices_apart(shop, period, raw)
            for key, _label, _widest in products:
                if key in apart:
                    SHOP_PRICE_APART[key] = apart[key]
                else:
                    SHOP_PRICE_APART.pop(key, None)
            if tracked is not None:
                # Stable within each half: the shop's own order is kept
                # on both sides of the split, so ticking one product
                # moves that product and nothing else.
                products = ([row for row in products
                             if _row_tracked(tracked, row[0])]
                            + [row for row in products
                               if not _row_tracked(tracked, row[0])])
            rows.extend(products)
        if events:
            live = event_rows(raw, now)
            if live:
                rows.append((EVENT_KEY_PREFIX, events, None))
                rows.extend(live)
        COLUMN_RESERVE[title] = tuple(reserve)
        out.append((title, tuple(rows)))
    return tuple(out)


# The rows' face -- a point above the app's body text, this tab being
# read rather than scanned. The column HEADINGS are not this: they come
# from the shared helper and keep its own face.
#
# Everything the block is sized and spaced by is measured off this, so
# changing it moves the rows, the stops and the block's height
# together, the checkboxes' own widths included (`_checkbox_overhead`).
ROW_FONT = ("Segoe UI", 10)

# The Activities row: the day's points against the 100 its reward
# wants, and whether that reward has been claimed.
#
# **The CLAIM is `point_entity`**, which the game writes ONLY when the
# day's reward is claimed (`guide_system` / `point_reward`). Nothing
# rolls it at reset, so:
#
#   `day_id` == today  ->  claimed today, at `day_point`
#   `day_id` <  today  ->  yesterday's record, so today is unclaimed
#
# `day_point` belongs to `day_id`, not to now: the point total the
# claim was paid against, frozen there.
#
# **The POINTS are the day's tasks** (`DAILY_TASK_FIELD`): each one done
# today pays its share toward the 100, which the client states
# (`game_client.known_daily_tasks`). The points come in as the tasks
# are done, with no claim of their own, so a full day can wait on the
# reward's claim -- which is what the row's blinking orange says.
ACTIVITY_FULL = 100
POINT_FIELD = "point_entity"
ACTIVITY_READING = "%d/%d"
# The day's tasks: one row each, its `score` and the `issued_time` the
# game gives the day's row on its first progress. A row issued before
# the day's reset is a past day's, and pays nothing today.
DAILY_TASK_FIELD = "daily_achieve"

# The week's Activity, read as the day's is: `point_entity`'s `week_id`
# and `week_point` are the week's claim, and the week's tasks the
# points, each paying once its score reaches the client's count
# (`game_client.known_weekly_tasks`). A task row issued before the
# weekly reset is last week's.
ACTIVITY_WEEKLY_FULL = 1000
WEEKLY_TASK_FIELD = "weekly_achieve"

# The two weekly currencies, and the cap the game states for the second.
# The Card states one too -- four -- but a row that only ever reads
# `0`..`4` says as much without it, where Reason is spent in sevens and
# the ceiling is what says whether a run is affordable.
CHAOS_CURRENCY = 2000027        # Loot Certification Card
SORTIE_CURRENCY = 2000036       # Reason
SORTIE_CAP = 9
CHAOS_CAP = 4

# What each gains at the Sunday reset, and the ceiling that gain stops
# at. **Not on the wire in any form**: the game client states both
# (`currency_charge`, `_charge`), and these stand where it is not read.
# A week the wire has not reported yet reads as an expectation, marked
# with `EXPECTED_VALUE`, until a capture replaces it with the real
# figure. See `_weekly_stock`.
#
# The grants are the game's own wording, and they match what the
# account did: `total_amount` moved by exactly these across each of the
# last four week boundaries. The Card's grant equals its cap, which is
# why it reads as a reset to four rather than a top-up.
#
# **Neither cap is a hard one.** 60 Aether buys one of either with no
# limit on the exchanges, so a holding can sit above the cap and must
# not be pulled back down to it.
CHAOS_WEEKLY_GRANT = 4
SORTIE_WEEKLY_GRANT = 3

# The two windows the module rows count the Time-Limited Command
# Delegation Modules' copies in, every length of module together
# (`period_items.module_expiries`; a length the program has not met is
# counted too, and named for the maintainer to approve). ROLLING, from
# the moment the tab is drawn -- not to the game's next reset. A copy
# expires on the stamp it carries, its days after it was acquired, and
# no reset moves it.
#
# `(span in seconds, row key, words, unit, what the words divide by,
# blinks, steady)`. A row reads two segments: the words, taking (how
# long the last counted copy has, the unit), in a column of their own
# between the label and the values (`MIDDLE_ROWS`), then how many copies
# expire in that time, at the column's value stop. So `6h!  2` where
# both copies are due today -- the window bounds what is counted, the
# words say what is actually about to go.
#
# `blinks` are the bands that make the row blink, as `(more than, at
# most, state)` in hours left, None for no lower bound. Read top down:
# the first band holding a copy decides, so the seven-day row's red
# outranks its orange. A row with copies in none of them holds still in
# `steady`: orange for the seven-day row, its copies days away. Inside a
# day it is the 24-hour row that blinks, and the seven-day row holds
# still.
MODULE_WINDOWS = (
    (24 * 3600, "modules_soon", "%d%s!", "h", 3600,
     ((None, 24, SOON),), TODO),
    (7 * 24 * 3600, "modules_week", "%d%s!", "d",
     24 * 3600, ((24, 48, SOON), (48, 72, WARN_BLINK)), WARN),
)

# **Expiring Items**: every item held that the game will delete, in a
# block of its own along the foot of the tab. `period_items.expiring`
# finds them, every way a snapshot can say one is held. One line an
# item -- its name without the time-limited marker, how many are held,
# how long the soonest copy has -- soonest first, top to bottom from
# under the tallest column, and on into the next column once the room
# down to the window's foot runs out. See `ChecklistTab._fill_expiring`.
#
# An item a row above already counts is left out: every Delegation
# Module is the Weekly column's module rows (`period_items.module_items`).
EXPIRING_HEADING = "Expiring Items"
EXPIRING_KEY_PREFIX = "expiring:"
# The whole line blinks as its soonest copy runs out: red inside two
# days, orange inside a week. (seconds under which, the state), read
# top down. Before that only its countdown is coloured, the yellow
# every countdown on the tab takes while it has days to run (`LATER`).
EXPIRING_STATES = ((2 * 24 * 3600, SOON), (7 * 24 * 3600, WARN_BLINK))
EXPIRING_LATER = LATER
# What the block says holding none, dim. A snapshot with no inventory
# at all reads `NO_DATA` instead: nothing held and nothing read are
# different answers.
EXPIRING_NONE = "None"
# What hovering an item's name says it does. Keyed on the name the line
# shows, so every copy of an item shares its words: a Core sold outright,
# one marked Time-Limited, and one a later season adds under a new id. An
# item not named here is listed without a tip.
EXPIRING_TIP_PREFIX = "expiringtip:"
EXPIRING_TIPS = {
    "Core of the Reverse": "Duplicate",
    "Core of Annihilation": "Remove",
    "Colorless Core": "Common Epiphany",
    "Abyssal Core": "Divine Epiphany",
    "Core of Archetype": "Add missing Signature Card",
    "Core of Potential": "Signature Epiphany",
    "Core of Variables": "Random Equipment",
    "Core of Phase": "Equipment",
    "Core of Resonance": "Add Neutral Card",
    "Core of Mutation": "Add Mutation effect to deck",
    "Diallos's Radiance": "Diallos's Divine Epiphany",
    "Vytor's Bloodletting": "Vytor's Divine Epiphany",
    "Nihilum's Encroachment": "Nihilum's Divine Epiphany",
    "Kyrken's Embrace": "Kyrken's Divine Epiphany",
    "Sekred's Ember": "Sekred's Divine Epiphany",
    "Caligo's Judgment": "Caligo's Divine Epiphany",
}

# The town's daily block: the coffee flag and the day's Communication
# Passes. **Neither carries a date of its own**, so nothing in them
# says which day they belong to -- and a snapshot taken yesterday read
# as a coffee already drunk today, green, for as long as the app was
# left open.
#
# `town_visit_reset_time` is the block's own stamp: the moment the
# game granted the day, lazily, at the first login after the reset. A
# block stamped before the LAST reset belongs to a day that is over,
# and everything in it is a past day's answer.
DAY_BLOCK_PATH = ("characters", "town_data", "day_changeable_data")
DAY_BLOCK_STAMP = "town_visit_reset_time"

# Today's coffee: a CAPABILITY, so the row inverts it. The two words
# are the whole of what that row says.
COFFEE_TODO = "Go drink!"
COFFEE_DONE = "Tasty~"

# The Arkhianon Supply. Its own record carries the pass level and the
# week's EXP; the missions are rows in `mission_entities`, and a row's
# `complete_time` is set when its REWARD IS CLAIMED, not when the task
# is finished -- which is what a checklist wants to know.
#
# The three daily ids were established by claiming them one at a time
# and reading the id off the request. **The weekly set is not here**:
# only one of the twelve has been identified, so the weekly row counts
# EXP instead, which needs no id at all.
PASS_FIELD = "season_pass_entity"
PASS_LIST_FIELD = "season_pass_entities"
PASS_MISSION_FIELD = "mission_entities"
PASS_MISSION_PREFIX = "pass_mission"
PASS_WEEK_EXP_FULL = 10000
PASS_LEVEL_FULL = 70

# How many daily missions the pass hands out, and which they are: the
# LOWEST numbered, `_01` through `_06`. The count is not derivable from
# the wire -- the game issues a mission lazily, so the rows carrying
# today's `issued_time` are the ones handed out so far and counting them
# understates the day. The client states it, a pass's missions that
# reset daily (`_pass_limits`); this stands where it is not read.
#
# **Being issued today does not make a mission daily.** A patch added
# `pass_mission_008_28`, a one-off issued and claimed the same day,
# which a test on `issued_time` counted as a seventh daily and read a
# five-of-six day as finished. The number is what separates them; the
# season in the middle of the id changes and this does not.
PASS_DAILY_COUNT = 6

# The stage whose per-period run limit IS the Simulation Challenges,
# and how many runs a week allows. Same shape as a shop row: `count` is
# the runs TAKEN and `reset_time` is when it last moved, so it goes
# stale across a reset the same way.
SIMULATION_FIELD = "stage_limit_entities"
SIMULATION_STAGE = "content_boss"
SIMULATION_RUNS = 3

# Today's Chaos Delegation, read off the free daily entry it costs.
# Holding one means the run is still there to do.
#
# **`last_update` does not answer this**, though it looks as though it
# should: the daily entry is GRANTED lazily, at the first login after
# the reset, and the grant stamps that field exactly as spending it
# does. In one capture the balance went 0 -> 1 six seconds after login
# with `last_update` jumping to 19:45 against an 18:00 reset -- nothing
# had been run, and a reading off the stamp alone said it had.
#
# So the balance is the reading, and the stamp only settles the case it
# cannot: an empty balance from BEFORE the day's reset is a grant that
# has not happened yet, not an entry that was spent.
DELEGATION_CURRENCY = 2000048
DELEGATION_PATH = ("characters", "currencies", str(DELEGATION_CURRENCY))
DELEGATION_TODO = "Go run!"
DELEGATION_DONE = "Done"

# The Basin of Hyperspace. Its progress is its OBJECTIVES, not its
# stages: `mission_seasson_entities` (the game's own spelling) holds
# them per Basin season, and a scored row is one done.
#
# **Two seasons run at once**, and the game shows one figure. The row
# reports the LEAST complete of them -- the one with work left -- so a
# fresh season shows through beside a finished one. With all of them
# done every choice reads the same.
BASIN_FIELD = "mission_seasson_entities"

# How many of a Basin season's star rewards have been claimed, one row
# per season keyed by the season id. The objectives and the rewards are
# separate: every objective can be scored with none of the rewards
# taken, and that is not a finished row.
BASIN_REWARD_FIELD = "reward_entities"

# The Full-Scale Offensive: one `remnants_entities` row per stage, each
# with a `star_count` out of three and a `best_score`. Three stages of
# three stars is the nine the screen shows, and the denominator is
# counted from the rows so a fourth stage needs no edit.
#
# **A boss has no row until it is fought**, so a new Offensive's board
# starts empty. The standings history keeps each past Offensive's
# fought stages, and the most any of them had stands in for the bosses
# not fought yet -- never fewer than the three every notice has
# announced, which is also the whole answer for an account with no
# history. See `_offensive`.
OFFENSIVE_FIELD = "remnants_entities"
OFFENSIVE_HISTORY_FIELD = "remnants_rankings"
OFFENSIVE_STANDING_FIELD = "remnants_entity"
OFFENSIVE_STARS = 3
OFFENSIVE_BOSSES = 3

# The Zero System Chaos Matrix: `reward_level` is how far up its reward
# track the account has claimed, out of a hundred. The same record's
# `chaos_orb_count` is the currency it is claimed with, which is a
# balance rather than a task and has no row.
MATRIX_FIELD = "zero_orb_entity"
MATRIX_LEVELS = 100

# The Galactic Disaster's weekly CHAOS progress, and its ceiling. The
# score is not capped on the wire -- `week_clear_score` reads 8000 with
# the screen showing 8000/8000 -- so the cap is the client's for the
# live season (`disaster_season`'s `max_clear_score`), else this, and
# the display clamps to it.
DISASTER_FIELD = "disaster_entities"
CHAOS_PROGRESS_FULL = 8000

# The Great Rift's weekly score. The standings nest season -> rank
# slot -> record, and the threshold that pays out rides in the same
# record once the week's reward is claimed -- it reads 0 before that.
# `GREAT_RIFT_TARGET` is what stands in where it is 0 or absent.
GREAT_RIFT_FIELD = "disaster_boss_rank_entities"
# From season 5 the score is the boss's row, the rank row reading 0:
# both are read, each nested season -> slot -> record.
GREAT_RIFT_BOSS_FIELD = "disaster_boss_reward_entities"
GREAT_RIFT_TARGET = 600000

# The standings spell the week stamp their own way, where every other
# weekly record uses `WEEK_STAMP`.
GREAT_RIFT_WEEK_STAMP = "score_week_id"

# A Joint Operation's weekly Operation Points: `{operation: {res_id:
# row}}`, the operation the `MULTIPLAY_SEASON` window running. Each of
# the week's reward tiers is a row whose `score` is the week's points,
# all of them alike, and whose `issued_time` says which week they are:
# a row from before the weekly reset is last week's, and the week has
# none yet. The tiers are the client's `MULTI_WEEKLY_POINT` rows
# (`multiplay_weekly`), else these, and the top one is the week's full.
# A tier belongs to the operation its id begins with, less `multiplay_`.
# `issued_time` is when a row was first issued, never moved by progress
# (as a Galactic Disaster achievement's), so the reading takes a weekly
# row as issued anew each week.
MULTIPLAY_FIELD = "multiplay_achievement_entities"
MULTIPLAY_GROUP = "MULTIPLAY_SEASON"
MULTIPLAY_PREFIX = "multiplay_"
CORE_BREAK = "multiplay_core_break_s001"
CORE_BREAK_TIERS = {"core_break_s001_%d" % n: 1000 * n for n in range(1, 6)}

# **The maximums above are the game client's where it states them**
# (`game_client.known_limits`), and these figures stand where it does
# not -- a client the program cannot read, an id it does not hold.
# `limit_mismatches` lists where the two part, which run from source the
# launch says. The day's Communication Passes are `excursions`' own
# figures, held the same way.


def _limit(kind, key=None):
    """The game client's figure for one of the maximums above, or None
    where it states none and this module's stands. `key` picks within a
    kind kept by id: a pass, a season, an Offensive, a reward track."""
    held = game_client.known_limits().get(kind)
    if key is None:
        return None if isinstance(held, dict) else held
    return held.get(key) if isinstance(held, dict) else None


def _charge(res_id, grant, cap):
    """(what a week adds to `res_id`, the cap it adds up to): the
    client's, else `grant` and `cap`."""
    stated = _limit("charges", str(res_id))
    return (stated[0], stated[1]) if stated else (grant, cap)


def _pass_limits(pass_id):
    """(a pass's weekly EXP, its top level, its daily missions): the
    client's for `pass_id`, else this module's."""
    stated = _limit("passes", pass_id) if pass_id else None
    return tuple(stated) if stated else (
        PASS_WEEK_EXP_FULL, PASS_LEVEL_FULL, PASS_DAILY_COUNT)


def limit_mismatches(raw=None, now=None):
    """Lines naming each maximum the game client states otherwise than
    this module, and each Supply round `SUPPLY_ROUNDS` dates otherwise
    than the client's offsets do: what the maintainer updates, the tab
    already reading the client's.

    With `raw`, the ids the snapshot has live -- its pass, its season,
    its Offensive, its reward track; without, every id the client holds
    but the Chinese server's (`_ch_`), which runs its own."""
    now = time.time() if now is None else now
    out = []

    def compare(what, ours, theirs):
        if theirs is not None and theirs != ours:
            out.append(f"{what}: {ours} here, {theirs} in the client")

    def keys(kind, live):
        held = game_client.known_limits().get(kind)
        if not isinstance(held, dict):
            return []
        if raw is not None:
            return [live] if live in held else []
        return sorted(key for key in held if "_ch" not in key)

    compare("ACTIVITY_FULL", ACTIVITY_FULL, _limit("activity"))
    compare("ACTIVITY_WEEKLY_FULL", ACTIVITY_WEEKLY_FULL,
            _limit("activity_weekly"))
    for res_id, grant, cap, names in (
            (CHAOS_CURRENCY, CHAOS_WEEKLY_GRANT, CHAOS_CAP,
             ("CHAOS_WEEKLY_GRANT", "CHAOS_CAP")),
            (SORTIE_CURRENCY, SORTIE_WEEKLY_GRANT, SORTIE_CAP,
             ("SORTIE_WEEKLY_GRANT", "SORTIE_CAP"))):
        stated = _limit("charges", str(res_id))
        if stated:
            compare(names[0], grant, stated[0])
            compare(names[1], cap, stated[1])
    live_pass = _live_pass(raw, now).get("res_id") if raw else None
    for pass_id in keys("passes", live_pass):
        for name, ours, theirs in zip(
                ("PASS_WEEK_EXP_FULL", "PASS_LEVEL_FULL", "PASS_DAILY_COUNT"),
                (PASS_WEEK_EXP_FULL, PASS_LEVEL_FULL, PASS_DAILY_COUNT),
                _limit("passes", pass_id), strict=True):
            compare(f"{name} ({pass_id})", ours, theirs)
    compare("SIMULATION_RUNS", SIMULATION_RUNS,
            _limit("simulation", SIMULATION_STAGE))
    live, _window = (schedules.live(COUNTDOWNS["offensive"], raw, now)
                     if raw else (None, None))
    for define in keys("offensives", live):
        bosses, stars = _limit("offensives", define)
        compare(f"OFFENSIVE_BOSSES ({define})", OFFENSIVE_BOSSES, bosses)
        compare(f"OFFENSIVE_STARS * OFFENSIVE_BOSSES ({define})",
                OFFENSIVE_STARS * OFFENSIVE_BOSSES, stars)
    track = ((raw.get(MATRIX_FIELD) or {}).get("reward_list_id")
             if raw and isinstance(raw.get(MATRIX_FIELD), dict) else None)
    for list_id in keys("matrix", track):
        compare(f"MATRIX_LEVELS ({list_id})", MATRIX_LEVELS,
                _limit("matrix", list_id))
    for season in keys("disaster_weekly", _live_season(raw) if raw else None):
        compare(f"CHAOS_PROGRESS_FULL ({season})", CHAOS_PROGRESS_FULL,
                _limit("disaster_weekly", season))
    compare("GREAT_RIFT_TARGET", GREAT_RIFT_TARGET, _limit("rift_target"))
    compare("CORE_BREAK_TIERS", CORE_BREAK_TIERS,
            _operation_tiers(CORE_BREAK) or None)
    compare("excursions.VISIT_TICKETS", excursions.VISIT_TICKETS,
            _limit("visit_tickets"))
    research = game_client.known_limits().get("visit_research")
    compare("excursions.VISIT_RESEARCH", excursions.VISIT_RESEARCH,
            research if isinstance(research, dict) and research else None)
    for season, days in sorted(SUPPLY_ROUNDS.items()):
        stated = _client_rounds(raw, season) if raw else None
        if stated is None:
            continue
        theirs = tuple(datetime.fromtimestamp(t, UTC).strftime(
            "%Y-%m-%d") for t in stated)
        compare(f"SUPPLY_ROUNDS[{season!r}]", tuple(days), theirs)
    return out


# What a value reads before any snapshot has reached the tab. NOT `0`,
# which is what an untouched day reads: nothing claimed and nothing
# recorded are different answers.
NO_DATA = "-"

# What separates one row from the next, as `spacing1` on every line
# after the first. A lever a rendered distance short of the rule: a
# Text line's own box already carries part of the pitch, and unlike a
# padding this cannot go negative.
ROW_PITCH = 4           # spacing: exception -- label row -> label row -- run, run ↕

# The same, for a row whose label is a CHECKBOX. Its own lever because
# a checkbox is taller than a text line, so the two cannot answer to
# one number.
#
# **This is the distance between the boxes, and a checkbox paints
# inset from its own**, so what the eye sees is this plus that inset
# twice over. Measured: the box-to-box gap is exactly `spacing1`,
# with nothing else of the widget's in it.
CHECKBOX_PITCH = 2      # spacing: exception -- label row -> label row -- checkbox, checkbox ↕

# And the FIRST product of a shop, which sits under the heading's words
# rather than under another box. A heading's ink stops at its baseline
# where a checkbox's stops at its own edge, so the same `spacing1`
# reads two wider there -- this is the two, given back.
CHECKBOX_UNDER_HEAD = 0  # spacing: exception -- label row -> label row -- heading, checkbox ↕

# What sets a block apart from the rows around it: extra space on the
# row that crosses a BOUNDARY -- the first row of a shop or of the
# Events list, and the first ordinary row after one.
#
# **Charged once per boundary, and only above.** Paying it below a
# block as well doubled it wherever two blocks touch, which on this tab
# is most of them -- every shop is followed by another. And the row at
# the TOP of a column crosses nothing: the Monthly column starts on a
# shop, and charging it there dropped that column below the other
# three for a gap with nothing on the other side of it.
BLOCK_PAD = 4           # spacing: exception -- label row -> label row -- run, run ↕

# And the same boundary crossed from a CHECKBOX row, which needs two
# more to read the same. Measured across every boundary on the tab: a
# heading under an ordinary row sat at 16 and one under a shop product
# at 14, the widget's ink reaching lower in its line than a glyph's
# does. Both are the one distance the eye is meant to see.
BLOCK_PAD_FROM_BOX = 6  # spacing: exception -- label row -> label row -- run, run ↕

# **A row with a checkbox at the END of it stands taller than its
# words.** The widget sets the line's height and its ink sits inside
# that, so the gap above such a row and the gap below it each read a
# pixel wider than the same `spacing1` between two rows of text.
# Measured down the Events block: 13 under a heading, 14 between two
# asking rows, 13 back to a row that is not asking, 12 between two
# that are not.
BOX_ROW_SLACK = 1

# A shop heading opening with one of these breaks after it, the shop's
# own name on a second line: the prefix says only that the row is a
# shop, or which menu holds it, and on one line with the name it made
# the heading -- and the total and countdown hanging off its words --
# the widest thing in its column. The longest that fits is taken, so
# list a longer one before the one it starts with. See `_label_lines`.
HEAD_BREAKS = ("Shop - Integrated Supply Exchange - ", "Shop - ")
# The second line's tag. Its `spacing1` is nothing: the two lines of
# one heading sit at the face's own line spacing, as a wrapped label's
# do, rather than a row's pitch apart. Not a gap between two rows, so
# no rule's.
HEAD_LINE_TAG = "headline"
HEAD_LINE_PITCH = 0

# What each line tag's `spacing1` is set from. The tags are configured
# on the Text and `_block_height` has to add the same numbers up, so
# one table serves both -- a pitch changed in one place and not the
# other sizes the block for rows it does not draw, and Tk clips the
# difference off the bottom without a word.
ROW_TAG_PITCH = {"row": ROW_PITCH, "blockrow": ROW_PITCH + BLOCK_PAD,
                 "boxblockrow": ROW_PITCH + BLOCK_PAD_FROM_BOX,
                 "boxrow": CHECKBOX_PITCH,
                 "boxheadrow": CHECKBOX_UNDER_HEAD,
                 # An ordinary row beside one asking `Finished?`, and
                 # one between two of them. See `BOX_ROW_SLACK`.
                 "row_beside_box": ROW_PITCH - BOX_ROW_SLACK,
                 "row_between_boxes": ROW_PITCH - 2 * BOX_ROW_SLACK,
                 HEAD_LINE_TAG: HEAD_LINE_PITCH}

# A row's words against its value, which is a left TAB STOP. A lever
# short of the rule, the words stopping inside their own advance.
#
# **A shop heading's total hangs off the same lever**, at a stop of its
# own so that it follows the heading's words rather than the column --
# see `_head_stop`.
LABEL_TO_VALUE = 6      # spacing: label ↔ its element -- run, run ↔

# The heading of a column against the first row under it. The gap runs
# from the heading's BASELINE to the row's CAPITAL, with the heading's
# box below its baseline and the row's box above its capital both
# inside it -- so most of the distance is already spent before this
# lever adds anything, and it cannot go below zero to take any back.
HEADING_GAP = 2         # spacing: exception -- panel ↕ unrelated label -- heading, frame ↕

# What a Text puts around its own content, both sides together. Its
# `width` is in CHARACTERS and this block is sized in pixels, so the
# holder is fixed and the Text fills it.
TEXT_INSET = 2

# Expiring Items' columns side by side: the end of one column's widest
# countdown against the next column's names. Each column is as wide as
# its own lines, so the columns sit left-aligned at this distance
# rather than spread across the tab.
EXPIRING_COLUMN_GAP = 16  # spacing: control group ↔ control group -- run, run ↔
# The tallest column's last row against the Expiring Items heading
# under it: the 16 that sets a block apart from the rows around it on
# this tab (`BLOCK_PAD`), the heading opening a block of its own. On
# top of the columns' own bottom pad.
#
# **Two levers, as the tab's block division has**: a column ending on
# a shop product needs two more, the checkbox's ink reaching lower in
# its line than a row of words does (`BLOCK_PAD_FROM_BOX`).
EXPIRING_GAP = 5  # spacing: exception -- label row -> label row -- run, heading ↕
EXPIRING_GAP_FROM_BOX = 7  # spacing: exception -- label row -> label row -- checkbox, heading ↕
# The least room between the block's last line and the window's foot,
# which is where a column stops and the next begins. A FLOOR: the lines
# come whole, so the room left is this plus whatever the last one did
# not fit into. The whole rule's distance, no container around the
# block padding the tab's foot.
EXPIRING_BOTTOM = 4  # spacing: minimum -- content frame -> content frame -- frame, frame ↕

# What a shop heading's total is tagged with, plus the heading's key.
# Each heading gets a tab stop of its OWN -- the stop is a tag option
# and a tag is shared by every line that carries it, so one stop per
# heading means one tag per heading.
SHOP_STOP_PREFIX = "headstop:"


def _head_stop(font, label):
    """Where a shop heading's total starts, in pixels from the left.

    Off the heading's OWN words rather than off the column's
    label/value stop: the total belongs to the shop it names, not to
    the column of readings beside it. Same lever and so the same gap,
    which is why a heading that IS its column's longest label lands on
    that stop exactly -- there is nowhere else the gap could put it.
    """
    # spacing: label ↔ its element -- run, run ↔
    return font.measure(label) + px(TEXT_INSET + LABEL_TO_VALUE)


def _label_lines(key, label):
    """A row's words as drawn, one string per line: a shop heading
    opening one of `HEAD_BREAKS` takes two, the shop's own name on the
    second. Everything that hangs off a row's words hangs off its LAST
    line."""
    if key.startswith(SHOP_HEAD_PREFIX):
        for prefix in HEAD_BREAKS:
            if label.startswith(prefix) and label[len(prefix):].strip():
                return (prefix.rstrip(), label[len(prefix):])
    return (label,)


def _value_lines(drawn):
    """The line each drawn row's reading sits on, its words' last
    (`_label_lines`). A patch rewrites a reading by its line, and a row
    whose words take two lines moves every row after it down one."""
    out, line = [], 0
    for (key, label, *_rest), *_tags in drawn:
        line += len(_label_lines(key, label))
        out.append(line)
    return out


def _value_blocks(rows):
    """{row key: the block its reading lines up in}, for a column in
    `SPLIT_COLUMNS`: `COUNTDOWN_FIXED` above the first shop, a shop
    heading's key for that shop and its products, `COUNTDOWN_EVENTS`
    for the Events list. The two countdown groups ARE two of the
    blocks, so a group's deadlines are measured off its block's stop."""
    out, block = {}, COUNTDOWN_FIXED
    for key, _label, _widest in rows:
        if key.startswith(SHOP_HEAD_PREFIX):
            block = key
        elif key.startswith(EVENT_KEY_PREFIX):
            block = COUNTDOWN_EVENTS
        out[key] = block
    return out


def _column_geometry(font, title, rows, overhead, reserve=None):
    """(the Text's own stop, the block's width, {tag: its tab stops})
    for one column's rows. `overhead` is how far a checkbox row's
    words start from its edge (`ChecklistTab._checkbox_overhead`), and
    `reserve` the rows sized for but not drawn, `COLUMN_RESERVE`'s by
    default.

    The words, plus a column reserved for the widest reading any row
    can show. RESERVED rather than fitted: a column that sized to its
    content would move every row's words the moment a figure gained a
    digit. A shop product's label is a CHECKBOX, so it reaches further
    right than its words alone say.

    **A shop HEADING never votes on either.** Its whole line hangs off
    its own words -- its total, then its countdown -- and `reach` is
    what accounts for it, so a heading that votes is counted twice:
    once in the column of readings it does not use and once where it
    actually sits. The column then reserves room for `99d left`
    beside `600/600` as well as where the heading draws it, and nothing
    looks wrong until the tab outgrows its window. A row showing NO
    value has no say either, for the same reason; shop PRODUCTS do,
    their counts being in that column. A shut shop's shelves vote as if
    drawn: `COLUMN_RESERVE`.

    In a column of `SPLIT_COLUMNS` each block of `_value_blocks` takes
    its own stop off its own voters, and the block is as wide as the
    widest of them.
    """
    measure = list(rows) + list(COLUMN_RESERVE.get(title, ())
                                if reserve is None else reserve)
    votes = [(key, label, w) for key, label, w in measure
             if w and not key.startswith(SHOP_HEAD_PREFIX)]
    blocks = _value_blocks(measure) if title in SPLIT_COLUMNS and votes \
        else {}
    groups = {}
    for key, label, w in votes or measure:
        groups.setdefault(blocks.get(key), []).append((label, w, key))
    # spacing: label ↔ its element -- run, run ↔
    gap = px(TEXT_INSET + LABEL_TO_VALUE)
    # A row of `MIDDLE_ROWS` needs its label, a label's gap and the
    # widest middle segment before its block's values can start; a shop
    # row priced apart, its price (`SHOP_PRICE_APART`).
    # spacing: label ↔ its element -- run, run ↔
    middle = px(LABEL_TO_VALUE) + font.measure(MIDDLE_WIDEST)
    priced = {key: SHOP_PRICE_APART[key] for key, _l, _w in measure
              if key in SHOP_PRICE_APART}
    # spacing: label ↔ its element -- checkbox, run ↔
    beside = {key: px(LABEL_TO_VALUE) + font.measure(words)
              for key, words in priced.items()}
    stops, widest = {}, {}
    for block, members in groups.items():
        stops[block] = gap + max(
            font.measure(_label_lines(key, label)[-1])
            + (overhead if _is_shop(key) else 0)
            + (middle if key in MIDDLE_ROWS else 0) + beside.get(key, 0)
            for label, _w, key in members)
        widest[block] = max([font.measure(w) for _l, w, _k in members if w]
                            or [0])
    first = next((blocks.get(key) for key, _l, _w in rows
                  if blocks.get(key) in stops), None)
    default = stops.get(COUNTDOWN_FIXED, stops.get(first, next(
        iter(stops.values()))))
    tags = {VALUE_STOP_PREFIX + block: (at,) for block, at in stops.items()
            if block and str(block).startswith(SHOP_HEAD_PREFIX)}
    # The middle column: right-aligned at the edge that centres its
    # widest segment between the rows' labels and their values.
    centred = [(font.measure(label), stops.get(blocks.get(key), default))
               for key, label, _w in rows if key in MIDDLE_ROWS]
    if centred:
        words, base = max(centred)
        tags[MIDDLE_STOP_TAG] = (
            round((words + base + font.measure(MIDDLE_WIDEST)) / 2),
            "right", base)
    # And a shop's rows priced apart, at a stop of the shop's own: its
    # widest price centred between those rows' checkboxes and the value
    # stop they share.
    heads = _value_blocks(rows)
    for head in sorted({heads[key] for key, _l, _w in rows if key in priced}):
        members = [(key, label) for key, label, _w in rows
                   if key in priced and heads[key] == head]
        words = max(font.measure(label) + overhead for _k, label in members)
        wide = max(font.measure(priced[key]) for key, _l in members)
        base = stops.get(blocks.get(members[0][0]), default)
        tags[MIDDLE_STOP_PREFIX + head] = (
            round((words + base + wide) / 2), "right", base)
    content = max(stops[block] + widest[block] for block in stops)
    # **A shop heading's line is outside those columns**, hanging off
    # its own words: its total, then its reserve, then anything else
    # the heading shows. So the block is as wide as whichever reaches
    # further, the readings at their stops or the longest heading here.
    reach = 0
    for key, label, w in measure:
        if not key.startswith(SHOP_HEAD_PREFIX):
            continue
        own = _head_stop(font, _label_lines(key, label)[-1])
        total = font.measure(SHOP_TOTAL_RESERVE.get(key, SHOP_TOTAL_FALLBACK))
        reach = max(reach, own + total + (font.measure(w) if w else 0))
        # Two stops, both the heading's own: the total, and whatever
        # follows it. **The second cannot be the column's stop.** A
        # total is wider than the gap between a heading and that stop,
        # so a tab aiming there is already behind the cursor -- and Tk
        # then falls through to a spacing of its own devising, which is
        # not a thing to lay a gap on.
        tags[SHOP_STOP_PREFIX + key] = (own, own + total)
    # **A stop per group of countdowns**, measured against that group's
    # own readings: the rows above the shops and the Events block below
    # them each line their deadlines up on their own, so a long reading
    # in one does not push the other's across. See `countdown_group`.
    #
    # The gap before the column is the width of `SEGMENT_GAP` in the
    # rows' own face, MEASURED rather than scaled: the font scaling has
    # already carried it, and two spaces is the narrowest a reading and
    # a deadline may sit.
    for group in sorted({countdown_group(key) for key, _l, _w in rows}
                        - {None}):
        base = stops.get(group, default)
        reserve = max([font.measure(countdown_reserve(w))
                       for key, _l, w in rows
                       if countdown_group(key) == group] or [0])
        at = base + reserve + font.measure(SEGMENT_GAP)
        if group == COUNTDOWN_EVENTS:
            # **And the Events group has one more**, for the
            # `Finished?` box at the end of a row whose ceiling nothing
            # proves. Room is reserved whether or not any row is asking
            # today: a column that widened the moment a question opened
            # would move every row beside it. The box ends the line, so
            # its trailing pad is inside the block: short of it, the
            # last glyph is what the holder clips.
            box = at + font.measure(WIDEST_COUNTDOWN) \
                + font.measure(SEGMENT_GAP)
            tags[COUNTDOWN_STOP_PREFIX + group] = (base, at, box)
            reach = max(reach, box + font.measure(FINISHED_LABEL)
                        + overhead + px(CHECKBOX_TRAIL))
        else:
            tags[COUNTDOWN_STOP_PREFIX + group] = (base, at)
            reach = max(reach, at + font.measure(WIDEST_COUNTDOWN))
    return default, max(content, reach), tags


def expiring_rows(raw, now):
    """[(row key, segments)] for the Expiring Items block, soonest first
    and by name among equals: each item's bare name, how many are held,
    and how long its soonest copy has. Inside a week all three take the
    line's blink (`EXPIRING_STATES`); before that the countdown alone is
    yellow (`EXPIRING_LATER`). An item nothing dates reads `NO_DATA` for
    its time, plain, after the dated ones.

    Where nothing is held, one row keyed `EXPIRING_KEY_PREFIX` alone,
    saying `EXPIRING_NONE`; `NO_DATA` where the snapshot holds no
    inventory to say either way.
    """
    if not (raw or {}).get("inventory"):
        return [(EXPIRING_KEY_PREFIX, ((NO_DATA, UNKNOWN),))]
    modules = period_items.module_items(raw["inventory"], item_name)
    lines = []
    for res_id, (count, end) in period_items.expiring(
            raw, now, item_name).items():
        if res_id in modules:
            continue
        name = period_items.bare_name(item_name(res_id)) or str(res_id)
        left = None if end is None else end - now
        state = UNKNOWN if left is None else next(
            (state for under, state in EXPIRING_STATES if left < under),
            UNKNOWN)
        words = NO_DATA if left is None else countdown_words(left)
        late = EXPIRING_LATER if left is not None and state is UNKNOWN \
            else state
        lines.append(((left is None, left or 0, name.casefold(), res_id),
                      EXPIRING_KEY_PREFIX + str(res_id),
                      ((name, state), (str(count), state), (words, late))))
    if not lines:
        return [(EXPIRING_KEY_PREFIX, ((EXPIRING_NONE, MUTED),))]
    return [(key, segments) for _order, key, segments in sorted(lines)]


def expiring_layout(font, rows, per_column):
    """(the lines, the Text's tab stops, its width) for the Expiring
    Items block: `rows` as `expiring_rows` gives them, `per_column` to
    a column, top to bottom and then on into the next.

    A line holds one row from each column, every field after its first
    reached through a tab. **Each column's stops are its own**: its
    widest name and the label gap, then its widest count and the gap a
    reading keeps from its countdown (`SEGMENT_GAP`, measured), then
    its widest countdown -- and the next column's names start
    `EXPIRING_COLUMN_GAP` after that. So every column is as wide as
    what it holds and the columns sit left-aligned, not spread. FITTED
    rather than reserved, which is what holds the gap between columns
    to its lever; a column whose widest countdown loses a digit moves
    the ones to its right by that digit.
    """
    per_column = max(1, per_column)
    columns = [rows[at:at + per_column]
               for at in range(0, len(rows), per_column)]
    lines = [[column[index] for column in columns if index < len(column)]
             for index in range(min(per_column, len(rows)))]
    stops, start, end = [], 0, 0
    for at, column in enumerate(columns):
        if at:
            # spacing: element and its label ↔ element and its label -- run, run ↔
            start = end + px(EXPIRING_COLUMN_GAP)
            stops.append(start)
        fields = max(len(segments) for _key, segments in column)
        widest = [max([font.measure(segments[field][0])
                       for _key, segments in column
                       if field < len(segments)] or [0])
                  for field in range(fields)]
        edge = start
        for field, wide in enumerate(widest):
            if field == 1:
                # spacing: label ↔ its element -- run, run ↔
                edge += px(TEXT_INSET + LABEL_TO_VALUE)
                stops.append(edge)
            elif field:
                edge += font.measure(SEGMENT_GAP)
                stops.append(edge)
            edge += wide
        end = edge
    return lines, tuple(stops), end + px(TEXT_INSET)


class ChecklistTab(BaseTab):
    """The recurring-task columns."""

    def __init__(self, parent, context):
        super().__init__(parent, context)
        # (Text, rows) per column heading, for the refresh to rewrite,
        # and the row set they were built for. A snapshot that changes
        # the set -- a shop gaining a product -- rebuilds them.
        self.column_texts = {}
        # **Kept PER COLUMN, and that is what stops the tab flashing.**
        # A redraw that rewrote all four destroyed and recreated every
        # embedded checkbox each time a capture saved or a box was
        # ticked. `_rendered` is what each column actually has drawn in
        # it, and the only thing a redraw is decided on: identical
        # leaves it alone, a reading moved patches that line, anything
        # else builds the column again.
        self._rendered = {}
        # The shop checkboxes embedded in each column, so a toggle can
        # find the widget it came from. Not owned: Tk destroys an
        # embedded window along with the Text holding it.
        self._boxes = {}
        # The last `shop_res_data` seen. A capture's first snapshot is
        # written before the shops arrive, and without this the whole
        # shop half of the tab vanishes until the next save.
        self._definitions = None
        # The countdown beside each period column's heading, and each
        # column's heading frame, whose width `_name_room` counts.
        self._period_labels = {}
        self._heads = {}
        # The tab width the event names were last fitted to, the height
        # the Expiring Items columns were, and the refit waiting for a
        # drag to stop. See `_follow_width`.
        self._fitted_width = None
        self._fitted_height = None
        self._width_after = None
        # What the Expiring Items block has drawn, which a redraw is
        # decided on as a column's is. See `_fill_expiring`.
        self._expiring_drawn = None
        # {tag: its tip's words} for the Expiring Items names given a
        # tip so far. See `_expiring_tip`.
        self._expiring_tips = {}
        # How tall a line holding a checkbox is. See `_checkbox_line`.
        self._box_line = None
        self._box_overhead = None
        # The full name behind a shortened product row, and the rates
        # behind a shop heading. One instance serves every target.
        self._tips = Tooltip(self.colors)
        # heading key -> the (label, value) rows its tip shows. Read at
        # HOVER time rather than at bind time, so a tip put on a tag
        # when the column was built still says what the tab says now.
        self._shop_tips = {}
        # event row key -> the whole name its row cuts short. See
        # `_name_room`.
        self._event_tips = {}
        # {row key: (claimed, total, ticked)} for the event rows the
        # `Finished?` question is open on. See `_mark_finished`.
        self._finishable = {}
        # The blink: which of `BLINK_COLOURS` is showing, the pending
        # step, and the heading labels in their last day. See `SOON`.
        self._blink_phase = 0
        self._blink_after = None
        self._blink_labels = []
        self.setup_ui()
        # Drawn once with nothing, so the tab is its rows rather than a
        # blank before the first capture.
        self.refresh_checklist()

        # And again whenever the tab is shown. **NOT redundant with the
        # load paths:** a refresh while another tab is showing records
        # and skips the drawing, and this is what draws it.
        self.when_shown(self.refresh_checklist)

    # ------------------------------------------------------------ blink

    def _blink_ink(self, state=SOON):
        """The colour a blinking `state` is drawn in at this step of the
        blink. See `BLINKING`."""
        name = BLINKING[state][self._blink_phase]
        return self.colors.get(name, name)

    def _blink_restart(self, readings):
        """Run the blink while anything on the tab blinks, from its
        bright step; stop it, on the bright step, while nothing does.

        Restarted on every draw rather than left running, so a draw
        and a step can never disagree about which ink is showing."""
        if self._blink_after is not None:
            try:
                self.frame.after_cancel(self._blink_after)
            except tk.TclError:
                pass
            self._blink_after = None
        self._blink_phase = 0
        self._blink_paint()
        if self._blink_labels or any(
                state in BLINKING for segments in readings.values()
                for _words, state in segments):
            self._blink_after = self.frame.after(BLINK_MS, self._blink_step)

    def _blink_step(self):
        """Swap the ink, and go on only while the tab is the one shown:
        switching back to it redraws, and the redraw restarts this."""
        self._blink_after = None
        if self.is_hidden():
            self._blink_phase = 0
            self._blink_paint()
            return
        self._blink_phase = 1 - self._blink_phase
        self._blink_paint()
        self._blink_after = self.frame.after(BLINK_MS, self._blink_step)

    def _blink_paint(self):
        inks = {state: self._blink_ink(state) for state in BLINKING}
        texts = [text for text, _rows in self.column_texts.values()]
        texts.append(self._expiring_text)
        try:
            for text in texts:
                for state, ink in inks.items():
                    text.tag_configure(state, foreground=ink)
            for label in self._blink_labels:
                label.config(foreground=inks[SOON])
        except tk.TclError:
            pass                         # the tab went away mid-blink

    # ------------------------------------------------------------ build

    def setup_ui(self):
        """Build the Checklist tab UI."""
        # **Created before anything else on the tab.** The audit reaches
        # the columns through the tab's FIRST CHILD, and `winfo_children`
        # is in creation order -- so a block built ahead of this one
        # takes that position and every Checklist entry skips, silently.
        # `checks/check_tabs_build.py` holds it there.
        columns = ttk.Frame(self.frame)

        # As tall as the tallest column and no taller: the Expiring
        # Items block starts under it.
        # spacing: content frame -> content frame -- frame, frame ↔↕
        # spacing: tab list -> first element -- tab, frame ↕
        columns.pack(fill=tk.X, padx=px(COLUMNS_PADX),
                     pady=px(COLUMNS_PADY))

        # Content in the EVEN grid columns, an empty expanding one
        # between each pair. Given to spacers of one uniform group the
        # leftover width lands as equal gaps with the block flush
        # against both edges; shared out inside the content cells it
        # lands unequally, the widest column keeping the least.
        for index in range(len(COLUMNS)):
            columns.grid_columnconfigure(2 * index, weight=0)
        # BETWEEN the columns only -- one fewer than there are. A
        # trailing spacer would take the whole leftover width itself
        # and leave the last column a hundred pixels short of the
        # edge the first one is four from.
        for index in range(len(COLUMNS) - 1):
            # spacing: content frame -> content frame -- frame, frame ↔
            # NOT TRACKED: the distance is whatever the tab has spare
            # divided five ways, so it moves with the window. What is
            # fixed is that the five are equal.
            columns.grid_columnconfigure(2 * index + 1, weight=1,
                                         uniform="checklist")
        columns.grid_rowconfigure(0, weight=1)

        # One frame per column, EMPTY. What goes in them depends on the
        # snapshot -- a shop's products are read off the wire -- so the
        # contents are built on the first refresh and rebuilt whenever
        # the row set changes. The frames themselves never move: the
        # audit reaches a column through its position among these.
        self._column_frames = []
        for index in range(len(COLUMNS)):
            column = ttk.Frame(columns)
            column.grid(row=0, column=2 * index, sticky="nsew")
            self._column_frames.append(column)

        # **Expiring Items, under the tallest column.** Built once and
        # rewritten in place, never rebuilt: it embeds no widget, so a
        # rewrite touches nothing a refresh could flash. Created after
        # the columns, which have to stay the tab's first child, and
        # packed after them, so they keep their height and the block
        # takes what is left: its columns are fitted to the room down
        # to the window's foot (`_expiring_fit`).
        block = ttk.Frame(self.frame)
        # The heading centred over the block's lines, the block being
        # as wide as they are -- or as the heading, where it is wider.
        self._expiring_head = make_heading(block, EXPIRING_HEADING)
        self._expiring_head.pack(anchor=tk.CENTER)
        holder = tk.Frame(block, width=1, height=1, bg=self.colors["bg"])
        holder.pack_propagate(False)
        # spacing: panel ↕ unrelated label -- heading, frame ↕
        holder.pack(anchor=tk.W, pady=px((HEADING_GAP, 0)))
        text = tk.Text(
            holder, wrap=tk.NONE, bd=0, highlightthickness=px(0),
            padx=px(0), pady=px(0),
            bg=self.colors["bg"], fg=self.colors["fg"], font=ROW_FONT,
            takefocus=0, insertwidth=px(0), cursor="arrow")
        text.pack(fill=tk.BOTH, expand=True)
        # spacing: exception -- label row -> label row -- run, run ↕
        text.tag_configure("row", spacing1=px(ROW_PITCH))
        for state in BLINKING:
            text.tag_configure(state, foreground=self._blink_ink(state))
        text.tag_configure(MUTED, foreground=self.colors["fg_dim"])
        text.tag_configure(EXPIRING_LATER, foreground=self.colors["yellow"])
        text.config(state=tk.DISABLED)
        self._expiring_holder, self._expiring_text = holder, text
        # spacing: content frame -> content frame -- frame, frame ↔
        block.pack(anchor=tk.W, padx=px((COLUMNS_PADX, 0)),
                   # spacing: exception -- label row -> label row -- run, heading ↕
                   # spacing: minimum -- content frame -> content frame -- frame, frame ↕
                   pady=px((EXPIRING_GAP, EXPIRING_BOTTOM)))
        self._expiring = block

        # The event names are fitted to the tab's width, and the
        # Expiring Items columns to its height: see `_follow_width`.
        self.frame.bind("<Configure>", self._follow_width, add="+")

    def _tracked(self, product_id):
        """Whether the user ticked one shop product. See ChecklistManager."""
        manager = getattr(self.context, "checklist_manager", None)
        return manager.is_tracked(
            self._tracking_id(product_id)) if manager else True

    def _tracking_id(self, product_id):
        """What `checklist.json` stores one product's tick under.

        The product id itself, for every shop whose shelves outlive a
        season: `town_shop_goods_005` names the same one for ever.

        **A seasonal product's id carries its season** --
        `disaster_s04_14` -- and every one of them is renamed when the
        next season opens, so a tick stored under it is lost at the
        turn of the season. Those are stored under what their ROW is
        merged on instead: the item, how many a purchase gives, and
        the price. See `_merged_as`.

        A season that reprices something starts that row at its
        default again, which is the smallest loss on offer -- nothing
        else about a shelf is certain to survive a season.
        """
        define = self._define_of(product_id)
        if (not define or define.get("link_shop_category_id")
                != SEASONAL_SHOP_CATEGORY):
            return product_id
        return SEASONAL_TRACKING % _merged_as(define)

    def _define_of(self, product_id):
        """One product's definition, or None.

        Off the REMEMBERED definitions rather than off the snapshot:
        the rows are built from those too, so this answers on a
        capture's first save while its row is still drawn.
        """
        for defines in (self._definitions or {}).values():
            define = (defines or {}).get(product_id) if isinstance(
                defines, dict) else None
            if isinstance(define, dict):
                return define
        return None

    def _toggle(self, products, variable):
        """Persist one checkbox, then redraw.

        **Every product under the row**, which for a merged one is
        several: the row is the unit the user ticks, and leaving the
        others behind would bill for a shelf the tab draws as
        untracked. See `_row_tracked`.

        **Redrawn on an idle callback, never here.** Ticking changes
        the row ORDER, so the redraw destroys every widget in the
        column -- this checkbox among them -- and doing that inside its
        own command is how Tk gets a callback on a dead widget.
        """
        manager = getattr(self.context, "checklist_manager", None)
        if manager is not None:
            for stored in {self._tracking_id(product_id)
                           for product_id in products}:
                manager.set_tracked(stored, bool(variable.get()))
        self.frame.after_idle(self.refresh_checklist)

    def _rebuild_columns(self, raw, readings):
        """(Re)build the heading and rows of any column that changed.

        **One column at a time.** A rebuild destroys a Text and every
        checkbox embedded in it, so rebuilding the four together made
        the whole tab flash for a change in one of them -- and ticking
        a box changes exactly one column, since an untracked product
        sinks within its own shop.

        **And the replacement is built and filled before the column it
        replaces is dropped**, all of it unmapped, so the swap is one
        paint rather than a Text appearing empty and filling in. See
        `_build_column`.

        **Anything `_fill` cannot patch is rebuilt here**, which is the
        whole of the rule: a patch rewrites a line's reading and
        touches no widget, and everything else needs new checkboxes.
        Deciding on the row keys alone left one case behind -- ticking
        a product already at the bottom of its shop changes its COLOUR
        and moves nothing, so the keys matched, no rebuild ran, and the
        rewrite landed on the Text that was already on screen.
        """
        # The shop DEFINITIONS are remembered across snapshots, so a
        # capture's first save -- written before the shop payloads
        # arrive -- cannot empty the tab. See `columns_for`.
        seen = shop_stock.definitions(raw)
        if seen:
            self._definitions = seen
        built = self._fit_event_names(size_event_readings(columns_for(
            raw, self._tracked, time.time(), self._definitions), readings))
        for frame, (title, rows) in zip(self._column_frames, built, strict=True):
            drawn = self._draw(rows, readings, title)
            # **What the rows reserve counts too**, not only what they
            # draw: an event reading a digit wider moves the deadlines'
            # stop, and a patch keeps the old stops.
            held = self.column_texts.get(title)
            if (_same_rows(self._rendered.get(title), drawn)
                    and (held[1] if held else ()) == rows):
                continue                    # `_fill` patches or skips
            outgoing = list(frame.winfo_children())
            # The old column's own state goes with it. The checkboxes
            # need no destroying: Tk destroys an embedded window with
            # the Text that holds it.
            self._boxes.pop(title, None)
            self._rendered.pop(title, None)
            self._period_labels.pop(title, None)
            # Dropped rather than overwritten: a column with no rows
            # builds no Text at all, and the old entry would otherwise
            # keep pointing at the one just destroyed.
            self.column_texts.pop(title, None)
            show = self._build_column(frame, title, rows)
            text = self.column_texts.get(title)
            if text is not None:
                self._fill(title, text[0], rows, readings)
            for child in outgoing:
                child.destroy()
            show()

    def _fit_event_names(self, built):
        """`columns_for`'s columns, every event name too wide for the
        room cut to fit, the whole names kept for the rows' tooltips.

        Here rather than in `event_rows`, which runs where there is no
        font to measure with. Everything after reads the cut rows, so
        the column is sized for what it draws. See `_name_room`.
        """
        font = tkfont.Font(font=ROW_FONT)
        room = self._fitted_room = self._name_room(font, built)
        self._event_tips = {}
        out = []
        for title, rows in built:
            fitted = []
            for key, label, widest in rows:
                if key.startswith(EVENT_KEY_PREFIX) and key != EVENT_KEY_PREFIX:
                    cut = cut_to_fit(font, label, room)
                    if cut != label:
                        self._event_tips[key] = label
                        label = cut
                fitted.append((key, label, widest))
            out.append((title, tuple(fitted)))
        return out

    def _name_room(self, font, built):
        """How wide an event's name may draw, in pixels. See
        `COLUMN_GAP_FLOOR`.

        The tab's width, less its inset each side, the floor between
        every two columns, every other column, and what the Events
        block draws beside its names. **A column is as wide as its rows
        or its heading**, whichever is wider -- the Galactic Disaster's
        heading outgrows its shelves between seasons.

        The tab's own width once it has been laid out, the default
        window's before. `_follow_width` refits when it changes.
        """
        width = self.frame.winfo_width()
        if width <= 1:
            width = px(WINDOW_W)
        self._fitted_width = width
        overhead = self._checkbox_overhead()
        room = (width - px(2 * COLUMNS_PADX)
                - (len(built) - 1) * px(COLUMN_GAP_FLOOR))
        for title, rows in built:
            events = [(key, "" if key != EVENT_KEY_PREFIX else label, w)
                      for key, label, w in rows
                      if key.startswith(EVENT_KEY_PREFIX)]
            if len(events) > 1:
                # The names are what is left to give: the Events block
                # drawn with every name empty is what it needs besides.
                # The rest of its column fits under whatever the names
                # make it, or the tab had no room to give them at all.
                room -= _column_geometry(font, title, events, overhead,
                                         reserve=())[1]
                continue
            room -= max(self._head_width(font, title),
                        _column_geometry(font, title, rows, overhead)[1]
                        if rows else 0)
        return room

    def _head_width(self, font, title):
        """How wide a column's heading and the countdown beside it ask
        to be: the built heading's own widgets where there are any, its
        words in the heading face before."""
        head = self._heads.get(title)
        try:
            if head is not None and head.winfo_exists():
                parts = head.winfo_children()
                return sum(part.winfo_reqwidth() for part in parts) + (
                    px(HEADING_COUNTDOWN_GAP) if len(parts) > 1 else 0)
        except tk.TclError:
            pass
        return tkfont.Font(font=HEADING_FONT).measure(title)

    def _follow_width(self, event):
        """Fit the event names, and the Expiring Items columns, again
        once the tab's size has settled somewhere new. A drag sends a
        stream of these, so the refit waits for it to stop; one for a
        size both already fit does nothing."""
        if event.widget is not self.frame or event.width <= 1 \
                or (event.width, event.height) == (
                    getattr(self, "_fitted_width", None),
                    getattr(self, "_fitted_height", None)):
            return
        if self._width_after is not None:
            self.frame.after_cancel(self._width_after)
        self._width_after = self.frame.after(WIDTH_SETTLE_MS, self._refit)

    def _refit(self):
        self._width_after = None
        if not self.is_hidden():
            self.refresh_checklist()

    def _build_column(self, parent, title, rows):
        """One heading and the rows under it, BUILT BUT NOT SHOWN.

        Returns the callable that shows it. Nothing here is packed:
        a widget with no geometry manager is never mapped, and neither
        are its children, so the whole column -- Text, embedded
        checkboxes and all -- is assembled without a single paint. The
        caller fills it, drops the column it replaces, and only then
        calls what comes back.

        That is what stops the flash. Tk destroys an embedded window
        when its text is deleted, so a rewrite has no choice but to
        build new checkboxes, and a checkbox built inside a MAPPED Text
        shows up at the widget's origin for the frame before
        `window_create` places it -- a white dot at the top left of the
        column, once per box.
        """
        show = []
        # The heading and its countdown travel together and the pair is
        # centred, so the heading itself sits a little left of centre.
        head = ttk.Frame(parent)
        self._heads[title] = head
        show.append(lambda: head.pack(anchor=tk.CENTER))
        make_heading(head, title).pack(side=tk.LEFT, anchor=tk.S)
        if title in PERIOD_LENGTHS or title == SEASONAL_COLUMN:
            # spacing: heading ↔ element -- heading, label ↕
            label = ttk.Label(head, text="", font=HEADING_COUNTDOWN_FONT)
            label.pack(side=tk.LEFT, anchor=tk.S,
                       padx=px((HEADING_COUNTDOWN_GAP, 0)),
                       pady=px((0, HEADING_COUNTDOWN_DROP)))
            self._period_labels[title] = label

        if not rows:
            return lambda: [do() for do in show]
        stop, width, stops = _column_geometry(
            tkfont.Font(font=ROW_FONT), title, rows, self._checkbox_overhead())
        holder = tk.Frame(parent, width=width,
                          height=self._block_height(rows),
                          bg=self.colors["bg"])
        holder.pack_propagate(False)
        # spacing: panel ↕ unrelated label -- heading, frame ↕
        # Packed LAST of the three, so it never maps as an empty
        # block waiting for its Text: a child packed into an unmapped
        # parent maps with it, all at once.
        def pack_holder():
            holder.pack(anchor=tk.N, pady=px((HEADING_GAP, 0)))

        text = tk.Text(
            holder, wrap=tk.NONE, bd=0, highlightthickness=px(0),
            padx=px(0), pady=px(0),
            bg=self.colors["bg"], fg=self.colors["fg"], font=ROW_FONT,
            # Selectable but never focusable, and no insertion cursor:
            # the rows can be copied, and nothing about them invites
            # typing.
            takefocus=0, insertwidth=px(0), cursor="arrow",
            # A LEFT stop: a row's reading sits beside its own words
            # rather than at the block's far edge, where it would read
            # as belonging to the column instead of to the row.
            tabs=(stop,),
        )
        show.append(lambda: text.pack(fill=tk.BOTH, expand=True))
        show.append(pack_holder)
        # Exactly ONE of these per line. Tk resolves two tags setting
        # the same option by priority rather than by sum, so a pad
        # stacked on top of `row` would depend on the order the tags
        # were created in -- which is not a thing to lay a gap on.
        # spacing: exception -- label row -> label row -- run, run ↕
        # spacing: exception -- label row -> label row -- checkbox, checkbox ↕
        # spacing: exception -- label row -> label row -- heading, checkbox ↕
        for tag, pitch in ROW_TAG_PITCH.items():
            text.tag_configure(tag, spacing1=px(pitch))
        # A line's stops come from the tags on its FIRST character, so
        # each set of stops needs a tag of its own: a countdown group's,
        # a split column's block, and each shop heading, one stop being
        # unable to serve two headings of different lengths.
        for tag, tabs in stops.items():
            text.tag_configure(tag, tabs=tabs)
        for key, _label, _w in rows:
            if not key.startswith(SHOP_HEAD_PREFIX):
                continue
            # What the shop's currency has been earning. Bound to the
            # TAG rather than to the words, and reading the rows back
            # when the pointer stops rather than now: the tag outlives
            # every rewrite of the line it covers, and the figures do
            # not.
            #
            # **Only where there is one to show.** Binding underlines
            # the heading and arms the pointer, so a shop with nothing
            # to say -- one selling for no single currency, which is
            # every free shelf -- advertised a tip that never came.
            # Whether a shop has one turns on its PRODUCTS, which are
            # what this block is rebuilt for, so the answer cannot go
            # stale between rebuilds.
            if key in self._shop_tips:
                self._tips.bind_tag(
                    text, SHOP_TIP_PREFIX + key,
                    lambda k=key: self._shop_tips.get(k))
        # A cut event name's whole, on the words alone. The block is
        # rebuilt whenever a name is cut or stops being cut, the row's
        # words having changed.
        for key, _label, _w in rows:
            if key in self._event_tips:
                self._tips.bind_tag(
                    text, EVENT_TIP_PREFIX + key,
                    lambda k=key: self._event_tips.get(k))
        # Green is nothing left to do on that row, red is something
        # left. A row a snapshot cannot answer for takes neither.
        text.tag_configure(DONE, foreground=self.colors["green"])
        text.tag_configure(TODO, foreground=self.colors["red"])
        # A floor draws red like any other unfinished row; one that
        # has stood at its ceiling for two days draws orange. See
        # `FLOOR`.
        text.tag_configure(FLOOR, foreground=self.colors["red"])
        text.tag_configure(STALE_FLOOR,
                           foreground=self.colors["orange"])
        text.tag_configure(LIKELY_DONE, foreground=self.colors["orange"])
        text.tag_configure(FINAL_WAITING, foreground=self.colors["red"])
        text.tag_configure(CYCLE_DONE, foreground=self.colors["orange"])
        # Bought out of everything on sale, with the rest on a page
        # still to open. See `LOCKED_PAGES`.
        text.tag_configure(LOCKED_PAGES, foreground=self.colors["orange"])
        text.tag_configure(GRANT_FITS, foreground=self.colors["orange"])
        text.tag_configure(REWARD_UNCLAIMED, foreground=self.colors["orange"])
        text.tag_configure(MUTED, foreground=self.colors["fg_dim"])
        # A shop heading's total, in the same yes and no a hair darker
        # and a hair stronger. It answers for the whole block under it,
        # so it reads as the block's verdict rather than as one more
        # row's. See `HEAD_STATE_TAGS`.
        for state, tag in HEAD_STATE_TAGS.items():
            text.tag_configure(tag, foreground=self.colors[
                "green_deep" if state is DONE else "red_deep"])
        # A shop heading's own colour. See `SHOP_LABEL_COLOURS`.
        for _words, colour in SHOP_LABEL_COLOURS:
            text.tag_configure(colour, foreground=self.colors[colour])
        # A countdown reddens as it runs out. The middle band is the
        # Materials tab's own warning colour, so the two agree. SOON is
        # a countdown's last day, in the deeper red every last day on
        # the tab takes -- see `LAST_DAY_HOURS` -- and it blinks: it is
        # drawn in whichever of its two inks the blink is on. So is
        # WARN_BLINK, in its oranges.
        for state in BLINKING:
            text.tag_configure(state, foreground=self._blink_ink(state))
        text.tag_configure(SOON_SETTLED, foreground=self.colors["red_last"])
        text.tag_configure(WARN, foreground=self.colors["orange"])
        text.tag_configure(LATER, foreground=self.colors["yellow"])
        self.column_texts[title] = (text, rows)
        return lambda: [do() for do in show]

    def _checkbox_line(self):
        """How tall a line holding a checkbox is, MEASURED once.

        **A `tk.Checkbutton` is taller than the text line it sits in**
        -- its indicator sets the height, not the words -- and Tk grows
        the line to fit the window embedded in it. So a block sized on
        the font's `linespace` alone comes up short by the difference
        on every checkbox row it holds, and `pack_propagate(False)`
        clips the shortfall off the bottom without a word: the shops at
        the foot of a column simply stop being drawn.

        Not written down as a number: it moves with the face and with
        the display scale, and a stale one here LOSES rows.

        The probe is never given a geometry manager, so it is built and
        destroyed without ever being mapped.
        """
        if self._box_line is None:
            # **In the rows' own face.** A checkbox a point smaller than
            # the rows it sits among is a pixel shorter, and a block
            # sized off that probe clips one pixel per checkbox row --
            # which the column's foot pays all at once.
            probe = make_checkbox(self.frame, self.colors, text="Ag",
                                  compact=True, font=ROW_FONT)
            self._box_line = probe.winfo_reqheight()
            self._box_overhead = (probe.winfo_reqwidth()
                                  - tkfont.Font(font=ROW_FONT).measure("Ag")
                                  - px(CHECKBOX_TRAIL))
            probe.destroy()
        return max(tkfont.Font(font=ROW_FONT).metrics("linespace"),
                   self._box_line)

    def _checkbox_overhead(self):
        """How far a checkbox row's words start from its left edge.

        Off the same probe as `_checkbox_line`, for the same reason: the
        indicator grows with the display scale and its gap to the words
        with the face, so a number written down holds at one scale only.
        See CHECKBOX_TRAIL.
        """
        self._checkbox_line()
        return self._box_overhead

    def _block_height(self, rows):
        """A column's height: its rows and the space around each.
        `rows` are `(key, label, ...)`, the label saying how many lines
        the row's words take (`_label_lines`).

        Measured off the face rather than multiplied by a guess -- a
        Text sizes in LINES and this block is pinned in pixels, so the
        two have to be reconciled somewhere.

        **Every row's OWN height and pitch**, not one figure times the
        row count: a checkbox row, a block boundary and an ordinary row
        differ in both, and a block sized on the ordinary one clips
        however many lines the difference adds up to.

        **An event row asking `Finished?` is a checkbox row too.** Its
        words are ordinary text, but the box embedded at the end of the
        line sets the line's height the same way a shop product's does
        -- and a block that counted it as text came up short by the
        difference, per asking row, and clipped the foot of the column.

        """
        # Each row's pitch counts, not each gap BETWEEN rows:
        # `spacing1` is drawn above EVERY line including the first, so
        # a block sized for the gaps alone is one pitch short and clips
        # its last line.
        line = tkfont.Font(font=ROW_FONT).metrics("linespace")
        box = self._checkbox_line()
        total, above = 0, None
        for key, label, *_rest in rows:
            total += (box if _is_shop(key) or key in self._finishable
                      else line)
            total += px(ROW_TAG_PITCH[
                _row_tags(key, above, self._finishable)[0]])
            total += (len(_label_lines(key, label)) - 1) * (
                line + px(ROW_TAG_PITCH[HEAD_LINE_TAG]))
            above = key
        return total

    # ----------------------------------------------------------- update

    def refresh_checklist(self):
        """Redraw every reading from the loaded snapshot.

        Called automatically after data loads.
        """
        raw = getattr(self.optimizer, "raw_data", None) or {}
        self._recall_streaks(raw)
        event_totals_onto(raw, time.time())
        readings = self._settle_floors(
            _readings(raw, tracked=self._tracked))
        # Before the columns are built: the sort reads the answers off
        # `raw`, and the rows are built from that.
        self._finishable = self._mark_finished(raw, readings)
        self._shop_tips = self._rates(raw, time.time())
        # Everything above records something and runs on every load.
        # What follows only draws, so it waits while another tab is
        # showing: `when_shown` refreshes the moment this one is.
        # It is most of a refresh, and a capture reloads after every
        # save while the user is usually elsewhere.
        if self.is_hidden():
            return
        # A rebuilt column is filled inside the rebuild, before it is
        # shown; this fills the ones that were left standing.
        self._rebuild_columns(raw, readings)
        for title, (text, rows) in self.column_texts.items():
            self._fill(title, text, rows, readings)
        # After the columns: its room is what the tallest leaves.
        self._fill_expiring(readings)
        self._fill_period_headings(raw)
        self._blink_restart(readings)

    def _mark_finished(self, raw, readings):
        """Fold the user's `Finished?` answers into the readings.

        Returns `{row key: (claimed, total, ticked)}` for every event
        row the question is open on -- which is what the column draws
        a checkbox for, ticked or not.

        **A ticked row reads GREEN and sorts down with the finished**,
        because the person who ticked it can see the game and this
        program cannot. The answer is written onto `raw` as well, for
        the sort: `event_rows` is built before these readings are.

        **An answer whose reading has moved is gone, not stale.** Every
        tick is remembered against the pair it was given for, so
        another reward claimed or another one to claim retires it --
        and the row goes back to red with the box unticked. A row not
        on the tab at all is left alone: its event may simply be over,
        and a tab with no snapshot behind it would otherwise wipe
        every answer at once.
        """
        manager = getattr(self.context, "checklist_manager", None)
        not_asked = {str(name) for group in NOT_ASKED_GROUPS
                     for name in schedules.groups(raw).get(group) or ()}
        # A chapter's `30/30` in red is rewards to claim, not a ceiling
        # nothing proves: its claims say when it is done.
        not_asked |= set(game_client.known_story_stars())
        client = ((raw or {}).get(EVENT_CLIENT_FIELD) or {}
                  if isinstance(raw, dict) else {})
        out = {}
        for key, segments in list(readings.items()):
            if not str(key).startswith(EVENT_KEY_PREFIX):
                continue
            name = key[len(EVENT_KEY_PREFIX):]
            # A final reward the client lists is certain, so a row
            # waiting on one asks nothing: the question is for a final
            # known only from the family's past. A step track still
            # asks, its claimed count being the unproven half.
            certain = (name in client and not client[name][2] and segments
                       and segments[0][1] is FINAL_WAITING)
            # **A row with no reading is asked too**, an event nothing
            # here reads -- the collab coupon, a Trauma Code -- having
            # only its deadline to show, and no other way to be done.
            # Ticked, the deadline greens (`DEADLINE_STATES`).
            read = [s for s in segments if s[1] not in DEADLINE_STATES]
            pair = (None if name in not_asked or certain
                    else unsure_ceiling(segments) if read
                    else NOTHING_READ)
            if pair is None:
                # The row exists and is not at an unproven ceiling, so
                # an answer about it is about a reading that is gone.
                if manager is not None and name in manager.finished:
                    manager.call_finished(name, 0, 0, done=False)
                continue
            ticked = bool(manager is not None
                          and manager.called_finished(name, *pair))
            if not ticked and manager is not None and name in manager.finished:
                manager.call_finished(name, 0, 0, done=False)
            out[key] = pair + (ticked,)
            if ticked and segments:
                readings[key] = ((segments[0][0], DONE),) + tuple(segments[1:])
        if isinstance(raw, dict):
            raw[EVENT_FINISHED_FIELD] = frozenset(
                key[len(EVENT_KEY_PREFIX):] for key, row in out.items()
                if row[2])
        return out

    def _recall_streaks(self, raw):
        """Put `completed` back on a streak the game has ended.

        **The game says a streak is over exactly once**, on the reply
        to the claim that finishes it. The login that follows sends
        the row without it, and that row cannot be told from a streak
        merely claimed for today -- so the answer has to be kept, or
        every finished streak reads unfinished from the next session
        until its event ends.

        The manager keeps it; this hands it back. Written onto the row
        rather than passed beside it because it IS the row's own field
        and the readers already know what it means -- the capture does
        the same thing one level down, carrying `completed` across the
        login that would otherwise overwrite it.

        Recording and recalling in one pass, so a streak finished this
        session is remembered for the next.
        """
        manager = getattr(self.context, "checklist_manager", None)
        rows = (raw or {}).get(ATTENDANCE_FIELD)
        if manager is None or not isinstance(rows, list):
            return
        for row in rows:
            event_id = row.get("event_id") if isinstance(row, dict) else None
            if event_id is None:
                continue
            if row.get(ATTENDANCE_OVER):
                manager.remember_streak(event_id)
            elif manager.streak_finished(event_id):
                row[ATTENDANCE_OVER] = True

    def _rates(self, raw, now):
        """{heading key: the rows its tip shows}, the ledger updated.

        **Recording and reading in one pass**, because the reading is
        of the record: today's point has to be in the ledger before a
        rate off it can include today. See `ChecklistManager`.

        A shop with no single currency gets no tip -- there is no
        holding for a rate to be a rate of.

        **Dated by the SNAPSHOT, not by the clock.** Opening an old
        capture file is an ordinary thing to do, and its figures belong
        to the day it was taken; written against today they would read
        as weeks of earnings undone. `now` only stands in where a
        snapshot carries no time of its own.
        """
        manager = getattr(self.context, "checklist_manager", None)
        if manager is None:
            return {}
        taken = _dig(raw, ("characters", "server_time"))
        day = weekly_reset.day_index(taken or now)
        made = _dig(raw, ("characters", "user", "createAt"))
        since = weekly_reset.day_index(made) if _is_count(made) and made else None
        out = {}
        for title, _fixed, shops, _events in COLUMNS:
            period = PERIOD_BY_COLUMN.get(title)
            for shop in shops if period else ():
                if shop_shut_for_now(shop, period, raw, now):
                    continue
                money = shop_currency(shop, period, raw)
                if money is None:
                    continue
                name = item_name(money) or str(money)
                if shop[0] == SEASONAL_SHOP_CATEGORY:
                    # **The seasonal shop has no rate to give, and
                    # nothing to record.** Its currency is wiped at the
                    # end of every season, so what was earned of it
                    # last season says nothing about this one and a
                    # lifetime total spans several wipes -- which is
                    # also why it stays out of the ledger.
                    #
                    # What the season HAS paid leads, being the one
                    # measurement among them; the estimate under it is
                    # a guess at that same figure, and the bill below
                    # is what it has to cover. `currency_earned`
                    # answering None is a reading rather than a zero,
                    # and drops the line.
                    earned, _kind = currency_earned(raw, money)
                    lines = () if earned is None else (
                        (SEASON_EARNED_LABEL, RATE_VALUE % (earned, name)),)
                    settings = getattr(self.context, "settings_manager",
                                       None)
                    runs_a_day = chaos_estimate.runs_per_day(
                        settings.get("chaos_runs_per_day")
                        if settings is not None else None)
                    # The runs' own file, and any a snapshot from
                    # before it still carries.
                    runs = chaos_store.merged(chaos_store.runs(OUTPUT_DIR),
                                              raw.get("chaos_runs"))
                    whole = season_estimate(_live_season(raw), raw, now,
                                            runs_a_day, runs)
                    if whole is not None:
                        lines += ((season_estimate_label(runs_a_day),
                                   RATE_VALUE % (whole, name)),)
                else:
                    value, kind = currency_earned(raw, money)
                    if value is None:
                        points = manager.currency_points(money)
                    else:
                        points = manager.record_currency(
                            money, value, day, kind, since)
                    word, days = shop_period(
                        period, raw, now,
                        shop_stock.season_group_of(shop[0]))
                    lines = shop_rates(points, word, days, name)
                # The rates first, then what a full period costs --
                # which is the figure they are worth reading against,
                # and which is there even on a ledger too young to
                # give a rate at all.
                rows = lines + (
                    (FULL_COST_LABEL,
                     RATE_VALUE % (shop_full_cost(shop, period, raw,
                                                  self._tracked), name)),)
                out[shop_head_key(shop, period)] = rows
        return out

    def _settle_floors(self, readings):
        """Turn a floor that has stopped moving orange.

        A `FLOOR` reading cannot say whether its work is finished --
        see the constant. What it CAN say is that it has not moved:
        the manager remembers when each row last read something new,
        and a row sitting at its own ceiling for two days has either
        finished or stopped being handed more. Neither is red, and
        neither is green.

        A row below its ceiling is still work, however long it has sat
        there, so only a full one settles.
        """
        manager = getattr(self.context, "checklist_manager", None)
        if manager is None:
            return readings
        now = time.time()
        for key, segments in readings.items():
            for at, (words, state) in enumerate(segments):
                if state is not FLOOR:
                    continue
                since = manager.first_seen(key, words, now)
                if _at_ceiling(words) and now - since >= FLOOR_SETTLES_AFTER:
                    segments[at] = (words, STALE_FLOOR)
        manager.forget_unseen(readings)
        return readings

    def _fill_period_headings(self, raw):
        """Rewrite the subtext beside each column heading that has one.

        **The Galactic Disaster's is not a period.** It counts a
        season rather than a reset, and between seasons it counts the
        next one up instead -- which has no share of anything left to
        colour, so it takes the dim ink a note takes.
        """
        now = time.time()
        self._blink_labels = []
        for title, label in self._period_labels.items():
            if title == SEASONAL_COLUMN:
                words, share, left = disaster_subtext(raw, now)
                colour = "fg_dim" if share is None \
                    else _heading_colour(_share_band(share), left)
                text = words or ""
            else:
                left, length = _period_left(title, raw, now)
                if left is None:
                    label.config(text="")
                    continue
                colour = _heading_colour(_period_band(left, length), left)
                text = _period_words(left)
            # A heading in its last day blinks with the rows: `SOON`.
            if colour == "red_last" and title not in STILL_HEADINGS:
                self._blink_labels.append(label)
            label.config(text=text, foreground=self.colors[colour])

    def _fill(self, title, text, rows, readings):
        """Rewrite one column: its rows, and any reading beside one.

        **Nothing happens when the column already reads that way.**
        The rewrite destroys and recreates every checkbox in the block,
        which reflows the Text visibly, and most refreshes -- a capture
        saving, the tab being shown again -- change nothing at all.

        **And when only the numbers moved, only the numbers are
        rewritten.** A countdown ticking over would otherwise rewrite
        the whole block, checkboxes and all, for a line of digits.

        **A shop product's label is a CHECKBOX**, embedded in the line
        with `window_create`, and its left edge lands where an ordinary
        row's words do.
        """
        drawn = self._draw(rows, readings, title)
        was = self._rendered.get(title)
        if drawn == was:
            return
        self._rendered[title] = drawn
        moved = [(index, after) for index, (before, after)
                 in enumerate(zip(was or (), drawn, strict=False)) if before != after]
        # **A line holding a `Finished?` box is never patched.** The
        # patch rewrites everything from the row's first tab to the end
        # of the line, and the box is in that stretch -- so a countdown
        # ticking over would take the checkbox with it.
        if _same_rows(was, drawn) and not any(after[0][4] for _i, after in moved):
            lines = _value_lines(drawn)
            text.config(state=tk.NORMAL)
            for index, after in moved:
                _patch_value(text, lines[index], after)
            text.config(state=tk.DISABLED)
            return
        for box in self._boxes.pop(title, ()):
            box.destroy()
        text.config(state=tk.NORMAL)
        text.delete("1.0", tk.END)
        for index, ((key, label, _tracked, segments, box), line,
                    label_tag, total) in enumerate(drawn):
            if index:
                text.insert(tk.END, LINE_SEP, line)
            if _is_shop(key):
                # The count's state, last: a row priced apart opens with
                # its price, in the shop's colour.
                head = segments[-1][1] if segments else UNKNOWN
                # **`window_create` takes no tags**, and a line reads
                # its own `spacing1` and its tab stops off its FIRST
                # character -- which for one of these rows is the
                # untagged character the window leaves behind. So the
                # tags on the rest of the line styled the words and
                # nothing else: a checkbox row took none of the pitch
                # above it, and changing that moved nothing on screen.
                # The window lands where `end` was before the call.
                at = text.index(tk.END + "-1c")
                text.window_create(tk.END, window=self._checkbox(
                    title, text, key, label, head))
                for tag in line:
                    text.tag_add(tag, at, at + "+1c")
            else:
                words = label_tag + (
                    (SHOP_TIP_PREFIX + key,)
                    if key.startswith(SHOP_HEAD_PREFIX) else ()) + (
                    (EVENT_TIP_PREFIX + key,)
                    if key in self._event_tips else ())
                first, *more = _label_lines(key, label)
                text.insert(tk.END, first, line + words)
                # A heading's second line takes its own pitch and the
                # row's other tags -- its stops among them, the total
                # and countdown being on this line.
                for part in more:
                    text.insert(tk.END, LINE_SEP, line)
                    text.insert(tk.END, part,
                                (HEAD_LINE_TAG,) + line[1:] + words)
            _insert_value(text, key, line, total, segments)
            # **The one question the program cannot answer**, at the
            # end of the row and at a stop of its own. Only where it
            # is open: a row the game has called finished, or one with
            # work left, is not asked about. See `_mark_finished`.
            if box is not None:
                text.insert(tk.END, COLUMN_SEP, line)
                text.window_create(tk.END, window=self._finished_box(
                    title, text, key, box))
        text.config(state=tk.DISABLED)

    def _fill_expiring(self, readings):
        """Rewrite the Expiring Items block: its lines, in columns of
        as many as fit (`_expiring_fit`), the holder sized to them.

        **Nothing happens when the block already reads that way**, as
        with a column (`_fill`): most refreshes change nothing, and a
        countdown that ticks over rewrites a block of a dozen short
        lines, which is no reason to decide on anything finer.
        """
        rows = [(key, tuple(segments)) for key, segments in readings.items()
                if str(key).startswith(EXPIRING_KEY_PREFIX)]
        tallest, gap = self._tallest_column()
        per_column = self._expiring_fit(tallest, gap)
        font = tkfont.Font(font=ROW_FONT)
        lines, stops, width = expiring_layout(font, rows, per_column)
        drawn = (tuple(rows), per_column, stops, width, gap)
        if drawn == self._expiring_drawn:
            return
        if gap != (self._expiring_drawn or (None,) * 5)[4]:
            # spacing: exception -- label row -> label row -- checkbox, heading ↕
            # spacing: minimum -- content frame -> content frame -- frame, frame ↕
            self._expiring.pack_configure(pady=px((gap, EXPIRING_BOTTOM)))
        self._expiring_drawn = drawn
        # Every line's own height and pitch, as `_block_height` adds a
        # column's up: `spacing1` is drawn above the first line too.
        pitch = font.metrics("linespace") + px(ROW_PITCH)
        self._expiring_holder.config(width=width, height=len(lines) * pitch)
        text = self._expiring_text
        text.config(state=tk.NORMAL, tabs=stops)
        text.delete("1.0", tk.END)
        for index, line in enumerate(lines):
            if index:
                text.insert(tk.END, LINE_SEP, ("row",))
            for column, (key, segments) in enumerate(line):
                for field, (words, state) in enumerate(segments):
                    # Apart from the words: a tip's underline and hover
                    # end at the name, and this tab would reach back
                    # across the gap before a later column's.
                    if column or field:
                        text.insert(tk.END, COLUMN_SEP, ("row",))
                    tip = () if field else self._expiring_tip(key, words)
                    text.insert(tk.END, words,
                                ("row",) + ((state,) if state else ()) + tip)
        text.config(state=tk.DISABLED)

    def _expiring_tip(self, key, name):
        """The tags that put an item's tip on its name: one, or none for
        a name `EXPIRING_TIPS` has no words for.

        Bound the first time a row is drawn and never again. A tag and
        its bindings outlive the text deleted from under it, and
        `bind_tag` adds a handler each call, so one bound per rewrite
        would arm a tip once for every rewrite so far.
        """
        words = EXPIRING_TIPS.get(name)
        if words is None:
            return ()
        tag = EXPIRING_TIP_PREFIX + key
        if tag not in self._expiring_tips:
            self._expiring_tips[tag] = words
            self._tips.bind_tag(self._expiring_text, tag, words)
        return (tag,)

    def _tallest_column(self):
        """(how tall the tallest column stands, the gap the Expiring
        Items block keeps under it): `EXPIRING_GAP_FROM_BOX` where that
        column ends on a shop product, `EXPIRING_GAP` where it ends on
        words. The first tallest, left to right, where two tie."""
        tallest, last = 0, None
        for frame, (title, *_rest) in zip(self._column_frames, COLUMNS, strict=True):
            tall = self._column_height(frame)
            if tall > tallest:
                rows = (self.column_texts.get(title) or (None, ()))[1]
                tallest, last = tall, rows[-1][0] if rows else None
        boxed = last is not None and _is_shop(last)
        return tallest, EXPIRING_GAP_FROM_BOX if boxed else EXPIRING_GAP

    def _expiring_fit(self, tallest, gap):
        """How many Expiring Items lines a column holds: the room the
        tallest column (`tallest` high, the block `gap` under it) leaves
        above the window's foot, less the block's heading and pads, in
        whole lines. At least one: where there is not even that, the
        block is cut off at the foot rather than sized to nothing.

        Off the tab's own height once it has been laid out. Before, off
        a page that has: every page of the notebook is as tall as the
        others, and the window's own height is a tab strip taller than
        any, enough to fit a line that is not there and redraw the block
        a moment after the tab is first shown. The default window's
        where no page has been laid out either; `_follow_width` fits
        again when the height changes."""
        height = self.frame.winfo_height()
        if height <= 1:
            pages = self.frame.master.winfo_children()
            height = max([page.winfo_height() for page in pages] or [1])
        if height <= 1:
            height = px(WINDOW_H)
        self._fitted_height = height
        # Each pad scaled on its own, as the geometry calls scale them:
        # scaled as one sum it can round a pixel away from what is laid
        # out, and a line's fit turns on the last pixel.
        pads = sum(px(pad) for pad in (*COLUMNS_PADY, gap, HEADING_GAP,
                                       EXPIRING_BOTTOM))
        room = (height - tallest - self._expiring_head.winfo_reqheight()
                - pads)
        pitch = tkfont.Font(font=ROW_FONT).metrics("linespace") \
            + px(ROW_PITCH)
        return max(1, room // pitch)

    def _column_height(self, frame):
        """How tall one column stands: its heading, and the block of
        rows under it where it has one.

        Off the parts' own requests: the frame's is the packer's, which
        it works out only when idle, so read straight after a rebuild it
        is still the column that was there before."""
        parts = frame.winfo_children()
        if not parts:
            return 0
        tall = max([part.winfo_reqheight()
                    for part in parts[0].winfo_children()] or [0])
        if len(parts) > 1:
            tall += px(HEADING_GAP) + int(parts[-1].cget("height"))
        return tall

    def _draw(self, rows, readings, title=None):
        """Every row's drawn form, each told what precedes it.

        One place, because the column is built from this twice -- once
        to decide whether anything changed and once to write it -- and
        two loops that drifted apart would compare a column against a
        different column and rewrite it every refresh.

        `title` is the column's, which says whether its readings line
        up block by block (`SPLIT_COLUMNS`).
        """
        blocks = _value_blocks(rows) if title in SPLIT_COLUMNS else {}
        # Each row's shop heading, whatever the column: what a row priced
        # apart takes its middle stop from (`SHOP_PRICE_APART`).
        heads = _value_blocks(rows)
        above = None
        out = []
        for key, label, _widest in rows:
            out.append(self._line(
                key, label, readings, above, blocks.get(key),
                heads.get(key) if key in SHOP_PRICE_APART else None))
            above = key
        return tuple(out)

    def _line(self, key, label, readings, above=None, block=None,
              priced=None):
        """One row's drawn form: its words, its readings, its tags.

        Everything that decides what the line LOOKS like, and nothing
        else, so two of these comparing equal means the column can be
        left alone. `tracked` is carried even though it shows only
        through the segment colours: it also colours the CHECKBOX, and
        a value patch does not repaint that.

        `above` is the key of the row OVER this one, or None at the top
        of the column, and it is what says whether this row pays the
        pad that sets a block apart -- see `_row_tags`. `priced` is the
        shop heading of a product row priced apart from its shop.

        The fourth field is a shop heading's own total, which sits at a
        stop of its own rather than in the column of readings.
        """
        tracked = not _is_shop(key) or _row_tracked(self._tracked, key)
        segments = tuple(readings.get(key) or ())
        if not tracked:
            # An untracked product says so in its colour: every segment
            # greys, red and green being about work left and a product
            # nobody tracks having none.
            segments = tuple((words, MUTED) for words, _s in segments)
        total = readings.get(SHOP_TOTAL_PREFIX + key)
        # The fifth field is the row's `Finished?` state, which is a
        # WIDGET rather than a reading: a value patch cannot repaint
        # it, so it belongs in what says whether the line is the same.
        return ((key, label, tracked, segments, self._finishable.get(key)),
                _row_tags(key, above, self._finishable, block, priced),
                _label_tag(key, label), total[0] if total else None)

    def _checkbox(self, title, parent, key, label, state):
        """One shop product's checkbox, kept alive on the tab.

        Held in `_boxes` under its own column because a Text does not
        own an embedded window: dropping the reference leaves the
        widget parented and undestroyed on the next rewrite.

        **The tip is bound to the WIDGET**, so a row whose words are
        cut short carries its full name wherever ticking sorts it --
        the box is rebuilt in its new place with the same binding.
        """
        products = _products_of(key)
        variable = tk.BooleanVar(value=_row_tracked(self._tracked, key))
        box = make_checkbox(
            parent, self.colors, text=label, variable=variable,
            compact=True, font=ROW_FONT,
            fg=self.colors["fg_dim"] if state is MUTED else None,
            command=lambda p=products, v=variable: self._toggle(p, v))
        tip = self._product_tip(products[0])
        if tip:
            self._tips.bind(box, tip)
        _wheel_reaches_the_text(box, parent)
        self._boxes.setdefault(title, []).append(box)
        return box

    def _finished_box(self, title, parent, key, state):
        """One event row's `Finished?` checkbox, kept alive on the tab.

        YELLOW while the question is open and ORANGE once answered:
        the reading beside it has gone green, and the answer is the
        user's rather than the game's -- which is a different kind of
        green from an event the wire called over.

        Held in `_boxes` with the shop ones, for the same reason: a
        Text does not own an embedded window.
        """
        claimed, total, ticked = state
        name = key[len(EVENT_KEY_PREFIX):]
        variable = tk.BooleanVar(value=ticked)
        box = make_checkbox(
            parent, self.colors, text=FINISHED_LABEL, variable=variable,
            compact=True, font=ROW_FONT,
            fg=self.colors["orange" if ticked else "yellow"],
            command=lambda n=name, c=claimed, t=total, v=variable:
                self._toggle_finished(n, c, t, v))
        _wheel_reaches_the_text(box, parent)
        self._boxes.setdefault(title, []).append(box)
        return box

    def _toggle_finished(self, name, claimed, total, variable):
        """Persist one `Finished?` answer, then redraw.

        **Redrawn on an idle callback, never here.** Answering moves
        the row down among the finished ones, so the redraw destroys
        every widget in the column -- this checkbox among them.
        """
        manager = getattr(self.context, "checklist_manager", None)
        if manager is not None:
            manager.call_finished(name, claimed, total,
                                  done=bool(variable.get()))
        self.frame.after_idle(self.refresh_checklist)

    def _product_tip(self, product_id):
        """One product's full name, or None where its row shows it.

        Off the remembered definitions -- see `_define_of` -- so a
        tip cannot go missing on a capture's first save while its row
        is still drawn.
        """
        define = self._define_of(product_id)
        return product_tip(define) if define else None



# What separates one row from the next, and a row from its value.
# Named because a Text's columns ARE its tabs and its rows ARE its
# newlines -- so these two characters are structure rather than
# punctuation.
LINE_SEP = "\n"
COLUMN_SEP = "\t"


def _pass_daily_number(res_id, count=PASS_DAILY_COUNT):
    """Whether a mission id is one of the pass's DAILY ones.

    `pass_mission_<season>_NN` with NN in the first `count`, the live
    pass's daily missions (`_pass_limits`). The season sits in the
    middle and changes; the trailing number does not.
    """
    text = str(res_id)
    if not text.startswith(PASS_MISSION_PREFIX):
        return False
    tail = text.rsplit("_", 1)[-1]
    return tail.isdigit() and 1 <= int(tail) <= count


def _this_week(record, now, field=WEEK_STAMP):
    """Whether a weekly record belongs to the week `now` falls in.

    **A weekly record is written lazily, exactly like a daily one.**
    Nothing zeroes it at the reset: last week's EXP, score and clear
    total survive untouched into the new week, and only the `week_id`
    beside them says which week they are. So the STAMP is the reading
    -- a number below this week's means the figures next to it belong
    to last week and this week's are all zero.

    A record with no stamp is taken at face value: nothing about it
    can say otherwise, and refusing to read it would blank a row that
    may be perfectly current.
    """
    stamp = (record or {}).get(field) if isinstance(record, dict) else None
    if not _is_count(stamp):
        return True
    return stamp >= weekly_reset.week_index(now)


def _weekly_stock(raw, res_id, grant, cap, now):
    """(how much of a weekly allowance is on hand, whether that is exact).

    These two are TOPPED UP at the reset rather than zeroed, and the
    top-up is applied lazily -- the record still carries last week's
    leftover until something in game touches that content. So once the
    week has rolled past the record, what it holds is not the stock
    and the stock has to be worked out:

        min(leftover + grant, cap)

    `grant` and `cap` are the game's own rule for the currency and are
    written down beside it. **The cap is HARD** -- the maintainer has
    tested that no amount of buying takes a holding past it -- so the
    top-up simply stops there.

    **The answer is then EXPECTED rather than read**, and the row says
    so with `EXPECTED_VALUE` until a capture replaces it with the real
    figure. Buying more with Aether is what can move it in between,
    which is also why a record that has been written this week is
    taken at face value however odd it looks.

    `last_update` is what dates the record. It is not a write stamp --
    spending the currency does not move it -- but it does move when
    the currency is GAINED, which is what the week's top-up is.
    """
    currencies = ((raw or {}).get("characters") or {}).get("currencies") or {}
    doc = currencies.get(str(res_id))
    doc = doc if isinstance(doc, dict) else {}
    amount = doc.get("amount")
    amount = amount if _is_count(amount) else 0
    touched = doc.get("last_update")
    if not _is_count(touched) or not touched:
        return amount, True
    if touched >= weekly_reset.last_weekly_reset(now):
        return amount, True
    return min(amount + grant, cap), False


def _tally(words):
    """`(claimed, total)` off an `n/m` reading, or None.

    The marks a reading can carry come off first: `UNKNOWN_MORE` says
    the total is a floor and `EXPECTED_VALUE` says it was worked out,
    and neither changes what the two numbers are.
    """
    words = str(words)
    words = words.removesuffix(UNKNOWN_MORE)
    words = words.removeprefix(EXPECTED_VALUE)
    parts = words.split("/")
    if len(parts) != 2 or not all(p.strip().isdigit() for p in parts):
        return None
    return int(parts[0]), int(parts[1])


def unsure_ceiling(segments):
    """`(claimed, total)` where a row is at a ceiling nothing proves.

    **The question the checkbox asks.** Everything claimed that the
    program can see, and no word from the game that the event is over
    -- which is the one state a person looking at the game can settle
    and this program cannot.

    A row the game HAS called finished is not asked about, and neither
    is one with work left to do.
    """
    if not segments:
        return None
    words, state = segments[0]
    if state is DONE:
        return None
    pair = _tally(words)
    if pair is None:
        return None
    # A final reward known only from the family's past is short of
    # its total by exactly that reward, and the question is the same
    # one: is there anything left? See `FINAL_WAITING`.
    if pair[0] < pair[1] and state is not FINAL_WAITING:
        return None
    return pair


def _at_ceiling(words):
    """Whether an `n/m` reading has n equal to m.

    `UNKNOWN_MORE` comes off first: a floor's `16/20+?` is at
    its ceiling on exactly the same terms as a plain `20/20`, and that
    suffix is the whole reason such a row can settle at all.
    """
    words = str(words)
    words = words.removesuffix(UNKNOWN_MORE)
    parts = words.split("/")
    if len(parts) != 2 or not all(p.strip().isdigit() for p in parts):
        return False
    return int(parts[0]) >= int(parts[1])


def _activity_full():
    """The day's Activity at its top tier: the client's, else
    `ACTIVITY_FULL`."""
    return _limit("activity") or ACTIVITY_FULL


def _activity_weekly_full():
    """The week's Activity at its top tier: the client's, else
    `ACTIVITY_WEEKLY_FULL`."""
    return _limit("activity_weekly") or ACTIVITY_WEEKLY_FULL


def _activity_points(raw, now):
    """Today's Activity points, at most the day's top tier
    (`_activity_full`), or None where the snapshot holds no daily tasks
    or nothing says what they pay.

    A task pays once its score reaches the client's count for it, and
    only on the day its row was issued: `issued_time` before the last
    reset is a past day's row. See `DAILY_TASK_FIELD`.
    """
    return _task_points((raw or {}).get(DAILY_TASK_FIELD),
                        game_client.known_daily_tasks(),
                        weekly_reset.last_daily_reset(now), _activity_full())


def _activity_weekly_points(raw, now):
    """This week's Activity points, the weekly counterpart of
    `_activity_points`. See `WEEKLY_TASK_FIELD`."""
    return _task_points((raw or {}).get(WEEKLY_TASK_FIELD),
                        game_client.known_weekly_tasks(),
                        weekly_reset.last_weekly_reset(now),
                        _activity_weekly_full())


def _task_points(rows, tasks, since, full):
    """The Activity `rows` pay, at most `full`: each row whose score has
    reached its count in `tasks`, issued at `since` or later. None where
    there are no rows or nothing says what they pay."""
    if not isinstance(rows, list) or not tasks:
        return None
    total = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        task = tasks.get(row.get("res_id"))
        issued, score = row.get("issued_time"), row.get("score")
        if (task and _is_count(issued) and issued >= since
                and _is_count(score) and score >= task[0]):
            total += task[1]
    return min(total, full)


def _claimed_points(point, stamp, figure, current):
    """The Activity `point_entity` says was claimed this period: its
    `figure` where its `stamp` is the `current` day or week, else 0 --
    an older stamp is a past period's claim. See `ACTIVITY_FULL`."""
    stamped, claimed = point.get(stamp), point.get(figure)
    return claimed if (_is_count(stamped) and _is_count(claimed)
                       and stamped >= current) else 0


def _activity_reading(claimed, points, full):
    """An Activity row: green once the full tier is claimed, BLINKING
    ORANGE with it reached and the claim still to make, red below."""
    if claimed >= full:
        return _one(ACTIVITY_READING % (full, full), DONE)
    if points is None:
        # No tasks on record: a claim below the full tier is all there
        # is to show, and no claim at all says nothing about the period.
        return (_one(ACTIVITY_READING % (claimed, full), TODO)
                if claimed else _one(NO_DATA, UNKNOWN))
    if max(points, claimed) >= full:
        return _one(ACTIVITY_READING % (full, full), WARN_BLINK)
    return _one(ACTIVITY_READING % (max(points, claimed), full), TODO)


def _day_block(raw, now):
    """(the town's daily block, whether it is TODAY's).

    See `DAY_BLOCK_PATH`. A block stamped before the last reset is a
    finished day's, and its readings have all come back -- so the
    caller answers from the reset rather than from the block.

    Where the stamp is missing, the CAPTURE's own time stands in: a
    snapshot written before the last reset cannot hold today's answers
    whatever it says. That is also what makes the rows come back with
    no capture running -- the clock moves and the snapshot does not.
    """
    block = _dig(raw, DAY_BLOCK_PATH)
    if not isinstance(block, dict):
        # **None is not a rolled day.** A snapshot that never carried
        # the block cannot say the coffee is waiting either, and a row
        # with no source reads its dash.
        return None, False
    since = weekly_reset.last_daily_reset(now)
    stamped = block.get(DAY_BLOCK_STAMP)
    if _is_count(stamped):
        return block, stamped >= since
    taken = _capture_time(raw)
    return block, taken is None or taken >= since


def _capture_time(raw):
    """When the snapshot was written, epoch seconds, or None.

    `capture_time` is a naive local timestamp, which is what the
    machine reading it runs on too, so it converts without a zone.
    """
    stamp = (raw or {}).get("capture_time")
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.fromisoformat(stamp).timestamp()
    except ValueError:
        return None


def _label_tag(key, label):
    """The tag a row's own words take, as a tuple for concatenation.

    Only a SHOP HEADING gets one -- see `SHOP_LABEL_COLOURS`. The
    products under it keep the ordinary foreground, so the heading is
    what the eye lands on when scanning for a shop.
    """
    if not key.startswith(SHOP_HEAD_PREFIX):
        return ()
    for words, colour in SHOP_LABEL_COLOURS:
        if words in label:
            return (colour,)
    return ()


def _same_rows(was, drawn):
    """True where two drawn columns differ only in their READINGS.

    That is the case a value can be patched into: the rows are the same
    things in the same order, each still tracked the way it was, so
    every line's label -- and any checkbox embedded in it -- already
    says what it should.
    """
    if was is None or len(was) != len(drawn):
        return False
    return all(before[0][:3] == after[0][:3] and before[0][4] == after[0][4]
               for before, after in zip(was, drawn, strict=True))


def _patch_value(text, lineno, drawn):
    """Rewrite one line's reading, leaving the rest of the line alone.

    The reading is everything from the row's FIRST tab to the end of
    the line, so the label -- or the embedded checkbox standing in for
    one -- is never touched. Destroying and recreating an embedded
    window is what makes the block visibly reflow.

    A shop heading's total is inside that stretch and is rewritten
    with the rest: it is a reading too, and it moves for the same
    reasons.
    """
    (key, _label, _tracked, segments, _box), line, _label_tag, total = drawn
    end = "%d.end" % lineno
    at = text.search(COLUMN_SEP, "%d.0" % lineno, end)
    if at:
        text.delete(at, end)
    _insert_value(text, key, line, total, segments, at="%d.end" % lineno)


def _insert_value(text, key, line, total, segments, at=tk.END):
    """Write a row's total and readings onto the end of its line.

    One place, because the line is written twice -- built whole, and
    patched when only its numbers moved -- and the two drifting apart
    would put a heading's total at a different stop each way.

    **The total goes in FIRST and takes the line's own first tab.** On
    a shop heading both stops are the heading's own, so a heading
    carrying a countdown as well reads name, total, countdown, each at
    a fixed distance from the words rather than from the column.

    Only a total takes the heading's shade and its hover; the segments
    after it are the row's own readings and keep the ordinary ones.
    """
    if total:
        words, state = total
        text.insert(at, COLUMN_SEP + words, line + _head_tags(key, state))
    # **A countdown in a group goes to that group's STOP.** Written
    # after a tab rather than after two spaces, so every deadline in
    # the group starts at one x however long the readings beside them
    # are -- and a row with no reading at all still lands there.
    aligned = any(str(tag).startswith(COUNTDOWN_STOP_PREFIX) for tag in line)
    # A row of `MIDDLE_ROWS`, and a shop row priced apart, reaches each
    # segment through a tab: its middle column's right-aligned stop,
    # then the value stop.
    middle = any(tag == MIDDLE_STOP_TAG
                 or str(tag).startswith(MIDDLE_STOP_PREFIX) for tag in line)
    for index, (words, state) in enumerate(segments):
        if middle:
            gap = COLUMN_SEP
        elif aligned and is_countdown(words):
            # TWO tabs where the row has no reading at all: the first
            # takes the reading's stop and the second the group's, so
            # a row that is only a deadline still lines up with the
            # deadlines beside it.
            gap = COLUMN_SEP * (2 if not index else 1)
        else:
            gap = COLUMN_SEP if not index else SEGMENT_GAP
        text.insert(at, gap + words, line + ((state,) if state else ()))


def _head_tags(key, state):
    """The tags a shop heading's own total takes."""
    return ((HEAD_STATE_TAGS.get(state, state),) if state else ()) \
        + (SHOP_TIP_PREFIX + key,)


def _readings(raw, now=None, tracked=None):
    """{row key: (text, alert)} for every row that shows a value.

    One place for all of them, and pure but for the clock, so the whole
    set can be exercised from a snapshot without a window. `now` is
    epoch seconds, defaulting to the real clock.

    A row whose source is missing reads `-` rather than `0`: nothing
    claimed and nothing recorded are different answers.

    `tracked` is a predicate on a shop product id, and only the shop
    HEADINGS use it -- a shop's bill is what its ticked products cost.
    None means everything is ticked, which is also what the tab reads
    before a settings manager exists.
    """
    now = time.time() if now is None else now
    amounts = item_amounts.held(raw)
    expiries = period_items.module_expiries(raw.get("inventory") or {},
                                            item_name)

    out = {}

    # Today's Activities: points from the day's tasks, and whether the
    # reward has been claimed. See `ACTIVITY_FULL`. Green once claimed
    # at the full 100, BLINKING ORANGE at 100 with the claim still to
    # make, red below.
    point = raw.get(POINT_FIELD)
    point = point if isinstance(point, dict) else {}
    out["activity"] = _activity_reading(
        _claimed_points(point, "day_id", "day_point",
                        weekly_reset.day_index(now)),
        _activity_points(raw, now), _activity_full())
    # The week's, the same way. See `ACTIVITY_WEEKLY_FULL`.
    out["activity_weekly"] = _activity_reading(
        _claimed_points(point, "week_id", "week_point",
                        weekly_reset.week_index(now)),
        _activity_weekly_points(raw, now), _activity_weekly_full())

    # Today's coffee. **The field is a CAPABILITY, so the row inverts
    # it**: `is_coffee_possible` true means one is still going begging.
    block, fresh = _day_block(raw, now)
    # A day that has rolled since the block was written has a coffee
    # waiting whatever the stale flag says.
    possible = None if block is None else (
        block.get("is_coffee_possible") if fresh else True)
    if isinstance(possible, bool):
        out["coffee"] = _one(COFFEE_TODO if possible else COFFEE_DONE,
                         _done(not possible))
    else:
        out["coffee"] = _one(NO_DATA, UNKNOWN)

    # Today's Chaos Delegation. See `DELEGATION_CURRENCY`: an entry in
    # hand is a run still to do, and an empty balance is only a run
    # taken if the balance was written since the day's reset.
    entry = _dig(raw, DELEGATION_PATH)
    entry = entry if isinstance(entry, dict) else {}
    held, stamped = entry.get("amount"), entry.get("last_update")
    if not _is_count(held):
        out["chaos_delegation"] = _one(NO_DATA, UNKNOWN)
    else:
        ran = (held == 0 and _is_count(stamped)
               and stamped >= weekly_reset.last_daily_reset(now))
        out["chaos_delegation"] = _one(DELEGATION_DONE if ran
                                   else DELEGATION_TODO, _done(ran))

    # Communication Passes left today, against the account's own
    # allowance. Spending one debits nothing -- `excursions.passes_left`
    # says why that reading is the only one a snapshot allows.
    # A day that has rolled brings the whole allowance back, and
    # the stale count says none of it was spent today.
    allowance = excursions.daily_passes(raw)
    left = (excursions.passes_left(raw) if fresh or block is None
            else allowance)
    out["excursions"] = _one(
        "%s/%d" % (NO_DATA if left is None else left, allowance),
        UNKNOWN if left is None else _done(left == 0))

    # Both weekly currencies are things to SPEND, so a holding is work
    # left rather than a stock to be pleased about.
    #
    # **Topped up weekly, and lazily.** A record the week has rolled
    # past still carries last week's leftover, so the row shows what
    # the week's rule says to EXPECT, marked as worked out rather
    # than read. See `_weekly_stock`.
    grant, cap = _charge(CHAOS_CURRENCY, CHAOS_WEEKLY_GRANT, CHAOS_CAP)
    cards, exact = _weekly_stock(raw, CHAOS_CURRENCY, grant, cap, now)
    out["chaos_currency"] = _one(
        "%s%d/%d" % ("" if exact else EXPECTED_VALUE, cards, cap),
        _done(cards == 0))
    grant, cap = _charge(SORTIE_CURRENCY, SORTIE_WEEKLY_GRANT, SORTIE_CAP)
    reason, exact = _weekly_stock(raw, SORTIE_CURRENCY, grant, cap, now)
    out["sortie_currency"] = _one(
        "%s%d/%d" % ("" if exact else EXPECTED_VALUE, reason, cap),
        _spend_state(reason, cap, grant))

    # A Joint Operation's weekly Operation Points, capped at the week's
    # full in the display as the Chaos progress row is.
    operation = _operation_points(raw, now)
    if operation is None:
        out["core_break"] = _one(DISASTER_NOT_OPEN, MUTED)
    else:
        points, full = operation
        out["core_break"] = _one(
            "%s/%d" % (NO_DATA if points is None else min(points, full),
                       full),
            UNKNOWN if points is None else _done(points >= full))

    # The Great Rift's weekly score against the threshold that pays.
    # **Capped in the DISPLAY**, because the figure runs to seven digits
    # and the row is about whether the threshold is cleared. No sign
    # marks a capped reading: a full bar reads as cleared, however far
    # past it the week went -- the Chaos progress row likewise.
    score, target, claimed = _great_rift(raw, now)
    off_season = disaster_off_season(raw, now)
    opens = None if off_season else rift_opens(raw, now)
    if off_season:
        out["seasonal_score"] = _one(DISASTER_NOT_OPEN, MUTED)
    elif opens is not None and now < opens:
        # **Not open before the season's second part**, so the row says
        # how long until it is, in no colour: an opening is no deadline,
        # and drawing it as one would warn of nothing.
        out["seasonal_score"] = _one(countdown_words(opens - now), UNKNOWN)
    elif score is None:
        out["seasonal_score"] = _one("%s/%d" % (NO_DATA, target), UNKNOWN)
    else:
        reached = score >= target
        out["seasonal_score"] = _one(
            "%d/%d" % (min(score, target), target),
            REWARD_UNCLAIMED if reached and not claimed else _done(reached))

    # The modules, by how long each copy has left. **The two windows
    # NEST**: everything inside 24 hours is inside seven days, so the
    # second count includes the first. That is what the two lines say,
    # and it is the opposite of the Materials tab's module buckets,
    # which partition.
    #
    # The number in the WORDS is the longest any counted copy has left,
    # not the window itself -- three copies all due in six hours read
    # `within 6h!` rather than `within 24h!`. Rounded UP, so a copy is
    # never promised time it has already spent. With none counted there
    # is no longest, and the window's own bound stands in.
    #
    # A copy in one of the row's bands blinks: see `MODULE_WINDOWS`.
    for span, key, words, unit, divisor, blinks, steady in MODULE_WINDOWS:
        inside = [end for end in expiries if end <= now + span]
        edge = (max(inside) - now) if inside else span
        state = DONE if not inside else next(
            (state for after, upto, state in blinks
             if any((after is None or end > now + after * 3600)
                    and end <= now + upto * 3600 for end in inside)),
            steady)
        out[key] = [(words % (max(1, math.ceil(edge / divisor)), unit),
                     state), (str(len(inside)), state)]

    # The Arkhianon Supply, three ways. A mission's `complete_time` is
    # set when its reward is CLAIMED, so a finished-but-unclaimed
    # mission still reads as work left -- which it is.
    # A DAILY mission is one of the six lowest-numbered, CLAIMED since
    # the day's own reset. See `PASS_DAILY_COUNT`.
    #
    # **A full WEEK finishes the row too.** The dailies exist to feed
    # the week's exp, so once that is capped there is nothing left for
    # them to earn and the day's remainder is not work owed.
    record = _live_pass(raw, now)
    week_top, level_top, dailies = _pass_limits(record.get("res_id"))
    week_exp = record.get("week_exp")
    # The pass's own `week_id` says which week that EXP belongs to.
    # Nothing zeroes it at the reset, so last week's full 10000 reads
    # as a finished week into a week with nothing done in it.
    if _is_count(week_exp) and not _this_week(record, now):
        week_exp = 0
    week_full = _is_count(week_exp) and week_exp >= week_top
    # A maxed pass ends the whole ladder: the dailies feed the week and
    # the week feeds the level, so once the level is full there is
    # nothing either of them can still earn. Read before the rows that
    # use it, the same way `week_full` already settles the dailies.
    level = record.get("free_reward_rank")
    season_full = _is_count(level) and level >= level_top
    missions = raw.get(PASS_MISSION_FIELD)
    if isinstance(missions, dict):
        since = weekly_reset.last_daily_reset(now)
        claimed = sum(1 for res_id, row in missions.items()
                      if _pass_daily_number(res_id, dailies)
                      and _is_count(row.get("complete_time"))
                      and row["complete_time"] >= since)
        out["supply_daily"] = _one(
            "%d/%d" % (claimed, dailies),
            _done(season_full or week_full or claimed >= dailies))
    else:
        out["supply_daily"] = _one("%s/%d" % (NO_DATA, dailies), UNKNOWN)

    # The week's EXP and the pass's level, both off the pass's own
    # record. EXP rather than a mission count, because only one of the
    # twelve weekly missions has been identified.
    if _is_count(week_exp):
        out["supply_weekly"] = _one(
            "%d/%d" % (min(week_exp, week_top), week_top),
            _done(season_full or week_exp >= week_top))
    else:
        out["supply_weekly"] = _one("%s/%d" % (NO_DATA, week_top), UNKNOWN)
    if _is_count(level):
        out["supply_season"] = _one("%d/%d" % (min(level, level_top),
                                               level_top),
                                    _done(level >= level_top))
    else:
        out["supply_season"] = _one("%s/%d" % (NO_DATA, level_top), UNKNOWN)

    # Simulation Challenges: the runs LEFT this week. Stale across a
    # reset the same way a shop row is, and read through the same
    # boundary.
    stage = (raw.get(SIMULATION_FIELD) or {}).get(SIMULATION_STAGE)         if isinstance(raw.get(SIMULATION_FIELD), dict) else None
    runs = _limit("simulation", SIMULATION_STAGE) or SIMULATION_RUNS
    left = None
    if isinstance(stage, dict) and _is_count(stage.get("count")):
        started = shop_stock.period_start("weekly", raw, now)
        touched = stage.get("reset_time")
        stale = isinstance(touched, int) and touched < started
        left = runs if stale else max(0, runs - stage["count"])
    if left is None:
        out["simulation"] = _one("%s/%d" % (NO_DATA, runs), UNKNOWN)
    else:
        out["simulation"] = _one("%d/%d" % (left, runs), _done(left == 0))

    # The Basin of Hyperspace: objectives done, out of the season's own
    # total. Nothing states the total, so it is how many the season
    # holds -- which is the same figure the game shows.
    # The Chaos Matrix's reward track, in levels claimed.
    matrix = raw.get(MATRIX_FIELD)
    claimed = matrix.get("reward_level") if isinstance(matrix, dict) else None
    levels = (_limit("matrix", matrix.get("reward_list_id"))
              if isinstance(matrix, dict) else None) or MATRIX_LEVELS
    if not _is_count(claimed):
        out["matrix"] = _one(NO_DATA, UNKNOWN)
    else:
        out["matrix"] = _one("%d/%d" % (claimed, levels),
                             _done(claimed >= levels))

    # The Full-Scale Offensive, scored in STARS. Each of its stages
    # carries a `star_count` out of three and its own `best_score`; the
    # screen's total score is those scores summed, which is a figure
    # this row has no room for and no deadline to measure it against.
    stars, most = _offensive(raw, now)
    if most is None:
        out["offensive"] = _one(NO_DATA, UNKNOWN)
    else:
        out["offensive"] = _one("%d/%d" % (stars, most),
                                _done(stars >= most))

    # **Green means nothing left to CLAIM**, not nothing left to do.
    # The objectives can all be scored with every star reward still
    # sitting there, which is a finished-looking row and a trip to the
    # game still owed.
    done, total, claimed = _basin(raw, now)
    if total is None:
        out["basin"] = _one(NO_DATA, UNKNOWN)
    else:
        out["basin"] = _one("%d/%d" % (done, total),
                            _done(done >= total and claimed >= done))

    # The shops, one sub-row per product. `-` where the field cannot be
    # read honestly -- see `shop_stock.remaining`.
    # The Galactic Disaster's weekly chaos progress, against a ceiling
    # the wire does not carry, and capped at it -- see the Great Rift
    # row above.
    score = _chaos_progress(raw, now)
    full = _limit("disaster_weekly", _live_season(raw)) or CHAOS_PROGRESS_FULL
    if off_season:
        out["chaos_progress"] = _one(DISASTER_NOT_OPEN, MUTED)
    elif score is None:
        out["chaos_progress"] = _one("%s/%d" % (NO_DATA, full), UNKNOWN)
    else:
        out["chaos_progress"] = _one("%d/%d" % (min(score, full), full),
                                     _done(score >= full))

    # Every live event: what is left to claim of it, and how long it
    # has. See `EVENT_MISSIONS` -- an event nobody has mapped shows the
    # deadline alone.
    live_events = {}
    for group in EVENT_GROUPS:
        for name, window in _live_in(group, raw, now):
            live_events[name] = (group, window)
    for key, _label, _widest in event_rows(raw, now):
        # The ID, not the label: the label drops the common
        # prefix and every reader looks the event up by its id.
        name = key[len(EVENT_KEY_PREFIX):]
        group, window = live_events.get(name, (None, {}))
        seconds = max(0, window.get("end_time", now) - now)
        reader = EVENT_READERS.get(group)
        segments = list(reader(raw, name, window, now)) if reader else []
        state = _countdown_state(seconds)
        if state == SOON and _segments_settled(raw, name, segments):
            state = SOON_SETTLED
        segments.append((countdown_words(seconds), state))
        out[key] = segments

    _add_countdowns(out, raw, now)

    for key, group, shut, priced in _shop_rows(raw, now):
        # A row priced apart from its shop says its price first, in its
        # middle column, whatever its count reads.
        price = [priced] if priced else []
        # A merged row counts down from the sum of its shelves, and one
        # shelf the snapshot cannot read leaves the whole row unread:
        # a partial sum drawn as a total would say a row is nearly
        # cleared on the strength of the pages it could see.
        counts = [shop_stock.remaining(product_id, define, raw, now)
                  for product_id, define in group]
        caps = [limit for _stock, limit in counts if limit is not None]
        if not caps:
            # No cap: it can always be bought, so nothing counts down
            # and nothing is finished. Such a product gets no ROW
            # either -- this is only here for a reading asked of one.
            continue
        limit = sum(caps)
        if any(stock is None for stock, _limit in counts):
            out[key] = price + _one("%s/%d" % (NO_DATA, limit), UNKNOWN)
            continue
        stock = sum(stock for stock, _limit in counts)
        # **What is left and what is not yet on sale can be the same
        # number**, and then there is nothing to buy however red the
        # row looks. See `LOCKED_PAGES`.
        state = LOCKED_PAGES if shut and stock == shut else _done(stock == 0)
        out[key] = price + _one("%d/%d" % (stock, limit), state)

    _add_shop_totals(out, raw, amounts, tracked, now)
    # The Expiring Items block's lines, in the order they are drawn.
    # See `EXPIRING_HEADING`.
    out.update((key, list(segments))
               for key, segments in expiring_rows(raw, now))
    return out


def _add_shop_totals(out, raw, amounts, tracked, now):
    """Fold each shop heading's own reading into `out`.

    `<currency on hand>/<what clearing the ticked products costs>`, so
    one glance says whether a shop can be finished this period.

    A shop with no single currency to its name has no total -- see
    `shop_currency`, which is where that is decided -- and a product
    priced in another currency than the shop's is not billed in it.

    **Only the TICKED products are billed.** The row answers "can I
    clear what I care about", and an untracked product is one the user
    has said they do not.

    A product whose remaining count the snapshot cannot give is left
    out of the bill, which then understates: such a total carries
    `UNKNOWN_MORE` and stays red, affordable-looking or not.
    """
    for title, _fixed, shops, _events in COLUMNS:
        period = PERIOD_BY_COLUMN.get(title)
        for shop in shops if period else ():
            if shop_shut_for_now(shop, period, raw, now):
                continue
            currency = shop_currency(shop, period, raw)
            if currency is None:
                continue
            bill, unknown = 0, False
            for product_id, define in shop_products(shop, period, raw):
                if tracked is not None and not tracked(product_id):
                    continue
                if define.get("price_link_item_id") != currency:
                    continue
                left, _cap = shop_stock.remaining(
                    product_id, define, raw, now)
                price = define.get("price_count")
                if left is None or not _is_count(price):
                    unknown = True
                    continue
                bill += left * price
            held = amounts.get(currency)
            held = held if _is_count(held) else 0
            out[SHOP_TOTAL_PREFIX + shop_head_key(shop, period)] = _one(
                "%d/%d%s" % (held, bill, UNKNOWN_MORE if unknown else ""),
                _done(not unknown and held >= bill))


def currency_earned(raw, res_id):
    """`(what has ever been earned of it, how that was arrived at)`.

    Two sources, and the first is simply read:

    * a currency in `characters.currencies` states its own lifetime
      gained as `total_amount`;
    * an ordinary inventory item states none, and the SHOPS account
      for it -- what is held plus everything ever bought with it, which
      is `shop_list[*].total_count` times each product's price.

    **The second is checked against the first.** For the five
    currencies carrying a `total_amount`, the shop sum reproduces it
    exactly at every reading of four of them, and within 300 in three
    readings of thirty-six for the fifth -- a capture that caught a
    purchase between the two payloads. So it is a reconstruction rather
    than a reading, and the ledger records which it got.

    `(None, None)` where the snapshot carries the id nowhere, which is
    not zero: a currency never held and one a capture has not reached
    look the same from here, and recording a zero for either would put
    a false floor in the ledger.
    """
    doc = ((raw or {}).get("characters") or {}).get("currencies") or {}
    doc = doc.get(str(res_id))
    if isinstance(doc, dict) and _is_count(doc.get("total_amount")):
        return doc["total_amount"], checklist_manager.FROM_WIRE
    held = item_amounts.held(raw).get(res_id)
    if not _is_count(held):
        return None, None
    bought = shop_stock.stock(raw)
    if not bought:
        # No `shop_list` is not "nothing bought": it is the payload not
        # having arrived. Recording the holding alone would put a total
        # in the ledger that every later reading has to climb back over.
        return None, None
    spent = 0
    for defines in shop_stock.definitions(raw).values():
        for product_id, define in (defines or {}).items():
            if (not isinstance(define, dict)
                    or define.get("price_link_item_id") != res_id):
                continue
            price = define.get("price_count")
            count = (bought.get(product_id) or {}).get("total_count")
            if _is_count(price) and _is_count(count):
                spent += price * count
    return held + spent, checklist_manager.FROM_SHOPS


def currency_rate(points, window):
    """`(earned per day, the days that covers)` over the last `window`.

    Points are `(day, lifetime total)` oldest first, so a rate is one
    subtraction across the pair that brackets the window -- no sum, and
    nothing to say about what was spent in between.

    **The window is what is ASKED FOR, and what comes back is what was
    available.** The far end is the recorded day NEAREST the one the
    window names, on either side of it -- so a ledger holding a seed at
    the account's creation and a week of recent days answers a
    four-week question with the week it has, rather than with the three
    hundred days the seed would drag in. The days actually covered come
    back beside the rate, and every caller states them.
    """
    if len(points) < 2:
        return None, 0
    last_day, last_total = points[-1]
    want = last_day - window
    first = min(points[:-1], key=lambda p: abs(p[0] - want))
    days = last_day - first[0]
    if days <= 0:
        return None, 0
    return (last_total - first[1]) / float(days), days


def shop_full_cost(shop, period, raw, tracked=None):
    """What a full period of one shop's ticked products costs.

    Every ticked product's cap times its price, whether or not any of
    it has been bought. **Distinct from the heading's own reading**,
    which is what finishing the period from HERE costs: this one does
    not move as the shelves empty, which is what makes it comparable
    against a rate.
    """
    total = 0
    for product_id, define in shop_products(shop, period, raw):
        if tracked is not None and not tracked(product_id):
            continue
        cap, price = define.get("limit_count"), define.get("price_count")
        if _is_count(cap) and _is_count(price):
            total += cap * price
    return total


def shop_rates(points, word, days, name):
    """A shop heading tip's two RATE lines, or `()`.

    `(label, value)` a row, which is what the tip draws as two aligned
    columns. **Both are per ROTATION of this shop** -- an average
    earned per day, times the days the shop's period runs -- and they
    differ in how far back that per-day figure was measured:
    `SHOP_RATE_ROLL` of the shop's own periods, and `SHOP_RATE_YEAR`
    days, each reaching for the recorded day nearest the one it wants.

    **ONE line where both windows land on the same days**, and it is
    the LONG one. A young ledger cannot tell recent from long-run -- it
    holds one stretch of record and both readings are of that stretch
    -- so printing two would present one measurement as two that agree,
    and calling that one `recent` would name a window it did not use.
    The second line appears when there is something for it to say.

    Nothing at all until the ledger spans `SHOP_RATE_FLOOR` days. A tip
    has to be worth stopping for, and a rate off two days is which
    content ran on them.
    """
    rows = []
    for label, window in ((RATE_RECENT_LABEL, days * SHOP_RATE_ROLL),
                          (RATE_LONG_LABEL, SHOP_RATE_YEAR)):
        rate, covered = currency_rate(points, window)
        if rate is None or covered < SHOP_RATE_FLOOR:
            continue
        rows.append((label % word,
                     RATE_VALUE % ("%d" % round(rate * days), name),
                     covered))
    if len(rows) == 2 and rows[0][2] == rows[1][2]:
        rows = rows[1:]
    return tuple((label, value) for label, value, _covered in rows)


def _period_left(title, raw, now):
    """(seconds left of this column's period, the period's length).

    A month is not a fixed length, so its bounds are the wire's own
    `month_start` and `month_end` -- and DERIVED where a snapshot
    carries neither, which is every fresh install until the first
    capture. The two agree: see `weekly_reset.month_bounds`.
    """
    length = PERIOD_LENGTHS.get(title)
    if title == "Daily":
        return weekly_reset.last_daily_reset(now) + length - now, length
    if title == "Weekly":
        return weekly_reset.next_reset(now) - now, length
    start = (raw or {}).get(shop_stock.MONTH_START_FIELD)
    end = (raw or {}).get("month_end")
    if not _is_count(start) or not _is_count(end) or end <= start:
        start, end = weekly_reset.month_bounds(now)
    return end - now, end - start


def _period_band(left, length):
    """Which quarter of its period a countdown is in."""
    return _share_band(max(0.0, left) / float(length) if length else 0.0)


def _heading_colour(band, left):
    """The palette key a heading countdown is drawn in: its band's, and
    in the red band's last day the deeper red. See `LAST_DAY_HOURS`."""
    colour = PERIOD_COLOURS[band]
    if colour == "red" and left is not None \
            and left < LAST_DAY_HOURS * 3600:
        return "red_last"
    return colour


def _share_band(share):
    """Which quarter a share of a span still to run falls in."""
    for above, band in HEADING_BANDS:
        if share > above:
            return band
    return HEADING_BANDS[-1][1]


def _period_words(left):
    """`18h left` under a day, `5d left` above it. Rounded DOWN."""
    left = max(0, int(left))
    if left >= 24 * 3600:
        return "%dd%s" % (left // (24 * 3600), HEADING_LEFT)
    return "%dh%s" % (left // 3600, HEADING_LEFT)


def _live_pass(raw, now):
    """The Arkhianon Supply's own record, or {}.

    Two shapes: a claim reply sends the ONE live pass as
    `season_pass_entity`, and the login burst sends every pass the
    account has played as a LIST. Past passes sit at their full 70 and
    10000, so taking the wrong one reads as a finished week -- the live
    one is the schedule's (`SEASON_PASS`), else the latest `week_id`.

    **A new pass has no record until its first claim**: the first login
    of `season_pass_009` listed only 007 and 008. So a live window
    naming a pass the account holds no record of is that pass
    untouched -- no level and no EXP -- and not the last one's 70/70.
    """
    record = raw.get(PASS_FIELD)
    name, _window = schedules.live(COUNTDOWNS["supply_season"], raw, now)
    if name:
        held = [row for row in (raw.get(PASS_LIST_FIELD) or [])
                if isinstance(row, dict) and row.get("res_id") == name]
        if isinstance(record, dict) and record.get("res_id") == name:
            return record
        return held[-1] if held else {"res_id": name,
                                      "free_reward_rank": 0, "week_exp": 0}
    if isinstance(record, dict) and record:
        return record
    live = None
    for row in raw.get(PASS_LIST_FIELD) or []:
        if not isinstance(row, dict):
            continue
        week = row.get("week_id") or 0
        if live is None or week >= live[0]:
            live = (week, row)
    return live[1] if live else {}


def _basin_claimed(raw, season):
    """How many of a Basin season's star rewards have been taken.

    `reward_entities` carries one row per season and only once
    something has been claimed from it, so an absent row is none.
    """
    for row in (raw or {}).get(BASIN_REWARD_FIELD) or []:
        if isinstance(row, dict) and row.get("res_id") == season:
            count = row.get("count")
            return count if _is_count(count) else 0
    return 0


def _basin(raw, now):
    """(objectives done this season, objectives in a season, rewards
    claimed of them), or (0, None, 0).

    **A season's own row count is not its size.** The game issues an
    objective lazily, so the live season carries only the ones it has
    got to -- fifteen rows, all fifteen scored, for a season of
    twenty-six. Read straight off, that is a finished season.

    So the numerator is the live season's and the denominator is the
    largest any season has reached, which a completed one states
    exactly. Both move to the season's real size as the rows arrive.
    """
    seasons = raw.get(BASIN_FIELD)
    if not isinstance(seasons, dict) or not seasons:
        return 0, None, 0
    sized = {name: rows for name, rows in seasons.items()
             if isinstance(rows, dict) and rows}
    if not sized:
        return 0, None, 0
    total = max(len(rows) for rows in sized.values())
    name, _window = schedules.current(COUNTDOWNS["basin"], raw, now)
    if name not in sized:
        # No schedule for it: the last season the account has rows for.
        name = max(sized)
    done = sum(1 for row in sized[name].values()
               if isinstance(row, dict) and row.get("score"))
    return done, total, _basin_claimed(raw, name)


def _offensive(raw, now):
    """(stars taken in the live Full-Scale Offensive, stars it holds),
    or (0, None) where the snapshot holds no Offensive at all.

    **Its stars are the game client's** for the Offensive running
    (`remnants_reward`'s most, over its `remnants_boss_penalty_list`
    stages). Where the client does not hold it, its bosses are the rows
    the board holds, or the most stages a past Offensive on record had,
    or `OFFENSIVE_BOSSES`, whichever is most: a boss has no row until it
    is fought. A row of another Offensive than the one running is a past
    season's and counts nothing.

    **The stars are the board's or the rewards claimed, whichever is
    more.** Resetting a boss zeroes its row's `star_count` and keeps
    the star rewards already claimed, so the board alone reads a reset
    Offensive as untouched. `remnants_entity.reward_count` counts those
    rewards, and only for the Offensive it names.
    """
    live, _window = schedules.live(COUNTDOWNS["offensive"], raw, now)
    board = raw.get(OFFENSIVE_FIELD)
    rows = [row for row in (board.values() if isinstance(board, dict)
                            else ())
            if isinstance(row, dict)
            and (live is None or row.get("define_id") in (None, live))]
    if not rows and live is None:
        return 0, None
    history = raw.get(OFFENSIVE_HISTORY_FIELD)
    past = [len(season.get("stages") or {})
            for name, season in (history.items()
                                 if isinstance(history, dict) else ())
            if name != live and isinstance(season, dict)]
    bosses = max([len(rows), OFFENSIVE_BOSSES] + past)
    stars = sum(row.get("star_count") or 0 for row in rows)
    standing = raw.get(OFFENSIVE_STANDING_FIELD)
    if (isinstance(standing, dict)
            and standing.get("define_id") in (None, live)
            and _is_count(standing.get("reward_count"))):
        stars = max(stars, standing["reward_count"])
    stated = _limit("offensives", live)
    return stars, (stated[1] if stated else OFFENSIVE_STARS * bosses)


def _one(text, state):
    """One reading, as the single segment a row usually has."""
    return [(text, state)]


def _countdown_state(seconds):
    """What colour a countdown is drawn in, by how long is left."""
    hours = seconds / 3600.0
    for under, state in COUNTDOWN_STATES:
        if under is None or hours < under:
            return state
    return LATER


def _add_countdowns(out, raw, now):
    """Fold each dated content's remaining time into its own row.

    APPENDED to whatever the row already reads rather than replacing
    it: the Basin says how many objectives are done AND how long is
    left, and the pass says its level and its season's end. A row with
    no other reading takes the time alone.

    A content whose window the snapshot does not carry is left as it
    was -- no window is not the same as no time left.
    """
    for key, group in COUNTDOWNS.items():
        seconds = schedules.remaining(group, raw, now)
        left = countdown_words(seconds)
        if not left:
            out.setdefault(key, _one(NO_DATA, UNKNOWN))
            continue
        # The dash is a stand-in for a reading, not a reading -- a row
        # whose only other segment is one drops it rather than saying
        # "nothing, ends in three days".
        rest = [pair for pair in out.get(key, ()) if pair[0] != NO_DATA]
        out[key] = rest + [(left, _countdown_state(seconds))]


def _chaos_progress(raw, now):
    """The live season's weekly chaos score, or None.

    Every season the account has played keeps a row, so the live one is
    the latest `week_id` -- past seasons sit at their own full 8000.

    That same stamp says whether the score is THIS week's. It is not
    zeroed at the reset, so a row left over from last week reads a full
    8000 into a week nothing has been cleared in -- see `_this_week`.
    """
    rows = raw.get(DISASTER_FIELD)
    live = None
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict) or not _is_count(
                row.get("week_clear_score")):
            continue
        week = row.get("week_id") or 0
        if live is None or week > live[0]:
            live = (week, row)
    if live is None:
        return None
    row = live[1]
    return row["week_clear_score"] if _this_week(row, now) else 0


def _operation_tiers(operation):
    """{tier res_id: the Operation Points it pays at} for `operation`:
    the client's, else `CORE_BREAK_TIERS`."""
    held = game_client.known_limits().get("multiplay_weekly")
    tiers = held if isinstance(held, dict) and held else CORE_BREAK_TIERS
    key = operation.removeprefix(MULTIPLAY_PREFIX) + "_"
    return {res_id: points for res_id, points in tiers.items()
            if str(res_id).startswith(key)}


def _operation_points(raw, now):
    """(the week's Operation Points, the week's full) for the Joint
    Operation running, the points None where no capture holds its
    table; None while none runs. See `MULTIPLAY_FIELD`."""
    live, _window = schedules.live(MULTIPLAY_GROUP, raw, now)
    if live is None:
        return None
    tiers = _operation_tiers(live)
    full = max(tiers.values(), default=0) or max(CORE_BREAK_TIERS.values())
    table = raw.get(MULTIPLAY_FIELD)
    if not isinstance(table, dict):
        return None, full
    rows = table.get(live)
    rows = rows if isinstance(rows, dict) else {}
    started = shop_stock.period_start("weekly", raw, now)
    points = 0
    for res_id, row in rows.items():
        if res_id not in tiers or not isinstance(row, dict) \
                or not _is_count(row.get("score")):
            continue
        issued = row.get("issued_time")
        if _is_count(issued) and issued < started:
            continue
        points = max(points, row["score"])
    return points, full


def _live_season(raw):
    """The live disaster season's id, or None.

    The season schedule's newest window, where the snapshot carries
    one: it opens with the season, the standings gaining a row of it
    only with its Great Rift, three weeks at the least later; and no
    season's window has ever been listed before it opened. Else the
    standings, which keep a row per season
    the account has played, the live one carrying the latest
    `score_week_id` -- the same reading the Great Rift row makes.
    """
    windows = schedules.groups(raw).get(
        shop_stock.season_group_of(SEASONAL_SHOP_CATEGORY)) or {}
    newest = max(((window["start_time"], name)
                  for name, window in windows.items()
                  if isinstance(window, dict)
                  and _is_count(window.get("start_time"))), default=None)
    if newest:
        return newest[1]
    seasons = raw.get(GREAT_RIFT_FIELD)
    live = None
    for name, slots in (seasons or {}).items() if isinstance(
            seasons, dict) else ():
        for row in (slots or {}).values() if isinstance(slots, dict) else ():
            if not isinstance(row, dict):
                continue
            week = row.get("score_week_id") or 0
            if live is None or week > live[0]:
                live = (week, name)
    return live[1] if live else None


def _shelf_season(raw):
    """The newest season whose seasonal shelves the wire lists, or None.

    An ended season's products stay in `shop_res_data` long after it:
    seasons 1, 2 and 4's were all there at season 5's first login.
    """
    seasons = {str(product_id).rsplit("_", 1)[0]
               for product_id in (shop_stock.definitions(raw).get(
                   SEASONAL_SHOP_CATEGORY) or {})}
    numbered = [(chaos_estimate.season_number(season), season)
                for season in seasons
                if chaos_estimate.season_number(season) is not None]
    return max(numbered)[1] if numbered else None


def _great_rift(raw, now):
    """(this week's score, the threshold that pays it out, whether the
    week's reward is claimed).

    The standings nest season -> rank slot -> record, and every season
    the account has played keeps its row -- so the live one is picked
    by the LATEST `score_week_id`, not by the biggest score. Past
    seasons carry higher totals than the current week does, and their
    thresholds differ too, one season's top tier asking 500000 and
    another's 300000.

    **A row is not zeroed at the reset**, so the latest one can still
    be last week's: its `score_week_id` is what says which, and a stale
    one scores nothing this week. See `_this_week`.

    The threshold rides in the chosen row once the week's reward is
    claimed, and reads 0 until then; the client's top weekly tier, else
    `GREAT_RIFT_TARGET`, stands in for a 0 as for a row with none. A 0
    taken at its word is a target every score clears. So a 0 is also
    what says the reward waits: claimed is the row's threshold reached.

    **From season 5 the score is on the boss's row**
    (`GREAT_RIFT_BOSS_FIELD`), the rank row of the same week reading 0;
    both tables are read, and the higher score of the week wins.
    """
    stand_in = _limit("rift_target") or GREAT_RIFT_TARGET
    tables = [raw.get(GREAT_RIFT_FIELD), raw.get(GREAT_RIFT_BOSS_FIELD)]
    live = None
    seasons = [s for t in tables if isinstance(t, dict) for s in t.values()]
    for slots in seasons:
        for row in (slots or {}).values() if isinstance(slots, dict) else ():
            if not isinstance(row, dict) or not _is_count(
                    row.get("week_total_score")):
                continue
            # Latest week first, then the higher score of that week's
            # rank slots -- the account holds one row per slot and they
            # report the same week differently.
            rank = (row.get("score_week_id") or 0, row["week_total_score"])
            if live is None or rank > live[0]:
                live = (rank, row)
    if live is None:
        return None, stand_in, False
    row = live[1]
    paid = row.get("week_total_score_reward")
    paid = paid if _is_count(paid) else 0
    this_week = _this_week(row, now, GREAT_RIFT_WEEK_STAMP)
    score = row["week_total_score"] if this_week else 0
    target = paid if paid > 0 else stand_in
    return score, target, this_week and paid >= target


def rift_opens(raw, now):
    """When the live Galactic Disaster season's Great Rift opens, or
    None: with its second part, as the shop's pages date the parts
    (`_page_openings`). None where nothing dates a second part, and the
    row reads the standings as it always has."""
    name, window = schedules.live(
        shop_stock.season_group_of(SEASONAL_SHOP_CATEGORY), raw, now)
    starts = _page_openings(raw, name, window) if name else None
    return starts[1] if starts and len(starts) > 1 else None


def _products_of(key):
    """The product ids inside a shop row's key. See `SHOP_KEY_JOIN`."""
    return tuple(key[len(SHOP_KEY_PREFIX):].split(SHOP_KEY_JOIN))


def _row_tracked(tracked, key):
    """Whether one shop ROW is ticked, merged or not.

    A merged row is ticked only while every product under it is. The
    manager keeps the answer per PRODUCT and ticking the row writes
    all of them, so the two disagree only for a product untracked
    before its row was merged -- which reads as untracked, and one
    click settles.
    """
    return all(tracked(product_id) for product_id in _products_of(key))


def _shop_rows(raw, now):
    """[(key, ((product id, definition), ...), shut, priced)] per shop
    sub-row.

    Off the COLUMNS rather than off the definitions whole, because a
    merged row's key is only knowable from the shop and period that
    merged it -- and a reading keyed differently from its row is a
    reading nothing draws. See `shop_display_rows`.

    `shut` is how much of the row's cap sits on a page that has not
    opened: nought for every shop but the seasonal one, and nought
    there too once its last page is up. See `shop_pages_open`.

    `priced` is the segment a row priced apart from its shop opens
    with -- its price, in the shop heading's colour -- or None
    (`shop_prices_apart`).
    """
    out = []
    for title, _fixed, shops, _events in COLUMNS:
        period = PERIOD_BY_COLUMN.get(title)
        for shop in shops if period else ():
            if shop_shut_for_now(shop, period, raw, now):
                continue
            opened = shop_pages_open(shop, period, raw, now)
            apart = shop_prices_apart(shop, period, raw)
            colour = (_label_tag(shop_head_key(shop, period),
                                 shop_stock.SHOPS[shop]) or (None,))[0]
            for key, group in shop_display_rows(shop, period, raw):
                shut = 0 if opened is None else sum(
                    define.get("limit_count") or 0
                    for _pid, define in group
                    if define.get("link_shop_sub_category_id") not in opened)
                out.append((key, group, shut,
                            (apart[key], colour) if key in apart else None))
    return out


def _expiring_by(expiries, deadline):
    """How many copies expire at or before `deadline`, epoch seconds."""
    return sum(1 for end in expiries if end <= deadline)


def _heads_a_block(key):
    """Whether a row introduces a block of rows below it.

    Every shop's heading, and the Events one. They read as titles
    rather than as tasks, so they take the extra space above that
    separates one block from the rows before it.
    """
    return key.startswith(SHOP_HEAD_PREFIX) or key == EVENT_KEY_PREFIX


def _wheel_reaches_the_text(widget, text):
    """Send a wheel turn over an embedded widget to the Text under it.

    A column taller than the tab scrolls, which is the only way to
    reach a row the block's foot has clipped -- but a checkbox
    embedded in the line is a WINDOW, and the wheel stops at whatever
    is under the pointer. Most of this tab's rows are checkboxes, so
    without this the column scrolls everywhere except where the user
    is likely to be pointing.

    Handed back to the Text's own class binding rather than scrolled
    here: how far one turn goes is Tk's to say, and a second opinion
    would drift from every other Text in the app.
    """
    def _turn(event, w=text):
        try:
            w.event_generate("<MouseWheel>", delta=event.delta)
        except tk.TclError:
            return None
        return "break"

    widget.bind("<MouseWheel>", _turn, add="+")


def _crosses_a_block(above, key):
    """Whether the gap between two rows is a block's own edge.

    True where `key` opens a block, and true where `above` closed one
    -- a shop's last product followed by anything that is not another
    of its products. **Once either way**: charging the pad on both
    sides of a boundary doubles it wherever two blocks touch, which on
    this tab is every shop but the first in its column.

    """
    if above is None:
        return False                # the top of a column crosses nothing
    return _heads_a_block(key) or (_is_shop(above) and not _is_shop(key))


def _row_tags(key, above, boxed=(), block=None, priced=None):
    """The line tags one row takes, beyond its own colours.

    **Exactly one pitch tag per line.** Tk resolves two tags setting
    the same option by tag PRIORITY rather than by adding them, so
    stacking a pad on top of `row` would give a gap that depends on
    the order the tags happened to be created in.

    `above` is the key of the row OVER this one, or None at the top of
    the column. The block pad rides the row below a boundary, so that
    is what says whether this row pays it.

    `boxed` is the keys of the rows carrying a checkbox at the END of
    the line -- the ones asking `Finished?`. Such a row stands taller
    than its words, so it and the row under it both sit closer.

    A shop heading also carries the tab stop its own total sits at --
    see `SHOP_STOP_PREFIX` -- and a shop product in a column of
    `SPLIT_COLUMNS` its shop's (`block`, the heading's key). A product
    priced apart from its shop carries its shop's middle stops instead
    (`priced`, the heading's key), the value stop among them. Those
    tags hold no pitch, and the pitch tag stays first: callers read
    `[0]` for it.
    """
    if _is_shop(key):
        # The first product of a shop sits under WORDS rather than
        # under another box, which the same `spacing1` reads two wider
        # under. See `CHECKBOX_UNDER_HEAD`.
        pitch = ("boxheadrow" if str(above or "").startswith(SHOP_HEAD_PREFIX)
                 else "boxrow")
        if priced:
            return (pitch, MIDDLE_STOP_PREFIX + priced)
        if block and str(block).startswith(SHOP_HEAD_PREFIX):
            return (pitch, VALUE_STOP_PREFIX + block)
        return (pitch,)
    # **A boundary crossed from a checkbox row pays more.** The
    # widget's ink sits lower in its line than a glyph's, so the same
    # `spacing1` reads two tighter under one. See `BLOCK_PAD_FROM_BOX`.
    if _crosses_a_block(above, key):
        pitch = "boxblockrow" if _is_shop(above) else "blockrow"
    else:
        # A row asking `Finished?` carries a checkbox at the end of it
        # and stands taller than its words, which widens the gap on
        # both sides of it. See `BOX_ROW_SLACK`.
        slack = (key in boxed) + (above in boxed)
        pitch = ("row", "row_beside_box", "row_between_boxes")[slack]
    if key.startswith(SHOP_HEAD_PREFIX):
        return (pitch, SHOP_STOP_PREFIX + key)
    if key in MIDDLE_ROWS:
        return (pitch, MIDDLE_STOP_TAG)
    # The stop its countdown lines up at, where it is in a group that
    # has one. See `countdown_group`.
    group = countdown_group(key)
    if group is not None:
        return (pitch, COUNTDOWN_STOP_PREFIX + group)
    return (pitch,)


def _is_count(value):
    """True for a plain int. `bool` is an int and is not a count."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_shop(key):
    """True for a row that is one shop product under its shop."""
    return key.startswith(SHOP_KEY_PREFIX)


def _done(finished):
    """`DONE` or `TODO`, which is what a value's colour comes from."""
    return DONE if finished else TODO


def _spend_state(held, cap, grant):
    """A weekly currency's colour: green at none, orange while the
    coming grant still fits under the cap, red once it would not."""
    if held <= 0:
        return DONE
    return GRANT_FITS if held <= cap - grant else TODO


def _dig(node, path):
    """The value at a path of dict keys, or None where it is not there."""
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node
