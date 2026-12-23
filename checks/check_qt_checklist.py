"""The Qt Checklist tab, built in a window over a copy of the settings
and the newest snapshot, at the default size, offscreen.

**The Tk tab's assertions, by name** (`check_tabs_build`): each function
below carries one over and says what it holds in Qt. Where the Tk one
guarded a mechanism the Qt tab does not have, the Qt one guards what
took its place:

- the Tk tab rebuilt and patched a Text, so `_checklist_redraw_replaces_
  nothing` counted widgets; here it counts the models' signals, and a
  refresh that changes nothing emits none;
- the Tk rows sat in a block of computed height, so `_checklist_block_
  is_tall_enough` and `_checklist_rows_are_all_drawn` measured Tk's
  layout against it; here each view is as tall as its rows and every
  row's pieces sit inside the row the view laid out;
- the Tk checkboxes were windows that swallowed the wheel; here a box is
  painted, and the wheel over one still has to scroll its column.

`_checklist_columns_come_first` has no successor: it pinned the child
order the Tk spacing audit's resolvers walked, and nothing in the Qt
build reaches the columns by child order.

With no snapshot the tab is built over nothing: the shops, events and
expiring items are absent, and what that leaves unchecked is noted.
"""

import tempfile
from itertools import pairwise

from ._harness import add_source_to_path, newest_snapshot, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "the Qt Checklist tab"

# Every UI scale the spacing audit renders: a font's metrics round
# differently at each, and the stops and heights are built from them.
SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)

# What the child could not cover, returned beside its complaints.
_SAID = []


def _say(text):
    _SAID.append(text)


# ------------------------------------------------------------ the setup

def _build(work):
    """(window, tab): a `MainWindow` over a copy of the settings and of
    the newest snapshot, at the default size, the Checklist shown."""
    import shutil
    from pathlib import Path

    from app_core import AppCore
    from ui_qt.main_window import MainWindow
    from views import shell

    data, defaults = scratch_data(work)
    core = AppCore(data, defaults)
    newest = newest_snapshot()
    if newest is not None:
        copy = Path(work) / Path(newest).name
        shutil.copyfile(newest, copy)
        core.load(str(copy))
    window = MainWindow(core, quiet=True)
    window.show()
    # At the design size whatever the scale, after the show: the window
    # sizes itself to the 1920x1080 offscreen screen, which from 1.25x
    # is smaller than the design size, and a squeezed tab is not the
    # layout these assertions are about.
    window.resize(shell.WINDOW_W, shell.WINDOW_H)
    window.tabs.setCurrentWidget(window.slots["checklist"].holder)
    pump()
    tab = window.tab("checklist")
    pump(50)
    return window, tab


class _Tally:
    """Every signal `models` emit that changes what a view shows:
    [(model number, kind, first row, roles)]."""

    def __init__(self, models):
        self.events = []
        for at, model in enumerate(models):
            model.modelReset.connect(
                lambda at=at: self.events.append((at, "reset", None, ())))
            model.layoutChanged.connect(
                lambda *_a, at=at: self.events.append(
                    (at, "layout", None, ())))
            for kind, signal in (("inserted", model.rowsInserted),
                                 ("removed", model.rowsRemoved)):
                signal.connect(lambda _p, first, _last, at=at, kind=kind:
                               self.events.append((at, kind, first, ())))
            model.rowsMoved.connect(
                lambda _p, first, *_a, at=at: self.events.append(
                    (at, "moved", first, ())))
            model.dataChanged.connect(
                lambda top, _bottom, roles=(), at=at: self.events.append(
                    (at, "changed", top.row(), tuple(roles))))

    def clear(self):
        del self.events[:]


class _Frozen:
    """The tab's clock held at one instant, so two refreshes read the
    same countdowns."""

    def __enter__(self):
        import time
        from types import SimpleNamespace

        from ui_qt import checklist_tab
        self.module = checklist_tab
        self.held = checklist_tab.time
        at = time.time()
        checklist_tab.time = SimpleNamespace(time=lambda: at)
        return self

    def __exit__(self, *_exc):
        self.module.time = self.held


def _row_rect(column, row):
    """Row `row` of `column` as its view lays it out."""
    return column.view.visualRect(column.model.index(row))


def _run_centre(column, row, run):
    delegate = column.view.itemDelegate()
    index = column.model.index(row)
    return delegate.run_rect(_row_rect(column, row), index, run).center()


def _tip_at(column, row, run):
    """The tip the pointer gets on `run` of `row`, through the view's
    own delegate."""
    delegate = column.view.itemDelegate()
    index = column.model.index(row)
    return delegate.tip_at(_row_rect(column, row), index,
                           _run_centre(column, row, run))


def _rows(tab):
    """(column, row, key, drawn, runs) for every row of every column."""
    for column in tab.columns:
        model = column.model
        for row in range(model.rowCount()):
            drawn = model.drawn(row)
            yield column, row, model.keys[row], drawn, column.runs_of(drawn)


def _column(tab, title):
    return next(column for column in tab.columns if column.title == title)


def _shop_rows(tab):
    from views import checklist as view
    return [(column, row, key) for column, row, key, _d, _r in _rows(tab)
            if view._is_shop(key)]


# ------------------------------------------------------------ the assertions

def _checklist_redraw_replaces_nothing(tab):
    """A refresh that changes nothing emits nothing; a changed reading
    is one `dataChanged` on its own row; a tick touches its own column.

    A capture saves many times a minute and each save refreshes the
    tab. A model reset, or a signal for a row that did not change,
    repaints or relays out rows for nothing: the flash the Tk tab had.
    Counted on the models' signals, the views' only source; and no
    widget is made or destroyed."""
    from PySide6.QtWidgets import QWidget

    from views import checklist as view
    out = []
    models = tab.models()
    with _Frozen():
        tab.refresh()
        pump()
        before = set(tab.findChildren(QWidget))
        tally = _Tally(models)
        tab.refresh()
        pump()
        if tally.events:
            out.append(f"refreshing the Checklist with unchanged data "
                       f"emitted {tally.events[:6]} (model, kind, row, "
                       f"roles). Every capture save refreshes the tab, so "
                       f"each repaints or relays out rows that did not "
                       f"change.")
        if set(tab.findChildren(QWidget)) != before:
            out.append("refreshing the Checklist with unchanged data made "
                       "or destroyed widgets: a row is a model row, and "
                       "nothing on the tab is rebuilt to show one.")

        # A changed reading: one row of one column.
        shops = _shop_rows(tab)
        if not shops:
            _say("no shop row on the Checklist, so a changed reading's "
                 "signals were not counted")
        else:
            column, row, key = shops[0]
            tally.clear()
            tab.readings = dict(tab.readings)
            tab.readings[key] = (("999999", view.TODO),)
            tab.draw()
            pump()
            want = [(tab.columns.index(column), "changed", row, ())]
            if tally.events != want:
                out.append(f"a changed reading on {key!r} emitted "
                           f"{tally.events[:6]}, not {want}: one "
                           f"`dataChanged`, on its own row and no other.")
            tab.refresh()
            pump()

            # A tick: its own column alone.
            tally.clear()
            tab.tick(key)
            pump(20)
            own = tab.columns.index(column)
            stray = [e for e in tally.events if e[0] != own
                     or e[1] in ("reset", "layout")]
            if stray:
                out.append(f"ticking {key!r} emitted {stray[:6]}: a tick "
                           f"moves its row within its own column, and "
                           f"nothing else changes.")
            if not tally.events:
                out.append(f"ticking {key!r} changed nothing on its "
                           f"column.")
            tab.tick(key)
            pump(20)
    return out


