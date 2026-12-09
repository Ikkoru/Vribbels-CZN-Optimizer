"""The Stats & Gacha History tab: every pull the game has listed, how
lucky it was, and the account's Sortie, Great Rift and Full-Scale
Offensive standings.

`gacha_history.py` does the gacha reading and arithmetic,
`stats_history.py` the standings', `views.gacha_history` words them and
`views.gacha_sheet` lays the gacha sheet out; this draws them. Two lists
side by side: one row per banner family with its luck on the left, and
the pulls of whichever family is selected, newest first. Under the
banners, the gacha figures across banners, and under those a list per
standing with a column per season, newest first.

**The Banners list takes the width the window leaves**, in its last
column; the Pulls list keeps its columns' width. The sheet and the
Great Rift's list sit in the Banners list's column and keep to its
width. The Offensive's and the Sortie's lists sit at the window's foot,
their tops level, under the banners while both fit there whole, else
across the whole window with the Pulls list ending above them; they
share their room so that each shows as many seasons as the other
(`share_pair`). A list past its room scrolls sideways, newest in view.

**Nothing is read until the tab is first shown.** The luck figures are
an exact convolution over every 5-star the history holds, which is a
few tenths of a second the first time.
"""

import json
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QSize, Qt
from PySide6.QtGui import QFontMetrics, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog,
                               QFrame, QMessageBox, QPushButton,
                               QSizePolicy, QWidget)

import gacha_history as gh
import stats_history as sh
from views import gacha_history as view
from views import gacha_sheet as sheet
from views.gacha_history import (
    BEHIND_TAG,
    DIVISION_COLOURS,
    FILTERS,
    HELP_TEXT,
    NO_VALUE,
    OFFENSIVE_NOTE,
    OFFENSIVE_TITLE,
    OVERALL_TITLE,
    RIFT_NOTE,
    RIFT_TITLE,
    ROW_TIPS,
    SEASON_HEADING,
    SORTIE_NOTE,
    SORTIE_TITLE,
    STAR_COLOURS,
    UNKNOWN_COLOUR,
    URGENT_TAG,
    _unit_names,
)

from . import spacing, theme
from .tables import KeepTone, KeyedTable, KeyedTableView
from .tips import TIPS
from .widgets import TIP_CURSOR, Asks, Panel, colour, label, paint_text

# (key, heading, the widest things it will hold, alignment). Widths are
# measured from those in the list's own fonts; a callable is read when
# the list is built.
SUMMARY_COLUMNS = (
    ("banner", "Banner", tuple(gh.POOL_LABELS.values()) + (gh.SKIN_LABEL,),
     "w"),
    ("pulls", "Pulls", ("99,999",), "e"),
    ("fives", "5★", ("999",), "e"),
    ("avg", "Avg 5★ pull", ("99.9",), "e"),
    ("game", "Expected avg", ("99.9",), "e"),
    ("luck", "Luck", ("Bottom 50%", "Bottom 0.1%", "Bottom <0.1%"), "e"),
    ("fifty", "50/50 won", ("99 of 99",), "e"),
    ("fours", "4★", ("9999",), "e"),
    ("four_avg", "Avg 4★ pull", ("99.9",), "e"),
    ("pity", "Pity now", ("99",), "e"),
    ("read", "Last read", ("0000-00-00 00:00",), "w"),
)
PULL_COLUMNS = (
    ("number", "#", ("99999",), "e"),
    ("unit", "Unit", _unit_names, "w"),
    ("stars", "Rarity", ("5★",), "c"),
    ("pull", "Pull", ("70",), "e"),
    ("featured", "Rate-up", _unit_names, "w"),
    ("outcome", "50/50", (gh.WON, gh.LOST, gh.GUARANTEED, gh.RATE_UP,
                          gh.UNKNOWN, gh.DUPLICATE), "w"),
    ("time", "Time", ("0000-00-00 00:00",), "w"),
)

