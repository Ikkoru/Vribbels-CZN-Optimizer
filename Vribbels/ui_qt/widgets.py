"""Small widgets more than one tab is built from: a titled panel, text
in a named colour, a label that toggles a checkbox, a slider and spin
boxes whose wheel steps one unit, a table over plain rows, a tab's
header, the All/None row under a set of checkboxes, read-only text
whose spans carry tooltips, and `Asks`, a tab's message boxes and
Yes/No questions, which a quiet window (a check's) keeps instead of
showing.

Colours are set on a widget's palette by name (`views.palette.COLORS`,
or any `#rrggbb`), never by a style sheet: a style sheet rule on a
widget switches it to Qt's style-sheet painter, which ignores the rest
of its palette.
"""

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QPalette, QStandardItem,
                           QStandardItemModel, QTextCursor)
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox,
                               QDoubleSpinBox, QFrame, QHeaderView, QLabel,
                               QMessageBox, QPushButton, QSizePolicy,
                               QSlider, QSpinBox, QTableView, QTextEdit,
                               QWidget)

from views.palette import COLORS

from . import spacing, theme
from .tips import TIPS, track


def colour(value):
    """A QColor from a colour name of `COLORS` or a `#rrggbb`."""
    return QColor(COLORS.get(value, value))


def paint_text(widget, name):
    """`widget`'s text in the colour `name`, enabled or not."""
    pal = widget.palette()
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(role, colour(name))
    widget.setPalette(pal)
    return widget


# What the pointer becomes over anything carrying a tip. The underline
# says there is more to read; the pointer says it shows on hover.
TIP_CURSOR = Qt.WhatsThisCursor


def set_tip(widget, text):
    """`text` as `widget`'s tooltip, and the widget marked while it has
    one: its words underlined and the pointer `TIP_CURSOR` over it.
    An empty `text` takes the tip and both marks away.

    The one way a tab gives a widget a tip, so that no tip goes
    unmarked: `check_qt_tips` holds `ui_qt/` to it. A widget with no
    words (a picture) shows the pointer alone. Give tips to labels and
    buttons, never to a field: underlined digits and a question-arrow
    pointer over a text field read wrong, and a field's caption carries
    its tip instead.

    The tip shows through `tips.track`, never as a `QToolTip`."""
    text = text or ""
    widget.setToolTip(text)
    track(widget)
    if not text:
        TIPS.leave(widget)
    font = widget.font()
    if font.underline() != bool(text):
        font.setUnderline(bool(text))
        widget.setFont(font)
    if text:
        widget.setCursor(TIP_CURSOR)
    else:
        widget.unsetCursor()
    return widget


def tip_format(fmt, text):
    """`text` as the tooltip of the text `fmt` formats, underlined as
    `set_tip` underlines a widget: the mark of a span in a
    `TipText`."""
    fmt.setToolTip(text or "")
    fmt.setFontUnderline(bool(text))
    return fmt


def label(text, parent=None, *, tone=None, wrap=False, font=None):
    """A QLabel, in the colour `tone` where given."""
    made = QLabel(text, parent)
    if tone:
        paint_text(made, tone)
    if wrap:
        made.setWordWrap(True)
    if font:
        made.setFont(theme.font(font) if isinstance(font, str) else font)
    return made


def struck(font):
    """A copy of `font` struck through."""
    made = QFont(font)
    made.setStrikeOut(True)
    return made


class Panel(QWidget):
    """A title over its content. `body` is the content's column; a
    framed panel draws a line round it (`theme`'s `QFrame#panel`), with
    the content an `EDGE` inside. `header` is the title's row, where a
    panel may put words beside its title.

    Height a panel is given past what it asks for goes to its body,
    never between the title and the body: a panel beside a taller one
    stays level with it, its frame as tall. Where it lands inside the
    body is the body's: a panel whose rows should not spread ends its
    body with a stretch."""

    def __init__(self, title, parent=None, *, framed=True, name=None,
                 body_spacing=None):
        super().__init__(parent)
        if name:
            self.setObjectName(name)
        outer = spacing.vbox(self, spacing.BLOCK)
        self.header = spacing.hbox(None, spacing.GROUP)
        self.title = label(title, self, tone=theme.LOOK.title_tone)
        if theme.LOOK.title_bold:
            bold = self.title.font()
            bold.setBold(True)
            self.title.setFont(bold)
        self.header.addWidget(self.title)
        self.header.addStretch(1)
        outer.addLayout(self.header)
        level = body_spacing or spacing.ROWS
        if framed:
            self.frame = QFrame(self)
            self.frame.setObjectName("panel")
            self.body = spacing.vbox(self.frame, level, spacing.EDGE)
            outer.addWidget(self.frame, 1)
        else:
            self.frame = None
            self.body = spacing.vbox(None, level)
            outer.addLayout(self.body, 1)
        self.outer = outer