def _checklist_records_while_hidden(tab):
    """A hidden Checklist records from every snapshot and draws only once
    shown, and then once.

    What the records read -- finished streaks, the floor clock, the
    currency ledger, answered questions -- the game purges, so a record
    skipped on one snapshot can be gone by the next."""
    from views import checklist_record as record
    out = []
    window = tab.window_
    names = ("recall_streaks", "settle_floors", "mark_finished", "rates")
    held = {name: getattr(record, name) for name in names}
    calls = dict.fromkeys(names + ("draw",), 0)

    def counting(name, made):
        def call(*args, **kwargs):
            calls[name] += 1
            return made(*args, **kwargs)
        return call

    for name in names:
        setattr(record, name, counting(name, held[name]))
    drawn = tab.draw
    tab.draw = counting("draw", drawn)
    other = next(key for key in window.slots if key != "checklist")
    try:
        window.tabs.setCurrentWidget(window.slots[other].holder)
        pump()
        calls.update(dict.fromkeys(calls, 0))
        tab.refresh()
        skipped = [name for name in names if not calls[name]]
        if skipped:
            out.append(f"a Checklist refresh while another tab showed "
                       f"skipped {', '.join(skipped)}. Those record from "
                       f"the snapshot, and what they read is purged by "
                       f"the game; only the drawing may wait for the tab "
                       f"to be shown.")
        if calls["draw"]:
            out.append("a Checklist refresh while another tab showed drew "
                       "its columns anyway, on every capture reload, for "
                       "a tab nobody is looking at.")
        calls.update(dict.fromkeys(calls, 0))
        window.tabs.setCurrentWidget(window.slots["checklist"].holder)
        pump()
        if calls["draw"] != 1:
            out.append(f"showing the Checklist after a hidden refresh drew "
                       f"it {calls['draw']} times, not once: it would show "
                       f"the rows of whenever it was last visible.")
    finally:
        for name in names:
            setattr(record, name, held[name])
        del tab.draw
    return out


def _checklist_reserve_follows_readings(tab):
    """An event reading a digit wider moves the Events' deadlines; a
    claim adding no digit moves nothing.

    Each event row reserves room for its own reading's shape, so the
    deadlines follow the widest live reading. A column that kept its
    stops when its reserve changed would run the wider reading into its
    deadline. Read off the column's STOP, and the deadline drawn at it:
    a deadline floating after its reading moves too, stop or no stop."""
    import time

    from views import checklist as view
    now = time.time()
    name = "event_schedule_probe_reserve_1"
    key = view.EVENT_KEY_PREFIX + name
    raw = {"event_schedules": {"EVENT_SCHEDULE": {name: {
        "start_time": int(now - 3600), "end_time": int(now + 3 * 86400)}}}}
    tag = view.COUNTDOWN_STOP_PREFIX + view.COUNTDOWN_EVENTS

    def deadline(words):
        """(the Events' deadline stop, where the probe's deadline is
        drawn), None for what is missing."""
        readings = view._readings(raw, now)
        readings[key] = ((words, view.TODO), ("3d left", view.LATER))
        tab.raw, tab.readings, tab.taken_at = raw, readings, now
        tab.finishable = {}
        tab.draw()
        for column in tab.columns:
            row = column.model.row_of(key)
            if row is not None:
                runs = column.runs_of(column.model.drawn(row))
                stops = column.geometry.stops.get(tag) or ()
                return (stops[1][0] if len(stops) > 1 else None,
                        next((run.x for run in runs
                              if run.text == "3d left"), None))
        return None, None

    try:
        (narrow, at), (same, _a), (wide, _w) = (
            deadline(words) for words in ("3/9", "4/9", "13/19"))
    finally:
        tab.refresh()
        pump()
    if None in (narrow, same, wide):
        return [f"the probe event's column declares no deadline stop "
                f"({narrow}, {same}, {wide}), so nothing about its reserve "
                f"was measured."]
    out = []
    if at != narrow:
        out.append(f"the probe event's deadline is drawn at {at}px, off "
                   f"its column's deadline stop at {narrow}.")
    if wide <= narrow:
        out.append(f"an event reading `13/19` where it read `3/9` left "
                   f"the deadlines' stop at {wide}px from {narrow}: the "
                   f"column kept its old stops, and the wider reading runs "
                   f"into its deadline.")
    if same != narrow:
        out.append(f"a claim adding no digit (`3/9` to `4/9`) moved the "
                   f"deadlines' stop from {narrow}px to {same}: digits "
                   f"share one width, so nothing should move.")
    return out


def _checklist_module_rows_take_the_middle(tab):
    """A module row draws its words, its window and its count, the window
    ending at the middle column's right stop and the count at the value
    stop, so both rows' windows and counts line up."""
    from views import checklist as view
    column = _column(tab, "Weekly")
    found = [(row, drawn, runs) for col, row, _k, drawn, runs in _rows(tab)
             if col is column and drawn[0][1].startswith("Delegation Module")]
    if len(found) != 2:
        return [f"the Weekly column draws {len(found)} Delegation Module "
                f"rows, not 2."]
    out = []
    for _row, drawn, runs in found:
        tags = drawn[1]
        values = [run for run in runs if run.kind == "value"]
        if view.MIDDLE_STOP_TAG not in tags or len(values) != 2:
            out.append(f"a Delegation Module row draws "
                       f"{[(r.kind, r.text) for r in runs]} with tags "
                       f"{tags!r}: its window and its count each sit at "
                       f"the middle column's stops.")
            continue
        stops = column.geometry.stops.get(view.MIDDLE_STOP_TAG)
        if stops is None:
            out.append("the Weekly column's rows ask for its middle stops "
                       "and its geometry declares none: the windows and "
                       "counts sit wherever the words end.")
            break
        (end, _right), (base, _left) = stops
        window, count = values
        if window.x + window.width != end or count.x != base:
            out.append(f"a Delegation Module row's window ends at "
                       f"{window.x + window.width}px and its count starts "
                       f"at {count.x}px, not at the middle stops {end} and "
                       f"{base}: the two rows' readings do not line up.")
    return out


def _checklist_prices_apart_take_the_middle(tab):
    """A shop row priced apart draws checkbox, price, count: the price
    ending at its shop's middle stop, in the shop heading's colour, the
    count at the value stop.

    Drawn in the row's red or green, the price would read as a
    verdict; written after the words, the count would land wherever
    the price ends."""
    from views import checklist as view
    out, seen = [], 0
    for column, _row, key, drawn, runs in _rows(tab):
        words = view.SHOP_PRICE_APART.get(key)
        if not words:
            continue
        seen += 1
        tag = next((t for t in drawn[1]
                    if str(t).startswith(view.MIDDLE_STOP_PREFIX)), None)
        values = [run for run in runs if run.kind == "value"]
        if tag is None or len(values) != 2 or values[0].text != words:
            out.append(f"the {column.title!r} row {key!r} draws "
                       f"{[(r.kind, r.text) for r in runs]} with tags "
                       f"{drawn[1]!r}: its price and its count each sit at "
                       f"its shop's middle stops.")
            continue
        head = tag[len(view.MIDDLE_STOP_PREFIX):]
        head_row = column.model.row_of(head)
        label = column.model.drawn(head_row)[0][1] if head_row is not None \
            else ""
        colour = (view._label_tag(head, label) or (None,))[0]
        stops = column.geometry.stops.get(tag)
        if stops is None:
            out.append(f"the {column.title!r} row {key!r} asks for its "
                       f"shop's middle stops {tag!r} and the column's "
                       f"geometry declares none.")
            continue
        (end, _r), (base, _l) = stops
        price, count = values
        if price.x + price.width != end or count.x != base:
            out.append(f"the {column.title!r} row {key!r} ends its price "
                       f"at {price.x + price.width}px and starts its count "
                       f"at {count.x}px, not at its shop's stops {end} and "
                       f"{base}.")
        if price.state != colour:
            out.append(f"the {column.title!r} row {key!r} draws its price "
                       f"in {price.state!r}, not its shop heading's "
                       f"{colour!r}.")
    if not seen:
        _say("no shop row priced apart from its shop was drawn, so the "
             "middle column's drawing was not checked")
    return out


