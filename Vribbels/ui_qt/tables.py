"""A table whose rows are keyed, brought to new rows in place: the
Combatants list and the Memory Fragments list.

`KeyedTable.sync` does for a table what `checklist_models.KeyedRows`
does for a list: a row whose key is gone is removed, a row that changed
place is MOVED (only those off the longest in-order run, `steady`), a
new row is inserted after the row it follows, and a row whose cells
changed gets one `dataChanged` across its columns. A capture's reload
or a heading click therefore never resets the model: the view keeps its
selection and its scroll position on the same keys, and repaints only
what changed. A sort is a sync to the same rows in another order.

A cell is (text, colour name or None); the colour is per cell, so a
row may be one colour (the Tk lists could do no other) or several.
"""

from PySide6.QtCore import (QAbstractTableModel, QEvent, QModelIndex, QSize,
                            Qt, Signal)
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QSizePolicy,
                               QStyledItemDelegate, QTableView)

from . import theme
from .checklist_models import steady
from .tips import TIPS
from .widgets import ALIGN, CELL_SLACK, TIP_CURSOR, colour

KEY_ROLE = Qt.UserRole + 1


class KeyedTable(QAbstractTableModel):
    """Rows of (key, cells), each cell (text, colour); columns are
    (key, title, alignment "w"/"e"/"c"). `tips` gives a heading's tip
    by column key."""

    def __init__(self, columns, parent=None, *, tips=None):
        super().__init__(parent)
        self.columns = list(columns)
        self.aligns = [ALIGN[c[2]] | Qt.AlignVCenter for c in columns]
        self.keys = []
        self.cells = []
        self.tips = tips or (lambda _key: None)

    # ------------------------------------------------------------ reading

    def rowCount(self, parent=None):
        if parent is not None and parent.isValid():
            return 0
        return len(self.keys)

    def columnCount(self, parent=None):
        if parent is not None and parent.isValid():
            return 0
        return len(self.columns)

    def row_of(self, key):
        try:
            return self.keys.index(key)
        except ValueError:
            return None

    def texts(self, row):
        return [text for text, _colour in self.cells[row]]

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.keys):
            return None
        text, tone = self.cells[index.row()][index.column()]
        if role == Qt.DisplayRole:
            return text
        if role == Qt.ForegroundRole and tone:
            return colour(tone)
        if role == Qt.TextAlignmentRole:
            return self.aligns[index.column()]
        if role == KEY_ROLE:
            return self.keys[index.row()]
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation != Qt.Horizontal or not \
                0 <= section < len(self.columns):
            return None
        if role == Qt.DisplayRole:
            return self.columns[section][1]
        if role == Qt.TextAlignmentRole:
            return self.aligns[section]
        if role == Qt.ToolTipRole:
            return self.tips(self.columns[section][0])
        if role == Qt.FontRole and self.tips(self.columns[section][0]):
            # Underlined, as `widgets.tip` marks a widget with a tip.
            font = theme.font("body")
            font.setUnderline(True)
            return font
        return None

    # ------------------------------------------------------------ writing

    def sync(self, rows):
        """Bring the table to `rows`, [(key, cells)], in place. Returns
        (removed, moved, inserted, changed) counts."""
        new_keys = [key for key, _cells in rows]
        if len(set(new_keys)) != len(new_keys):
            raise ValueError("a table's keys must be unique")
        cells = {key: list(value) for key, value in rows}
        wanted = set(new_keys)
        removed = moved = inserted = changed = 0

        # Gone: a contiguous run at a time, from the bottom.
        at = len(self.keys) - 1
        while at >= 0:
            if self.keys[at] in wanted:
                at -= 1
                continue
            end = at
            while at > 0 and self.keys[at - 1] not in wanted:
                at -= 1
            self.beginRemoveRows(QModelIndex(), at, end)
            del self.keys[at:end + 1]
            del self.cells[at:end + 1]
            self.endRemoveRows()
            removed += end - at + 1
            at -= 1

        # Out of place: the rows in order among themselves stay; each
        # other moves once, to just after the row it follows.
        present = set(self.keys)
        survivors = [key for key in new_keys if key in present]
        place = {key: at for at, key in enumerate(self.keys)}
        keep = {survivors[at] for at in steady([place[key]
                                                for key in survivors])}
        placed = set(keep)
        for at, key in enumerate(survivors):
            if key in keep:
                continue
            before = next((survivors[j] for j in range(at - 1, -1, -1)
                           if survivors[j] in placed), None)
            source = self.keys.index(key)
            target = 0 if before is None else self.keys.index(before) + 1
            if target not in (source, source + 1):
                self.beginMoveRows(QModelIndex(), source, source,
                                   QModelIndex(), target)
                dest = target if target < source else target - 1
                self.keys.insert(dest, self.keys.pop(source))
                self.cells.insert(dest, self.cells.pop(source))
                self.endMoveRows()
                moved += 1
            placed.add(key)

        # New: a contiguous run at a time, after the row it follows.
        at = 0
        while at < len(new_keys):
            if new_keys[at] in present:
                at += 1
                continue
            end = at
            while end < len(new_keys) and new_keys[end] not in present:
                end += 1
            where = 0 if at == 0 else self.keys.index(new_keys[at - 1]) + 1
            self.beginInsertRows(QModelIndex(), where, where + end - at - 1)
            self.keys[where:where] = new_keys[at:end]
            self.cells[where:where] = [cells[k] for k in new_keys[at:end]]
            self.endInsertRows()
            present.update(new_keys[at:end])
            inserted += end - at
            at = end

        # Changed: one `dataChanged` a row, across its columns.
        last = len(self.columns) - 1
        for row, key in enumerate(self.keys):
            if self.cells[row] != cells[key]:
                self.cells[row] = cells[key]
                self.dataChanged.emit(self.index(row, 0),
                                      self.index(row, last))
                changed += 1
        return removed, moved, inserted, changed

    def set_row(self, key, cells):
        """One row's cells rewritten where it stands."""
        row = self.row_of(key)
        if row is None or self.cells[row] == list(cells):
            return
        self.cells[row] = list(cells)
        self.dataChanged.emit(self.index(row, 0),
                              self.index(row, len(self.columns) - 1))