class ClickLabel(QLabel):
    """A label that says it was clicked: the set name beside its
    checkbox, which a click on toggles as a click on the box would."""

    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


def _wheel_steps(event):
    """Whole wheel notches in `event`, up positive; a touchpad's part
    notches add up to one before they count."""
    delta = event.angleDelta().y()
    return (delta > 0) - (delta < 0)


class StepSlider(QSlider):
    """A 0-100 slider whose wheel moves it one unit a notch. Qt's own
    wheel moves a slider its single step times the system's scroll
    lines, three by default, and every integer has to be reachable."""

    def __init__(self, parent=None, *, top=100):
        super().__init__(Qt.Horizontal, parent)
        self.setRange(0, top)
        self.setSingleStep(1)
        self.setPageStep(10)

    def wheelEvent(self, event):
        step = _wheel_steps(event)
        if step:
            self.setValue(self.value() + step)
        event.accept()


class TenthSpin(QDoubleSpinBox):
    """A percentage to one decimal: its arrows step 1, its wheel 0.1,
    so a minimum can be set to the tenth without typing."""

    def __init__(self, parent=None, *, top=999.9):
        super().__init__(parent)
        self.setDecimals(1)
        self.setRange(0.0, top)
        self.setSingleStep(1.0)
        self.setKeyboardTracking(False)

    def wheelEvent(self, event):
        step = _wheel_steps(event)
        if step:
            self.setValue(round(self.value() + step / 10, 1))
        event.accept()


def spin(lo, hi, parent=None, *, value=None):
    """A whole-number spin box, `lo` to `hi`. What is typed is held to
    the range as it is typed (Qt's own validator); a value commits on
    Enter, focus leaving or a step, not on every key."""
    made = QSpinBox(parent)
    made.setRange(lo, hi)
    made.setKeyboardTracking(False)
    made.setCorrectionMode(QAbstractSpinBox.CorrectToPreviousValue)
    if value is not None:
        made.setValue(value)
    return made


class LevelSpin(QSpinBox):
    """The `Optimize for LVL` stepper: Auto, then each level of
    `choices`. Auto is the minimum, so stepping below the lowest level
    lands on it -- the only way into it from the arrows -- and it shows
    as its word. What is typed snaps as `snap(text, last good)` says:
    a number into the band, one below it to Auto, anything else back
    to what the field held."""

    def __init__(self, choices, snap, parent=None):
        super().__init__(parent)
        self.auto_word = choices[0]
        self.levels = [int(c) for c in choices[1:]]
        self._snap = snap
        self.setRange(self.levels[0] - 1, self.levels[-1])
        self.setSpecialValueText(self.auto_word)
        self.setWrapping(False)
        self.setKeyboardTracking(False)
        self.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

    def text_value(self):
        """The stepper as the settings hold it: the word or a level."""
        value = self.value()
        return self.auto_word if value == self.minimum() else str(value)

    def set_text_value(self, text):
        self.setValue(self.minimum() if text == self.auto_word
                      else int(text))

    def validate(self, text, pos):
        from PySide6.QtGui import QValidator
        stripped = text.strip()
        if stripped == self.auto_word or stripped in map(str, self.levels):
            return QValidator.Acceptable, text, pos
        if not stripped or stripped.isdigit() or \
                self.auto_word.lower().startswith(stripped.lower()):
            return QValidator.Intermediate, text, pos
        return QValidator.Invalid, text, pos

    def fixup(self, text):
        return self._snap(text, self.text_value())

    def valueFromText(self, text):
        snapped = self._snap(text, self.text_value())
        return self.minimum() if snapped == self.auto_word else int(snapped)

    def commit(self):
        """Snap what the field holds and take it, as focus leaving
        does; callable, so a check can type without a keyboard."""
        snapped = self._snap(self.lineEdit().text(), self.text_value())
        self.set_text_value(snapped)
        self.lineEdit().setText(self.textFromValue(self.value()))
        return snapped

    def focusOutEvent(self, event):
        self.commit()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.commit()
        super().keyPressEvent(event)


