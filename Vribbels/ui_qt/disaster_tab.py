"""The Galactic Disaster tab: what is left on the live season's
challenge pages.

A column per page of the game's Challenge Mission screen, Weekly
Progress aside: its title and a `done/total` count, then the
requirements still to meet, one block of wrapped words each, and a line
per batch of achievements still locked. One collecting a list carries
the items still to find as its tip.

**A page with nothing left moves.** Its heading goes green into a
column of its own at the tab's right, absent while no page is finished,
and the pages still open share the width it leaves. A page with a
reward waiting has its count in orange, blinking once the page has
moved.

**A requirement says what to pick.** Equipment names in its words are
red, combatant names purple, and the words on the game's button for it
follow in green, a line each, the variant of the Unidentified Area it
is on after it where the buttons are on different ones. While the
capture says the player stands on an Event it is done on, the rest of
its words are orange, a button on another variant is grey, and its page
scrolls to it.

**Drawn only while the tab shows**, and caught up when it is shown;
the clock is read again every `TICK_MS` while it shows.

`disaster_challenges.board` reads the snapshot and `views.disaster`
words it; `docs/disaster_challenges.md` has both.
"""

import re
import time

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import (QPalette, QTextBlockFormat, QTextCharFormat,
                           QTextCursor)
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

import disaster_challenges
from views import checklist_record as record
from views import disaster as view
from views.checklist import WARN_BLINK_COLOURS
from views.disaster import (AWAY_TAG, COMBATANT_COLOUR, EQUIPMENT_COLOUR,
                            FINISHED_COLOUR, FIRST_TAG, LIT_COLOUR,
                            LOCKED_TAG, OPTION_COLOUR, OPTION_TAG,
                            VARIANT_TAG)
from views.palette import COLORS

from . import spacing, theme
from .widgets import TipText, colour, paint_text, tip_format

# The requirements' face: the Checklist's rows'.
ROW_FONT = "reading"
# How often the tab rereads the clock while it is showing: a locked
# batch's countdown, and a gate opening, move with nothing else.
TICK_MS = 60 * 1000
# The colour of each run's tag; a tag not here is the words' own.
TAG_COLOURS = {OPTION_TAG: OPTION_COLOUR, VARIANT_TAG: "fg_dim",
               AWAY_TAG: "fg_dim", LOCKED_TAG: "fg_dim"}


def requirement_pitch():
    """One requirement above the next: a row's distance and a block's,
    so the space between two reads apart from the space inside one."""
    return spacing.ROWS.px + spacing.BLOCK.px


class PageText(TipText):
    """One open page's requirements: wrapped words, a block a
    requirement, a line each for its buttons and for the locked
    batches; tips on a list's words. Scrolled with the wheel, as the
    Tk tab's Text was, with no bar."""

    def __init__(self, parent=None):
        super().__init__(parent, inset=(0, 0))
        self.setFont(theme.font(ROW_FONT))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus)
        pal = self.palette()
        pal.setColor(QPalette.Base, colour("bg"))
        self.setPalette(pal)
        # The columns share the width: none asks for its words' width.
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        # Each row's first character, by the row's id: where a lit row
        # is scrolled to.
        self.starts = {}

    def see(self, position):
        """Scroll so the character at `position` shows."""
        cursor = QTextCursor(self.document())
        cursor.setPosition(position)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()


def _block(cursor, pitch):
    """Start a new block `pitch` below the last, or the first at the top."""
    fmt = QTextBlockFormat()
    fmt.setTopMargin(pitch)
    if cursor.position() == 0 and cursor.block().text() == "":
        cursor.setBlockFormat(fmt)
    else:
        cursor.insertBlock(fmt)


def _char(tone, tip=None):
    fmt = QTextCharFormat()
    fmt.setForeground(colour(tone))
    if tip:
        tip_format(fmt, tip)
    return fmt


