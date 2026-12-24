"""The Setup & Settings tab: what a capture needs and has, the
certificate, Restore Defaults, the update check, the game client's
folder, Share Game Data, the program's own settings, and links.

**A grid of two columns and three rows.** The left column is as wide
as `Setup Instructions` needs to read unwrapped; the right takes the
rest. Each row's two cells share a top and a height:

* Setup Status and its buttons | Restore Defaults and the certificate
  note, the buttons and the note at the row's foot;
* Setup Instructions | Update Status, Client Status and Share Game
  Data, then Settings;
* Links | Application Information.

**Nothing that shells out runs on the window's thread**: the
prerequisite probe, the certificate's removal, the update check and the
archive's count each run on a worker and answer through a signal.

`Restore Defaults` opens one dialog per defaultable file
(`RestoreDialog`): the defaults the user's file lacks, to restore, and
the ones the user changed, to replace; a Gear Score preset may be kept
under a new name before its default replaces it. The diff and the
writing are `views.setup`'s, shared with the Tk tab.

UI scale, optimizer cores and compression apply on the next launch,
and each says so beside itself.
"""

import json
import os
import threading
import webbrowser
from datetime import date
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFontMetrics, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog,
                               QFrame, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QScrollArea, QSizePolicy,
                               QWidget)

import release_check
import scale_choices
import shared_facts
from defaults_sync import FOLLOW_KEY
from views import setup as view
from views.setup import (ARCHIVE_NOTE, ARCHIVE_WORDS, CERT_DANGER,
                         CERT_DANGER_TIP, CERT_DELETE, CERT_NOTE,
                         CLIENT_BUTTON, CLIENT_NOT_FOUND, FOLLOW_TEXT,
                         FOLLOW_TIP, INSTRUCTIONS, KOFI_URL,
                         RENAME_PLACEHOLDER, RESTORE_KINDS, SCALE_NOTE,
                         SHARE_NOTE, SPONSORS_URL, WORKERS_WARNING)

from . import spacing, theme
from .widgets import (Asks, ClickLabel, Panel, TipText, all_none_row,
                      label, paint_text, set_tip, tab_header)

# The prerequisite probe's start, after the tab is built: the window
# paints first.
PROBE_DELAY_MS = 1000
# Share Game Data's width; Update Status is its readings' and Client
# Status takes the rest.
SHARE_PANEL_WIDTH = 580
# Setup Instructions' text inside its background, (across, down).
INSTRUCTIONS_INSET = (4, 2)
# The Ko-fi badge, beside the donation button and as tall as it.
KOFI_BADGE = "support_me_on_kofi_blue.png"
IMAGES_DIR = Path(__file__).resolve().parent.parent / "images"
SHARE_ISSUE_URL = (f"https://github.com/{release_check.GITHUB_REPO}"
                   "/issues/new")
LINKS = (("View Releases on GitHub", release_check.RELEASES_HTML_URL),
         ("Report an Issue",
          f"https://github.com/{release_check.GITHUB_REPO}/issues"),
         ("Documentation",
          f"https://github.com/{release_check.GITHUB_REPO}#readme"))
APP_NAME = "Vribbels CZN Optimizer (Ikkoru)"
APP_BLURB = ("A fork of a Fribbels-inspired gear management and "
             "optimization tool")
# Restore Defaults' rows: (button, what it restores, kind).
RESTORE_ROWS = (
    ("Presets",
     "Restores default Gear Score presets.\nDoes NOT delete user presets.",
     "presets"),
    ("Combatant Presets",
     "Restores default per-Combatant preset assignments.\n"
     "Does NOT delete user assignments.",
     "character_preset"),
    ("Combatant Settings",
     "Restores default Optimizer tab settings per Combatant.\n"
     "Does NOT delete user settings.",
     "optimizer_settings"),
)
CERT_QUESTION = (
    "Remove the mitmproxy certificate from Windows' trusted "
    "certificates, and delete it and its key from "
    "%USERPROFILE%\\.mitmproxy?\n\n"
    "To start capturing again requires reinstalling by pressing "
    "Generate & Install Cert, which makes a new one.")


class _Answers(QObject):
    """Workers' answers, delivered on the window's thread."""

    status = Signal(object)
    removal = Signal(object)
    counted = Signal(object)