# The Banners list shows at most this many rows and scrolls past them:
# with every banner family listed, the standings under it would run past
# the default window's foot.
BANNER_ROWS = 6
# The width the status lines wrap at, so a long one takes height from
# the toolbar rather than width from the help text beside it.
STATUS_WIDTH = 320
# How many rounds of layout requests `settle` delivers: one per level of
# panels a list's new size climbs, with room to spare.
SETTLE_ROUNDS = 6
# What a row of this tab's lists has over its text's line, two pixels
# less than every other list's (`KeyedTableView`): it is what lets the
# standings fit under the gacha sheet in the default window.
ROW_LEADING = 2


def short_rows(table):
    """`table`'s rows this tab's height."""
    # The header holds a row at least its style's minimum, taller than this.
    table.verticalHeader().setMinimumSectionSize(1)
    table.verticalHeader().setDefaultSectionSize(
        table.fontMetrics().height() + ROW_LEADING)
    table.updateGeometry()


# A row's colour by its tags.
SUMMARY_TONES = {URGENT_TAG: "red", BEHIND_TAG: "orange"}
STAR_TONES = {view.star_tag(stars): tone
              for stars, tone in STAR_COLOURS.items()}
STAR_TONES[view.star_tag(None)] = UNKNOWN_COLOUR


def sheet_gaps():
    """The sheet's distances, on the levels: a row's name to its value
    and a tie's units to its date within one control; the value to its
    ties, one tie to the next, a section to the one beside it and a
    heading to its note as separate groups."""
    return sheet.Gaps(figure_to_value=spacing.CONTROL.px,
                      value_to_units=spacing.GROUP.px,
                      units_to_date=spacing.CONTROL.px,
                      tie_to_tie=spacing.GROUP.px,
                      beside=spacing.GROUP.px,
                      note=spacing.GROUP.px)


def line_pitch(kind):
    """The distance above a sheet line of pitch `kind`: rows `ROWS`
    apart, a heading opening its section a `BLOCK` further."""
    return {sheet.TOP: 0, sheet.ROW: spacing.ROWS.px,
            sheet.HEADING: spacing.ROWS.px + spacing.BLOCK.px}[kind]


def share_pair(room, natural, per, labels, headers, gap):
    """The Offensive's and the Sortie's seasons' widths within `room`,
    so that each list shows as many seasons as the other: the same
    number `k` of each list's average season (`per`), `k` as large as
    the room allows. A list narrower than its title takes the title's
    width as well, which costs nothing, and the pixels the room has over
    go to a list that still scrolls. `labels` and `headers` are each
    list's names' and title's widths; `gap` lies between the two."""

    def width(shown):
        return sum(max(lab + s, head) for lab, s, head
                   in zip(labels, shown, headers, strict=True)) + gap

    if width(natural) <= room:
        return list(natural)

    def at(k):
        return [min(n, int(k * s)) for n, s in zip(natural, per, strict=True)]

    low, high = 0.0, max(n / s for n, s in zip(natural, per, strict=True))
    for _ in range(40):
        mid = (low + high) / 2
        if width(at(mid)) <= room:
            low = mid
        else:
            high = mid
    shown = at(low)
    free = [max(0, head - lab) for lab, head in zip(labels, headers,
                                                     strict=True)]
    shown = [max(s, min(n, f)) for s, n, f in zip(shown, natural, free,
                                                  strict=True)]
    for i in range(len(shown)):
        left = room - width(shown)
        if left > 0 and shown[i] < natural[i]:
            shown[i] = min(natural[i], shown[i] + left)
    return shown


def pair_width(shown, labels, headers, gap):
    """The two panels side by side, their seasons `shown` wide."""
    return sum(max(lab + s, head) for lab, s, head
               in zip(labels, shown, headers, strict=True)) + gap