def _checklist_block_is_tall_enough(tab):
    """Each column's view is as tall as its rows, and every row is as
    tall as its lines and the room above it.

    A view shorter than its rows clips the foot of the column without
    a word; a line shorter than a checkbox cuts the box. So: the view
    asks for the sum of its rows, gets it at the default window, and
    lays each row out at the height the delegate gives it; a line is
    at least an indicator tall."""
    from views import checklist as view
    out = []
    for column in tab.columns:
        model, cview = column.model, column.view
        if column.line < column.indicator.height():
            out.append(f"the {column.title!r} column's line is "
                       f"{column.line}px, under its checkbox's "
                       f"{column.indicator.height()}px: every box is cut.")
        want = cview.content_height()
        if cview.viewport().height() < want:
            out.append(f"the {column.title!r} column's rows take {want}px "
                       f"and its view shows {cview.viewport().height()}px "
                       f"at the default window: the rows at its foot are "
                       f"not drawn.")
        delegate = cview.itemDelegate()
        for row in range(model.rowCount()):
            index = model.index(row)
            (key, label, *_r), *_t = model.drawn(row)
            lines = len(view._label_lines(key, label))
            tall = delegate.sizeHint(None, index).height()
            if tall != delegate.row_pad(index) + lines * column.line:
                out.append(f"the {column.title!r} row {key!r} asks for "
                           f"{tall}px, not its room above and {lines} "
                           f"line(s) of {column.line}px.")
                break
            laid = cview.visualRect(index).height()
            if laid != tall:
                out.append(f"the {column.title!r} row {key!r} is laid out "
                           f"{laid}px tall where it asks for {tall}px.")
                break
    return out


def _checklist_rows_are_all_drawn(tab):
    """Every piece of every row sits inside the row its view laid out,
    and every row inside its view, at the default window.

    A run placed past its row is painted over by the next row or cut by
    the view's edge, and nothing on screen says what is missing."""
    out = []
    for column in tab.columns:
        cview = column.view
        port = cview.viewport().rect()
        delegate = cview.itemDelegate()
        bad = None
        for row in range(column.model.rowCount()):
            index = column.model.index(row)
            rect = cview.visualRect(index)
            if not port.contains(rect):
                bad = (f"the {column.title!r} row "
                       f"{column.model.keys[row]!r} is laid out at {rect} "
                       f"outside its view's {port}: it is not drawn.")
                break
            for run in delegate.runs(index):
                box = delegate.run_rect(rect, index, run)
                if not rect.contains(box):
                    bad = (f"the {column.title!r} row "
                           f"{column.model.keys[row]!r} places its "
                           f"{run.kind} {run.text!r} at {box}, outside the "
                           f"row's {rect}: it is cut, or painted over by "
                           f"the next row.")
                    break
            if bad:
                break
        if bad:
            out.append(bad)
        if not column.model.rowCount():
            out.append(f"the {column.title!r} column drew no rows, so "
                       f"nothing about it was measured.")
    return out


def _a_wheel_over_a_checkbox_scrolls_its_column(tab):
    """A column too tall for the tab scrolls under the wheel, the pointer
    on a checkbox too: the only way to reach the rows its foot clips.

    The view is held short here: at a supported window every column
    fits, and what is exercised is the wheel, not the layout."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    shops = _shop_rows(tab)
    if not shops:
        _say("no shop row on the Checklist, so the wheel over a checkbox "
             "was not tried")
        return []
    column, row, key = shops[0]
    cview = column.view
    tall = cview.height()
    cview.setFixedHeight(max(column.line, _row_rect(column, row).bottom()
                             - _row_rect(column, 0).top() + 1))
    pump()
    try:
        bar = cview.verticalScrollBar()
        bar.setValue(0)
        if bar.maximum() <= 0:
            return [f"the {column.title!r} column held to "
                    f"{cview.height()}px has nowhere to scroll, so the "
                    f"wheel was not tried."]
        box = next(run for run in column.runs_of(column.model.drawn(row))
                   if run.kind == "box")
        at = QPointF(_run_centre(column, row, box))
        wheel = QWheelEvent(at, QPointF(cview.viewport().mapToGlobal(
            at.toPoint())), QPoint(0, 0), QPoint(0, -120), Qt.NoButton,
            Qt.NoModifier, Qt.NoScrollPhase, False)
        QApplication.sendEvent(cview.viewport(), wheel)
        pump()
        if bar.value() == 0:
            return [f"a wheel turn over {key!r}'s checkbox in the "
                    f"{column.title!r} column moved nothing. The rows its "
                    f"foot clips can only be reached by scrolling."]
        return []
    finally:
        cview.setMinimumHeight(0)
        cview.setMaximumHeight(16777215)
        cview.verticalScrollBar().setValue(0)
        cview.resize(cview.width(), tall)
        pump()


def _the_checklist_fits_its_window(tab):
    """Every column fits the default window, a `GROUP` at least from the
    next, each as wide as its rows.

    The columns cannot shrink, so a tab wider than its window runs its
    last column off the right edge, where what is missing is invisible
    because nothing beside it looks short."""
    from ui_qt import spacing
    from views import shell
    out = []
    window = tab.window()
    if window.width() > shell.WINDOW_W:
        out.append(f"the window holding the Checklist is "
                   f"{window.width()}px wide, past the default "
                   f"{shell.WINDOW_W}: the columns ask for more than it "
                   f"has.")
    edges = []
    for column in tab.columns:
        left = column.mapTo(tab, column.rect().topLeft()).x()
        edges.append((left, left + column.width(), column))
        if column.view.width() < column.geometry.width:
            out.append(f"the {column.title!r} column's view is "
                       f"{column.view.width()}px wide, under the "
                       f"{column.geometry.width}px its rows take: the "
                       f"columns ask for more than the window has, and "
                       f"each row's end is cut.")
    edges.sort(key=lambda edge: edge[0])
    over = edges[-1][1] - (tab.width() - spacing.EDGE.px)
    if over > 0:
        out.append(f"the Checklist's last column runs {over}px past the "
                   f"tab's edge in a default-sized window.")
    for (_l, right, one), (left, _r, two) in pairwise(edges):
        if left - right < spacing.GROUP.px:
            out.append(f"the {one.title!r} and {two.title!r} columns are "
                       f"{left - right}px apart, under a GROUP "
                       f"({spacing.GROUP.px}px).")
    return out


def _countdowns_line_up(tab):
    """Deadlines sit in a column, and the Events block has its own.

    The rows above the shops write their countdowns to one stop and the
    Events rows to another, each measured against its own rows, so a
    long reading in one does not push the other's deadlines across. The
    `Finished?` boxes share a stop past the Events' deadlines."""
    from views import checklist as view
    column = _column(tab, "Other")
    stops = column.geometry.stops
    groups = {}
    finished = set()
    for col, _row, _key, drawn, runs in _rows(tab):
        if col is not column:
            continue
        tag = next((t for t in drawn[1]
                    if str(t).startswith(view.COUNTDOWN_STOP_PREFIX)), None)
        if tag is None:
            continue
        for run in runs:
            if run.kind == "value" and view.is_countdown(run.text):
                groups.setdefault(tag, set()).add(run.x)
            if run.kind == "finished":
                finished.add(run.x)
    fixed = view.COUNTDOWN_STOP_PREFIX + view.COUNTDOWN_FIXED
    events = view.COUNTDOWN_STOP_PREFIX + view.COUNTDOWN_EVENTS
    out = []
    if len(stops.get(fixed, ())) < 2 \
            or (events in groups and len(stops.get(events, ())) < 3):
        return [f"the two deadline columns declare "
                f"{ {t: stops.get(t) for t in (fixed, events)} }. The rows "
                f"above the shops need a stop for their countdown; the "
                f"Events block needs that and one more for its "
                f"`Finished?` box."]
    for tag, xs in groups.items():
        want = {stops[tag][1][0]}
        if xs != want:
            out.append(f"the deadlines of {tag!r} start at {sorted(xs)}, "
                       f"not all at their stop {sorted(want)}: each starts "
                       f"wherever the reading beside it ends.")
    if finished and finished != {stops[events][2][0]}:
        out.append(f"the `Finished?` boxes start at {sorted(finished)}, not "
                   f"at their stop {stops[events][2][0]}.")
    if events in groups and stops[fixed][1][0] == stops[events][1][0]:
        out.append(f"both deadline columns landed on {stops[fixed][1][0]}. "
                   f"They are measured against different rows and only "
                   f"agree by accident.")
    if fixed not in groups:
        _say("no row above the shops drew a countdown, so the fixed "
             "deadlines' line was not checked")
    return out


