"""The Checklist tab: what resets, and how often.

Five headed columns side by side, one per reset period and one for the
Galactic Disaster season, each listing what comes back on it with what
is left to do beside it; under them, Expiring Items. What each row
reads, and which rows there are, is `views/checklist.py`; what a
refresh records, and each row's drawn form, `views/checklist_record.py`;
where each piece of a row sits, `ui_qt/checklist_layout.py`.

**Each column is a view over a model** (`ui_qt/checklist_models.py`).
A row is a model row, keyed; a shop product's tick is a checkable item;
a reading that moves is one `dataChanged`; a row set that changes is
rows removed, moved and inserted in place. Nothing resets a model, so a
capture's saves update the tab in place however often they come. The
blink is a timer flipping a role. Expiring Items is a view of its own.

**A refresh records on every load and draws only while the tab is
shown** (`refresh`): the records come from what the game later purges,
and showing the tab refreshes it. `MainWindow` builds the tab before it
replaces a snapshot the tab has not read.

**Layout, the Tk tab's on the Qt levels**: the columns spread across
the tab, a `GROUP` at least apart with the spare width shared evenly
between them; each column's heading and its countdown centred over its
rows, `BLOCK` above them; rows `ROWS` apart, and a block of rows (a
shop, the Events list, the rows after a shop) another `BLOCK` from the
rows before it; a row's words a `CONTROL` from its reading. Expiring
Items is `UNRELATED` under the tallest column, its lines in columns a
`GROUP` apart, as many to a column as fit above the tab's foot; in a
tab too short for that, as many as keep it inside the tab's width, the
columns above giving up the height and scrolling.

**An event's name is cut to the room the tab has** (`_name_room`), its
whole name in the row's tip: the columns are as wide as their rows and
cannot shrink.
"""

import time

from PySide6.QtCore import QEvent, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QFrame,
                               QLabel, QListView, QSizePolicy,
                               QStyle, QStyledItemDelegate,
                               QStyleOptionButton, QToolTip, QWidget)

import shop_stock
from views import checklist as view
from views import checklist_record as record
from views import shell

from . import spacing, theme
from .checklist_layout import column_geometry, expiring_layout, place
from .checklist_models import BLINK_ROLE, KEY_ROLE, ColumnRows, ExpiringRows
from .widgets import colour, paint_text

# The rows' face, a point above the body text: this tab is read rather
# than scanned. The headings keep the tab heading's face; the countdown
# beside each takes the rows'.
ROW_FONT = "reading"
# How long the tab's width holds still before the event names are fitted
# to it again: a window being dragged wider sends a stream of resizes.
WIDTH_SETTLE_MS = 250
# A pitch tag that opens a block: the row pays another `BLOCK` above it.
BLOCK_PITCHES = frozenset({"blockrow", "boxblockrow"})
# What the pointer becomes over words that carry a tip.
TIP_CURSOR = Qt.WhatsThisCursor


def _measure(font):
    metrics = QFontMetrics(font)
    return metrics.horizontalAdvance


class _Measure:
    """A font as `views.checklist.cut_to_fit` asks for one."""

    def __init__(self, font):
        self.measure = _measure(font)


def tip_html(rows):
    """A tip of (label, value) rows as two aligned columns."""
    import html
    cells = "".join(
        f"<tr><td>{html.escape(str(label))}</td>"
        f"<td style='padding-left:{spacing.CONTROL.px}px'>"
        f"{html.escape(str(value))}</td></tr>" for label, value in rows)
    return f"<table cellspacing=0 cellpadding=0>{cells}</table>"


def tip_text(words):
    """A plain tip, wrapped as rich text so a long one breaks."""
    import html
    return f"<p>{html.escape(str(words))}</p>"