class PathLabel(QLabel):
    """The game client's folder, broken after a `/` wherever the width
    it is given runs out (`views.setup.wrap_path`); `CLIENT_NOT_FOUND`
    in yellow where there is none. Gives width up rather than asking
    for its longest line."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path = None
        self.room = 0
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.show_path(None)

    def show_path(self, path):
        self.path = path
        if path is None:
            paint_text(self, "yellow")
            self.setText(CLIENT_NOT_FOUND)
            return
        paint_text(self, "fg")
        self._wrap()

    def _wrap(self):
        if self.path is None:
            return
        width = max(1, self.width())
        self.setText(view.wrap_path(
            self.path, QFontMetrics(self.font()).horizontalAdvance, width))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != self.room:
            self.room = event.size().width()
            self._wrap()


class UpdatePanel(Panel):
    """Update Status: the latest release, when it was asked, a verdict
    and Check Now. The readings' value column is as wide as the widest
    reading it can show (`release_check.RESERVED_READINGS`), and the
    panel no wider: a long verdict takes more lines."""

    arrived = Signal(object)

    def __init__(self, settings_manager, parent=None):
        super().__init__("Update Status", parent, name="update_status")
        self.settings_manager = settings_manager
        self.current = release_check.current_version()
        self.checking = False
        frame = self.frame
        grid = spacing.grid(None, spacing.CONTROL, spacing.ROWS)
        grid.addWidget(label("Latest version:", frame), 0, 0)
        grid.addWidget(label("Last checked:", frame), 1, 0)
        self.latest = label("", frame)
        self.latest.setObjectName("update_latest")
        self.checked = label("", frame)
        self.checked.setObjectName("update_checked")
        reserved = release_check.RESERVED_READINGS + (
            f"{release_check.version_name(self.current)} (up to date)",)
        measure = QFontMetrics(self.checked.font()).horizontalAdvance
        self.checked.setMinimumWidth(max(measure(text) for text in reserved))
        grid.addWidget(self.latest, 0, 1)
        grid.addWidget(self.checked, 1, 1)
        grid.setColumnStretch(1, 1)
        self.body.addLayout(grid)
        self.verdict = label("", frame, tone="fg_dim", wrap=True)
        self.verdict.setObjectName("update_verdict")
        self.verdict.setSizePolicy(QSizePolicy.Ignored,
                                   QSizePolicy.Preferred)
        self.body.addWidget(self.verdict)
        spacing.add_gap(self.body, spacing.BLOCK)
        # Check Now at the foot, level with Client Status' Browse: the
        # row takes the tallest panel's height, Share Game Data's at
        # some font sizes, and the room it leaves goes above the button.
        self.body.addStretch(1)
        self.button = QPushButton("Check Now", frame)
        self.button.setObjectName("check_now")
        self.button.clicked.connect(self.check_now)
        self.body.addWidget(self.button, 0, Qt.AlignLeft)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        self.arrived.connect(self._apply)
        self.restore_cached()

    def check_now(self, fetch=release_check.fetch_latest):
        """Ask GitHub on a worker, unless a check is running."""
        if self.checking:
            return
        self.checking = True
        self.button.setEnabled(False)
        self.button.setText("Checking...")
        self._verdict("Checking GitHub...", "fg_dim")
        threading.Thread(target=lambda: self.arrived.emit(fetch()),
                         daemon=True, name="update check").start()

    def _apply(self, result):
        self.checking = False
        self.button.setEnabled(True)
        self.button.setText("Check Now")
        self.render(*release_check.record_result(self.settings_manager,
                                                 result))

    def restore_cached(self):
        """The last check's readings, as recorded."""
        sm = self.settings_manager
        if sm is None:
            return
        latest = sm.get("update_latest_version")
        when_iso = sm.get("update_last_checked")
        if latest or when_iso:
            self.render(latest, when_iso, None)

    def render(self, latest, when_iso, error):
        name = release_check.version_name
        if latest and self.current and name(latest) == name(self.current):
            self.latest.setText(f"{latest} (up to date)")
        else:
            self.latest.setText(latest or "")
        self.checked.setText(release_check.format_age(when_iso))
        if error:
            self._verdict(f"Check failed: {error}", "red")
        elif not latest or not self.current:
            self._verdict("", "fg_dim")
        elif release_check.is_newer(latest, self.current):
            self._verdict("Update available", "accent")
        else:
            self._verdict("Up to date", "green")

    def _verdict(self, text, tone):
        paint_text(self.verdict, tone)
        self.verdict.setText(text)