def _finished_boxes_ask_only_where_it_is_open(tab):
    """The `Finished?` box is on exactly the rows it is a question for:
    a tally at its own ceiling that nothing proves, an event nothing
    reads but its deadline, or one the user has answered; never a story
    chapter's stars, a group the game settles, or a final reward the
    client lists. Counted against the READINGS, never against the tab's
    own list of open questions."""
    import game_client
    import schedules
    from views import checklist as view
    column = _column(tab, "Other")
    manager = tab.manager
    held = schedules.groups(tab.raw)
    never = {str(name) for group in view.NOT_ASKED_GROUPS
             for name in held.get(group) or ()}
    never |= set(game_client.known_story_stars())
    never |= set(game_client.known_dispatches())
    client = tab.raw.get(view.EVENT_CLIENT_FIELD) or {}
    want, carry, boxes = set(), set(), 0
    for col, _row, key, drawn, runs in _rows(tab):
        # The Events block's own heading row is keyed by the bare prefix.
        if col is not column or key == view.EVENT_KEY_PREFIX \
                or not key.startswith(view.EVENT_KEY_PREFIX):
            continue
        (_k, _label, _ticked, segments, box), *_rest = drawn
        if box is not None:
            carry.add(key)
        boxes += sum(run.kind == "finished" for run in runs)
        name = key[len(view.EVENT_KEY_PREFIX):]
        answered = bool(manager is not None and name in manager.finished)
        read = [s for s in segments if s[1] not in view.DEADLINE_STATES]
        certain = bool(name in client and not client[name][2] and segments
                       and segments[0][1] is view.FINAL_WAITING)
        if name not in never and not certain and (
                answered or not read
                or view.unsure_ceiling(segments) is not None):
            want.add(key)
    out = []
    if carry != want:
        out.append(f"the Events block draws `Finished?` on {sorted(carry)} "
                   f"where the readings leave the question open on "
                   f"{sorted(want)}. Drawing it where the GAME has answered "
                   f"invites a user to contradict it.")
    if boxes != len(carry):
        out.append(f"{len(carry)} row(s) carry the question and {boxes} "
                   f"box(es) are drawn.")
    if not want:
        _say("no event's question was open, so the `Finished?` boxes "
             "were checked only for their absence")
    return out


def _a_shut_seasonal_shop_keeps_its_width(tab):
    """The Galactic Disaster column is as wide shut as with its shelves.

    Between seasons it draws one line where the shop stood; a column
    sized to that line would hand its width to the gaps, the whole tab
    shifting at the season's end. `COLUMN_RESERVE` hands the shut column
    the newest listed season's shelves to be measured by."""
    from views import checklist as view
    raw = tab.raw
    shelf = view._shelf_season(raw)
    if not shelf:
        _say("no seasonal shelves on the wire, so a shut shop's width was "
             "not checked")
        return []
    shop = (view.SEASONAL_SHOP_CATEGORY, view.shop_stock.ALL_SCREENS)
    period = view.PERIOD_BY_COLUMN[view.SEASONAL_COLUMN]
    head = view.shop_head_key(shop, period)
    drawn = ((head, view.shop_stock.SHOPS[shop], None),) + view.shop_rows(
        shop, period, raw, shelf)
    waiting = ((view.NEXT_DISASTER_ROW, view.DISASTER_NEXT % "20 days",
                None),)
    column = _column(tab, view.SEASONAL_COLUMN)
    had_total = view.SHOP_TOTAL_RESERVE.get(head)
    had = view.COLUMN_RESERVE.get(view.SEASONAL_COLUMN)
    try:
        view.SHOP_TOTAL_RESERVE[head] = view.shop_total_widest(
            shop, period, raw, shelf)
        view.COLUMN_RESERVE[view.SEASONAL_COLUMN] = ()
        open_wide = column.geometry_for(drawn).width
        view.COLUMN_RESERVE[view.SEASONAL_COLUMN] = drawn
        shut_wide = column.geometry_for(waiting).width
    finally:
        for table, key, value in (
                (view.SHOP_TOTAL_RESERVE, head, had_total),
                (view.COLUMN_RESERVE, view.SEASONAL_COLUMN, had)):
            if value is None:
                table.pop(key, None)
            else:
                table[key] = value
    if shut_wide != open_wide:
        return [f"the Galactic Disaster column is {shut_wide}px wide shut "
                f"and {open_wide}px with {shelf}'s shelves drawn. Every gap "
                f"between the columns takes up the difference, so the tab "
                f"shifts when the season ends and back when the next shop "
                f"opens."]
    return []


def _a_seasonal_tick_outlives_its_season(tab):
    """A Galactic Disaster tick survives the season turning over.

    Every one of that shop's product ids carries its season, so a tick
    stored under one is lost the day the next season opens. The
    settings store the OFFER instead; this renames a season's products
    to prove the answers follow, and that a shop whose ids outlive a
    season keeps them."""
    from views import checklist as view
    from views import checklist_record as record
    out = []
    live = (tab.definitions or {}).get(view.SEASONAL_SHOP_CATEGORY) or {}
    season = view._shelf_season(tab.raw)
    mine = {product: define for product, define in live.items()
            if season and str(product).startswith(season)}
    if not mine:
        _say("no seasonal shop products to rename, so a tick's season was "
             "not checked")
        return []
    ahead = season[:-2] + "%02d" % (int(season[-2:]) + 1)
    renamed = {product.replace(season, ahead): dict(
        define, id=product.replace(season, ahead))
        for product, define in mine.items()}
    for product in sorted(mine):
        here = record.tracking_id({view.SEASONAL_SHOP_CATEGORY: mine},
                                  product)
        later = record.tracking_id({view.SEASONAL_SHOP_CATEGORY: renamed},
                                   product.replace(season, ahead))
        if here != later:
            out.append(f"{product} is stored under {here!r} and its "
                       f"{ahead} twin under {later!r}. Every tick on this "
                       f"shop is lost the day the season turns.")
            break
        if season in str(here):
            out.append(f"{product} is stored under {here!r}, which names "
                       f"the season.")
            break
    for product in ("town_shop_goods_005", "card_factor_4"):
        if record.define_of(tab.definitions, product) \
                and record.tracking_id(tab.definitions, product) != product:
            out.append(f"{product} is stored under "
                       f"{record.tracking_id(tab.definitions, product)!r} "
                       f"rather than its own id. Only the seasonal shop "
                       f"renames its products.")
    return out


def _checklist_short_names_keep_their_tip(tab):
    """A product whose name is cut short carries the full one: marked,
    and its tip under the pointer on its words.

    `SHORT_NAMES` trades words for column width, and only the tip gives
    them back. A shortened row with no tip is a product named by an
    ellipsis."""
    from views import checklist as view
    out = []
    for res_id, short in view.SHORT_NAMES.items():
        full = view.item_name(res_id)
        if not full:
            out.append(f"SHORT_NAMES shortens item {res_id}, which "
                       f"`item_names` does not name: the tip would have "
                       f"nothing to say.")
        elif len(short) >= len(full):
            out.append(f"SHORT_NAMES turns {full!r} into {short!r}, which "
                       f"is no shorter.")
    shortened = set(view.SHORT_NAMES.values())
    seen = 0
    for column, row, key, drawn, runs in _rows(tab):
        if not view._is_shop(key) or not any(
                drawn[0][1].startswith(short) for short in shortened):
            continue
        seen += 1
        label = next(run for run in runs if run.kind == "label")
        tip = _tip_at(column, row, label)
        if "label" not in column.model.marks(row) or not tip:
            out.append(f"the shop row {drawn[0][1]!r} is a shortened name "
                       f"{'unmarked' if tip else 'with no tip'}, so the "
                       f"full name is nowhere on the tab.")
            break
    if view.SHORT_NAMES and _shop_rows(tab) and not seen:
        out.append("no shop row on the Checklist carries a shortened "
                   "name, so nothing here was checked: SHORT_NAMES no "
                   "longer matches anything the shops sell, or the labels "
                   "stopped going through `product_label`.")
    return out