class KeyedTableView(QTableView):
    """A `KeyedTable` shown: rows selected whole, one at a time; a
    heading click emits `heading` with the column's key and the caller
    sorts; selecting a row emits `picked` with its key.

    Each column is as wide as its title or the widest `samples` text
    given for it (`fit_columns`); the `stretch` column takes what is
    left. Typing a name jumps to the row whose `search` column starts
    with it (`QAbstractItemView.keyboardSearch`), cycling on the same
    letter.

    A `narrow` view gives up width past its first column's when its
    page is short of it, and scrolls across; otherwise it holds every
    column's."""

    picked = Signal(object)
    heading = Signal(str)

    def __init__(self, model, parent=None, *, stretch=None, name=None,
                 rows_shown=None, search=0, narrow=False):
        super().__init__(parent)
        if name:
            self.setObjectName(name)
        self.setModel(model)
        self.stretch = stretch
        self.search = search
        self.narrow = narrow
        self.rows_shown = rows_shown
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.ElideRight)
        self.verticalHeader().hide()
        rows = self.verticalHeader()
        rows.setSectionResizeMode(QHeaderView.Fixed)
        rows.setDefaultSectionSize(self.fontMetrics().height() + 4)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionsClickable(True)
        header.setMinimumSectionSize(1)
        header.sectionClicked.connect(
            lambda index: self.heading.emit(model.columns[index][0]))
        # The pointer over a heading with a tip, as over any tip-bearer.
        header.setMouseTracking(True)
        header.viewport().installEventFilter(self)
        self.widths = []
        self.fit_columns({})
        self.selectionModel().selectionChanged.connect(self._selected)
        if rows_shown is not None:
            self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def heading_tip_at(self, x):
        """The tip of the heading at viewport `x`, or None."""
        section = self.horizontalHeader().logicalIndexAt(x)
        if section < 0:
            return None
        return self.model().headerData(section, Qt.Horizontal,
                                       Qt.ToolTipRole)

    def eventFilter(self, watched, event):
        header = self.horizontalHeader()
        if watched is header.viewport():
            kind = event.type()
            if kind == QEvent.MouseMove:
                x = event.position().x()
                tip = self.heading_tip_at(x)
                watched.setCursor(TIP_CURSOR if tip else Qt.ArrowCursor)
                TIPS.hover(watched, tip, key=header.logicalIndexAt(x))
            elif kind == QEvent.Leave:
                TIPS.leave(watched)
            elif kind == QEvent.ToolTip:
                # The heading's tip shows through `tips`, not QToolTip.
                return True
        return super().eventFilter(watched, event)

    def fit_columns(self, samples):
        """Each column as wide as its title or its widest sample text,
        the `stretch` column the rest."""
        model = self.model()
        metrics = self.fontMetrics()
        header = self.horizontalHeader()
        bold = header.fontMetrics()
        self.widths = []
        for index, (key, title, _align) in enumerate(model.columns):
            texts = [title, *samples.get(key, ())]
            width = max(max(bold.horizontalAdvance(title),
                            *(metrics.horizontalAdvance(t) for t in texts))
                        + CELL_SLACK, 1)
            self.widths.append(width)
            header.setSectionResizeMode(
                index, QHeaderView.Stretch if key == self.stretch
                else QHeaderView.Fixed)
            self.setColumnWidth(index, width)
        self.updateGeometry()

    def sizeHint(self):
        hint = super().sizeHint()
        width = sum(self.widths) + self.frameWidth() * 2 \
            + theme.SCROLLBAR_WIDTH
        if self.rows_shown is None:
            return QSize(width, hint.height())
        height = (self.horizontalHeader().sizeHint().height()
                  + self.verticalHeader().defaultSectionSize()
                  * self.rows_shown + self.frameWidth() * 2)
        return QSize(width, height)

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        if self.narrow and self.widths:
            return QSize(self.widths[0] + self.frameWidth() * 2
                         + theme.SCROLLBAR_WIDTH, hint.height())
        return QSize(self.sizeHint().width(), hint.height())

    def selected_key(self):
        rows = self.selectionModel().selectedRows()
        return self.model().keys[rows[0].row()] if rows else None

    def select_key(self, key):
        """Select the row of `key` and show it; False where none is."""
        row = self.model().row_of(key)
        if row is None:
            return False
        self.selectRow(row)
        self.scrollTo(self.model().index(row, 0))
        return True

    def keyboardSearch(self, search):
        # The search runs in the current index's column: held to the
        # one holding the names, wherever the row was clicked.
        current = self.currentIndex()
        row = current.row() if current.isValid() else 0
        if self.model().rowCount():
            self.selectionModel().setCurrentIndex(
                self.model().index(row, self.search),
                self.selectionModel().SelectionFlag.NoUpdate)
        super().keyboardSearch(search)

    def _selected(self, *_args):
        key = self.selected_key()
        if key is not None:
            self.picked.emit(key)


class KeepTone(QStyledItemDelegate):
    """Draws a selected cell in its own colour where it has one. The
    style draws a selected cell's text in the palette's highlighted-text
    colour over any colour the model gives, so a row coloured by its
    rarity or its warning would lose the colour on being picked."""

    def initStyleOption(self, option, index):
        # The base named, not `super()`: `checks/faults.py` runs a copy of
        # this method outside its class, where `super()` finds no class.
        QStyledItemDelegate.initStyleOption(self, option, index)
        tone = index.data(Qt.ForegroundRole)
        if tone is not None:
            option.palette.setColor(QPalette.HighlightedText, tone)