class Sheet(QWidget):
    """The Overall Gacha Stats sheet, painted: its words at the stops
    `views.gacha_sheet` works out for the sheet's own width, which is
    the Banners list's. What runs past that width is clipped."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("gacha_sheet")
        self.plain = theme.font("body")
        self.bold = theme.font("body")
        self.bold.setBold(True)
        self.rows = view.overall_rows(None)
        self.fitted = self.rows
        self.layout_ = None
        self.lines = []
        self.tops = []
        self._reserve = None
        self._right = None
        # The width the sheet asks for nothing of: it takes its column's.
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.relayout()

    def fonts(self):
        plain, bold = QFontMetrics(self.plain), QFontMetrics(self.bold)
        return sheet.Fonts(plain.horizontalAdvance, bold.horizontalAdvance)

    def reserved(self):
        """The reserved record, measured once and kept, so neither a
        resize nor a refill moves the columns."""
        if self._reserve is None:
            self._reserve = sheet.reserve(self.fonts().plain,
                                          sheet.combatant_names())
            self._right = sheet.right_width(self.fonts(), sheet_gaps(),
                                            self._reserve)
        return self._reserve

    def right_width(self):
        self.reserved()
        return self._right

    def set_rows(self, rows):
        self.rows = rows
        self.relayout()

    def relayout(self):
        """Cut the first column's ties to the width, place every field,
        and set the height the lines take."""
        fonts, gaps = self.fonts(), sheet_gaps()
        room = max(1, self.width())
        self.fitted = sheet.fit_ties(self.rows, fonts, gaps, room,
                                     self.right_width(), self.reserved())
        self.layout_ = sheet.layout(self.fitted, fonts, gaps, room,
                                    self.right_width(), self.reserved())
        self.lines = sheet.placed_lines(self.fitted, self.layout_)
        line = self.line_height()
        self.tops, y = [], 0
        for n, row in enumerate(self.fitted):
            y += line_pitch(sheet.pitch(n, row))
            self.tops.append(y)
            y += line
        self.setFixedHeight(max(1, y))
        self.update()

    def line_height(self):
        return max(QFontMetrics(self.plain).height(),
                   QFontMetrics(self.bold).height())

    def second_column(self):
        return sheet.second_column(self.fitted, self.layout_)

    def sizeHint(self):
        return QSize(self.layout_.widest if self.layout_ else 1,
                     self.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.relayout()

    def paintEvent(self, _event):
        painter = QPainter(self)
        ascent = QFontMetrics(self.plain).ascent()
        tones = {sheet.PLAIN: "fg", sheet.BOLD: "fg", sheet.NOTE: "fg_dim"}
        for top, line in zip(self.tops, self.lines, strict=True):
            for x, text, kind in line:
                painter.setFont(self.bold if kind == sheet.BOLD
                                else self.plain)
                painter.setPen(colour(tones[kind]))
                painter.drawText(x, top + ascent, text)
        painter.end()


class StandingsTable(KeyedTable):
    """A standings list's model: columns replaced on every fill, and a
    row named in `ROW_TIPS` underlined, as a widget with a tip is."""

    def __init__(self, columns, parent=None):
        super().__init__(columns, parent)
        self.tipped = set()

    def reset(self, columns, rows, tipped=()):
        from .widgets import ALIGN
        self.beginResetModel()
        self.columns = list(columns)
        self.aligns = [ALIGN[c[2]] | Qt.AlignVCenter for c in columns]
        self.keys = [key for key, _cells in rows]
        self.cells = [list(cells) for _key, cells in rows]
        self.tipped = set(tipped)
        self.endResetModel()

    def data(self, index, role=Qt.DisplayRole):
        if role == Qt.FontRole and index.isValid() \
                and self.keys[index.row()] in self.tipped:
            font = theme.font("body")
            font.setUnderline(True)
            return font
        # The base named, not `super()`: `checks/faults.py` runs a copy of
        # this method outside its class, where `super()` finds no class.
        return KeyedTable.data(self, index, role)


class StandingsView(KeyedTableView):
    """One part of a standings list: rows that select nothing, drawn
    without a frame so the names and the seasons read as one table."""

    def __init__(self, model, parent=None, *, name=None, scrolls=False):
        super().__init__(model, parent, name=name)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarAsNeeded if scrolls else Qt.ScrollBarAlwaysOff)
        self.horizontalHeader().setSectionsClickable(False)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        short_rows(self)

    def natural_width(self):
        return sum(self.widths)

    def rows_height(self):
        return (self.horizontalHeader().sizeHint().height()
                + self.verticalHeader().defaultSectionSize()
                * self.model().rowCount())


class Standings(Panel):
    """A standings list: its title and what to open in game beside it,
    then the rows' names held still at the left and the seasons beside
    them, scrolling sideways past their room. Two views, because a
    table cannot hold one column still while the rest scroll."""

    def __init__(self, title, note, parent=None, *, name=None):
        super().__init__(title, parent, framed=False, name=name)
        self.note = label(note, self, tone="fg_dim")
        self.header.insertWidget(1, self.note)
        lists = spacing.hbox(None, spacing.NONE)
        self.labels = StandingsView(
            StandingsTable([("label", SEASON_HEADING, "w")]), self,
            name=f"{name}_labels")
        self.data = StandingsView(StandingsTable([]), self,
                                  name=f"{name}_data", scrolls=True)
        self.labels.setItemDelegate(KeepTone(self.labels))
        self.data.setItemDelegate(KeepTone(self.data))
        lists.addWidget(self.labels, 0, Qt.AlignTop)
        lists.addWidget(self.data, 0, Qt.AlignTop)
        lists.addStretch(1)
        self.body.addLayout(lists)
        self.labels.viewport().setMouseTracking(True)
        self.labels.viewport().installEventFilter(self)
        self.shown = 1

    def write(self, rows, columns):
        """Write the rows' names, then a column per season, each as wide
        as its widest text. A list with nothing read keeps one empty
        column, so it still reads as a table."""
        tags = view.division_tags(rows)
        tones = [DIVISION_COLOURS[tag[0].split("_", 1)[1]] if tag else None
                 for tag in tags]
        self.labels.model().reset(
            [("label", SEASON_HEADING, "w")],
            [(name, [(name, tone)]) for name, tone
             in zip(rows, tones, strict=True)],
            tipped=[name for name in rows if name in ROW_TIPS])
        self.labels.fit_columns({"label": list(rows)})
        columns = view.standings_columns(rows, columns)
        keys = ["season%d" % n for n in range(len(columns))]
        self.data.model().reset(
            [(key, heading, "e") for key, (heading, _cells)
             in zip(keys, columns, strict=True)],
            [(name, [(value, tone) for value
                     in view.standings_values(columns, n)])
             for n, (name, tone) in enumerate(zip(rows, tones,
                                                  strict=True))])
        self.data.fit_columns({key: [cell or NO_VALUE for cell in cells]
                               for key, (_heading, cells)
                               in zip(keys, columns, strict=True)})

    def season_count(self):
        return self.data.model().columnCount()

    def header_width(self):
        return self.header.sizeHint().width()

    def fit(self, shown):
        """The seasons `shown` pixels wide at most, scrolling past them,
        the newest at the left in view."""
        natural = self.data.natural_width()
        shown = max(1, min(natural, shown))
        self.shown = shown
        height = self.labels.rows_height()
        self.labels.setFixedSize(self.labels.natural_width(), height)
        scrolls = natural > shown
        bar = self.data.horizontalScrollBar().sizeHint().height() \
            if scrolls else 0
        self.data.setFixedSize(shown, height + bar)
        if not scrolls:
            self.data.horizontalScrollBar().setValue(0)

    def scrolls(self):
        return self.data.natural_width() > self.shown

    def eventFilter(self, watched, event):
        if watched is self.labels.viewport():
            kind = event.type()
            if kind == QEvent.MouseMove:
                self.row_tip(event.position().toPoint().y())
            elif kind == QEvent.Leave:
                self.row_tip(None)
        return super().eventFilter(watched, event)

    def row_tip(self, y):
        """Put up, or take down, the tip of the row at viewport `y`;
        None is the pointer leaving the list."""
        viewport = self.labels.viewport()
        row = self.labels.rowAt(y) if y is not None else -1
        model = self.labels.model()
        name = model.keys[row] if 0 <= row < len(model.keys) else None
        tip = ROW_TIPS.get(name) if name else None
        viewport.setCursor(TIP_CURSOR if tip else Qt.ArrowCursor)
        if tip:
            TIPS.hover(viewport, tip, key=row)
        else:
            TIPS.leave(viewport)


class GachaTab(QWidget, Asks):
    """The Stats & Gacha History tab, over `core`; `window` the main
    window, None for a tab built alone."""

    def __init__(self, core, window=None):
        # The base named, not `super()`: `checks/faults.py` runs a copy of
        # this method outside its class, where `super()` finds no class.
        QWidget.__init__(self)
        self.setObjectName("gacha_tab")
        self.core = core
        self._init_asks(window)
        self.history = None
        # What `stats_history.py` read out of old captures, or None.
        self.stats = None
        self.loaded = False
        self.pool = None
        self.wide = None
        self._settling = False
        self._build()
        self._fill_overall()
        self._fill_standings()
        if window is not None:
            if hasattr(window, "data_loaded"):
                window.data_loaded.connect(self.refresh_standings)
            bridge = getattr(window, "bridge", None)
            if bridge is not None:
                bridge.stats_written.connect(self.refresh_standings)
                bridge.gacha_written.connect(self.on_capture_update)

    @property
    def optimizer(self):
        return self.core.optimizer

    # ------------------------------------------------------------ build

    def _build(self):
        self.page = spacing.vbox(self, spacing.UNRELATED, spacing.EDGE)

        toolbar = spacing.hbox(None, spacing.GROUP)
        controls = spacing.hbox(None, spacing.SET)
        self.import_button = QPushButton("Import JSON", self)
        self.import_button.clicked.connect(self._import)
        self.export_button = QPushButton("Export JSON", self)
        self.export_button.clicked.connect(self._export)
        controls.addWidget(self.import_button)
        controls.addWidget(self.export_button)
        show = spacing.hbox(None, spacing.CONTROL)
        show.addWidget(label("Show:", self), 0, Qt.AlignVCenter)
        self.filter = QComboBox(self)
        self.filter.addItems([word for word, _stars in FILTERS])
        self.filter.currentIndexChanged.connect(self._fill_pulls)
        show.addWidget(self.filter)
        for part in (controls, show):
            toolbar.addLayout(part)
            part.setAlignment(Qt.AlignTop)
        self.help = label(HELP_TEXT, self, tone="fg_dim", wrap=True)
        self.help.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        toolbar.addWidget(self.help, 1)
        # The status lines, stacked at the toolbar's right end: the two
        # warnings, most severe first, then anything else there is to
        # say, flush as the lines of one text. A line with nothing to say
        # is hidden.
        status = spacing.vbox(None, spacing.NONE)
        self.urgent_label = self._status_line("red", bold=True)
        self.behind_label = self._status_line("orange")
        self.gap_label = self._status_line("orange")
        self.status_label = self._status_line("fg_dim")
        for line in (self.urgent_label, self.behind_label, self.gap_label,
                     self.status_label):
            status.addWidget(line)
        status.addStretch(1)
        toolbar.addLayout(status)
        self.page.addLayout(toolbar)

        # The two lists side by side; the standings' pair at the foot.
        self.top = spacing.hbox(None, spacing.GROUP)
        self.left = spacing.vbox(None, spacing.UNRELATED)
        self.banners = Panel("Banners", self, framed=False,
                             name="gacha_banners")
        self.summary_model = KeyedTable(
            [(key, title, align) for key, title, _s, align
             in SUMMARY_COLUMNS])
        self.summary = KeyedTableView(self.summary_model, self,
                                      stretch="read", name="gacha_summary",
                                      rows_shown=1)
        self.summary.setItemDelegate(KeepTone(self.summary))
        short_rows(self.summary)
        self.summary.fit_columns(_samples(SUMMARY_COLUMNS))
        self.summary.picked.connect(self._on_pick)
        self.banners.body.addWidget(self.summary)
        self.banners.installEventFilter(self)
        self.left.addWidget(self.banners)

        self.overall = Panel(OVERALL_TITLE, self, framed=False,
                             name="gacha_overall")
        self.sheet = Sheet(self)
        self.overall.body.addWidget(self.sheet)
        self.left.addWidget(self.overall)

        self.rift_list = Standings(RIFT_TITLE, RIFT_NOTE, self,
                                   name="gacha_rift")
        self.left.addWidget(self.rift_list)
        self.left.addStretch(1)

        self.pair = QWidget(self)
        self.pair.setObjectName("gacha_pair")
        pair = spacing.hbox(self.pair, spacing.GROUP)
        self.offensive_list = Standings(OFFENSIVE_TITLE, OFFENSIVE_NOTE,
                                        self.pair, name="gacha_offensive")
        self.sortie_list = Standings(SORTIE_TITLE, SORTIE_NOTE, self.pair,
                                     name="gacha_sortie")
        pair.addWidget(self.offensive_list, 0, Qt.AlignTop)
        pair.addWidget(self.sortie_list, 0, Qt.AlignTop)
        pair.addStretch(1)

        self.pulls_panel = Panel(view.PULLS_TITLE, self, framed=False,
                                 name="gacha_pulls")
        self.pulls_model = KeyedTable(
            [(key, title, align) for key, title, _s, align
             in PULL_COLUMNS])
        self.pulls = KeyedTableView(self.pulls_model, self, stretch="time",
                                    name="gacha_pulls_list")
        self.pulls.setItemDelegate(KeepTone(self.pulls))
        short_rows(self.pulls)
        self.pulls.fit_columns(_samples(PULL_COLUMNS))
        self.pulls.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.pulls_panel.body.addWidget(self.pulls, 1)

        self.top.addLayout(self.left, 1)
        self.top.addWidget(self.pulls_panel, 0)
        self.page.addLayout(self.top, 1)
        self._place_pair(False)

    def _status_line(self, tone, bold=False):
        line = label("", self, tone=tone, wrap=True)
        if bold:
            font = line.font()
            font.setBold(True)
            line.setFont(font)
        line.setMaximumWidth(STATUS_WIDTH)
        line.hide()
        return line

    # ------------------------------------------------------------ reading

    def _folder(self):
        """The history's folder, or None for a core with no data folder
        (a mockup's)."""
        data = getattr(self.core, "data_dir", None)
        return gh.folder_in(Path(data) / "snapshots") if data else None


    def showEvent(self, event):
        super().showEvent(event)
        if not self.loaded:
            self.refresh()
            self.refresh_standings()
        self.settle()

    def settle(self):
        """Lay the tab out whole now. A list sized while laid out asks
        its panel for a new size, which asks the pair, each in an event
        of its own; delivered here, the tab is settled when a fill
        returns rather than some events later."""
        self._settling = True
        try:
            for _ in range(SETTLE_ROUNDS):
                QCoreApplication.sendPostedEvents(None, QEvent.LayoutRequest)
            self.layout().activate()
        finally:
            self._settling = False

    def refresh_standings(self, *_args):
        """Redraw the standings lists from the loaded snapshot and the
        file of old captures. A tab never shown yet does nothing: it
        reads them the first time it is."""
        if not self.loaded:
            return
        folder = getattr(self.core, "settings_dir", None)
        self.stats = sh.load(folder) if folder else None
        self._fill_standings()

    def on_capture_update(self, *_args):
        """The capture wrote the history file. Only a tab that has
        already been shown reads it again."""
        if self.loaded:
            self.refresh()

    def refresh(self):
        """Read the history folder again and redraw both lists."""
        self.loaded = True
        folder = self._folder()
        try:
            self.history = gh.load(folder) if folder else None
        except Exception as e:                       # noqa: BLE001
            self.history = None
            self._show_status(view.READ_FAILED % e, "red")
        else:
            if self.history is None:
                self._show_status(view.NO_HISTORY, "fg_dim")
            else:
                self._show_status(*view.status(self.history))
        self._fill_summary()
        self._fill_overall()
        self._fill_pulls()

    def _shown_pools(self):
        return view.shown_pools(self.history)

    def _show_status(self, text, tone):
        """The warnings the shown banners call for, then `text`; a line
        with nothing to say hidden."""
        lines = (*zip((self.urgent_label, self.behind_label,
                       self.gap_label),
                      view.warnings(self._shown_pools()), strict=True),
                 (self.status_label, text))
        paint_text(self.status_label, tone)
        for line, words in lines:
            line.setText(words)
            line.setVisible(bool(words))
            # Its text's width up to `STATUS_WIDTH`, where it wraps: left
            # to the layout, the help text beside it would take the
            # width and wrap the line into a column.
            natural = max([line.fontMetrics().horizontalAdvance(part)
                           for part in words.split("\n")] + [0])
            line.setMinimumWidth(min(STATUS_WIDTH, natural))

    def _fill_summary(self):
        pools = self._shown_pools()
        self.summary_model.sync([
            (pool.pool, [(str(value), _tone(view.summary_tags(pool),
                                            SUMMARY_TONES))
                         for value in view.summary_row(pool)])
            for pool in pools])
        self._show_banner_rows(len(pools))
        keys = [pool.pool for pool in pools]
        keep = self.pool if self.pool in keys else (keys[0] if keys
                                                    else None)
        self.pool = keep
        if keep:
            self.summary.select_key(keep)

    def _show_banner_rows(self, count):
        """The Banners list `count` families tall, up to `BANNER_ROWS`,
        scrolling past them."""
        self.summary.rows_shown = max(1, min(count, BANNER_ROWS))
        self.summary.updateGeometry()

    def _fill_overall(self):
        self.sheet.set_rows(view.overall_rows(self.history))

    def _fill_standings(self):
        """Write the three standings lists from what is loaded. The
        shipped facts add a column for every season they know of on the
        account's server, and fill what its own readings lack."""
        raw = getattr(self.optimizer, "raw_data", None) or {}
        shipped = getattr(self.core, "shared_facts", None)
        for parts, table in ((self.sortie_list, sh.sortie_table),
                             (self.rift_list, sh.rift_table),
                             (self.offensive_list, sh.offensive_table)):
            parts.write(*table(raw, self.stats, shipped))
        self._size_standings()
        self.settle()

    def _on_pick(self, key):
        if key != self.pool:
            self.pool = key
            self._fill_pulls()

    def _fill_pulls(self, *_args):
        pool = (self.history.pools.get(self.pool)
                if self.history is not None and self.pool else None)
        self.pulls_panel.title.setText(view.pulls_title(pool))
        rows = []
        if pool is not None:
            wanted = FILTERS[max(0, self.filter.currentIndex())][1]
            for n, (tags, values) in enumerate(view.pull_rows(pool, wanted)):
                tone = _tone(tags, STAR_TONES)
                rows.append((n, [(str(value), tone) for value in values]))
        self.pulls_model.sync(rows)

    # ------------------------------------------------------------ fitting

    def eventFilter(self, watched, event):
        if watched is self.banners and event.type() == QEvent.Resize:
            self._refit()
        return super().eventFilter(watched, event)

    def _refit(self):
        """Fit the standings to a new width and, where that moved
        anything, lay the tab out again now. A resize arrives after the
        tab's layout has placed everything, so what the fit changes
        would otherwise wait, half laid out, for a later event."""
        if self._settling:
            return
        before = self._fitted()
        self._size_standings()
        if self._fitted() != before:
            self.settle()

    def _fitted(self):
        """What a fit sets: where the pair stands and every list's
        size."""
        views = [view_ for parts in (self.rift_list, self.offensive_list,
                                     self.sortie_list)
                 for view_ in (parts.labels, parts.data)]
        return (self.wide,) + tuple(v.minimumSize().toTuple()
                                    for v in views)

    def column_width(self):
        """The Banners list's column's width, which the sheet and the
        Great Rift's list keep to."""
        return self.banners.width()

    def _pair_measures(self):
        pair = (self.offensive_list, self.sortie_list)
        natural = [p.data.natural_width() for p in pair]
        labels = [p.labels.natural_width() for p in pair]
        headers = [p.header_width() for p in pair]
        per = [(n + 0.0) / max(1, p.season_count())
               for n, p in zip(natural, pair, strict=True)]
        return pair, natural, labels, headers, per

    def _size_standings(self):
        """Fit each standings list to its room: the Great Rift's to the
        Banners list's column, the pair under it while both fit there
        whole, else across the whole tab, sharing that."""
        width = self.column_width()
        room_rift = max(1, width - self.rift_list.labels.natural_width())
        self.rift_list.fit(min(self.rift_list.data.natural_width(),
                               room_rift))
        pair, natural, labels, headers, per = self._pair_measures()
        gap = spacing.GROUP.px
        wide = pair_width(natural, labels, headers, gap) > width
        room = self.contentsRect().width() - 2 * spacing.EDGE.px \
            if wide else width
        self._place_pair(wide)
        shown = share_pair(room, natural, per, labels, headers, gap)
        for parts, shown_ in zip(pair, shown, strict=True):
            parts.fit(shown_)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refit()

    def _place_pair(self, wide):
        """The pair under the banners alone, or across the tab with the
        pulls list ending above it. Only a change is laid out."""
        if wide == self.wide:
            return
        self.wide = wide
        self.left.removeWidget(self.pair)
        self.page.removeWidget(self.pair)
        if wide:
            self.page.addWidget(self.pair)
        else:
            self.left.addWidget(self.pair)

    # ------------------------------------------------------ import/export

    def _ask_open(self):
        path, _kind = QFileDialog.getOpenFileName(
            self, "Import JSON", str(self._folder().parent),
            "JSON files (*.json);;All files (*.*)")
        return path

    def _ask_save(self):
        path, _kind = QFileDialog.getSaveFileName(
            self, "Export JSON",
            str(self._folder().parent / view.export_name()),
            "JSON files (*.json)")
        return path

    def _import(self):
        path = self._ask_open()
        if not path:
            return
        name = Path(path).name
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            batches, skipped = gh.parse_import(data, name)
            skins, skin_names = gh.parse_skin_import(data)
        except (OSError, ValueError) as e:
            # ImportRejected is a ValueError, and says what it expected.
            self.tell("Import JSON", "%s: %s" % (name, e), QMessageBox.Critical)
            return
        before = gh.load(self._folder()).total
        try:
            gh.merge_import(self._folder(), batches, skins, skin_names)
        except (gh.StoreError, OSError) as e:
            self.tell("Import JSON", str(e), QMessageBox.Critical)
            return
        self.refresh()
        after = self.history.total if self.history is not None else before
        read = sum(len(b["reward"]) for b in batches) + gh.skin_pull_count(
            skins)
        self.tell("Import JSON", view.imported_words(
            read, name, after - before, skipped))

    def _export(self):
        if self.history is None or not self.history.total:
            self.tell("Export JSON", view.NOTHING_TO_EXPORT)
            return
        path = self._ask_save()
        if not path:
            return
        try:
            count = gh.export(self.history, path)
        except OSError as e:
            self.tell("Export JSON", str(e), QMessageBox.Critical)
            return
        self.tell("Export JSON", view.exported_words(count, path))


def _samples(columns):
    return {key: tuple(samples() if callable(samples) else samples)
            for key, _title, samples, _align in columns}


def _tone(tags, tones):
    return next((tones[tag] for tag in tags if tag in tones), None)