def _checklist_recalls_a_finished_streak(tab):
    """A streak the game ended reads finished on the next session too:
    a row carrying `completed` is remembered, a row without it gets the
    flag back, and a streak nobody finished stays unfinished."""
    from views import checklist as view
    from views import checklist_record as record
    manager = tab.manager
    if manager is None:
        return ["the Checklist tab was built with no manager, so the "
                "streak memory was never reached."]
    out = []
    was = dict(manager.streaks)
    try:
        raw = {view.ATTENDANCE_FIELD: [
            {"event_id": "check_streak", "received_days": 7,
             "current_days": 7, view.ATTENDANCE_OVER: True}]}
        record.recall_streaks(manager, raw)
        if not manager.streak_finished("check_streak"):
            out.append("a streak arriving with `completed` was not "
                       "remembered. It is said once.")
        raw = {view.ATTENDANCE_FIELD: [
            {"event_id": "check_streak", "received_days": 7,
             "current_days": 7}]}
        record.recall_streaks(manager, raw)
        if not raw[view.ATTENDANCE_FIELD][0].get(view.ATTENDANCE_OVER):
            out.append("a remembered streak did not get its `completed` "
                       "back, so it reads as unfinished from the next "
                       "login onwards.")
        raw = {view.ATTENDANCE_FIELD: [
            {"event_id": "check_other", "received_days": 3,
             "current_days": 3}]}
        record.recall_streaks(manager, raw)
        if raw[view.ATTENDANCE_FIELD][0].get(view.ATTENDANCE_OVER):
            out.append("a streak nobody has finished came back finished.")
    finally:
        manager.streaks = was
        manager._write()
    return out


def _checklist_blinks_while_due(tab):
    """Something about to be lost blinks, and nothing else does.

    A `SOON` row and a period heading in its last day swap between the
    two `SOON` inks each step, a `WARN_BLINK` row between its two; the
    Daily heading, always in its last day, holds still; each step is a
    `BLINK_ROLE` change on the blinking rows alone; a step while the tab
    is hidden stops the blink on its bright ink, and with nothing due
    it stops there too."""
    from ui_qt.checklist_models import BLINK_ROLE
    from ui_qt.widgets import colour
    from views import checklist as view
    from views import checklist_record as record
    from PySide6.QtGui import QPalette

    out = []
    held = (view._period_left, view.disaster_subtext, view.expiring_rows)
    column = tab.columns[0]
    key = column.model.keys[0] if column.model.rowCount() else None
    if key is None:
        return [f"the {column.title!r} column has no row to blink."]
    labels = {c.title: c.countdown for c in tab.columns if c.countdown}
    models = tab.models()

    def heads_ink():
        return {label.palette().color(QPalette.WindowText).name()
                for label in tab.blink_labels}

    def show(state, last_day):
        if last_day:
            view._period_left = lambda title, raw, now: (3600, 86400)
            view.disaster_subtext = lambda raw, now: ("1h left", 0.01, 3600)
        else:
            view._period_left = lambda title, raw, now: (
                5 * 86400, 7 * 86400)
            view.disaster_subtext = lambda raw, now: (
                "20d left", 0.9, 20 * 86400)
        tab.readings = {key: (("x", state),)}
        tab.draw()
        pump()

    def phases():
        return {model.blink_phase for model in models}

    view.expiring_rows = lambda raw, now: []
    tally = _Tally(models)
    try:
        show(view.SOON, True)
        still = [t for t in view.STILL_HEADINGS
                 if labels.get(t) in tab.blink_labels]
        moving = [t for t in labels if t not in view.STILL_HEADINGS
                  and labels[t] not in tab.blink_labels]
        if still or moving:
            out.append(f"in their last day, headings {still} blink and "
                       f"{moving} hold still. Every heading but "
                       f"{sorted(view.STILL_HEADINGS)} blinks.")
        bright = colour(record.ink(view.SOON, 0)).name()
        dark = colour(record.ink(view.SOON, 1)).name()
        if not tab.blink.isActive() or phases() != {0} \
                or heads_ink() - {bright}:
            out.append(f"with a SOON row drawn, the blink is "
                       f"{'' if tab.blink.isActive() else 'not '}running, "
                       f"the rows on step {phases()} and the headings in "
                       f"{heads_ink()}, not step 0 and {bright}.")
        tally.clear()
        tab._blink_step()
        blinking = {(at, row) for at, model in enumerate(models)
                    for row in range(model.rowCount())
                    if model.blinking(row)}
        stepped = {(at, row) for at, kind, row, roles in tally.events
                   if kind == "changed" and roles == (BLINK_ROLE,)}
        other = [e for e in tally.events
                 if e[1] != "changed" or e[3] != (BLINK_ROLE,)]
        if stepped != blinking or other:
            out.append(f"one blink step signalled rows {sorted(stepped)} "
                       f"(and {other[:4]}), where {sorted(blinking)} "
                       f"blink: a step is a `BLINK_ROLE` change on the "
                       f"blinking rows and nothing else.")
        if phases() != {1} or heads_ink() - {dark}:
            out.append(f"one blink step left the rows on {phases()} and "
                       f"the headings in {heads_ink()}, not 1 and {dark}.")
        tab.showing = lambda: False
        tab._blink_step()
        del tab.showing
        if tab.blink.isActive() or phases() != {0}:
            out.append("a step while another tab shows keeps the blink "
                       "running, or stops it on its dark step. Showing "
                       "the tab redraws it, and the redraw restarts it.")
        show(view.WARN_BLINK, False)
        if not tab.blink.isActive() or phases() != {0}:
            out.append("with only a WARN_BLINK row drawn the blink does "
                       "not run from its bright step: an item a week from "
                       "expiring holds still.")
        tab._blink_step()
        if phases() != {1}:
            out.append(f"one blink step left a WARN_BLINK row on "
                       f"{phases()}, not 1.")
        show(view.TODO, False)
        if tab.blink.isActive() or phases() != {0}:
            out.append("with nothing due the blink keeps running, or stops "
                       "on its dark step.")
    finally:
        view._period_left, view.disaster_subtext, view.expiring_rows = held
        tab.__dict__.pop("showing", None)
        tab.refresh()
        pump()
    return out


def _checklist_heading_totals_are_marked(tab):
    """A shop heading's name and total carry its tip and the tail does
    not, and the total takes a heading's shade of its verdict.

    The tip has to reach both the shop's name and its figures, either
    being what a reader points at; a tip about rates over the Sortie
    heading's countdown answers a question nobody asked; and the shade
    is all that separates a heading's answer from its products'."""
    from views import checklist as view
    out = []
    seen = 0
    for column, row, key, drawn, runs in _rows(tab):
        if not key.startswith(view.SHOP_HEAD_PREFIX) or drawn[3] is None:
            continue
        if str(drawn[3][0]).startswith(view.NO_DATA):
            continue
        seen += 1
        label = next(run for run in runs if run.kind == "label")
        total = next((run for run in runs if run.kind == "total"), None)
        if total is None:
            out.append(f"the {column.title!r} heading {key!r} has a total "
                       f"and draws none.")
            continue
        on_label, on_total = (_tip_at(column, row, label),
                              _tip_at(column, row, total))
        if not on_label or not on_total:
            out.append(f"the {column.title!r} heading {key!r} carries its "
                       f"tip on {'its name' if on_label else 'not its name'}"
                       f" and {'its total' if on_total else 'not its total'}"
                       f". Both are what a reader points at.")
        if total.state not in set(view.HEAD_STATE_TAGS.values()):
            out.append(f"the {column.title!r} heading {key!r} draws its "
                       f"total in {total.state!r}, none of HEAD_STATE_TAGS: "
                       f"a heading's verdict is inked the same as its "
                       f"rows'.")
        for tail in runs[runs.index(total) + 1:]:
            if _tip_at(column, row, tail):
                out.append(f"the {column.title!r} heading {key!r} puts its "
                           f"tip on {tail.text!r} after its total, which "
                           f"the rates say nothing about.")
                break
    if not seen:
        said = ("no shop heading on the Checklist showed a total, so "
                "nothing here was checked.")
        if newest_snapshot() is None:
            _say(said)
        else:
            out.append(said)
    return out


def _a_marked_shop_heading_has_something_to_say(tab):
    """A shop heading is underlined exactly where a tip will appear.

    The underline and the pointer are the tab's promise of more to read;
    the free shelves have no rates and no bill, so nothing behind a
    mark there."""
    from views import checklist as view
    out = []
    marked = 0
    for column, row, key, _drawn, runs in _rows(tab):
        if not key.startswith(view.SHOP_HEAD_PREFIX):
            continue
        under = "label" in column.model.marks(row)
        label = next(run for run in runs if run.kind == "label")
        has = bool(_tip_at(column, row, label))
        marked += under
        if under and not has:
            out.append(f"{key!r} in the {column.title!r} column is "
                       f"underlined and has no tip to show.")
        if has and not under:
            out.append(f"{key!r} in the {column.title!r} column has a tip "
                       f"and is not marked, so nothing on screen says to "
                       f"hover it.")
    if not marked:
        said = "no shop heading is marked as carrying a tip"
        if newest_snapshot() is None:
            _say(said + ", with no snapshot to give one rates")
        else:
            out.append(said + ", so this is watching nothing.")
    return out