class DisasterTab(QWidget):
    """The live Galactic Disaster season's challenge pages, over `core`;
    `window` the main window, None for a tab built alone."""

    def __init__(self, core, window=None):
        super().__init__()
        self.setObjectName("disaster_tab")
        self.core = core
        self.window_ = window
        # {page: (column, heading, count, PageText)} and {page: (heading,
        # done, total)} in the finished column. Built once and shown or
        # hidden; never rebuilt.
        self.columns = {}
        self.finished = {}
        # What each page's words show, so a refresh that changes nothing
        # touches nothing.
        self.drawn = {}
        self.split = None
        self.blinking = []
        self.blink_phase = 0
        self.stale = False
        self._build()
        self.blink = QTimer(self)
        self.blink.setInterval(record.BLINK_MS)
        self.blink.timeout.connect(self._blink_step)
        self.tick = QTimer(self)
        self.tick.setInterval(TICK_MS)
        self.tick.timeout.connect(self.refresh_disaster)
        if window is not None:
            for name in ("data_loaded", "client_applied"):
                if hasattr(window, name):
                    getattr(window, name).connect(self.refresh_disaster)
            bridge = getattr(window, "bridge", None)
            if bridge is not None:
                bridge.event_moved.connect(self.refresh_disaster)
        self.refresh_disaster()

    @property
    def optimizer(self):
        return self.core.optimizer

    # ------------------------------------------------------------ build

    def _build(self):
        page = spacing.vbox(self, spacing.NONE, spacing.EDGE)
        self.holder = QWidget(self)
        # Resized, the open pages share the new width (`share`).
        self.holder.installEventFilter(self)
        self.holder.setObjectName("disaster_columns")
        row = spacing.hbox(self.holder, spacing.GROUP)
        for key in disaster_challenges.PAGES:
            column = self._build_page(key)
            row.addWidget(column, 1)
            column.hide()
        # The finished pages: a row per page, its heading, then its count
        # in two halves, the done figure right-aligned and `/total`
        # left-aligned, so every row's slash falls in one column. Alone,
        # it still keeps to the right (`_lay_out`).
        self.finished_holder = QWidget(self.holder)
        self.finished_holder.setObjectName("disaster_finished")
        outer = spacing.hbox(self.finished_holder, spacing.NONE)
        outer.addStretch(1)
        grid = spacing.grid(None, spacing.NONE, spacing.ROWS)
        for index, key in enumerate(disaster_challenges.PAGES):
            heading = QLabel("", self.finished_holder)
            heading.setFont(theme.font("heading"))
            done = QLabel("", self.finished_holder)
            done.setFont(theme.font(ROW_FONT))
            total = QLabel("", self.finished_holder)
            total.setFont(theme.font(ROW_FONT))
            # The count a `CONTROL` past the widest heading, as on an
            # open page; the two halves flush, read as one figure.
            cell = spacing.hbox(None, spacing.NONE)
            cell.addWidget(heading, 0, Qt.AlignBottom)
            spacing.add_gap(cell, spacing.CONTROL)
            grid.addLayout(cell, index, 0, Qt.AlignLeft)
            grid.addWidget(done, index, 1, Qt.AlignRight | Qt.AlignBottom)
            grid.addWidget(total, index, 2, Qt.AlignLeft | Qt.AlignBottom)
            self.finished[key] = (heading, done, total)
            for widget in (heading, done, total):
                widget.hide()
        column = spacing.vbox(None, spacing.NONE)
        column.addLayout(grid)
        column.addStretch(1)
        outer.addLayout(column)
        self.finished_grid = grid
        row.addWidget(self.finished_holder, 0)
        self.finished_holder.hide()
        self.row = row
        page.addWidget(self.holder, 1)
        # What stands instead of the columns when there are no pages to
        # show, and why.
        # The note at the top left, the tab's slack past it.
        self.note_box = QWidget(self)
        self.note_box.setObjectName("disaster_note_box")
        down = spacing.vbox(self.note_box, spacing.NONE)
        across = spacing.hbox(None, spacing.NONE)
        self.note = QLabel("", self.note_box)
        self.note.setObjectName("disaster_note")
        self.note.setFont(theme.font(ROW_FONT))
        paint_text(self.note, "fg_dim")
        across.addWidget(self.note)
        across.addStretch(1)
        down.addLayout(across)
        down.addStretch(1)
        self.note_box.hide()
        page.addWidget(self.note_box, 1)

    def _build_page(self, key):
        """One page's column: its heading and count, centred over the
        words of its requirements."""
        column = QWidget(self.holder)
        column.setObjectName(f"disaster_{key}")
        column.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        layout = spacing.vbox(column, spacing.BLOCK)
        head = spacing.hbox(None, spacing.CONTROL)
        heading = QLabel("", column)
        heading.setFont(theme.font("heading"))
        count = QLabel("", column)
        count.setFont(theme.font(ROW_FONT))
        head.addWidget(heading, 0, Qt.AlignBottom)
        head.addWidget(count, 0, Qt.AlignBottom)
        layout.addLayout(head)
        layout.setAlignment(head, Qt.AlignHCenter)
        text = PageText(column)
        text.setObjectName(f"disaster_text_{key}")
        layout.addWidget(text, 1)
        self.columns[key] = (column, heading, count, text)
        return column

    # ----------------------------------------------------------- update

    def refresh_disaster(self, *_args):
        """Read the loaded snapshot and draw it. Called after every load,
        after the game client is read, when the player steps on or off
        an Event, every `TICK_MS` and whenever the tab is shown. Nothing
        here records, so a hidden tab waits to be shown."""
        if not self.isVisible():
            self.stale = True
            return
        self.stale = False
        raw = getattr(self.optimizer, "raw_data", None) or {}
        manager = getattr(self.window_, "capture_manager", None)
        event = getattr(manager, "chaos_event", None)
        self.draw(disaster_challenges.board(raw, time.time(), event=event))

    def showEvent(self, event):
        super().showEvent(event)
        self.tick.start()
        self.refresh_disaster()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.tick.stop()
        self.blink.stop()
        self._blink_set(0)

    def draw(self, board):
        if board.note:
            self.holder.hide()
            self.note.setText(board.note)
            self.note_box.show()
            self.blinking = []
            self._blink_restart()
            # Laid out now rather than at the next event: a draw from
            # `showEvent` is measured before the loop runs again.
            self.layout().activate()
            return
        self.note_box.hide()
        self.holder.show()
        pages, open_pages, done_pages = view.split(board)
        for key in open_pages:
            self._fill_page(pages[key])
        self.blinking = []
        for key in done_pages:
            heading, done, total = self.finished[key]
            heading.setText(pages[key].title)
            paint_text(heading, FINISHED_COLOUR)
            done_words, total_words = view.finished_count(pages[key])
            done.setText(done_words)
            total.setText(total_words)
            if pages[key].unclaimed:
                self.blinking.extend((done, total))
            else:
                for half in (done, total):
                    paint_text(half, FINISHED_COLOUR)
        self._lay_out(open_pages, done_pages)
        # Every draw: a page's longest line moves with its words.
        self.share()
        self._blink_restart()
        self.layout().activate()

    def _fill_page(self, page):
        """One open page's heading, count and requirements, the words
        rewritten only where they changed."""
        _column, heading, count, text = self.columns[page.page]
        heading.setText(page.title)
        count.setText(view.count_words(page))
        paint_text(count, view.count_colour(page))
        lines = tuple(page.rows) + tuple(page.locked)
        if self.drawn.get(page.page) == lines:
            return
        was_lit = {row.id for row in self.drawn.get(page.page) or ()
                   if isinstance(row, disaster_challenges.Row) and row.lit}
        self.drawn[page.page] = lines
        top = text.verticalScrollBar().value()
        newly_lit = self._write(text, page, was_lit)
        # A rewrite keeps where the reader had scrolled to: a long page
        # runs past the window's foot and is read with the wheel. A row
        # just lit is the exception, being what the reader is here for.
        text.verticalScrollBar().setValue(top)
        if newly_lit is not None:
            text.see(newly_lit)

    def _write(self, text, page, was_lit):
        """`page`'s words into `text`; the start of the first row lit
        that was not lit before, or None."""
        text.clear()
        text.apply_inset()
        text.starts = {}
        cursor = QTextCursor(text.document())
        pitch = {FIRST_TAG: 0}
        newly_lit = None
        for index, row in enumerate(page.rows):
            tags = view.row_tags(row, index)
            _block(cursor, pitch.get(tags[0], requirement_pitch()))
            start = cursor.position()
            text.starts[row.id] = start
            tip = view.tip_words(row) if row.tip else None
            cursor.insertText(row.text, _char(
                LIT_COLOUR if row.lit else "fg", tip))
            # Over the lit orange: a lit row keeps its red and purple.
            for names, tone in ((row.equipment, EQUIPMENT_COLOUR),
                                (row.combatants, COMBATANT_COLOUR)):
                for name in names:
                    self._colour_words(cursor, start, row.text, name, tone,
                                       tip)
            cursor.movePosition(QTextCursor.End)
            for option in row.options:
                for words, run_tags in view.option_runs(option):
                    if words.startswith("\n"):
                        _block(cursor, 0)
                        words = words[1:]
                    cursor.insertText(words, _char(
                        TAG_COLOURS.get(run_tags[0], "fg")))
            if row.lit and row.id not in was_lit and newly_lit is None:
                newly_lit = start
        for words, run_tags in view.locked_runs(page):
            _block(cursor, pitch.get(run_tags[0], requirement_pitch()))
            cursor.insertText(words.lstrip("\n"), _char(
                TAG_COLOURS[LOCKED_TAG]))
        return newly_lit

    @staticmethod
    def _colour_words(cursor, start, words, name, tone, tip):
        """Every whole-word `name` in `words` from `start` on in `tone`:
        a combatant called Nine is not in Ninety."""
        for found in re.finditer(r"\b%s\b" % re.escape(name), words):
            cursor.setPosition(start + found.start())
            cursor.setPosition(start + found.end(), QTextCursor.KeepAnchor)
            cursor.setCharFormat(_char(tone, tip))

    def _lay_out(self, open_pages, done_pages):
        """The open pages left to right, sharing the width, and the
        finished column at the right while any page is finished. Only
        where the split moved: the clock redraws every minute."""
        split = (tuple(open_pages), tuple(done_pages))
        if self.split == split:
            return
        self.split = split
        for key in disaster_challenges.PAGES:
            self.columns[key][0].setVisible(key in open_pages)
            for widget in self.finished[key]:
                widget.setVisible(key in done_pages)
        self.finished_holder.setVisible(bool(done_pages))
        # Alone, the finished column takes the width and keeps its
        # words at the right.
        self.row.setStretchFactor(self.finished_holder,
                                  0 if open_pages else 1)
        # Beside open pages, no wider than it asks: `share` gives the
        # pages the rest, and any it took past its hint came out of
        # theirs unevenly.
        self.finished_holder.setSizePolicy(
            QSizePolicy.Maximum if open_pages else QSizePolicy.Preferred,
            QSizePolicy.Preferred)

    def natural_width(self, key):
        """How wide page `key`'s column would be with nothing wrapped:
        its longest line, its inset included, or its heading and count."""
        _column, heading, count, text = self.columns[key]
        doc = text.document().clone()
        doc.setTextWidth(-1)
        head = (heading.sizeHint().width() + spacing.CONTROL.px
                + count.sizeHint().width())
        return max(head, int(doc.idealWidth()) + 1)

    def share(self):
        """The open pages' widths: each its longest line and an even
        share of what is left, so every page's words end the same
        distance short of the next column; short of room, each in
        proportion to its longest line. Set as the columns' stretch
        factors, the columns asking for no width of their own."""
        shown = [key for key in disaster_challenges.PAGES
                 if key in (self.split or ((), ()))[0]]
        if not shown:
            return
        room = self.holder.contentsRect().width() - spacing.GROUP.px * (
            len(shown) - 1)
        if self.finished_holder.isVisibleTo(self.holder):
            room -= (self.finished_holder.sizeHint().width()
                     + spacing.GROUP.px)
        natural = [self.natural_width(key) for key in shown]
        spare = room - sum(natural)
        if spare >= 0:
            widths = [n + spare / len(shown) for n in natural]
        else:
            widths = [n * room / sum(natural) for n in natural]
        for key, width in zip(shown, widths, strict=True):
            self.row.setStretchFactor(self.columns[key][0],
                                      max(1, round(width)))

    def eventFilter(self, watched, event):
        if watched is self.holder and event.type() == QEvent.Resize:
            self.share()
        return super().eventFilter(watched, event)

    # ------------------------------------------------------------ blink

    def _blink_restart(self):
        """Blink the finished pages' counts with a reward waiting, from
        the bright step, while the tab shows; stop on the bright step
        while nothing blinks."""
        self.blink.stop()
        self._blink_set(0)
        if self.blinking and self.isVisible():
            self.blink.start()

    def _blink_step(self):
        self._blink_set(1 - self.blink_phase)

    def _blink_set(self, phase):
        self.blink_phase = phase
        name = WARN_BLINK_COLOURS[phase]
        for half in self.blinking:
            paint_text(half, COLORS.get(name, name))