class RowDelegate(QStyledItemDelegate):
    """Paints one column's rows from their drawn form: the words (a
    checkbox and its words for a shop product), the readings at the
    column's stops, a `Finished?` box where the question is open. Says
    where a click toggles and where a tip is."""

    def __init__(self, column):
        super().__init__(column)
        self.column = column

    # ------------------------------------------------------------ geometry

    def runs(self, index):
        model = index.model()
        return self.column.runs_of(model.drawn(index.row()))

    def row_pad(self, index):
        """The room above a row's first line: none at a column's top,
        `ROWS` between rows, and a `BLOCK` more above a row opening a
        block."""
        if index.row() == 0:
            return 0
        tags = index.model().drawn(index.row())[1]
        pad = spacing.ROWS.px
        if tags and tags[0] in BLOCK_PITCHES:
            pad += spacing.BLOCK.px
        return pad

    def sizeHint(self, option, index):
        (key, label, *_r), *_t = index.model().drawn(index.row())
        lines = len(view._label_lines(key, label))
        return QSize(self.column.geometry.width,
                     self.row_pad(index) + lines * self.column.line)

    def run_rect(self, rect, index, run):
        """Where `run` sits inside the row drawn at `rect`."""
        top = rect.top() + self.row_pad(index) + run.line * self.column.line
        return QRect(rect.left() + run.x, top, run.width, self.column.line)

    def run_at(self, rect, index, pos):
        # The view asks for a tip with an invalid index where the
        # pointer is over no row.
        if not index.isValid():
            return None
        for run in self.runs(index):
            if self.run_rect(rect, index, run).contains(pos):
                return run
        return None

    # ------------------------------------------------------------ painting

    def paint(self, painter, option, index):
        model = index.model()
        drawn = model.drawn(index.row())
        marks = model.marks(index.row())
        phase = index.data(BLINK_ROLE) or 0
        (key, _label, ticked, segments, _finished), *_rest = drawn
        column = self.column
        painter.save()
        base = column.font
        under = QFont(base)
        under.setUnderline(True)
        ascent = QFontMetrics(base).ascent()
        muted = segments and segments[-1][1] is view.MUTED
        for run in self.runs(index):
            box = self.run_rect(option.rect, index, run)
            if run.kind == "box":
                column.draw_indicator(painter, box, ticked)
                continue
            if run.kind == "finished":
                column.draw_indicator(painter, box, run.state)
                painter.setFont(base)
                painter.setPen(colour(record.FINISHED_ANSWERED if run.state
                                      else record.FINISHED_OPEN))
                painter.drawText(box.left() + column.overhead,
                                 box.top() + ascent, view.FINISHED_LABEL)
                continue
            if run.kind == "label" and view._is_shop(key) and muted:
                name = "fg_dim"
            else:
                name = record.ink(run.state, phase)
            painter.setPen(colour(name or "fg"))
            painter.setFont(under if run.kind in marks else base)
            painter.drawText(box.left(), box.top() + ascent, run.text)
        painter.restore()

    # ------------------------------------------------------------ input

    def editorEvent(self, event, model, option, index):
        """A click on a product's box or words ticks it; one on a
        `Finished?` box answers it."""
        if event.type() not in (QEvent.MouseButtonRelease,
                                QEvent.MouseButtonDblClick) \
                or event.button() != Qt.LeftButton:
            return False
        run = self.run_at(option.rect, index, event.position().toPoint())
        if run is None:
            return False
        if event.type() == QEvent.MouseButtonDblClick:
            return True
        key = model.data(index, KEY_ROLE)
        if run.kind in ("box", "label") and view._is_shop(key):
            self.column.tick(key)
            return True
        if run.kind == "finished":
            self.column.answer(key)
            return True
        return False

    def tip_at(self, rect, index, pos):
        """The tip over `pos` in the row drawn at `rect`, or None."""
        run = self.run_at(rect, index, pos)
        if run is None:
            return None
        key = index.model().keys[index.row()]
        return self.column.tip_for(key, run.kind)

    def helpEvent(self, event, view_, option, index):
        if event.type() != QEvent.ToolTip:
            return super().helpEvent(event, view_, option, index)
        tip = self.tip_at(option.rect, index, event.pos())
        if tip:
            QToolTip.showText(event.globalPos(), tip, view_)
        else:
            QToolTip.hideText()
            event.ignore()
        return True