EXPIRING_PROBE = range(3920033, 3920047)


def _expiring_items_fit_under_the_columns(tab):
    """Expiring Items starts an `UNRELATED` under the tallest column and
    ends inside the tab, every line it lays out drawn; held with every
    Time-Limited item a season's shop sells, more than one column's
    worth, so the fit decides the layout."""
    import time

    from ui_qt import spacing
    raw = tab.core.optimizer.raw_data if tab.core.optimizer else None
    if not isinstance(raw, dict):
        _say("nothing loaded to put expiring items into, so Expiring "
             "Items' fit was not checked")
        return []
    kept = raw.get("inventory", None)
    ends = int(time.time()) + 30 * 24 * 3600
    inventory = dict(kept) if isinstance(kept, dict) else {}
    inventory["period_items"] = [
        {"res_id": res_id, "value": [{"count": 2, "end_time": ends}]}
        for res_id in EXPIRING_PROBE]
    raw["inventory"] = inventory
    out = []
    try:
        tab.refresh()
        pump()
        shown = tab.expiring
        lines = shown.layout_.per_column
        if lines >= len(EXPIRING_PROBE):
            out.append(f"fourteen Expiring Items took {lines} lines in one "
                       f"column at the default window, so nothing here "
                       f"exercised the fit that moves the rest into a "
                       f"second.")
        for _row, _field, box, words, _state in shown.cells():
            if box.bottom() >= shown.height() or box.right() >= \
                    shown.width():
                out.append(f"Expiring Items lays {words!r} out at {box}, "
                           f"past its {shown.width()}x{shown.height()}: "
                           f"the lines at its foot are clipped.")
                break
        tallest = max(column.view.mapTo(tab, column.view.rect()
                                        .bottomLeft()).y() + 1
                      for column in tab.columns)
        head = tab.expiring_head.mapTo(tab, tab.expiring_head.rect()
                                       .topLeft()).y()
        if head - tallest != spacing.UNRELATED.px:
            out.append(f"the Expiring Items heading starts {head - tallest}"
                       f"px under the foot of the tallest column, not an "
                       f"UNRELATED ({spacing.UNRELATED.px}px).")
        foot = shown.mapTo(tab, shown.rect().bottomLeft()).y() + 1
        if foot > tab.height() - spacing.EDGE.px:
            out.append(f"Expiring Items ends {foot}px down a tab "
                       f"{tab.height()}px tall: its last lines are cut.")
        out.extend(_expiring_tips_sit_on_the_names(tab))
        out.extend(_expiring_items_stay_inside_a_short_tab(tab))
    finally:
        if kept is None:
            raw.pop("inventory", None)
        else:
            raw["inventory"] = kept
        tab.refresh()
        pump()
    return out


# A window too short for the tallest column and the expiring lines
# under it: under the app's minimum on purpose, as a small screen at a
# high scale makes it; the window holds itself at its minimum, which is
# short enough.
SHORT_H = 600
SETTLE_MS = 100


def _expiring_items_stay_inside_a_short_tab(tab):
    """In a tab too short for its columns, Expiring Items stays inside
    the tab's width, taking lines from the columns above. Called with
    the probe items held.

    Qt's layout gives the columns their height first; left at the one
    line that leaves it, the block lays its items out a column each,
    past the tab's right edge, where nothing says they are missing."""
    from ui_qt import spacing
    out = []
    window = tab.window()
    size = window.size()
    window.resize(size.width(), SHORT_H)
    # Long enough for the layout's passes: the block's new minimum
    # takes height from the columns, which lays the block out again.
    pump(SETTLE_MS)
    try:
        shown = tab.expiring
        right = shown.mapTo(tab, shown.rect().topRight()).x() + 1
        if right > tab.width() - spacing.EDGE.px \
                or shown.layout_.width > shown.width():
            out.append(f"in a window {SHORT_H}px tall, Expiring Items lays "
                       f"its lines out {shown.layout_.width}px wide, "
                       f"{shown.layout_.per_column} to a column, and ends "
                       f"at {right}px of a tab {tab.width()}px wide: the "
                       f"items past the edge are not drawn.")
        for _row, _field, box, words, _state in shown.cells():
            if box.bottom() >= shown.height():
                out.append(f"in a window {SHORT_H}px tall, Expiring Items "
                           f"lays {words!r} at {box}, below its "
                           f"{shown.height()}px.")
                break
    finally:
        window.resize(size)
        pump(SETTLE_MS)
    return out


def _expiring_tips_sit_on_the_names(tab):
    """Each drawn Expiring Items name carries its own tip, and nothing
    else on its line does. Called with the probe items held."""
    import period_items
    from ui_qt.checklist_tab import tip_text
    from views import checklist as view
    shown, out = tab.expiring, []
    names = {period_items.bare_name(view.item_name(res_id))
             for res_id in EXPIRING_PROBE}
    found = set()
    for row, field, box, words, _state in shown.cells():
        tip = shown.tip_at(box.center())
        if field == 0 and words in names:
            found.add(words)
            want = view.EXPIRING_TIPS.get(words)
            if not shown.model.tipped(row) or (
                    want and tip != tip_text(want)):
                out.append(f"{words!r}'s tip is {tip!r}, marked "
                           f"{shown.model.tipped(row)}, not its own.")
        elif field and tip:
            out.append(f"the pointer on {words!r}, beside a name, shows a "
                       f"tip: the underline says where the tip is, and it "
                       f"ends at the name.")
            break
    if found != names:
        out.append(f"Expiring Items drew {sorted(found)} of the probe's "
                   f"{sorted(names)}.")
    return out


def _click(column, row, run):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.mouseClick(column.view.viewport(), Qt.LeftButton, Qt.NoModifier,
                     _run_centre(column, row, run))
    pump(20)


def _a_click_ticks_a_product_and_answers_a_question(tab):
    """A click on a product's box ticks or unticks it, and so does one
    on its words; a click on a `Finished?` box answers it. Through the
    view, as the pointer does: the assertions above call the tab."""
    from views import checklist as view
    out = []
    shops = _shop_rows(tab)
    if not shops:
        _say("no shop row on the Checklist, so a click on a product was "
             "not tried")
    else:
        column, row, key = shops[0]
        for kind in ("box", "label", "box"):
            row = column.model.row_of(key)
            drawn = column.model.drawn(row)
            run = next(r for r in column.runs_of(drawn) if r.kind == kind)
            _click(column, row, run)
            after = column.model.drawn(column.model.row_of(key))[0][2]
            if after == drawn[0][2]:
                out.append(f"a click on {key!r}'s {kind} left it "
                           f"{'ticked' if after else 'unticked'}.")
                break
        # An odd number of clicks: one more puts it back.
        row = column.model.row_of(key)
        box = next(r for r in column.runs_of(column.model.drawn(row))
                   if r.kind == "box")
        _click(column, row, box)
    column = _column(tab, "Other")
    asked = [(row, key) for _c, row, key, drawn, _r in _rows(tab)
             if _c is column and drawn[0][4] is not None]
    manager = tab.manager
    if not asked or manager is None:
        _say("no `Finished?` question open, so a click on one was not "
             "tried")
        return out
    row, key = asked[0]
    name = key[len(view.EVENT_KEY_PREFIX):]
    was = name in manager.finished
    run = next(r for r in column.runs_of(column.model.drawn(row))
               if r.kind == "finished")
    _click(column, row, run)
    if (name in manager.finished) == was:
        out.append(f"a click on {key!r}'s `Finished?` box left it "
                   f"{'answered' if was else 'open'}.")
    else:
        row = column.model.row_of(key)
        run = next(r for r in column.runs_of(column.model.drawn(row))
                   if r.kind == "finished")
        _click(column, row, run)
    return out