ALIGN = {"w": Qt.AlignLeft, "e": Qt.AlignRight, "c": Qt.AlignHCenter}
# Room in a cell past its widest text: Fusion's cell padding, both
# sides, and a pixel for the text's side bearing.
CELL_SLACK = 10


class RowsTable(QTableView):
    """A table over plain rows: each row a tuple of strings, coloured
    by a tag the caller maps to a colour name. Columns are (key, title,
    alignment) with alignment "w", "e" or "c"; each is as wide as its
    title or the text `samples` gives for it, whichever is wider, and
    the `stretch` column takes what is left.

    Selecting a row emits `picked` with its index in the rows given;
    a header click emits `heading` with the column's key, and the
    caller decides the order."""

    picked = Signal(int)
    heading = Signal(str)

    def __init__(self, columns, parent=None, *, samples=None, stretch=None,
                 tags=None, rows_shown=None, name=None, sorts=False):
        super().__init__(parent)
        if name:
            self.setObjectName(name)
        self.keys = [c[0] for c in columns]
        self.aligns = [ALIGN[c[2]] for c in columns]
        self.tags = dict(tags or {})
        self.model_ = QStandardItemModel(0, len(columns), self)
        self.model_.setHorizontalHeaderLabels([c[1] for c in columns])
        for index, align in enumerate(self.aligns):
            self.model_.horizontalHeaderItem(index).setTextAlignment(
                align | Qt.AlignVCenter)
        samples = samples or {}
        metrics = self.fontMetrics()
        widths = [max(metrics.horizontalAdvance(c[1]) + CELL_SLACK,
                      metrics.horizontalAdvance(samples.get(c[0], ""))
                      + CELL_SLACK) for c in columns]
        self.setModel(self.model_)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setAlternatingRowColors(False)
        self.verticalHeader().hide()
        rows = self.verticalHeader()
        rows.setSectionResizeMode(QHeaderView.Fixed)
        rows.setDefaultSectionSize(self.fontMetrics().height() + 4)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionsClickable(sorts)
        header.setMinimumSectionSize(1)
        self.widths = widths
        for index, key in enumerate(self.keys):
            if key == stretch:
                header.setSectionResizeMode(index, QHeaderView.Stretch)
            else:
                header.setSectionResizeMode(index, QHeaderView.Fixed)
            self.setColumnWidth(index, widths[index])
        header.sectionClicked.connect(
            lambda index: self.heading.emit(self.keys[index]))
        self.selectionModel().selectionChanged.connect(self._selected)
        self.rows_shown = rows_shown
        if rows_shown is not None:
            self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def sizeHint(self):
        hint = super().sizeHint()
        width = sum(self.widths) + self.frameWidth() * 2
        if self.verticalScrollBarPolicy() != Qt.ScrollBarAlwaysOff \
                and self.rows_shown is None:
            width += theme.SCROLLBAR_WIDTH
        if self.rows_shown is None:
            return QSize(width, hint.height())
        height = (self.horizontalHeader().sizeHint().height()
                  + self.verticalHeader().defaultSectionSize()
                  * self.rows_shown + self.frameWidth() * 2)
        return QSize(width, height)

    def minimumSizeHint(self):
        return self.sizeHint() if self.rows_shown is not None \
            else super().minimumSizeHint()

    def set_rows(self, rows, keep=None):
        """Show `rows`, each (values, tag). The selection goes, unless
        `keep` names the row to select again."""
        self.model_.removeRows(0, self.model_.rowCount())
        for values, tag in rows:
            items = []
            for index, value in enumerate(values):
                item = QStandardItem(str(value))
                item.setTextAlignment(self.aligns[index] | Qt.AlignVCenter)
                if tag and tag in self.tags:
                    item.setForeground(colour(self.tags[tag]))
                items.append(item)
            self.model_.appendRow(items)
        if keep is not None and 0 <= keep < self.model_.rowCount():
            self.selectRow(keep)

    def set_row(self, row, values, tag):
        """Rewrite one row in place: one `dataChanged`, no reset."""
        for index, value in enumerate(values):
            item = self.model_.item(row, index)
            item.setText(str(value))
            item.setForeground(colour(self.tags[tag]) if tag in self.tags
                               else QColor(COLORS["fg"]))

    def row_values(self, row):
        return [self.model_.item(row, c).text()
                for c in range(self.model_.columnCount())]

    def selected_row(self):
        rows = self.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def _selected(self, *_args):
        row = self.selected_row()
        if row is not None:
            self.picked.emit(row)


def separator(parent=None):
    """A line across, for between parts no level separates enough."""
    line = QFrame(parent)
    line.setFrameShape(QFrame.HLine)
    line.setObjectName("rule")
    return line