class ColumnView(QListView):
    """One column's rows: as wide as the column's geometry and as tall
    as its rows, scrolling with the wheel where the tab is shorter."""

    def __init__(self, column):
        super().__init__(column)
        self.column = column
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setFocusPolicy(Qt.NoFocus)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setUniformItemSizes(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        # The window's own ground, not a list's: the rows stand on the
        # tab as the Tk Text did.
        self.viewport().setAutoFillBackground(False)
        self.setAutoFillBackground(False)

    def content_height(self):
        model, delegate = self.model(), self.itemDelegate()
        if model is None:
            return 0
        return sum(delegate.sizeHint(None, model.index(row)).height()
                   for row in range(model.rowCount()))

    def sizeHint(self):
        return QSize(self.column.geometry.width, self.content_height())

    def minimumSizeHint(self):
        return QSize(self.column.geometry.width,
                     min(self.content_height(), self.column.line))

    def mouseMoveEvent(self, event):
        """The pointer says where a tip is, as the Tk tab's did."""
        super().mouseMoveEvent(event)
        index = self.indexAt(event.position().toPoint())
        tip = None
        if index.isValid():
            tip = self.itemDelegate().tip_at(
                self.visualRect(index), index, event.position().toPoint())
        self.viewport().setCursor(TIP_CURSOR if tip else Qt.ArrowCursor)


class Column(QWidget):
    """One headed column: its heading and countdown, and its rows."""

    ticked = Signal(str)
    answered = Signal(str)

    def __init__(self, tab, title):
        super().__init__(tab)
        self.tab = tab
        self.title = title
        self.setObjectName(f"checklist_{title}")
        self.font = theme.font(ROW_FONT)
        self.measure = _measure(self.font)
        metrics = QFontMetrics(self.font)
        style = self.style()
        self.indicator = QSize(style.pixelMetric(QStyle.PM_IndicatorWidth),
                               style.pixelMetric(QStyle.PM_IndicatorHeight))
        # How far a checkbox's words start from its edge: its indicator
        # and the style's gap before the words.
        self.overhead = (self.indicator.width()
                         + style.pixelMetric(QStyle.PM_CheckBoxLabelSpacing))
        self.line = max(metrics.height(), self.indicator.height())
        self.finished_width = self.overhead + self.measure(
            view.FINISHED_LABEL)
        self.geometry = column_geometry(self.measure, title, (),
                                        self.overhead, spacing.CONTROL.px,
                                        self.finished_width, reserve=())
        self._runs = {}

        layout = spacing.vbox(self, spacing.BLOCK)
        head = spacing.hbox(None, spacing.CONTROL)
        self.heading = QLabel(title, self)
        self.heading.setFont(theme.font("heading"))
        head.addWidget(self.heading, 0, Qt.AlignBottom)
        self.countdown = None
        if title in view.PERIOD_LENGTHS or title == view.SEASONAL_COLUMN:
            self.countdown = QLabel("", self)
            self.countdown.setFont(self.font)
            head.addWidget(self.countdown, 0, Qt.AlignBottom)
        layout.addLayout(head)
        layout.setAlignment(head, Qt.AlignHCenter)
        self.model = ColumnRows(self)
        self.view = ColumnView(self)
        self.view.setModel(self.model)
        self.view.setItemDelegate(RowDelegate(self))
        layout.addWidget(self.view, 0, Qt.AlignHCenter)
        layout.addStretch(1)

    # ------------------------------------------------------------ drawing

    def runs_of(self, drawn):
        runs = self._runs.get(drawn)
        if runs is None:
            runs = self._runs[drawn] = place(drawn, self.geometry,
                                             self.measure, self.overhead,
                                             self.finished_width)
        return runs

    def geometry_for(self, rows, reserve=None):
        return column_geometry(self.measure, self.title, rows, self.overhead,
                               spacing.CONTROL.px, self.finished_width,
                               reserve=reserve)

    def show_rows(self, rows, forms):
        """The column's rows (`columns_for`'s) and each one's form, in
        place. Returns the model's (removed, moved, inserted, changed)."""
        geometry = self.geometry_for(rows) if rows else self.geometry_for(
            (), reserve=())
        relaid = geometry != self.geometry
        if relaid:
            self.geometry = geometry
            self._runs = {}
        counts = self.model.sync(forms)
        if relaid or any(counts[:3]):
            self.view.updateGeometry()
        if relaid:
            # Every row's stops moved: repaint them all, with no change
            # to the rows themselves.
            self.view.doItemsLayout()
            self.view.viewport().update()
        return counts

    def head_width(self):
        """How wide the heading and its countdown ask to be."""
        return self.layout().itemAt(0).sizeHint().width()

    def width_needed(self):
        return max(self.head_width(), self.geometry.width)

    def draw_indicator(self, painter, box, on):
        option = QStyleOptionButton()
        option.initFrom(self.view)
        option.rect = QRect(box.left(),
                            box.top() + (box.height()
                                         - self.indicator.height()) // 2,
                            self.indicator.width(), self.indicator.height())
        option.state = (QStyle.State_Enabled
                        | (QStyle.State_On if on else QStyle.State_Off))
        self.style().drawPrimitive(QStyle.PE_IndicatorCheckBox, option,
                                   painter, self.view)

    # ------------------------------------------------------------ input

    def tick(self, key):
        self.ticked.emit(key)

    def answer(self, key):
        self.answered.emit(key)

    def tip_for(self, key, kind):
        return self.tab.tip_for(key, kind)


class ExpiringView(QWidget):
    """Expiring Items' lines, in columns of as many as fit its height,
    soonest first down each column and on into the next: a view over
    `ExpiringRows`, repainting what its model says changed.

    **Never wider than `room()`**, the width the tab has for it: a tab
    too short for the lines would lay them out a column each, past its
    right edge. The view then asks for as many lines as keep it inside,
    and the columns above give up the height; they scroll."""

    def __init__(self, parent, room):
        super().__init__(parent)
        self.room = room
        self.need = 1
        self.setObjectName("checklist_expiring")
        self.font = theme.font(ROW_FONT)
        self.setFont(self.font)
        self.measure = _measure(self.font)
        self.line = QFontMetrics(self.font).height()
        self.model = ExpiringRows(self)
        for signal in (self.model.rowsInserted, self.model.rowsRemoved,
                       self.model.rowsMoved, self.model.dataChanged,
                       self.model.modelReset):
            signal.connect(self._changed)
        self.layout_ = None
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self._relayout()

    def pitch(self):
        return self.line + spacing.ROWS.px

    def fit(self, height=None):
        """How many lines a column holds in `height` (this view's own by
        default): whole lines, `ROWS` apart, at least one."""
        height = self.height() if height is None else height
        return max(1, (height + spacing.ROWS.px) // self.pitch())

    def _rows(self):
        model = self.model
        return [(model.keys[row], model.segments(row))
                for row in range(model.rowCount())]

    def _laid(self, rows, per_column):
        return expiring_layout(self.measure, rows, per_column,
                               spacing.CONTROL.px, spacing.GROUP.px)

    def _lines_needed(self, rows):
        """The fewest lines to a column that keep the block inside
        `room()`; all of them where nothing narrower fits."""
        room = self.room()
        for per_column in range(1, len(rows)):
            if self._laid(rows, per_column).width <= room:
                return per_column
        return max(1, len(rows))

    def _relayout(self, *_args):
        rows = self._rows()
        need = self._lines_needed(rows)
        made = self._laid(rows, max(self.fit(), need))
        grown = need != self.need
        self.need = need
        if made != self.layout_ or grown:
            width = self.layout_.width if self.layout_ else None
            self.layout_ = made
            if made.width != width or grown:
                self.updateGeometry()
        self.update()

    def _changed(self, *_args):
        self._relayout()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()

    def sizeHint(self):
        return QSize(self.layout_.width, self.pitch())

    def minimumSizeHint(self):
        return QSize(self.layout_.width,
                     self.need * self.pitch() - spacing.ROWS.px)

    def cells(self):
        """[(row, field, QRect, words, state)] for every field drawn."""
        out = []
        for row in range(self.model.rowCount()):
            column, line = self.layout_.cell(row)
            if column >= len(self.layout_.fields):
                continue
            xs = self.layout_.fields[column]
            top = line * self.pitch()
            for field, (words, state) in enumerate(self.model.segments(row)):
                words = str(words)
                out.append((row, field,
                            QRect(xs[field], top, self.measure(words),
                                  self.line), words, state))
        return out

    def paintEvent(self, event):
        painter = QPainter(self)
        under = QFont(self.font)
        under.setUnderline(True)
        ascent = QFontMetrics(self.font).ascent()
        phase = self.model.blink_phase
        for row, field, box, words, state in self.cells():
            painter.setPen(colour(record.ink(state, phase) or "fg"))
            painter.setFont(under if field == 0 and self.model.tipped(row)
                            else self.font)
            painter.drawText(box.left(), box.top() + ascent, words)
        painter.end()

    def tip_at(self, pos):
        for row, field, box, words, _state in self.cells():
            if field == 0 and box.contains(pos) and self.model.tipped(row):
                return tip_text(view.EXPIRING_TIPS[words])
        return None

    def event(self, event):
        if event.type() == QEvent.ToolTip:
            tip = self.tip_at(event.pos())
            if tip:
                QToolTip.showText(event.globalPos(), tip, self)
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.setCursor(TIP_CURSOR if self.tip_at(event.position().toPoint())
                       else Qt.ArrowCursor)


class ChecklistTab(QWidget):
    """The Checklist over `core` (an `AppCore`, or the mockups' canned
    one with no managers); `window` the main window, None for a tab
    built alone."""

    # A refresh drew the tab: for a check waiting on one.
    drawn = Signal()

    def __init__(self, core, window=None):
        super().__init__()
        self.setObjectName("checklist_tab")
        self.core = core
        self.window_ = window
        # The last `shop_res_data` seen: a capture's first snapshot is
        # written before the shops arrive, and without it the shop half
        # of the tab would vanish until the next save.
        self.definitions = None
        self.raw = {}
        self.readings = {}
        self.finishable = {}
        self.shop_tips = {}
        self.event_tips = {}
        self.taken_at = None

        layout = spacing.vbox(self, spacing.UNRELATED, spacing.EDGE)
        row = spacing.hbox(None, spacing.GROUP)
        self.columns = []
        for index, (title, *_rest) in enumerate(view.COLUMNS):
            if index:
                # The spare width shared evenly between the columns.
                row.addStretch(1)
            column = Column(self, title)
            column.ticked.connect(self.tick)
            column.answered.connect(self.answer)
            row.addWidget(column)
            self.columns.append(column)
        layout.addLayout(row)

        block = QWidget(self)
        block.setObjectName("checklist_expiring_block")
        inner = spacing.vbox(block, spacing.BLOCK)
        self.expiring_head = QLabel(view.EXPIRING_HEADING, block)
        self.expiring_head.setFont(theme.font("heading"))
        inner.addWidget(self.expiring_head, 0, Qt.AlignHCenter)
        self.expiring = ExpiringView(
            block, lambda: self.width() - 2 * spacing.EDGE.px)
        inner.addWidget(self.expiring, 1)
        foot = spacing.hbox(None, spacing.NONE)
        foot.addWidget(block)
        foot.addStretch(1)
        layout.addLayout(foot, 1)

        self.blink = QTimer(self)
        self.blink.setInterval(record.BLINK_MS)
        self.blink.timeout.connect(self._blink_step)
        self.blink_phase = 0
        self.blink_labels = []
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(WIDTH_SETTLE_MS)
        self._settle.timeout.connect(self._refit)
        self._fitted_width = None

        if window is not None and hasattr(window, "data_loaded"):
            window.data_loaded.connect(self.refresh)
        self.refresh()

    # ------------------------------------------------------------ context

    @property
    def manager(self):
        return getattr(self.core, "checklist_manager", None)

    @property
    def settings_manager(self):
        return getattr(self.core, "settings_manager", None)

    def tracked(self, product_id):
        return record.tracked(self.manager, self.definitions, product_id)

    def showing(self):
        return self.isVisible()

    # ------------------------------------------------------------ refresh

    def refresh(self):
        """Record from the loaded snapshot, and draw it where the tab is
        shown. Called on every load, on a tick and on every show.

        Everything before `if not self.showing()` records and runs on
        every load: what it reads, the game later purges."""
        raw = getattr(getattr(self.core, "optimizer", None), "raw_data",
                      None) or {}
        now = time.time()
        manager = self.manager
        record.recall_streaks(manager, raw)
        view.event_totals_onto(raw, now)
        readings = record.settle_floors(
            manager, view._readings(raw, now, tracked=self.tracked), now)
        # Before the columns are built: the sort reads the answers off
        # `raw`, and the rows are built from that.
        self.finishable = record.mark_finished(manager, raw, readings)
        self.shop_tips = record.rates(manager, self.settings_manager, raw,
                                      now, self.tracked)
        self.raw, self.readings, self.taken_at = raw, readings, now
        seen = shop_stock.definitions(raw)
        if seen:
            self.definitions = seen
        if not self.showing():
            return
        self.draw()

    def draw(self):
        """Bring every model to the last refresh's readings, in place."""
        raw, readings, now = self.raw, self.readings, self.taken_at
        built = view.size_event_readings(view.columns_for(
            raw, self.tracked, now, self.definitions), readings)
        built = self._fit_event_names(built)
        for column, (title, rows) in zip(self.columns, built, strict=True):
            drawn = record.draw(rows, readings, title, self.tracked,
                                self.finishable)
            forms = [(form[0][0], (form, self._marks(form)))
                     for form in drawn]
            column.show_rows(rows, forms)
        self.expiring.model.sync([
            (key, (tuple(segments),
                   key != view.EXPIRING_KEY_PREFIX
                   and str(segments[0][0]) in view.EXPIRING_TIPS))
            for key, segments in view.expiring_rows(raw, now)])
        self._fill_headings(raw, now)
        self._blink_restart()
        self.drawn.emit()

    def _marks(self, drawn):
        """Which parts of a row carry a tip: underlined, and the pointer
        changes over them. A shop heading only where it has something
        to say; a product where its row shortens its name; an event
        where its name is cut."""
        (key, *_rest), *_tags = drawn
        if key.startswith(view.SHOP_HEAD_PREFIX):
            return frozenset({"label", "total"}) if key in self.shop_tips \
                else frozenset()
        if view._is_shop(key):
            return frozenset({"label"}) if self._product_tip(key) \
                else frozenset()
        if key in self.event_tips:
            return frozenset({"label"})
        return frozenset()

    def _product_tip(self, key):
        return record.product_tip_of(self.definitions,
                                     view._products_of(key)[0])

    def tip_for(self, key, kind):
        """The tip over part `kind` of row `key`, or None."""
        if key.startswith(view.SHOP_HEAD_PREFIX):
            rows = self.shop_tips.get(key)
            return tip_html(rows) if rows and kind in ("label",
                                                       "total") else None
        if view._is_shop(key) and kind in ("label", "box"):
            words = self._product_tip(key)
            return tip_text(words) if words else None
        if kind == "label" and key in self.event_tips:
            return tip_text(self.event_tips[key])
        return None

    # ------------------------------------------------------------ names

    def _fit_event_names(self, built):
        """`columns_for`'s columns, every event name too wide for the
        room cut to fit, the whole names kept for the rows' tips."""
        font = _Measure(theme.font(ROW_FONT))
        room = self._name_room(built)
        self.event_tips = {}
        out = []
        for title, rows in built:
            fitted = []
            for key, label, widest in rows:
                if key.startswith(view.EVENT_KEY_PREFIX) \
                        and key != view.EVENT_KEY_PREFIX:
                    cut = view.cut_to_fit(font, label, room)
                    if cut != label:
                        self.event_tips[key] = label
                        label = cut
                fitted.append((key, label, widest))
            out.append((title, tuple(fitted)))
        return out

    def _name_room(self, built):
        """How wide an event's name may draw: the tab's width, less its
        edges, the least gap between every two columns, every other
        column, and what the Events block draws beside its names. The
        default window's width before the tab is laid out."""
        width = self.width() if self.showing() and self.width() > 1 \
            else shell.WINDOW_W
        self._fitted_width = width
        room = width - 2 * spacing.EDGE.px \
            - (len(built) - 1) * spacing.GROUP.px
        for column, (_title, rows) in zip(self.columns, built, strict=True):
            events = [(key, "" if key != view.EVENT_KEY_PREFIX else label, w)
                      for key, label, w in rows
                      if key.startswith(view.EVENT_KEY_PREFIX)]
            if len(events) > 1:
                # The names are what is left to give: the Events block
                # drawn with every name empty is what it needs besides.
                room -= column.geometry_for(events, reserve=()).width
                continue
            room -= max(column.head_width(),
                        column.geometry_for(rows).width if rows else 0)
        return room

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            # Expiring Items' room is the tab's width.
            self.expiring._relayout()
        if event.size().width() != self._fitted_width:
            self._settle.start()

    def _refit(self):
        if self.showing() and self.width() != self._fitted_width:
            self.draw()

    # ------------------------------------------------------------ headings

    def _fill_headings(self, raw, now):
        """The countdown beside each heading that has one. The Galactic
        Disaster's counts a season, not a period; between seasons it has
        no share to colour and takes a note's dim ink."""
        self.blink_labels = []
        for column in self.columns:
            label = column.countdown
            if label is None:
                continue
            if column.title == view.SEASONAL_COLUMN:
                words, share, left = view.disaster_subtext(raw, now)
                name = "fg_dim" if share is None else view._heading_colour(
                    view._share_band(share), left)
                text = words or ""
            else:
                left, length = view._period_left(column.title, raw, now)
                if left is None:
                    label.setText("")
                    continue
                name = view._heading_colour(view._period_band(left, length),
                                            left)
                text = view._period_words(left)
            # A heading in its last day blinks with the rows (`SOON`).
            if name == "red_last" and column.title not in \
                    view.STILL_HEADINGS:
                self.blink_labels.append(label)
                name = record.ink(view.SOON, self.blink_phase)
            label.setText(text)
            paint_text(label, name)

    # ------------------------------------------------------------ blink

    def models(self):
        return [column.model for column in self.columns] \
            + [self.expiring.model]

    def _blink_restart(self):
        """Run the blink while anything on the tab blinks; stop it on
        the bright step while nothing does or the tab is not shown."""
        due = self.showing() and (self.blink_labels or any(
            model.any_blinking() for model in self.models()))
        if due:
            if not self.blink.isActive():
                self.blink.start()
            return
        self.blink.stop()
        self._blink_set(0)

    def _blink_step(self):
        if not self.showing():
            self.blink.stop()
            self._blink_set(0)
            return
        self._blink_set(1 - self.blink_phase)

    def _blink_set(self, phase):
        self.blink_phase = phase
        for model in self.models():
            model.set_blink(phase)
        for label in self.blink_labels:
            paint_text(label, record.ink(view.SOON, phase))

    # ------------------------------------------------------------ input

    def tick(self, key):
        """Tick or untick one product row, then redraw: the row sinks
        within its shop, or comes back up. Redrawn once the click is
        done, not inside it."""
        model_row = None
        for column in self.columns:
            model_row = column.model.row_of(key)
            if model_row is not None:
                ticked = column.model.drawn(model_row)[0][2]
                break
        else:
            return
        record.set_tracked(self.manager, self.definitions,
                           view._products_of(key), not ticked)
        QTimer.singleShot(0, self.refresh)

    def answer(self, key):
        """Answer one `Finished?`, then redraw: answered, the row sorts
        down among the finished."""
        state = self.finishable.get(key)
        manager = self.manager
        if state is None or manager is None:
            return
        claimed, total, ticked = state
        manager.call_finished(key[len(view.EVENT_KEY_PREFIX):], claimed,
                              total, done=not ticked)
        QTimer.singleShot(0, self.refresh)

    # ------------------------------------------------------------ showing

    def showEvent(self, event):
        """Draw what loaded while another tab showed: a refresh records
        on every load and draws only while the tab is shown."""
        super().showEvent(event)
        self.refresh()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.blink.stop()
        self._blink_set(0)