def _the_pointer_gets_the_tip(tab):
    """The tip reaches the pointer: the pointer onto a shop heading's
    name arms its tip (`ui_qt.tips`), which is what goes up; Qt's own
    tooltip event shows no `QToolTip` beside it; and the pointer over
    no row, where the view finds an invalid index, arms nothing and
    raises nothing."""
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QHelpEvent, QMouseEvent
    from PySide6.QtWidgets import QApplication, QToolTip

    from ui_qt.tips import TIPS
    from views import checklist as view
    out = []
    column = tab.columns[0]
    port = column.view.viewport()

    def move(at):
        # Called directly rather than sent: an exception in a Python
        # override that Qt calls is printed and swallowed.
        column.view.mouseMoveEvent(QMouseEvent(
            QEvent.MouseMove, QPointF(at), QPointF(port.mapToGlobal(at)),
            Qt.NoButton, Qt.NoButton, Qt.NoModifier))

    try:
        move(QPoint(-1, -1))
    except Exception as exc:                            # noqa: BLE001
        out.append(f"the pointer over no row raised {exc!r}: the "
                   f"pointer between rows breaks the tab's tips.")
    if TIPS.owner is port:
        out.append("the pointer over no row armed a tip.")
    TIPS.hide()
    heads = [(column, row, key, runs) for column, row, key, _d, runs
             in _rows(tab) if key.startswith(view.SHOP_HEAD_PREFIX)
             and key in tab.shop_tips]
    if not heads:
        _say("no shop heading with a tip, so the tooltip event was not "
             "tried")
        return out
    column, row, key, runs = heads[0]
    label = next(r for r in runs if r.kind == "label")
    at = _run_centre(column, row, label)
    port = column.view.viewport()
    QToolTip.hideText()
    QApplication.sendEvent(port, QHelpEvent(QEvent.ToolTip, at,
                                            port.mapToGlobal(at)))
    pump()
    if QToolTip.text():
        out.append(f"Qt's tooltip event on {key!r}'s name showed a "
                   f"QToolTip, beside the tab's own tip.")
        QToolTip.hideText()
    move(at)
    TIPS.show_now()
    shown = TIPS.shown()
    TIPS.hide()
    want = tab.tip_for(key, "label")
    if shown != want:
        out.append(f"the pointer on {key!r}'s name showed {shown!r}, "
                   f"not its tip.")
    return out


# ------------------------------------------------------------ the run

STEPS = (
    _checklist_redraw_replaces_nothing,
    _checklist_records_while_hidden,
    _checklist_reserve_follows_readings,
    _checklist_module_rows_take_the_middle,
    _checklist_prices_apart_take_the_middle,
    _checklist_block_is_tall_enough,
    _checklist_rows_are_all_drawn,
    _a_wheel_over_a_checkbox_scrolls_its_column,
    _the_checklist_fits_its_window,
    _countdowns_line_up,
    _finished_boxes_ask_only_where_it_is_open,
    _a_shut_seasonal_shop_keeps_its_width,
    _a_seasonal_tick_outlives_its_season,
    _checklist_short_names_keep_their_tip,
    _checklist_recalls_a_finished_streak,
    _checklist_blinks_while_due,
    _checklist_heading_totals_are_marked,
    _a_marked_shop_heading_has_something_to_say,
    _expiring_items_fit_under_the_columns,
    _a_click_ticks_a_product_and_answers_a_question,
    _the_pointer_gets_the_tip,
)


def _a_reload_lets_an_unbuilt_checklist_record(work):
    """A capture's reload builds the Checklist, if it is not built, from
    the snapshot it is about to replace: the tab records from every
    snapshot it reads, and the game purges what it reads."""
    import shutil
    from pathlib import Path

    from app_core import AppCore
    from capture import CaptureManager
    from ui_qt.main_window import MainWindow
    from views import checklist_record as record

    newest = newest_snapshot()
    if newest is None:
        _say("no snapshot to reload over, so a reload's record of the one "
             "before it was not checked")
        return []
    data, defaults = scratch_data(Path(work) / "reload")
    copy = Path(work) / "reload" / Path(newest).name
    shutil.copyfile(newest, copy)
    core = AppCore(data, defaults)
    manager = CaptureManager(output_folder=str(Path(work) / "capture"),
                             log_callback=lambda *a, **k: None)
    manager.get_latest_capture = lambda: str(copy)
    window = MainWindow(core, capture_manager=manager, quiet=True)
    window.load_latest()
    window.show()
    pump()
    out = []
    try:
        if window.tab("checklist") is not None:
            _say("the window built its Checklist unasked, so a reload's "
                 "building of it was not checked")
            return []
        read = []
        held = record.recall_streaks
        record.recall_streaks = lambda manager, raw: (read.append(raw),
                                                      held(manager, raw))
        before = core.optimizer.raw_data
        try:
            window.reload_latest()
            pump()
        finally:
            record.recall_streaks = held
        if not any(raw is before for raw in read):
            out.append("a reload replaced the snapshot without the unbuilt "
                       "Checklist reading it first: what it records from "
                       "that snapshot is lost when the game purges it.")
    finally:
        window.close()
    return out


def _check(work):
    window, tab = _build(work)
    out = []
    for step in STEPS:
        out.extend(f"{step.__name__}: {c}" for c in step(tab))
    window.close()
    out.extend(f"_a_reload_lets_an_unbuilt_checklist_record: {c}"
               for c in _a_reload_lets_an_unbuilt_checklist_record(work))
    return {"failures": out, "notes": list(_SAID)}


def run():
    require_qt()
    add_source_to_path()
    out, said = [], []
    for scale in SCALES:
        got = in_qt("checks.check_qt_checklist:_check", scale=scale,
                    args=(tempfile.mkdtemp(prefix="qt_checklist_"),))
        out.extend(f"at {scale:g}x: {c}" for c in got["failures"])
        said.extend(n for n in got["notes"] if n not in said)
    for text in said:
        note(text)
    return out


# Faults in methods that call zero-argument `super()`, which a text
# fault cannot recompile: each replaces or wraps the method instead.

def _shown_draws_nothing():
    from PySide6.QtWidgets import QWidget

    from ui_qt import checklist_tab
    checklist_tab.ChecklistTab.showEvent = (
        lambda self, event: QWidget.showEvent(self, event))


def _line_under_its_box():
    from ui_qt import checklist_tab
    made = checklist_tab.Column.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.line = self.indicator.height() - 2

    checklist_tab.Column.__init__ = init


def _wheel_swallowed():
    from ui_qt import checklist_tab
    checklist_tab.ColumnView.wheelEvent = lambda self, event: event.accept()


def _move_arms_nothing():
    from ui_qt import checklist_tab
    from ui_qt.tips import TIPS
    made = checklist_tab.ColumnView.mouseMoveEvent

    def move(self, event):
        made(self, event)
        TIPS.leave(self.viewport())

    checklist_tab.ColumnView.mouseMoveEvent = move


def _no_row_asked():
    from ui_qt import checklist_tab

    def move(self, event):
        at = event.position().toPoint()
        index = self.indexAt(at)
        self.itemDelegate().tip_at(self.visualRect(index), index, at)

    checklist_tab.ColumnView.mouseMoveEvent = move


def _expiring_hangs_close():
    from ui_qt import checklist_tab, spacing
    made = checklist_tab.ChecklistTab.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.layout().setSpacing(spacing.BLOCK.px)

    checklist_tab.ChecklistTab.__init__ = init


