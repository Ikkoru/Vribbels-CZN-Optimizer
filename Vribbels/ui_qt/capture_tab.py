"""The Capture tab: starting and stopping a capture, its status and
region, the Capture Log, and the Upgrade Log Settings.

**The capture's threads never wait on this tab.** Every line, status,
region and failure flag reaches it as a signal from
`capture_bridge.CaptureBridge`, queued onto the window's thread; the
prerequisite probe runs on a worker and reports the same way.

**The log is one block a line**, coloured by character formats
(`views.capture.line_spans`), held to `LOG_MAX_LINES` by the document
itself. The last Upgraded line carries a serial in its block's user
state, so a change to the Upgrade Log Settings rewrites that line where
it stands, its Debug WS timing kept, and a line trimmed off the top is
simply not found.

**Ctrl+F opens a find box over the log's corner**, moving no line;
every match is marked, and lines written while it is open are searched
as they arrive. Escape closes it.

**A failure the user must act on marks the tab** (`MainWindow.mark_tab`)
and blinks the log's title for `TITLE_BLINK_MS`. Started while another
tab shows, the title's blink waits until this tab is shown, which is
also when the mark comes off; leaving the tab ends it.

The words and the colouring rules are `views.capture`'s, shared with
the Tk tab.
"""

import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QKeySequence, QPalette, QShortcut,
                           QTextCharFormat, QTextCursor, QTextDocument)
from PySide6.QtWidgets import (QCheckBox, QFrame, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QTextEdit,
                               QWidget)

from capture import MITMPROXY_SLOW, CaptureError, check_prerequisites
from game_data.constants import RARITY_COLORS
from upgrade_log_filters import (SLOT6_ATK_HEAL_ABOVE_KEY,
                                 SLOT6_ATK_HEAL_FILTER, filter_flags)
from views import capture as view
from views.palette import COLORS

from . import spacing, theme
from .widgets import (Asks, ClickLabel, Panel, label, paint_text, set_tip,
                      spin, tab_header)

# The log keeps this many lines; the oldest go as new ones come.
LOG_MAX_LINES = 20000
# The find box: its entry's width in characters, and its distance from
# the log's top-right corner.
FIND_ENTRY_CHARS = 38
FIND_INSET = 4
# How long the log's title blinks for a failure.
TITLE_BLINK_MS = 7000
# Columns of the Upgrade Log options.
OPTION_COLUMNS = 4
# The prerequisite probe's start, after the tab is built: the window
# paints first.
PROBE_DELAY_MS = 500
# The waits between tries at resolving the game servers, then the wait
# between every try after them.
RESOLVE_RETRY_DELAYS = (1, 2, 3, 3, 3)
RESOLVE_RETRY_EVERY = 3
# A colour name a log tag draws in.
TAG_TONES = {"success": "green", "error": "red", "warning": "yellow",
             "info": "accent", "event_good": "green", "event_bad": "red",
             "value_good": "green", "value_poor": "yellow",
             "value_floor": "yellow_dim", "event_new": "blue_light",
             "preset_name": "preset", "item_unknown": "yellow_dim",
             "item_provisional": "red", view.MYTHIC_TAG: RARITY_COLORS[5],
             view.LAG_TAG: "fg_dim"}
REQUIREMENTS = (
    "- Run as Administrator (required for hosts file modification)\n"
    "- Certificate installed (see Setup & Settings tab)\n"
    "- Game must be closed before starting capture\n"
    "- Start capture, then launch the game and load into the main menu\n"
    "- Keep capture running to see live updates as you make changes\n"
    "- If you stop the capture, close the game before starting a new "
    "capture")
LOG_SETTINGS_NOTE = ("Assigned presets compared in the Upgraded log lines' "
                     "Highest Potential. Checking or unchecking a preset "
                     "excludes it (and re-writes the last Upgraded line).")
# The Upgrade Log options: (label, settings key, row, column, default,
# tip). The Slot VI ATK% filter is column 2's, built apart.
OPTIONS = (
    ("Don't show presets on ATK/DEF mismatch",
     "upgrade_log_ignore_atkdef_mismatch", 0, 0, True, None),
    ("Don't show presets on Element mismatch",
     "upgrade_log_ignore_element_mismatch", 1, 0, True, None),
    ("Don't show DPS presets for HP% MFs", "upgrade_log_ignore_dps_hp",
     0, 1, True, None),
    ("Don't show DPS presets for Ego MFs", "upgrade_log_ignore_dps_ego",
     1, 1, True, None),
    ("Show average Potential", "upgrade_log_show_average", 0, 3, False,
     None),
    (view.LIKELY_POTENTIAL_LABEL, "upgrade_log_likely_potential", 1, 3,
     False, view.LIKELY_POTENTIAL_TIP),
)


