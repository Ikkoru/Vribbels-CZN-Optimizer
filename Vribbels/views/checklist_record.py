"""What one refresh of the Checklist records, and how each row is drawn,
decided without a toolkit.

`views/checklist.py` reads the snapshot; this is the part of a refresh
that needs the user's own answers as well, kept by `ChecklistManager`:
which shop products are ticked, the `Finished?` answers, the streaks the
game ended, the floor clock and the currency ledger. The Qt tab
(`ui_qt/checklist_tab.py`) calls it on every load; the Tk tab keeps its
own copy of the same methods.

**A refresh records as it reads.** Finished streaks, the floor clock and
the currency ledger come from what the game later purges, so every
snapshot has to pass through `record`, whether or not the tab is shown.
Only the drawing may wait.

Every function takes the manager as an argument and copes with None:
the mockups and the spacing audit build the tab with no settings.
"""

import time

import chaos_estimate
import chaos_store
import game_client
import schedules
import shop_stock
import weekly_reset
from capture.constants import OUTPUT_DIR

from views.checklist import (
    ATTENDANCE_FIELD,
    ATTENDANCE_OVER,
    COLUMNS,
    CYCLE_DONE,
    DEADLINE_STATES,
    DONE,
    EVENT_CLIENT_FIELD,
    EVENT_FINISHED_FIELD,
    EVENT_KEY_PREFIX,
    FINAL_WAITING,
    FLOOR,
    FLOOR_SETTLES_AFTER,
    FULL_COST_LABEL,
    GRANT_FITS,
    HEAD_STATE_TAGS,
    LATER,
    LIKELY_DONE,
    LOCKED_PAGES,
    MUTED,
    NOTHING_READ,
    NOT_ASKED_GROUPS,
    PERIOD_BY_COLUMN,
    RATE_VALUE,
    REWARD_UNCLAIMED,
    SEASONAL_SHOP_CATEGORY,
    SEASONAL_TRACKING,
    SEASON_EARNED_LABEL,
    SHOP_LABEL_COLOURS,
    SHOP_PRICE_APART,
    SHOP_TOTAL_PREFIX,
    SOON,
    SOON_SETTLED,
    SPLIT_COLUMNS,
    STALE_FLOOR,
    TODO,
    WARN,
    WARN_BLINK,
    WARN_BLINK_COLOURS,
    _at_ceiling,
    _dig,
    _is_count,
    _is_shop,
    _label_tag,
    _live_season,
    _merged_as,
    _row_tags,
    _row_tracked,
    _value_blocks,
    currency_earned,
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
    unsure_ceiling,
)

# Each state's ink, by colour name (`views.palette.COLORS`). Green is
# nothing left to do, red something left; a row a snapshot cannot
# answer for takes neither and draws in the ordinary foreground.
#
# A floor draws red like any other unfinished row, and one that has
# stood at its ceiling for two days orange (`FLOOR`). A shop heading's
# own total takes the same yes and no a hair darker and stronger: it
# answers for the whole block under it (`HEAD_STATE_TAGS`). A countdown
# reddens as it runs out; its last day blinks (`BLINKING`).
STATE_COLOURS = {
    DONE: "green", TODO: "red", FLOOR: "red", STALE_FLOOR: "orange",
    LIKELY_DONE: "orange", FINAL_WAITING: "red", CYCLE_DONE: "orange",
    LOCKED_PAGES: "orange", GRANT_FITS: "orange",
    REWARD_UNCLAIMED: "orange", MUTED: "fg_dim",
    HEAD_STATE_TAGS[DONE]: "green_deep", HEAD_STATE_TAGS[TODO]: "red_deep",
    SOON_SETTLED: "red_last", WARN: "orange", LATER: "yellow",
}
# A shop heading's own colour (`SHOP_LABEL_COLOURS`) is its tag's name.
STATE_COLOURS.update({colour: colour for _words, colour in SHOP_LABEL_COLOURS})