class RestoreDialog(QDialog):
    """One kind's Restore Defaults: `missing` and `changed`, lists of
    (key, display name), each a checkbox ticked to start with. For
    presets, a changed one may also be kept under a new name.

    Window-modal and not waited on: `apply` does the work, and a check
    drives the boxes and calls it."""

    def __init__(self, tab, kind, mgr, defaults_path, missing, changed):
        super().__init__(tab)
        self.tab, self.kind, self.mgr = tab, kind, mgr
        self.defaults_path = defaults_path
        self.meta = RESTORE_KINDS[kind]
        self.setObjectName(f"restore_{kind}")
        self.setWindowTitle(self.meta["dialog_title"])
        self.setWindowModality(Qt.WindowModal)
        self.missing = {}
        self.changed = {}
        page = spacing.vbox(self, spacing.UNRELATED, spacing.EDGE)
        halves = spacing.hbox(None, spacing.GROUP)
        halves.addWidget(self._half("Restore Missing", missing,
                                    self.missing, False), 1)
        halves.addWidget(self._half("Replace Changed", changed,
                                    self.changed, self.meta["show_rename"]),
                         1)
        page.addLayout(halves, 1)
        buttons = spacing.hbox(None, spacing.SET)
        buttons.addStretch(1)
        restore = QPushButton("Restore", self)
        restore.setObjectName("restore_apply")
        restore.setDefault(True)
        restore.clicked.connect(self.apply)
        cancel = QPushButton("Cancel", self)
        cancel.setObjectName("restore_cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(restore)
        buttons.addWidget(cancel)
        page.addLayout(buttons)
        self.summary = None

    def _half(self, title, rows, into, rename):
        """One side: a header, a checkbox per entry, All and None."""
        panel = Panel(title, self)
        frame = panel.frame
        inner = QWidget()
        grid = spacing.grid(inner, spacing.CONTROL, spacing.ROWS)
        bold = theme.font("body")
        bold.setBold(True)
        grid.addWidget(label("Name", inner, font=bold), 0, 0)
        if rename:
            grid.addWidget(label("Also Rename and Keep Current", inner,
                                 font=bold), 0, 1, 1, 2)
        if not rows:
            grid.addWidget(label("(none missing)" if into is self.missing
                                 else "(no changes)", inner, tone="fg_dim"),
                           1, 0)
        for row, (key, display) in enumerate(rows, start=1):
            box = QCheckBox(display, inner)
            box.setChecked(True)
            grid.addWidget(box, row, 0)
            entry = {"box": box, "display": display}
            if rename:
                self._rename_cells(grid, row, inner, entry)
            into[key] = entry
        grid.setColumnStretch(3 if rename else 1, 1)
        grid.setRowStretch(len(rows) + 1, 1)
        scroll = QScrollArea(frame)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(inner)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        panel.body.addWidget(scroll, 1)
        row, _every, _none = all_none_row(
            frame, lambda: self._tick(into, True),
            lambda: self._tick(into, False))
        panel.body.addLayout(row)
        return panel

    @staticmethod
    def _rename_cells(grid, row, parent, entry):
        """Rename's checkbox, and its field, shown while it is ticked.
        Ticking Rename ticks Replace; unticking Replace unticks Rename.
        The field keeps its place hidden, so nothing moves."""
        rename = QCheckBox(parent)
        field = QLineEdit(parent)
        field.setPlaceholderText(RENAME_PLACEHOLDER)
        policy = field.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        field.setSizePolicy(policy)
        field.setMinimumWidth(QFontMetrics(field.font()).horizontalAdvance(
            RENAME_PLACEHOLDER + "  "))
        field.hide()
        box = entry["box"]

        def renamed(on):
            if on:
                box.setChecked(True)
            field.setVisible(on)

        def replaced(on):
            if not on:
                rename.setChecked(False)

        rename.toggled.connect(renamed)
        box.toggled.connect(replaced)
        grid.addWidget(rename, row, 1)
        grid.addWidget(field, row, 2)
        entry["rename"] = rename
        entry["field"] = field

    @staticmethod
    def _tick(entries, on):
        for entry in entries.values():
            entry["box"].setChecked(on)

    def chosen(self):
        """(restore, replace, renames) as the boxes stand."""
        restore = [k for k, e in self.missing.items() if e["box"].isChecked()]
        replace = [k for k, e in self.changed.items() if e["box"].isChecked()]
        renames = {k: e["field"].text() for k, e in self.changed.items()
                   if e["box"].isChecked() and "rename" in e
                   and e["rename"].isChecked()}
        return restore, replace, renames

    def apply(self):
        """Write what is ticked, say what was done, refresh the tabs
        that show it, and close. Stays open on a refusal."""
        title = self.meta["dialog_title"]
        restore, replace, renames = self.chosen()
        if self.meta["show_rename"]:
            error = view.rename_error(restore, renames,
                                      set(self.mgr.presets.keys()))
            if error:
                self.tab.tell(title, error, QMessageBox.Critical)
                return False
        if not restore and not replace:
            self.tab.tell(title, "No changes selected.")
            return False
        try:
            with open(self.defaults_path, encoding="utf-8") as handle:
                default_raw = json.load(handle)
        except Exception as exc:                         # noqa: BLE001
            self.tab.tell(title, f"Could not read bundled defaults:\n{exc}",
                          QMessageBox.Critical)
            return False
        try:
            self.summary = view.apply_restore(self.kind, self.mgr,
                                              default_raw, restore, replace,
                                              renames)
        except Exception as exc:                         # noqa: BLE001
            self.tab.tell(title, f"Restore failed mid-operation:\n{exc}\n\n"
                          "Your settings file may be partially updated.",
                          QMessageBox.Critical)
            return False
        self.accept()
        self.tab.tell(title, self.summary)
        self.tab.restored(self.kind)
        return True


class SetupTab(QWidget, Asks):
    """The Setup & Settings tab over `core`; `window` the main window,
    None for a tab built alone. See the module docstring."""

    # Setup Status was painted from a probe: for a check waiting on it.
    status_shown = Signal()

    def __init__(self, core, window=None):
        super().__init__()
        self.setObjectName("setup_tab")
        self.core = core
        self.window = window
        self._init_asks(window)
        self.checking = False
        self.removing = False
        self.share_checked = False
        self.dialog = None
        self.archive_current = None
        self.archive_counted = None
        self.archive_counting = None
        self.archive_held = (0, 0)
        self.archive_error = None
        self.answers_ = _Answers(self)
        self.answers_.status.connect(self._apply_status)
        self.answers_.removal.connect(self._removed)
        self.answers_.counted.connect(self._take_count)
        self._build()
        self.refresh_archive_sizes()
        if not self.quiet():
            QTimer.singleShot(PROBE_DELAY_MS, self.check_status)

    # ------------------------------------------------------------ context

    @property
    def settings_manager(self):
        return getattr(self.core, "settings_manager", None)

    def _save(self, key, value):
        sm = self.settings_manager
        if sm is not None:
            sm.set(key, value)

    # ------------------------------------------------------------ layout

    def _build(self):
        page = spacing.vbox(self, spacing.UNRELATED, spacing.EDGE)
        page.addLayout(tab_header(
            "Setup & Settings",
            "Complete these steps before using the capture feature", self))
        grid = spacing.grid(None, spacing.GROUP, spacing.UNRELATED)
        left = spacing.vbox(None, spacing.BLOCK)
        left.addWidget(self._status_panel())
        left.addStretch(1)
        left.addLayout(self._setup_buttons())
        grid.addLayout(left, 0, 0)
        right = spacing.vbox(None, spacing.BLOCK)
        right.addWidget(self._restore_panel())
        right.addStretch(1)
        self.cert_note = label(CERT_NOTE, self, tone="fg_dim", wrap=True)
        self.cert_note.setObjectName("cert_note")
        right.addWidget(self.cert_note)
        grid.addLayout(right, 0, 1)
        grid.addWidget(self._instructions_panel(), 1, 0)
        stack = spacing.vbox(None, spacing.UNRELATED)
        row = spacing.hbox(None, spacing.GROUP)
        self.update_panel = UpdatePanel(self.settings_manager, self)
        row.addWidget(self.update_panel)
        row.addWidget(self._client_panel(), 1)
        row.addWidget(self._share_panel())
        stack.addLayout(row)
        stack.addWidget(self._settings_panel())
        stack.addStretch(1)
        grid.addLayout(stack, 1, 1)
        grid.addWidget(self._links_panel(), 2, 0)
        grid.addWidget(self._app_info_panel(), 2, 1)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(3, 1)
        page.addLayout(grid, 1)

    def _status_panel(self):
        panel = Panel("Setup Status", self, name="setup_status")
        grid = spacing.grid(None, spacing.GROUP, spacing.ROWS)
        self.status_labels = {}
        places = {"python": (0, 0), "mitmproxy": (1, 0), "cert": (2, 0),
                  "admin": (3, 0), "client": (0, 1)}
        for key, text in view.CHECKING:
            made = label(text, panel.frame, tone="fg_dim", font="status")
            made.setObjectName(f"status_{key}")
            self.status_labels[key] = made
            grid.addWidget(made, *places[key])
        grid.setColumnStretch(1, 1)
        panel.body.addLayout(grid)
        return panel

    def _setup_buttons(self):
        row = spacing.hbox(None, spacing.SET)
        for text, slot, name in (
                ("Check Status", self.check_status, "check_status"),
                ("Generate && Install Cert", self.setup_cert, "setup_cert")):
            button = QPushButton(text, self)
            button.setObjectName(name)
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch(1)
        danger = spacing.hbox(None, spacing.CONTROL)
        warning = label(CERT_DANGER, self, tone="red")
        set_tip(warning, CERT_DANGER_TIP)
        danger.addWidget(warning)
        self.delete_cert_button = QPushButton(CERT_DELETE, self)
        self.delete_cert_button.setObjectName("delete_cert")
        self.delete_cert_button.clicked.connect(self.delete_cert)
        danger.addWidget(self.delete_cert_button)
        row.addLayout(danger)
        return row

    def _instructions_panel(self):
        """Setup Instructions: the left column is as wide as these
        read unwrapped, and the text never scrolls."""
        panel = Panel("Setup Instructions", self, name="setup_instructions")
        spacing.set_margins(panel.body, spacing.NONE)
        text = TipText(panel.frame, wrap=False, inset=INSTRUCTIONS_INSET)
        text.setObjectName("instructions")
        text.setFont(theme.font("prose"))
        text.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        text.show_text(INSTRUCTIONS)
        document = text.document()
        document.setDefaultFont(text.font())
        width = int(document.idealWidth()) + 1
        document.setTextWidth(width)
        text.setFixedWidth(width + 2 * text.frameWidth())
        text.setMinimumHeight(int(document.size().height()) + 1
                              + 2 * text.frameWidth())
        text.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.instructions = text
        panel.body.addWidget(text, 1)
        return panel

    def _restore_panel(self):
        panel = Panel("Restore Defaults", self, name="restore_defaults")
        frame = panel.frame
        halves = spacing.hbox(None, spacing.GROUP)
        rows = spacing.grid(None, spacing.CONTROL, spacing.ROWS)
        self.restore_buttons = {}
        for index, (text, explanation, kind) in enumerate(RESTORE_ROWS):
            button = QPushButton(text, frame)
            button.setObjectName(f"restore_{kind}_button")
            button.clicked.connect(lambda _c=False, k=kind:
                                   self.open_restore(k))
            self.restore_buttons[kind] = button
            rows.addWidget(button, index, 0)
            rows.addWidget(label(explanation, frame, tone="fg_dim"),
                           index, 1)
        halves.addLayout(rows)
        second = spacing.vbox(None, spacing.BLOCK)
        size = QPushButton("Window Size", frame)
        size.setObjectName("window_size")
        size.clicked.connect(self.restore_window_size)
        second.addWidget(size, 0, Qt.AlignLeft)
        second.addStretch(1)
        sm = self.settings_manager
        self.follow = QCheckBox(FOLLOW_TEXT, frame)
        self.follow.setObjectName(FOLLOW_KEY)
        set_tip(self.follow, FOLLOW_TIP)
        self.follow.setChecked(bool(sm.get(FOLLOW_KEY, True))
                               if sm is not None else True)
        self.follow.toggled.connect(lambda on: self._save(FOLLOW_KEY,
                                                          bool(on)))
        second.addWidget(self.follow)
        halves.addLayout(second)
        halves.addStretch(1)
        panel.body.addLayout(halves)
        return panel

    def _client_panel(self):
        panel = Panel("Client Status", self, name="client_status")
        frame = panel.frame
        row = spacing.hbox(None, spacing.CONTROL)
        row.addWidget(label("Client Path:", frame), 0, Qt.AlignTop)
        self.client_path = PathLabel(frame)
        self.client_path.setObjectName("client_path")
        row.addWidget(self.client_path, 1)
        panel.body.addLayout(row)
        panel.body.addStretch(1)
        browse = QPushButton(CLIENT_BUTTON, frame)
        browse.setObjectName("browse_client")
        browse.clicked.connect(self.browse_client)
        panel.body.addWidget(browse, 0, Qt.AlignLeft)
        return panel

    def _share_panel(self):
        panel = Panel("Share Game Data", self, name="share_game_data")
        frame = panel.frame
        row = spacing.hbox(None, spacing.CONTROL)
        export = QPushButton("Export Facts", frame)
        export.setObjectName("export_facts")
        export.clicked.connect(self.export_facts)
        row.addWidget(export)
        self.share_status = label("", frame)
        self.share_status.setObjectName("share_status")
        self.share_status.setSizePolicy(QSizePolicy.Ignored,
                                        QSizePolicy.Preferred)
        row.addWidget(self.share_status, 1)
        panel.body.addLayout(row)
        panel.body.addWidget(label(SHARE_NOTE, frame, tone="fg_dim",
                                   wrap=True))
        panel.body.addStretch(1)
        panel.setFixedWidth(SHARE_PANEL_WIDTH)
        return panel

    def _settings_panel(self):
        panel = Panel("Settings", self, name="settings")
        frame = panel.frame
        sm = self.settings_manager
        columns = spacing.hbox(None, spacing.GROUP)
        left = spacing.vbox(None, spacing.BLOCK)
        self.scale_box = self._choice(
            left, frame, "UI scale:", "ui_scale",
            scale_choices.SCALE_CHOICES,
            sm.get("ui_scale", scale_choices.DEFAULT_SCALE)
            if sm is not None else scale_choices.DEFAULT_SCALE,
            lambda word: self._save("ui_scale", word))
        left.addWidget(label(SCALE_NOTE, frame, tone="fg_dim"))
        spacing.add_gap(left, spacing.UNRELATED)
        self.workers_box = self._choice(
            left, frame, "Optimizer cores:", "optimizer_workers",
            view.workers_choices(os.cpu_count()),
            view.workers_word(sm.get("optimizer_workers", 0)
                              if sm is not None else 0),
            self._save_workers, tone="red")
        left.addWidget(label(WORKERS_WARNING, frame, tone="red"))
        columns.addLayout(left)
        right = spacing.vbox(None, spacing.BLOCK)
        config = getattr(self.core, "config", None)
        self.archive_box = self._choice(
            right, frame, "Compression:", "capture_archive",
            list(ARCHIVE_WORDS.values()),
            view.archive_word(getattr(config, "capture_archive",
                                      "balanced")),
            self._save_archive)
        right.addWidget(label(ARCHIVE_NOTE, frame, tone="fg_dim"))
        spacing.add_gap(right, spacing.UNRELATED)
        sizes = spacing.hbox(None, spacing.GROUP)
        self.archive_size = label("", frame)
        self.archive_size.setObjectName("archive_size")
        self.loose_size = label("", frame)
        self.loose_size.setObjectName("loose_size")
        sizes.addWidget(self.archive_size)
        sizes.addWidget(self.loose_size)
        sizes.addStretch(1)
        right.addLayout(sizes)
        right.addStretch(1)
        self.delete_archive_button = QPushButton("Delete Archive", frame)
        self.delete_archive_button.setObjectName("delete_archive")
        self.delete_archive_button.clicked.connect(self.delete_archive)
        right.addWidget(self.delete_archive_button, 0, Qt.AlignRight)
        columns.addLayout(right)
        columns.addStretch(1)
        panel.body.addLayout(columns)
        return panel

    @staticmethod
    def _choice(column, frame, caption, name, words, current, on_pick,
                tone=None):
        """A caption and its dropdown, in a row of `column`."""
        row = spacing.hbox(None, spacing.CONTROL)
        row.addWidget(label(caption, frame, tone=tone))
        box = QComboBox(frame)
        box.setObjectName(name)
        box.addItems(list(words))
        index = box.findText(str(current))
        box.setCurrentIndex(max(0, index))
        box.currentTextChanged.connect(on_pick)
        row.addWidget(box)
        row.addStretch(1)
        column.addLayout(row)
        return box

    def _links_panel(self):
        panel = Panel("Links", self, name="links")
        frame = panel.frame
        self.link_buttons = []
        for text, url in LINKS:
            panel.body.addWidget(self._link_button(text, url, frame))
        row = spacing.hbox(None, spacing.SET)
        donate = self._link_button("Donate through GitHub", SPONSORS_URL,
                                   frame)
        self.kofi = self._kofi_badge(frame, donate.sizeHint().height())
        if self.kofi is not None:
            row.addWidget(self.kofi)
        row.addWidget(donate, 1)
        panel.body.addLayout(row)
        panel.body.addStretch(1)
        return panel

    def _link_button(self, text, url, parent):
        # A link reads as one, as the Tk tab's: its words from the left,
        # the hand over it, and no tip, which would underline it and
        # put the tip's pointer in the hand's place.
        button = QPushButton(text, parent)
        button.setObjectName("link")
        paint_text(button, "accent")
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(lambda _c=False, u=url: webbrowser.open(u))
        self.link_buttons.append(button)
        return button

    @staticmethod
    def _kofi_badge(parent, height):
        """The Ko-fi badge at `height`, its shape kept; None where the
        picture cannot be read."""
        picture = QPixmap(str(IMAGES_DIR / KOFI_BADGE))
        if picture.isNull():
            return None
        ratio = parent.devicePixelRatioF() or 1.0
        picture = picture.scaledToHeight(round(height * ratio),
                                         Qt.SmoothTransformation)
        picture.setDevicePixelRatio(ratio)
        badge = ClickLabel(parent)
        badge.setObjectName("kofi")
        badge.setPixmap(picture)
        badge.setCursor(Qt.PointingHandCursor)
        set_tip(badge, KOFI_URL)
        badge.clicked.connect(lambda: webbrowser.open(KOFI_URL))
        return badge

    def _app_info_panel(self):
        """What this build is, centred both ways in a panel as tall as
        Links."""
        panel = Panel("Application Information", self, name="app_info")
        frame = panel.frame
        panel.body.addStretch(1)
        version = release_check.current_version() or "Version Unknown"
        for text, font in ((APP_NAME, "heading"), (version, "heading"),
                           (APP_BLURB, None)):
            made = label(text, frame, font=font)
            made.setAlignment(Qt.AlignHCenter)
            panel.body.addWidget(made)
        panel.body.addStretch(1)
        return panel

    def showEvent(self, event):
        super().showEvent(event)
        if not self.share_checked:
            self.share_checked = True
            self.check_share()
        self.refresh_archive_sizes()

    # ------------------------------------------------------------ status

    def check_status(self):
        """Probe what a capture needs, on a worker; Setup Status says
        what it found. `views.setup.prerequisites` shells out and can
        block, which is why it never runs here."""
        if self.checking:
            return
        self.checking = True
        for key, text in view.CHECKING:
            paint_text(self.status_labels[key], "fg_dim")
            self.status_labels[key].setText(text)
        sm = self.settings_manager
        answers = self.answers_

        def work():
            try:
                found = view.prerequisites(sm)
            except Exception:                            # noqa: BLE001
                found = {}
            answers.status.emit(found)

        threading.Thread(target=work, daemon=True,
                         name="setup probe").start()

    def _apply_status(self, status):
        self.checking = False
        for key, _checking in view.CHECKING:
            text, tone = status.get(key, view.UNKNOWN)
            paint_text(self.status_labels[key], tone)
            self.status_labels[key].setText(text)
        self.client_path.show_path(status.get("client_path"))
        self.status_shown.emit()

    # ------------------------------------------------------------ certificate

    def setup_cert(self):
        from capture import open_certificate, setup_certificate
        try:
            cert_path = setup_certificate()
        except Exception as exc:                         # noqa: BLE001
            self.tell("Error", f"Failed to generate certificate: {exc}",
                      QMessageBox.Critical)
            return
        self.tell("Certificate Generated",
                  f"Certificate generated at:\n{cert_path}\n\n"
                  "Opening certificate installer...")
        try:
            open_certificate(cert_path)
        except Exception as exc:                         # noqa: BLE001
            self.tell("Error", f"Failed to open the certificate: {exc}",
                      QMessageBox.Critical)
        self.check_status()

    def delete_cert(self, remove=None):
        """Take the certificate out of Windows' trust and delete its
        files, once asked; refused while capturing, since the game
        connects through it. On a worker: Current User's store waits on
        Windows' own prompt. `remove` replaces the removal (a check's)."""
        if self.removing:
            return
        manager = getattr(self.window, "capture_manager", None)
        if manager is not None and manager.is_capturing():
            self.tell(CERT_DELETE, "Stop the capture first: the game "
                      "connects through the certificate while it runs.",
                      QMessageBox.Warning)
            return
        if not self.ask(CERT_DELETE, CERT_QUESTION):
            return
        if remove is None:
            from capture import remove_certificate as remove
        self.removing = True
        answers = self.answers_

        def work():
            from capture.setup import CertificateRemoval
            try:
                done = remove()
            except Exception as exc:                     # noqa: BLE001
                done = CertificateRemoval([], [], [("certutil", str(exc))])
            answers.removal.emit(done)

        threading.Thread(target=work, daemon=True,
                         name="certificate removal").start()

    def _removed(self, done):
        self.removing = False
        report, failed = view.removal_report(done)
        self.tell(CERT_DELETE, report,
                  QMessageBox.Warning if failed else QMessageBox.Information)
        self.check_status()

    # ------------------------------------------------------------ restore

    def _manager_for(self, kind):
        return getattr(self.core, {
            "presets": "preset_manager",
            "character_preset": "character_preset_manager",
            "optimizer_settings": "optimizer_settings_manager"}[kind], None)

    def open_restore(self, kind):
        """Restore Defaults for `kind`: the dialog, or what stands in
        its way. Returns the dialog, or None."""
        meta = RESTORE_KINDS[kind]
        title = meta["dialog_title"]
        mgr = self._manager_for(kind)
        if mgr is None:
            self.tell(title, "The required manager isn't available. "
                      "Restart the program and try again.",
                      QMessageBox.Warning)
            return None
        if hasattr(mgr, "is_corrupted") and mgr.is_corrupted():
            self.tell(title, "This settings file could not be read when the "
                      "program started, so nothing can be restored into "
                      "it. Restart the program once it can be read.",
                      QMessageBox.Warning)
            return None
        folder = getattr(self.core, "defaults_dir", None)
        path = Path(folder) / meta["filename"] if folder else None
        if path is None or not path.exists():
            self.tell(title, "No bundled defaults available for this kind.")
            return None
        missing, changed = view.diffs(kind, mgr, path)
        if not missing and not changed:
            self.tell(title, "Nothing to restore -- your settings match the "
                      "bundled defaults (no missing entries, no value "
                      "changes).")
            return None
        self.dialog = RestoreDialog(self, kind, mgr, path, missing, changed)
        if not self.quiet():
            self.dialog.open()
        return self.dialog

    def restored(self, kind):
        """Redraw what shows the file a restore wrote."""
        window = self.window
        if window is None:
            return
        if kind in ("presets", "character_preset"):
            window.presets_changed.emit()
        elif kind == "optimizer_settings":
            optimizer = window.tab("optimizer")
            if optimizer is not None:
                optimizer.refresh_after_load()

    def restore_window_size(self):
        """The window back to a fresh launch's size, where it stands."""
        if self.window is not None:
            self.window.resize(self.window.default_size())

    # ------------------------------------------------------------ client

    def browse_client(self, folder=None):
        """Ask where the game is installed, keep it in `game_client_dir`
        and read the client from there. `folder` answers the question
        (a check's)."""
        import game_client
        if folder is None:
            start = self.client_path.path or str(
                game_client.DEFAULT_INSTALL.parent)
            folder = QFileDialog.getExistingDirectory(
                self, "Where is Chaos Zero Nightmare installed?", start)
        if not folder:
            return
        install = game_client.install_at(folder)
        if install is None:
            self.tell("Game client not found",
                      f"There is no Chaos Zero Nightmare client in "
                      f"{folder}.\n\nPick the folder the game is installed "
                      "in: the one holding its \"bin\" folder.",
                      QMessageBox.Warning)
            return
        self._save("game_client_dir", str(install))
        if self.window is not None:
            self.window.reread_client()
        self.check_status()

    # ------------------------------------------------------------ share

    def facts_to_share(self):
        """(facts the captures hold that the program does not ship,
        the snapshot they came from or None)."""
        folder = getattr(self.core, "data_dir", None)
        if folder is None:
            return shared_facts.empty(), None
        optimizer = getattr(self.core, "optimizer", None)
        raw = getattr(optimizer, "raw_data", None) or None
        mine = shared_facts.collect_from(folder, raw=raw)
        return shared_facts.missing(mine, self.core.shared_facts), raw

    def check_share(self):
        try:
            facts, _raw = self.facts_to_share()
        except Exception as exc:                         # noqa: BLE001
            text, tone = view.share_unreadable(exc)
        else:
            text, tone = view.share_status(
                sum(shared_facts.tally(facts).values()))
        paint_text(self.share_status, tone)
        self.share_status.setText(text)
        set_tip(self.share_status, text)

    def export_facts(self, path=None):
        """Save what the program does not have yet, and offer to open a
        new GitHub issue to attach it to. `path` answers where (a
        check's)."""
        self.check_share()
        facts, raw = self.facts_to_share()
        if not any(shared_facts.tally(facts).values()):
            self.tell("Export Facts", "Nothing to export: the program "
                      "already has every fact your captures hold.")
            return None
        today = date.today().isoformat()
        if path is None:
            path, _filter = QFileDialog.getSaveFileName(
                self, "Export Facts", f"shared_facts_{today}.json",
                "JSON (*.json)")
        if not path:
            return None
        try:
            shared_facts.write(path, shared_facts.document(
                facts, app_version=release_check.current_version(),
                region=(raw or {}).get("detected_region"), exported=today))
        except OSError as exc:
            self.tell("Export Facts", f"The file could not be saved: {exc}",
                      QMessageBox.Critical)
            return None
        if self.ask("Export Facts", "Saved %s: %s.\n\nOpen a new issue on "
                    "GitHub to attach it to?" % (
                        Path(path).name, shared_facts.describe(
                            shared_facts.tally(facts)))):
            webbrowser.open(SHARE_ISSUE_URL)
        return path

    # ------------------------------------------------------------ settings

    def _save_workers(self, word):
        value = view.workers_setting(word)
        if value is not None:
            self._save("optimizer_workers", value)

    def _save_archive(self, word):
        """Kept for the next launch: compaction runs once, at startup,
        off the window's thread, and a dropdown that started a pass of
        up to half a minute would not look like it did."""
        key = view.archive_setting(word)
        config = getattr(self.core, "config", None)
        if key is not None and config is not None:
            config.capture_archive = key

    def _archive_folder(self):
        manager = getattr(self.window, "capture_manager", None)
        return getattr(manager, "output_folder", None)

    @staticmethod
    def _archive_key(book):
        """(size, modification time) of the archive, or None where there
        is none: a rebuild or a delete changes it, nothing else does."""
        try:
            stat = book.stat() if book else None
        except OSError:
            return None
        return (stat.st_size, stat.st_mtime_ns) if stat else None

    def refresh_archive_sizes(self):
        """The archive's size and the loose captures' beside it, which
        excludes the archive, so the two add up."""
        from capture import archive
        folder = self._archive_folder()
        book = folder / archive.ARCHIVE_NAME if folder else None
        key = self._archive_key(book)
        packed = key[0] if key else 0
        loose = 0
        if folder and folder.is_dir():
            for path in folder.iterdir():
                if path.is_file() and path != book:
                    try:
                        loose += path.stat().st_size
                    except OSError:
                        pass
        packed_text, loose_text = view.archive_sizes(packed, loose)
        self.archive_size.setText(packed_text)
        self.loose_size.setText(loose_text)
        self.delete_archive_button.setEnabled(bool(packed))
        self.archive_current = key if packed else None
        if packed:
            self._count_archive(folder, key)
        self._archive_tip()

    def _count_archive(self, folder, key):
        """Count what the archive holds, on a worker, once per file:
        listing a `.tar.xz` decompresses all of it."""
        if key in (self.archive_counted, self.archive_counting):
            return
        from capture import archive
        self.archive_counting = key
        answers = self.answers_

        def work():
            box = {"key": key}
            try:
                held = archive.contents(folder)
                box["held"] = (len(held), sum(s for _n, s in held))
            except Exception as exc:                     # noqa: BLE001
                box["error"] = exc
            answers.counted.emit(box)

        threading.Thread(target=work, daemon=True,
                         name="archive count").start()

    def _take_count(self, box):
        """A finished count, kept only for the archive still on disk."""
        key = box["key"]
        if self.archive_counting == key:
            self.archive_counting = None
        if key != self.archive_current:
            return
        self.archive_held = box.get("held", (0, 0))
        self.archive_error = box.get("error")
        self.archive_counted = key
        self._archive_tip()

    def _archive_tip(self):
        set_tip(self.archive_size, view.archive_tip(
            self.archive_current, self.archive_counted, self.archive_error,
            self.archive_held))

    def delete_archive(self):
        """Delete the archive to the Recycle Bin, once asked. The one
        irreversible action here: everything else the archiver deletes
        has a verified copy, and this is the copy."""
        from capture import archive
        from recycle import recycle
        folder = self._archive_folder()
        book = folder / archive.ARCHIVE_NAME if folder else None
        if not book or not book.exists():
            return False
        if self.archive_counted == self._archive_key(book):
            count, inside = self.archive_held
        else:
            try:
                held = archive.contents(folder)
            except Exception:                            # noqa: BLE001
                held = []
            count, inside = len(held), sum(s for _n, s in held)
        if not self.ask("Delete Archive", view.delete_archive_prompt(
                count, inside, book.stat().st_size)):
            return False
        if not recycle(book):
            self.tell("Delete Archive", f"{archive.ARCHIVE_NAME} could not "
                      "be deleted. It may be open in another program.",
                      QMessageBox.Critical)
            return False
        self.refresh_archive_sizes()
        return True