FAULTS = [
    ("a draw resets every column's model",
     "ui_qt.checklist_tab:ChecklistTab.draw",
     "            column.show_rows(rows, forms)\n",
     "            column.model.beginResetModel()\n"
     "            column.model.endResetModel()\n"
     "            column.show_rows(rows, forms)\n",
     "unchanged data emitted"),
    ("every row repaints on a draw",
     "ui_qt.checklist_models:KeyedRows.sync",
     "            if self.forms[row] != forms[key]:\n",
     "            if True:\n",
     "unchanged data emitted"),
    ("a hidden refresh records nothing",
     "ui_qt.checklist_tab:ChecklistTab.refresh",
     "        record.recall_streaks(manager, raw)\n",
     "        if not self.showing():\n            return\n"
     "        record.recall_streaks(manager, raw)\n",
     "skipped"),
    ("a hidden refresh draws",
     "ui_qt.checklist_tab:ChecklistTab.refresh",
     "        if not self.showing():\n            return\n        self.draw()\n",
     "        self.draw()\n",
     "drew its columns anyway"),
    ("showing the tab draws nothing", _shown_draws_nothing, None, None,
     "not once"),
    ("a column keeps the stops it was built with",
     "ui_qt.checklist_tab:Column.show_rows",
     "        relaid = geometry != self.geometry\n",
     "        relaid = False\n",
     "declares no deadline stop"),
    ("the events' reserve not sized to their readings",
     "ui_qt.checklist_tab:ChecklistTab.draw",
     "        built = view.size_event_readings(view.columns_for(\n"
     "            raw, self.tracked, now, self.definitions), readings)\n",
     "        built = view.columns_for(raw, self.tracked, now,"
     " self.definitions)\n",
     "kept its old stops"),
    ("the module rows' window left-aligned",
     "ui_qt.checklist_layout:column_geometry",
     "            (round((words + base + measure(MIDDLE_WIDEST)) / 2), RIGHT),\n",
     "            (round((words + base + measure(MIDDLE_WIDEST)) / 2), LEFT),\n",
     "Delegation Module row's window ends"),
    ("a price apart drawn as a verdict",
     "views.checklist:_shop_rows",
     "(apart[key], colour) if key in apart else None",
     "(apart[key], TODO) if key in apart else None",
     "not its shop heading's"),
    ("a price apart at the column's stops",
     "views.checklist_record:draw",
     "heads.get(key) if key in SHOP_PRICE_APART else None",
     "None",
     "its shop's middle stops"),
    ("a view shorter than its rows",
     "ui_qt.checklist_tab:ColumnView.sizeHint",
     "return QSize(self.column.geometry.width, self.content_height())",
     "return QSize(self.column.geometry.width, self.content_height() - 40)",
     "rows at its foot are not drawn"),
    ("a line shorter than a checkbox", _line_under_its_box, None, None,
     "under its checkbox"),
    ("a row asks for less than its lines",
     "ui_qt.checklist_tab:RowDelegate.sizeHint",
     "self.row_pad(index) + lines * self.column.line",
     "self.row_pad(index) + lines * self.column.line - 2",
     "asks for"),
    ("a row's pieces placed a line low",
     "ui_qt.checklist_tab:RowDelegate.run_rect",
     "top = rect.top() + self.row_pad(index) + run.line * self.column.line",
     "top = rect.top() + self.row_pad(index)"
     " + (run.line + 1) * self.column.line",
     "outside the row's"),
    ("the wheel stops at a column", _wheel_swallowed, None, None,
     "moved nothing"),
    ("the columns wider than their rows",
     "ui_qt.checklist_tab:ColumnView.sizeHint",
     "return QSize(self.column.geometry.width, self.content_height())",
     "return QSize(self.column.geometry.width + 400, self.content_height())",
     "ask for more than the window has"),
    ("a lone countdown at the reading's stop",
     "ui_qt.checklist_layout:place",
     'tab_to(words, "value", state, 2 if not index else 1)',
     'tab_to(words, "value", state)',
     "wherever the reading beside it ends"),
    ("`Finished?` asked nowhere",
     "ui_qt.checklist_tab:ChecklistTab.draw",
     "            drawn = record.draw(rows, readings, title, self.tracked,\n"
     "                                self.finishable)\n",
     "            drawn = record.draw(rows, readings, title, self.tracked,"
     " {})\n",
     "readings leave the question open"),
    ("a shut seasonal column sized to its line",
     "ui_qt.checklist_layout:column_geometry",
     "    measured = list(rows) + list(COLUMN_RESERVE.get(title, ())\n"
     "                                 if reserve is None else reserve)\n",
     "    measured = list(rows)\n",
     "wide shut"),
    ("a seasonal tick stored under its product id",
     "views.checklist_record:tracking_id",
     "    return SEASONAL_TRACKING % _merged_as(define)\n",
     "    return product_id\n",
     "lost the day the season turns"),
    ("a shortened name with no tip",
     "ui_qt.checklist_tab:ChecklistTab.tip_for",
     "            words = self._product_tip(key)\n",
     "            words = None\n",
     "full name is nowhere"),
    ("a finished streak not remembered",
     "views.checklist_record:recall_streaks",
     "            manager.remember_streak(event_id)\n",
     "            pass\n",
     "not remembered"),
    ("the Daily heading blinks",
     "ui_qt.checklist_tab:ChecklistTab._fill_headings",
     '            if name == "red_last" and column.title not in \\\n'
     "                    view.STILL_HEADINGS:\n",
     '            if name == "red_last":\n',
     "hold still"),
    ("a blink step signals every row",
     "ui_qt.checklist_models:KeyedRows.set_blink",
     "            if self.blinking(row):\n",
     "            if True:\n",
     "blinking rows and nothing else"),
    ("the blink runs on while hidden",
     "ui_qt.checklist_tab:ChecklistTab._blink_step",
     "        if not self.showing():\n            self.blink.stop()\n"
     "            self._blink_set(0)\n            return\n",
     "",
     "another tab shows"),
    ("a WARN_BLINK row holds still",
     "views.checklist_record:BLINKING",
     ", WARN_BLINK: WARN_BLINK_COLOURS",
     "",
     "WARN_BLINK row drawn the blink does not run"),
    ("a heading's total in its rows' shade",
     "ui_qt.checklist_layout:place",
     'tab_to(words, "total", HEAD_STATE_TAGS.get(state, state))',
     'tab_to(words, "total", state)',
     "none of HEAD_STATE_TAGS"),
    ("a heading's total carries no tip",
     "ui_qt.checklist_tab:ChecklistTab.tip_for",
     'kind in ("label",\n'
     '                                                       "total")',
     'kind == "label"',
     "not its total"),
    ("a heading's tip on its countdown",
     "ui_qt.checklist_tab:ChecklistTab.tip_for",
     'kind in ("label",\n'
     '                                                       "total")',
     'kind in ("label", "total", "value")',
     "after its total"),
    ("every shop heading marked",
     "ui_qt.checklist_tab:ChecklistTab._marks",
     'return frozenset({"label", "total"}) if key in self.shop_tips \\\n'
     "                else frozenset()",
     'return frozenset({"label", "total"})',
     "no tip to show"),
    ("Expiring Items in one column however tall",
     "ui_qt.checklist_tab:ExpiringView.fit",
     "return max(1, (height + spacing.ROWS.px) // self.pitch())",
     "return 99",
     "fourteen Expiring Items"),
    ("Expiring Items close under the columns", _expiring_hangs_close,
     None, None, "not an UNRELATED"),
    ("a click on a product's words does nothing",
     "ui_qt.checklist_tab:RowDelegate.editorEvent",
     'if run.kind in ("box", "label") and view._is_shop(key):',
     'if run.kind == "box" and view._is_shop(key):',
     "a click on"),
    ("a click on `Finished?` does nothing",
     "ui_qt.checklist_tab:RowDelegate.editorEvent",
     '        if run.kind == "finished":\n',
     "        if False:\n",
     "`Finished?` box left it"),
    ("the pointer on a tip arms nothing", _move_arms_nothing, None, None,
     "not its tip"),
    ("a reload replaces a snapshot the Checklist never read",
     "ui_qt.main_window:MainWindow.reload_latest",
     "            self._let_the_checklist_record()\n",
     "",
     "without the unbuilt Checklist reading it"),
    ("a tip asked over no row", _no_row_asked, None, None,
     "over no row raised"),
    ("Expiring Items runs past a short tab's edge",
     "ui_qt.checklist_tab:ExpiringView._relayout",
     "        need = self._lines_needed(rows)\n",
     "        need = 1\n",
     "the items past the edge are not drawn"),
    ("an expiring count carries its name's tip",
     "ui_qt.checklist_tab:ExpiringView.tip_at",
     "            if field == 0 and box.contains(pos) and "
     "self.model.tipped(row):\n"
     "                return tip_text(view.EXPIRING_TIPS[words])\n",
     "            if box.contains(pos) and self.model.tipped(row):\n"
     "                return tip_text(view.EXPIRING_TIPS["
     "str(self.model.segments(row)[0][0])])\n",
     "beside a name, shows a tip"),
]