# Something about to be lost blinks between two inks: a countdown's last
# day (`SOON`) in the deeper reds, an item a week from expiring
# (`WARN_BLINK`) in two oranges. The second red is the spin boxes'
# clamp alert, `#9b0f1b`, the darkest red the program draws.
BLINKING = {SOON: ("red_last", "#9b0f1b"), WARN_BLINK: WARN_BLINK_COLOURS}
BLINK_MS = 1200

# The `Finished?` box's words: yellow while the question is open, orange
# once answered -- the reading beside it has gone green, and the answer
# is the user's rather than the game's.
FINISHED_OPEN, FINISHED_ANSWERED = "yellow", "orange"


def ink(state, phase=0):
    """The colour name a state draws in at step `phase` of the blink,
    or None for the ordinary foreground."""
    if state in BLINKING:
        return BLINKING[state][phase]
    return STATE_COLOURS.get(state)


def blinks(segments):
    """Whether any of `segments` blinks."""
    return any(state in BLINKING for _words, state in segments or ())


# ------------------------------------------------------------ tracking

def define_of(definitions, product_id):
    """One product's definition off the REMEMBERED definitions, or None.

    The rows are built from those too, so this answers on a capture's
    first save while the row is still drawn.
    """
    for defines in (definitions or {}).values():
        define = (defines or {}).get(product_id) if isinstance(
            defines, dict) else None
        if isinstance(define, dict):
            return define
    return None


def tracking_id(definitions, product_id):
    """What `checklist.json` stores one product's tick under.

    The product id itself, for every shop whose shelves outlive a
    season. **A seasonal product's id carries its season** and is
    renamed when the next one opens, so those are stored under what
    their ROW is merged on: the item, how many a purchase gives, and the
    price (`_merged_as`). A season that reprices something starts that
    row at its default again.
    """
    define = define_of(definitions, product_id)
    if (not define or define.get("link_shop_category_id")
            != SEASONAL_SHOP_CATEGORY):
        return product_id
    return SEASONAL_TRACKING % _merged_as(define)


def tracked(manager, definitions, product_id):
    """Whether the user ticked one shop product."""
    if manager is None:
        return True
    return manager.is_tracked(tracking_id(definitions, product_id))


def set_tracked(manager, definitions, products, on):
    """Tick or untick every product under one row: the row is the unit
    the user ticks, and leaving the others behind would bill for a shelf
    the tab draws as untracked (`_row_tracked`)."""
    if manager is None:
        return
    for stored in {tracking_id(definitions, pid) for pid in products}:
        manager.set_tracked(stored, bool(on))


def product_tip_of(definitions, product_id):
    """One product's full name, or None where its row shows it."""
    define = define_of(definitions, product_id)
    return product_tip(define) if define else None


# ------------------------------------------------------------ recording

def recall_streaks(manager, raw):
    """Put `completed` back on a streak the game has ended, and remember
    one it ends now.

    **The game says a streak is over exactly once**, on the reply to the
    claim that finishes it; the next login sends the row without it.
    Written onto the row because it IS the row's own field, which the
    readers already know.
    """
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


def settle_floors(manager, readings, now=None):
    """Turn a floor that has sat at its own ceiling for two days orange.

    A `FLOOR` reading cannot say whether its work is finished; it can
    say it has not moved. The manager remembers when each row last read
    something new. A row below its ceiling is still work, however long
    it has sat there.
    """
    if manager is None:
        return readings
    now = time.time() if now is None else now
    for key, segments in readings.items():
        for at, (words, state) in enumerate(segments):
            if state is not FLOOR:
                continue
            since = manager.first_seen(key, words, now)
            if _at_ceiling(words) and now - since >= FLOOR_SETTLES_AFTER:
                segments[at] = (words, STALE_FLOOR)
    manager.forget_unseen(readings)
    return readings


