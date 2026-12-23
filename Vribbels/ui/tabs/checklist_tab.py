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
import time
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

import chaos_estimate
import chaos_store
import game_client
import schedules
import shop_stock
import weekly_reset
from capture.constants import OUTPUT_DIR

from ..base_tab import BaseTab
from ..utils.checkbox import make_checkbox
from ..utils.spinbox_clamp import CLAMP_ALERT
from ..utils.tab_header import HEADING_FONT, make_heading
from ..utils.tooltip import Tooltip
from ui.scaling import WINDOW_H, WINDOW_W, px
from views.checklist import (
    ATTENDANCE_FIELD,
    ATTENDANCE_OVER,
    COLUMNS,
    COLUMN_RESERVE,
    COLUMN_SEP,
    COUNTDOWN_EVENTS,
    COUNTDOWN_FIXED,
    COUNTDOWN_STOP_PREFIX,
    CYCLE_DONE,
    DEADLINE_STATES,
    DONE,
    EVENT_CLIENT_FIELD,
    EVENT_FINISHED_FIELD,
    EVENT_KEY_PREFIX,
    EVENT_TIP_PREFIX,
    EXPIRING_HEADING,
    EXPIRING_KEY_PREFIX,
    EXPIRING_LATER,
    EXPIRING_TIPS,
    EXPIRING_TIP_PREFIX,
    FINAL_WAITING,
    FINISHED_LABEL,
    FLOOR,
    FLOOR_SETTLES_AFTER,
    FULL_COST_LABEL,
    GRANT_FITS,
    HEAD_LINE_TAG,
    HEAD_STATE_TAGS,
    LATER,
    LIKELY_DONE,
    LINE_SEP,
    LOCKED_PAGES,
    MIDDLE_ROWS,
    MIDDLE_STOP_PREFIX,
    MIDDLE_STOP_TAG,
    MIDDLE_WIDEST,
    MUTED,
    NOTHING_READ,
    NOT_ASKED_GROUPS,
    PERIOD_BY_COLUMN,
    PERIOD_LENGTHS,
    RATE_VALUE,
    REWARD_UNCLAIMED,
    SEASONAL_COLUMN,
    SEASONAL_SHOP_CATEGORY,
    SEASONAL_TRACKING,
    SEASON_EARNED_LABEL,
    SEGMENT_GAP,
    SHOP_HEAD_PREFIX,
    SHOP_LABEL_COLOURS,
    SHOP_PRICE_APART,
    SHOP_STOP_PREFIX,
    SHOP_TIP_PREFIX,
    SHOP_TOTAL_FALLBACK,
    SHOP_TOTAL_PREFIX,
    SHOP_TOTAL_RESERVE,
    SOON,
    SOON_SETTLED,
    SPLIT_COLUMNS,
    STALE_FLOOR,
    STILL_HEADINGS,
    TODO,
    UNKNOWN,
    VALUE_STOP_PREFIX,
    WARN,
    WARN_BLINK,
    WARN_BLINK_COLOURS,
    WIDEST_COUNTDOWN,
    _at_ceiling,
    _dig,
    _head_tags,
    _heading_colour,
    _is_count,
    _is_shop,
    _label_lines,
    _label_tag,
    _live_season,
    _merged_as,
    _period_band,
    _period_left,
    _period_words,
    _products_of,
    _readings,
    _row_tags,
    _row_tracked,
    _same_rows,
    _share_band,
    _value_blocks,
    _value_lines,
    columns_for,
    countdown_group,
    countdown_reserve,
    currency_earned,
    cut_to_fit,
    disaster_subtext,
    event_totals_onto,
    is_countdown,
    item_name,
    product_tip,
    season_estimate,
    season_estimate_label,
    shop_currency,
    shop_full_cost,
    shop_head_key,
    shop_period,
    shop_rates,
    shop_shut_for_now,
    size_event_readings,
    unsure_ceiling,
)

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
BLINK_COLOURS = ("red_last", CLAMP_ALERT)
BLINKING = {SOON: BLINK_COLOURS, WARN_BLINK: WARN_BLINK_COLOURS}
BLINK_MS = 1200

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


# The rows' face -- a point above the app's body text, this tab being
# read rather than scanned. The column HEADINGS are not this: they come
# from the shared helper and keep its own face.
#
# Everything the block is sized and spaced by is measured off this, so
# changing it moves the rows, the stops and the block's height
# together, the checkboxes' own widths included (`_checkbox_overhead`).
ROW_FONT = ("Segoe UI", 10)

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
        # Nor is a day of dispatches: it comes back tomorrow.
        not_asked |= set(game_client.known_dispatches())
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