def _format(tag):
    fmt = QTextCharFormat()
    tone = TAG_TONES.get(tag)
    fmt.setForeground(QColor(COLORS.get(tone, tone)) if tone
                      else QColor(COLORS["fg"]))
    return fmt


class _Said(QObject):
    """The probe's lines and verdict, from its worker to the tab."""

    line = Signal(str, object)
    done = Signal(bool)


class PresetFlow(QWidget):
    """The Log Presets' checkboxes in as many columns as their widths
    fit, `GROUP` apart, rows `ROWS` apart; reflowed when the width
    changes the count, the boxes moved rather than remade."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("log_presets")
        self.grid = spacing.grid(self, spacing.GROUP, spacing.ROWS)
        self.boxes = []
        self.columns = 0
        self.empty = None

    def set_boxes(self, boxes, empty_text=None):
        for box in self.boxes:
            self.grid.removeWidget(box)
            box.deleteLater()
        if self.empty is not None:
            self.grid.removeWidget(self.empty)
            self.empty.deleteLater()
            self.empty = None
        self.boxes = list(boxes)
        if empty_text is not None:
            self.empty = label(empty_text, self, tone="fg_dim")
            self.grid.addWidget(self.empty, 0, 0)
        self.columns = 0
        self.reflow()

    def columns_for(self, width):
        """The most columns whose widest members and gaps fit."""
        widths = [box.sizeHint().width() for box in self.boxes]
        if not widths:
            return 1
        gap = spacing.GROUP.px
        best = 1
        for n in range(1, len(widths) + 1):
            per = [max(widths[c::n]) for c in range(n) if widths[c::n]]
            if sum(per) + gap * (len(per) - 1) <= width:
                best = n
        return best

    def reflow(self):
        columns = self.columns_for(max(self.width(), 1))
        if columns == self.columns:
            return
        self.columns = columns
        for box in self.boxes:
            self.grid.removeWidget(box)
        for index, box in enumerate(self.boxes):
            self.grid.addWidget(box, index // columns, index % columns,
                                Qt.AlignLeft)
        for column in range(max(self.grid.columnCount(), columns)):
            self.grid.setColumnStretch(column, 0)
        self.grid.setColumnStretch(columns - 1, 1)
        # The rows at the top, the height the panel gives past them
        # under the last.
        rows = -(-len(self.boxes) // columns)
        for row in range(max(self.grid.rowCount(), rows + 1)):
            self.grid.setRowStretch(row, 1 if row == rows else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow()


class CaptureTab(QWidget, Asks):
    """The Capture tab over `core`; `window` the main window, None for a
    tab built alone. `probe` replaces the prerequisite probe's steps (a
    check's); it returns whether a capture can start."""

    # The probe's verdict is in: for a check waiting on it.
    probed = Signal(bool)

    def __init__(self, core, window=None, probe=None):
        super().__init__()
        self.setObjectName("capture_tab")
        self.core = core
        self._init_asks(window)
        self.manager = getattr(window, "capture_manager", None)
        self.bridge = getattr(window, "bridge", None)
        self.probe = probe or self._run_probe
        self.prereq = None
        self.upgrade_serial = 0
        self.upgrade_lag = ""
        self.options = {}
        self.preset_boxes = {}
        self.preset_signature = None
        self.title_pending = False
        self.blink_until = 0.0
        self.said = _Said(self)
        self.said.line.connect(self.log_line)
        self.said.done.connect(self._probed)
        self._build()
        self.refresh_log_presets()
        if self.bridge is not None:
            bridge = self.bridge
            bridge.line.connect(self.log_line)
            bridge.upgraded.connect(self.log_upgrade)
            bridge.status.connect(self.set_status)
            bridge.region.connect(self.set_region)
            bridge.flag.connect(self.flag_failure)
        if window is not None:
            for text, tag, stamp in getattr(window, "take_backlog",
                                            list)():
                self.log_line(text, tag, stamp)
            if hasattr(window, "presets_changed"):
                window.presets_changed.connect(self.refresh_log_presets)
        if self.manager is not None and not self.quiet():
            QTimer.singleShot(PROBE_DELAY_MS, self.check_prerequisites)

    # ------------------------------------------------------------ context

    @property
    def settings_manager(self):
        return getattr(self.core, "settings_manager", None)

    # ------------------------------------------------------------ layout

    def _build(self):
        page = spacing.vbox(self, spacing.UNRELATED, spacing.EDGE)
        top = spacing.hbox(None, spacing.GROUP)
        top.addLayout(self._left_column(), 0)
        top.addWidget(self._log_settings(), 1)
        page.addLayout(top)
        self.log_panel = Panel("Capture Log", self, name="capture_log_panel")
        # The log runs to its frame, its background reaching the border;
        # its inset is the text's own.
        spacing.set_margins(self.log_panel.body, spacing.NONE)
        self.log = QPlainTextEdit(self.log_panel.frame)
        self.log.setObjectName("capture_log")
        self.log.setReadOnly(True)
        self.log.setUndoRedoEnabled(False)
        self.log.setFont(theme.font("prose"))
        self.log.setFrameShape(QFrame.NoFrame)
        self.log.setMaximumBlockCount(LOG_MAX_LINES)
        self.log.setTextInteractionFlags(Qt.TextSelectableByMouse
                                         | Qt.TextSelectableByKeyboard)
        self.log_panel.body.addWidget(self.log, 1)
        page.addWidget(self.log_panel, 1)
        self._build_find()

    def _left_column(self):
        column = spacing.vbox(None, spacing.UNRELATED)
        column.addLayout(tab_header(
            "Data Capture", "Capture game data by intercepting API traffic",
            self))
        status = Panel("Status", self, name="capture_status")
        row = spacing.hbox(None, spacing.GROUP)
        self.status = label("Ready", status.frame, font="status")
        self.status.setObjectName("capture_status_text")
        self.info = label("Click 'Start Capture' to begin", status.frame,
                          tone="fg_dim")
        row.addWidget(self.status, 0, Qt.AlignBottom)
        row.addWidget(self.info, 0, Qt.AlignBottom)
        row.addStretch(1)
        status.body.addLayout(row)
        column.addWidget(status)

        region = Panel("Server Region", self, name="capture_region")
        row = spacing.hbox(None, spacing.CONTROL)
        row.addWidget(label("Region:", region.frame))
        self.region = label(view.REGION_UNKNOWN, region.frame, tone="fg_dim")
        self.region.setObjectName("capture_region_text")
        row.addWidget(self.region)
        row.addStretch(1)
        region.body.addLayout(row)
        column.addWidget(region)

        buttons = spacing.hbox(None, spacing.SET)

        def button(text, slot, name, enabled=True):
            made = QPushButton(text, self)
            made.setObjectName(name)
            made.clicked.connect(slot)
            made.setEnabled(enabled)
            buttons.addWidget(made)
            return made

        self.start = button("Start Capture", self.start_capture,
                            "start_capture", False)
        self.stop = button("Stop Capture", self.stop_capture,
                           "stop_capture", False)
        self.open_folder = button("Open Snapshots", self.open_snapshots,
                                  "open_snapshots", self.manager is not None)
        self.debug = QCheckBox("Debug WS", self)
        self.debug.setObjectName("debug_ws")
        buttons.addWidget(self.debug)
        buttons.addStretch(1)
        column.addLayout(buttons)

        needs = Panel("Requirements", self, name="capture_requirements")
        needs.body.addWidget(label(REQUIREMENTS, needs.frame))
        column.addWidget(needs)
        column.addStretch(1)
        return column

    def _log_settings(self):
        panel = Panel("Upgrade Log Settings", self, name="log_settings")
        frame = panel.frame
        panel.body.addWidget(label(LOG_SETTINGS_NOTE, frame, tone="fg_dim",
                                   wrap=True))
        self.flow = PresetFlow(frame)
        panel.body.addWidget(self.flow, 1)
        spacing.add_gap(panel.body, spacing.UNRELATED)
        panel.body.addWidget(label(view.MYTHIC_NOTE, frame, tone="fg_dim",
                                   wrap=True))
        grid = spacing.grid(None, spacing.GROUP, spacing.ROWS)
        sm = self.settings_manager
        for text, key, row, col, default, tip in OPTIONS:
            box = QCheckBox(text, frame)
            box.setObjectName(key)
            box.setChecked(bool(sm.get(key, default)) if sm else default)
            if tip:
                set_tip(box, tip)
            box.toggled.connect(lambda on, k=key: self._option(k, on))
            self.options[key] = box
            grid.addWidget(box, row, col)
        self._slot6(grid, frame)
        grid.setColumnStretch(OPTION_COLUMNS - 1, 1)
        panel.body.addLayout(grid)
        return panel

    def _slot6(self, grid, frame):
        """The Slot VI ATK% filter in column 2: its checkbox on the
        first row; on the second the rest of its words, which toggle it
        as a click on the box does, and the threshold after them."""
        sm = self.settings_manager
        box = QCheckBox(view.SLOT6_ATK_LABEL, frame)
        box.setObjectName(SLOT6_ATK_HEAL_FILTER)
        box.setChecked(bool(sm.get(SLOT6_ATK_HEAL_FILTER, True))
                       if sm else True)
        box.toggled.connect(
            lambda on: self._option(SLOT6_ATK_HEAL_FILTER, on))
        self.options[SLOT6_ATK_HEAL_FILTER] = box
        grid.addWidget(box, 0, 2)
        second = spacing.hbox(None, spacing.CONTROL)
        words = ClickLabel(view.SLOT6_ATK_LABEL_2, frame)
        words.clicked.connect(box.toggle)
        second.addWidget(words)
        self.slot6_spin = spin(0, 100, frame,
                               value=filter_flags(sm)[SLOT6_ATK_HEAL_ABOVE_KEY])
        self.slot6_spin.setObjectName(SLOT6_ATK_HEAL_ABOVE_KEY)
        self.slot6_spin.valueChanged.connect(self._slot6_changed)
        second.addWidget(self.slot6_spin)
        grid.addLayout(second, 1, 2, Qt.AlignRight)

    # ------------------------------------------------------------ find

    def _build_find(self):
        """The Ctrl+F box, built hidden, a child of the log laid over
        its top-right corner."""
        bar = QFrame(self.log)
        bar.setObjectName("find_bar")
        bar.setFrameShape(QFrame.StyledPanel)
        bar.setAutoFillBackground(True)
        row = spacing.hbox(bar, spacing.CONTROL, spacing.EDGE)
        row.addWidget(label(view.FIND_CAPTION, bar))
        self.find_entry = QLineEdit(bar)
        self.find_entry.setObjectName("find_entry")
        self.find_entry.setFixedWidth(
            self.find_entry.fontMetrics().horizontalAdvance("0")
            * FIND_ENTRY_CHARS)
        self.find_entry.textChanged.connect(lambda _t: self.mark_found())
        row.addWidget(self.find_entry)
        bar.hide()
        self.find_bar = bar
        for widget in (self.log, self.find_entry):
            toggle = QShortcut(QKeySequence.Find, widget)
            toggle.setContext(Qt.WidgetShortcut)
            toggle.activated.connect(self.toggle_find)
            escape = QShortcut(QKeySequence(Qt.Key_Escape), widget)
            escape.setContext(Qt.WidgetShortcut)
            escape.activated.connect(self.close_find)
        self.found = []

    def find_open(self):
        return self.find_bar.isVisible()

    def toggle_find(self):
        if self.find_open():
            self.close_find()
        else:
            self.open_find()

    def _place_find(self):
        bar = self.find_bar
        bar.adjustSize()
        viewport = self.log.viewport().geometry()
        bar.move(viewport.right() - bar.width() - FIND_INSET + 1,
                 viewport.top() + FIND_INSET)

    def open_find(self):
        self._place_find()
        self.find_bar.show()
        self.find_bar.raise_()
        self.find_entry.setFocus()
        self.find_entry.selectAll()
        self.mark_found()

    def close_find(self):
        if not self.find_open():
            return
        self.find_bar.hide()
        self.found = []
        self.log.setExtraSelections([])
        self.log.setFocus()

    def _match(self, cursor):
        selection = QTextEdit.ExtraSelection()
        selection.cursor = cursor
        selection.format.setBackground(QColor(COLORS["select"]))
        return selection

    def mark_found(self, block=None):
        """Mark every place the typed text appears: in the whole log
        when the text changes, from `block` on when a line is written
        while the box is open."""
        if block is None:
            self.found = []
        term = self.find_entry.text()
        if not term or not self.find_open():
            self.log.setExtraSelections([])
            return
        document = self.log.document()
        at = QTextCursor(document) if block is None else QTextCursor(block)
        while True:
            at = document.find(term, at, QTextDocument.FindFlag(0))
            if at.isNull():
                break
            self.found.append(self._match(QTextCursor(at)))
        self.log.setExtraSelections(self.found)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.find_open():
            self._place_find()

    # ------------------------------------------------------------ log

    def _write(self, cursor, msg, tag, stamp):
        """`msg` at `cursor`, in its tag's colour, then its timing; its
        verdicts coloured. Returns the timing's text."""
        start = cursor.position()
        cursor.insertText(msg, _format(tag))
        lag = view.lag_text(stamp, time.time()) if stamp is not None else ""
        if lag:
            cursor.insertText(lag, _format(view.LAG_TAG))
        for first, last, span_tag in view.line_spans(msg):
            self._colour(start + first, start + last, span_tag)
        return lag

    def _colour(self, first, last, tag):
        cursor = QTextCursor(self.log.document())
        cursor.setPosition(first)
        cursor.setPosition(last, QTextCursor.KeepAnchor)
        cursor.mergeCharFormat(_format(tag))

    def _end_cursor(self):
        """A cursor on a new last line."""
        cursor = QTextCursor(self.log.document())
        cursor.movePosition(QTextCursor.End)
        if not self.log.document().isEmpty():
            cursor.insertBlock()
        return cursor

    def _scroll_end(self):
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())

    def log_line(self, msg, tag=None, stamp=None):
        """One line at the log's end."""
        cursor = self._end_cursor()
        block = cursor.block()
        self._write(cursor, str(msg), tag, stamp)
        if self.find_open():
            self.mark_found(block)
        self._scroll_end()

    def log_upgrade(self, msg, tag=None, stamp=None, beats=()):
        """An Upgraded line: the line, its ceilings that beat what the
        preset's combatant wears in the Mythic colour, and its block
        numbered so a settings change can rewrite it."""
        cursor = self._end_cursor()
        block = cursor.block()
        start = cursor.position()
        self.upgrade_lag = self._write(cursor, str(msg), tag, stamp)
        self._mark_beaten(start, msg, beats)
        self.upgrade_serial += 1
        block.setUserState(self.upgrade_serial)
        if self.find_open():
            self.mark_found(block)
        self._scroll_end()

    def _mark_beaten(self, start, msg, beats):
        for first, last in view.beaten_spans(msg, beats):
            self._colour(start + first, start + last, view.MYTHIC_TAG)

    def last_upgrade_block(self):
        """The last Upgraded line's block, or None where there was none
        or it has been trimmed off."""
        if not self.upgrade_serial:
            return None
        block = self.log.document().lastBlock()
        while block.isValid():
            if block.userState() == self.upgrade_serial:
                return block
            block = block.previous()
        return None

    def rewrite_last_upgrade(self, msg, tag=None, beats=()):
        """The last Upgraded line replaced by `msg`, where it stands,
        its timing kept: it still reports the reply that wrote it."""
        block = self.last_upgrade_block()
        if block is None:
            return False
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        cursor.removeSelectedText()
        start = cursor.position()
        cursor.insertText(msg, _format(tag))
        if self.upgrade_lag:
            cursor.insertText(self.upgrade_lag, _format(view.LAG_TAG))
        for first, last, span_tag in view.line_spans(msg):
            self._colour(start + first, start + last, span_tag)
        self._mark_beaten(start, msg, beats)
        return True

    def set_status(self, text):
        self.status.setText(str(text))

    def set_region(self, region_id):
        """The region the capture talked to; a real one is kept as the
        server region setting."""
        self.region.setText(view.region_words(region_id))
        if region_id in (None, "", "conflict"):
            return
        config = getattr(self.core, "config", None)
        if config is not None:
            try:
                config.server_region = region_id
            except Exception:                            # noqa: BLE001
                pass

    # ------------------------------------------------------------ alert

    def flag_failure(self):
        """The tab marked and the log's title blinking, for a failure
        the user must act on. With the tab elsewhere the blink waits
        for it to be shown."""
        window = self.window_
        if window is not None and hasattr(window, "mark_tab") \
                and window.mark_tab("capture"):
            self.title_pending = True
        else:
            self._start_blink()

    def _start_blink(self):
        from .main_window import ALERT_BLINK_MS
        if getattr(self, "_blink", None) is None:
            self._blink = QTimer(self)
            self._blink.setInterval(ALERT_BLINK_MS)
            self._blink.timeout.connect(self._blink_step)
        self.blink_until = time.monotonic() + TITLE_BLINK_MS / 1000
        self.blink_on = False
        self._blink.start()
        self._blink_step()

    def _blink_step(self):
        if time.monotonic() >= self.blink_until:
            self._stop_blink()
            return
        self.blink_on = not self.blink_on
        self._paint_title(self.blink_on)

    def _stop_blink(self):
        blink = getattr(self, "_blink", None)
        if blink is not None:
            blink.stop()
        self.blink_on = False
        self._paint_title(False)

    def blinking(self):
        blink = getattr(self, "_blink", None)
        return blink is not None and blink.isActive()

    def _paint_title(self, alert):
        title = self.log_panel.title
        title.setAutoFillBackground(alert)
        pal = title.palette()
        pal.setColor(QPalette.Window, QColor(COLORS["red"]))
        title.setPalette(pal)
        paint_text(title, "bg" if alert else "accent")

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_log_presets()
        if self.title_pending:
            self.title_pending = False
            self._start_blink()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.blinking():
            self._stop_blink()

    # ------------------------------------------------------------ presets

    def refresh_log_presets(self):
        """A box per distinct preset assigned to a combatant, ticked
        where any of its combatants is selected. The same presets with
        the same ticks and colours replace nothing."""
        cpm = getattr(self.core, "character_preset_manager", None)
        pm = getattr(self.core, "preset_manager", None)
        lpm = getattr(self.core, "log_presets_manager", None)
        if cpm is None or pm is None or cpm.is_corrupted():
            if self.preset_signature is None:
                self.preset_signature = ()
                self.flow.set_boxes([], view.NO_PRESETS)
            return
        presets = view.log_presets(
            cpm.assignments_by_id, pm.has_preset,
            lpm.is_selected if lpm is not None else None)
        signature = tuple((name, colour, checked)
                          for name, _ids, colour, checked in presets)
        if signature == self.preset_signature:
            return
        self.preset_signature = signature
        self.preset_boxes = {}
        boxes = []
        for name, _ids, colour, checked in presets:
            box = QCheckBox(name, self.flow)
            box.setObjectName(f"log_preset_{name}")
            box.setChecked(checked)
            if colour:
                paint_text(box, colour)
            box.toggled.connect(lambda on, n=name: self._preset_toggled(n, on))
            self.preset_boxes[name] = box
            boxes.append(box)
        self.flow.set_boxes(boxes, None if boxes else view.NO_PRESETS)

    def _preset_toggled(self, name, on):
        cpm = getattr(self.core, "character_preset_manager", None)
        lpm = getattr(self.core, "log_presets_manager", None)
        if cpm is None or lpm is None or cpm.is_corrupted():
            return
        ids = [rid for rid, p in cpm.assignments_by_id.items() if p == name]
        lpm.set_selected(ids, bool(on))
        # The box already shows the tick: the next refresh finds the
        # list as drawn.
        self.preset_signature = tuple(
            (n, c, bool(on) if n == name else k)
            for n, c, k in self.preset_signature or ())
        self._settings_changed()

    # ------------------------------------------------------------ options

    def _option(self, key, on):
        sm = self.settings_manager
        if sm is not None:
            sm.set(key, bool(on))
        self._settings_changed()

    def _slot6_changed(self, value):
        sm = self.settings_manager
        if sm is not None:
            sm.set(SLOT6_ATK_HEAL_ABOVE_KEY, int(value))
        self._settings_changed()

    def _settings_changed(self):
        """What reads the Upgrade Log Settings redrawn: the last
        Upgraded line, and, through the window, the Memory Fragments
        list where it takes them."""
        if self.bridge is not None:
            again = self.bridge.recompute_last_upgrade()
            if again is not None:
                text, beats = again
                self.rewrite_last_upgrade(text, "info", beats)
        window = self.window_
        if window is not None and hasattr(window, "log_settings_changed"):
            window.log_settings_changed.emit()

    # ------------------------------------------------------------ capture

    def check_prerequisites(self):
        """Say what a capture needs and has, from a worker; Start
        Capture unlocks once the probe says a capture can start."""
        self.log_line("Checking prerequisites...")
        self.prereq = None
        said = self.said

        def work():
            ready = False
            try:
                ready = bool(self.probe(lambda msg, tag=None:
                                        said.line.emit(msg, tag)))
            except Exception as exc:                     # noqa: BLE001
                said.line.emit(f"[X] Could not check prerequisites: {exc}",
                               "error")
            said.done.emit(ready)

        threading.Thread(target=work, daemon=True,
                         name="capture probe").start()

    def _probed(self, ready):
        self.prereq = ready
        manager = self.manager
        if ready and not (manager is not None and manager.is_capturing()):
            self.start.setEnabled(True)
        self.probed.emit(ready)

    def _run_probe(self, log):
        """The probe's steps, said through `log`, on the worker. True
        when a capture can start."""
        manager = self.manager
        try:
            if not manager.is_capturing() and manager.remove_hosts_redirect():
                log("[!] Removed a leftover capture redirect from the "
                    "hosts file", "warning")
        except CaptureError as exc:
            log(f"[!] {exc}", "warning")
        try:
            status = check_prerequisites()
        except Exception:                                # noqa: BLE001
            status = None
        if status is None:
            log("[X] Could not check prerequisites", "error")
            return False
        if status.is_admin:
            log("[OK] Running as Administrator", "success")
        else:
            log("[!] Not running as Administrator", "warning")
        if self._client_found():
            log("[OK] Game client found", "success")
        else:
            log("[!] Game client not found", "warning")
            log("  See Setup & Settings tab", "info")
        if not status.has_mitmproxy:
            log(view.MITMPROXY_LINES[status.mitmproxy_state], "error")
            log("  See Setup & Settings tab", "info")
            return False
        if status.mitmproxy_state == MITMPROXY_SLOW:
            log(view.MITMPROXY_LINES[MITMPROXY_SLOW], "warning")
        else:
            log(f"[OK] mitmproxy version {status.mitmproxy_version}",
                "success")
        if status.has_certificate:
            log("[OK] Certificate found", "success")
        else:
            log("[!] Certificate not found - see Setup & Settings tab",
                "warning")
        log("Resolving game servers...")
        for host, ip in self._resolve(log).items():
            log(f"  {host} -> {ip}")
        log("[OK] Ready to capture!", "success")
        return True

    def _resolve(self, log):
        """The game servers' addresses, asked for until they answer:
        the waits of `RESOLVE_RETRY_DELAYS`, each said, then every
        `RESOLVE_RETRY_EVERY` seconds, quietly."""
        manager = self.manager
        failures = 0
        while True:
            try:
                manager.resolve_game_server()
                ips = dict(manager.game_server_ips or {})
            except Exception:                            # noqa: BLE001
                ips = {}
            if ips:
                if failures:
                    log("[OK] Game servers resolved", "success")
                return ips
            if failures < len(RESOLVE_RETRY_DELAYS):
                wait = RESOLVE_RETRY_DELAYS[failures]
                log(f"[!] Could not resolve game servers. Retrying in "
                    f"{wait}s...", "warning")
            else:
                wait = RESOLVE_RETRY_EVERY
                if failures == len(RESOLVE_RETRY_DELAYS):
                    log("[X] Could not resolve game servers", "error")
                    log(f"  Retrying every {wait}s. Start Capture unlocks "
                        f"once they resolve.", "info")
            failures += 1
            time.sleep(wait)

    def _client_found(self):
        import game_client
        sm = self.settings_manager
        try:
            return game_client.find_install(
                (sm.get("game_client_dir", "") if sm else "") or None) \
                is not None
        except Exception:                                # noqa: BLE001
            return False

    def start_capture(self):
        manager = self.manager
        if manager is None:
            return
        try:
            self.region.setText(view.REGION_UNKNOWN)
            self.debug.setEnabled(False)
            manager.start_capture(debug_mode=self.debug.isChecked())
        except CaptureError as exc:
            self.debug.setEnabled(True)
            self.tell("Capture Error", str(exc), QMessageBox.Critical)
            return
        self.start.setEnabled(False)
        self.stop.setEnabled(True)
        self.info.setText("Keep running for live updates.")

    def stop_capture(self):
        manager = self.manager
        if manager is None:
            return
        result = manager.stop_capture()
        self.debug.setEnabled(True)
        self.start.setEnabled(True)
        self.stop.setEnabled(False)
        self.info.setText("Saved in the snapshots folder")
        if result:
            captured, region = result
            self.set_region(region)
            self.log_line(f"Capture file: {captured.name}", "success")

    def open_snapshots(self):
        if self.manager is not None:
            self.manager.open_snapshots_folder()