def tab_header(title, subtitle, parent=None):
    """A tab's heading with its subtitle beside it, on one baseline:
    a row layout for the tab to place."""
    row = spacing.hbox(None, spacing.GROUP)
    heading = label(title, parent, font="heading")
    heading.setObjectName("tab_heading")
    row.addWidget(heading, 0, Qt.AlignBottom)
    row.addWidget(label(subtitle, parent, tone="fg_dim"), 0,
                  Qt.AlignBottom)
    row.addStretch(1)
    return row


def all_none_row(parent, on_all, on_none):
    """The All and None buttons under a set of checkboxes: (row layout,
    All, None)."""
    row = spacing.hbox(None, spacing.SET)
    every = QPushButton("All", parent)
    none = QPushButton("None", parent)
    every.setObjectName("all")
    none.setObjectName("none")
    every.clicked.connect(on_all)
    none.clicked.connect(on_none)
    row.addWidget(every)
    row.addWidget(none)
    row.addStretch(1)
    return row, every, none


class Asks:
    """`tell` and `ask` for a tab: a message box or a Yes/No question
    over it, or, for a tab built alone or in a check's window, only
    kept in `told` (a question then answers No, or the next of
    `answers`, which a check fills)."""

    def _init_asks(self, window):
        self.window_ = window
        self.told = []
        self.answers = []

    def quiet(self):
        return self.window_ is None or getattr(self.window_, "quiet", False)

    def tell(self, title, text, icon=QMessageBox.Information):
        from . import notices
        self.told.append((title, text))
        if self.quiet():
            return None
        return notices.message(self, title, text, icon)

    def ask(self, title, text):
        self.told.append((title, text))
        if self.quiet():
            return self.answers.pop(0) if self.answers else False
        return QMessageBox.question(
            self, title, text, QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No) == QMessageBox.Yes


class TipText(QTextEdit):
    """Read-only rich text whose character formats carry tooltips
    (`QTextCharFormat.setToolTip`): the tip of the text under the
    pointer shows, and nothing where it carries none.

    Its text sits `inset` (across, down) inside its background. A
    document has one margin for its four sides, and `setPlainText` and
    `clear` put it back to Qt's own, so the inset goes on the root
    frame's four margins after each (`show_text`, `apply_inset`)."""

    def __init__(self, parent=None, *, wrap=True, framed=False,
                 inset=(4, 4)):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.setLineWrapMode(QTextEdit.WidgetWidth if wrap
                             else QTextEdit.NoWrap)
        if not framed:
            self.setFrameShape(QFrame.NoFrame)
        self.inset = inset
        self.apply_inset()
        # Move events with no button held, for the pointer over tips.
        self.viewport().setMouseTracking(True)

    def apply_inset(self):
        root = self.document().rootFrame()
        fmt = root.frameFormat()
        across, down = self.inset
        fmt.setLeftMargin(across)
        fmt.setRightMargin(across)
        fmt.setTopMargin(down)
        fmt.setBottomMargin(down)
        root.setFrameFormat(fmt)

    def show_text(self, text):
        """`text`, plain, inside the inset, from the top."""
        self.setPlainText(text)
        self.apply_inset()
        self.moveCursor(QTextCursor.Start)

    def tip_at(self, point):
        """The tip of the character at viewport `point`, or ""."""
        position = self.document().documentLayout().hitTest(
            point + QPoint(self.horizontalScrollBar().value(),
                           self.verticalScrollBar().value()),
            Qt.ExactHit)
        if position < 0:
            return ""
        cursor = QTextCursor(self.document())
        cursor.setPosition(position)
        cursor.movePosition(QTextCursor.NextCharacter,
                            QTextCursor.KeepAnchor)
        return cursor.charFormat().toolTip()

    def viewportEvent(self, event):
        kind = event.type()
        if kind == QEvent.MouseMove:
            # `TIP_CURSOR` over a span carrying a tip, as `set_tip` gives a
            # widget carrying one; the text cursor elsewhere. The span's
            # tip is armed as the pointer comes onto it (`tips`).
            tip = self.tip_at(event.position().toPoint())
            self.viewport().setCursor(TIP_CURSOR if tip else Qt.IBeamCursor)
            TIPS.hover(self.viewport(), tip)
        elif kind == QEvent.Leave:
            TIPS.leave(self.viewport())
        elif kind == QEvent.ToolTip:
            return True
        return super().viewportEvent(event)
