"""The shell's dialogs: a warning, the update notice, the settings
notice. Each opens WINDOW-modal and returns at once (`QDialog.open`),
so a check reading one is not stopped by it, and the window keeps
painting behind it. They take the application's palette: dark, frame
included (`theme.apply`).

The words are toolkit-free: `release_check` for the update notice,
`views.defaults_notice` for the settings notice.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QMessageBox, QPlainTextEdit,
                               QPushButton)

import release_check
from views import defaults_notice

from . import spacing, theme


def message(parent, title, text, icon=QMessageBox.Warning):
    """A message box over `parent`, open, not waited on."""
    box = QMessageBox(icon, title, text, QMessageBox.Ok, parent)
    box.setAttribute(Qt.WA_DeleteOnClose)
    box.setTextInteractionFlags(Qt.TextSelectableByMouse)
    box.open()
    return box


def update_notice(parent, latest, current, *, on_open, on_ignore):
    """The update notice for a release `latest` over this `current`:
    open the releases page, ignore it this time, or ignore it until the
    program is updated. `on_open` and `on_ignore` (Ignore Until Updated)
    run as it closes; Ignore This Time, Escape and the close box only
    close it."""
    box = QMessageBox(QMessageBox.Information, release_check.NOTICE_TITLE,
                      release_check.notice_text(latest, current),
                      QMessageBox.NoButton, parent)
    box.setAttribute(Qt.WA_DeleteOnClose)
    opener = box.addButton(release_check.OPEN_TEXT, QMessageBox.AcceptRole)
    later = box.addButton(release_check.LATER_TEXT, QMessageBox.RejectRole)
    ignore = box.addButton(release_check.IGNORE_TEXT,
                           QMessageBox.DestructiveRole)
    box.setDefaultButton(opener)
    box.setEscapeButton(later)

    def chosen(button):
        if button is opener:
            on_open()
        elif button is ignore:
            on_ignore()

    box.buttonClicked.connect(chosen)
    box.open()
    return box


class DefaultsNotice(QDialog):
    """What the startup sync changed in the user's settings, with Undo
    where a backup was made and something updated, and a button to open
    the backup."""

    # The text's size: characters across, and the most lines it shows
    # before it scrolls.
    WIDTH = 80
    MAX_LINES = 18

    def __init__(self, parent, report, *, on_undo, on_open):
        super().__init__(parent)
        self.setWindowTitle(defaults_notice.TITLE)
        self.setAttribute(Qt.WA_DeleteOnClose)
        text = defaults_notice.notice_text(report)
        body = QPlainTextEdit(self)
        body.setReadOnly(True)
        body.setFont(theme.font("prose"))
        body.setPlainText(text)
        metrics = body.fontMetrics()
        body.setMinimumWidth(metrics.horizontalAdvance("0") * self.WIDTH)
        lines = min(self.MAX_LINES, max(4, text.count("\n") + 2))
        body.setMinimumHeight(metrics.lineSpacing() * lines)
        self.body = body

        outer = spacing.vbox(self, spacing.BLOCK, spacing.EDGE)
        outer.addWidget(body)
        buttons = spacing.hbox(None, spacing.SET)
        buttons.addStretch(1)
        self.buttons = {}
        if report.backup is not None:
            if report.updated:
                undo = QPushButton("Undo", self)

                def undone():
                    self.close()
                    on_undo()

                undo.clicked.connect(undone)
                buttons.addWidget(undo)
                self.buttons["Undo"] = undo
            opener = QPushButton("Open Backup Folder", self)
            opener.clicked.connect(on_open)
            buttons.addWidget(opener)
            self.buttons["Open Backup Folder"] = opener
        ok = QPushButton("OK", self)
        ok.setDefault(True)
        ok.clicked.connect(self.close)
        buttons.addWidget(ok)
        self.buttons["OK"] = ok
        outer.addLayout(buttons)


def defaults_notice_dialog(parent, report, *, on_undo, on_open):
    """The settings notice for `report`, open, not waited on."""
    dialog = DefaultsNotice(parent, report, on_undo=on_undo, on_open=on_open)
    dialog.open()
    return dialog