def mark_finished(manager, raw, readings):
    """Fold the user's `Finished?` answers into the readings.

    Returns `{row key: (claimed, total, ticked)}` for every event row the
    question is open on: the rows that draw the box, ticked or not.

    **A ticked row reads GREEN and sorts down with the finished**: the
    answer is written onto `raw` for the sort as well. **An answer whose
    reading has moved is gone**: it is kept against the pair it was
    given for, so another reward claimed or another one to claim retires
    it. A row not on the tab is left alone: its event may be over.
    """
    not_asked = {str(name) for group in NOT_ASKED_GROUPS
                 for name in schedules.groups(raw).get(group) or ()}
    # A chapter's `30/30` in red is rewards to claim, not a ceiling
    # nothing proves.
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
        # A final reward the client lists is certain, so a row waiting
        # on one asks nothing.
        certain = (name in client and not client[name][2] and segments
                   and segments[0][1] is FINAL_WAITING)
        # A row with no reading is asked too: an event nothing here
        # reads has only its deadline, and no other way to be done.
        read = [s for s in segments if s[1] not in DEADLINE_STATES]
        pair = (None if name in not_asked or certain
                else unsure_ceiling(segments) if read
                else NOTHING_READ)
        if pair is None:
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


def rates(manager, settings, raw, now, is_tracked):
    """{shop heading key: the (label, value) rows its tip shows}, the
    ledger updated.

    **Recording and reading in one pass**: today's point has to be in
    the ledger before a rate off it can include today. **Dated by the
    snapshot**, not the clock: an old capture's figures belong to the
    day it was taken. A shop with no single currency gets no tip. The
    seasonal shop has no rate and records nothing: its currency is
    wiped every season; it says what the season has paid and the
    estimate instead.
    """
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
                earned, _kind = currency_earned(raw, money)
                lines = () if earned is None else (
                    (SEASON_EARNED_LABEL, RATE_VALUE % (earned, name)),)
                runs_a_day = chaos_estimate.runs_per_day(
                    settings.get("chaos_runs_per_day")
                    if settings is not None else None)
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
                    period, raw, now, shop_stock.season_group_of(shop[0]))
                lines = shop_rates(points, word, days, name)
            out[shop_head_key(shop, period)] = lines + (
                (FULL_COST_LABEL,
                 RATE_VALUE % (shop_full_cost(shop, period, raw, is_tracked),
                               name)),)
    return out


# ------------------------------------------------------------ drawing

def draw(rows, readings, title, is_tracked, finishable):
    """Every row's drawn form, each told what precedes it: what decides
    what the line LOOKS like, and nothing else, so two equal forms mean
    the row can be left alone.

    One row's form is `((key, label, tracked, segments, finished),
    line tags, label tags, total)`: `finished` the row's `Finished?`
    state or None, `line tags` its pitch and its stops (`_row_tags`),
    `total` a shop heading's own total, `(words, state)`, or None.
    """
    blocks = _value_blocks(rows) if title in SPLIT_COLUMNS else {}
    heads = _value_blocks(rows)
    above = None
    out = []
    for key, label, _widest in rows:
        out.append(line(key, label, readings, is_tracked, finishable, above,
                        blocks.get(key),
                        heads.get(key) if key in SHOP_PRICE_APART else None))
        above = key
    return tuple(out)


def line(key, label, readings, is_tracked, finishable, above=None,
         block=None, priced=None):
    """One row's drawn form; see `draw`. An untracked product greys
    every segment: red and green are about work left, and a product
    nobody tracks has none."""
    ticked = not _is_shop(key) or _row_tracked(is_tracked, key)
    segments = tuple(readings.get(key) or ())
    if not ticked:
        segments = tuple((words, MUTED) for words, _s in segments)
    total = readings.get(SHOP_TOTAL_PREFIX + key)
    return ((key, label, ticked, segments, finishable.get(key)),
            _row_tags(key, above, finishable, block, priced),
            _label_tag(key, label), total[0] if total else None)
