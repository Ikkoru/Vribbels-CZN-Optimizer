"""Mockup mode: a tab, or the whole window, on canned data with no
logic behind it, so a layout can be looked at and judged before it is
wired.

    python czn_optimizer_qt.py --mockup <name> [--shot FILE] [--level SET=6]

`<name>` is one of `MOCKUPS`: `levels` (every spacing level, side by
side, for setting their numbers), `shell` (the main window, every tab a
placeholder), or a tab's key (`shell.TABS`), which shows that tab as it
stands. `--shot` renders it offscreen to a PNG instead of showing it,
so a session can look at what it built. `--level` tries a number on a
level for this run (`spacing.override`).

A mockup reads no settings and no snapshot, takes no lock and asks for
nothing: it can run beside the program.
"""

from types import SimpleNamespace

from PySide6.QtWidgets import (QCheckBox, QFrame, QLabel, QLineEdit,
                               QListWidget, QPushButton, QSpinBox, QWidget)

from views import shell

from . import spacing, theme


def _caption(level, words, parent, *more):
    """`LEVEL -- words: Npx`, then each of `more` (level, words) the
    same way, joined by "; "."""
    parts = [(level, words), *more]
    label = QLabel("; ".join(f"{lv.name} -- {w}: {lv.px}px"
                             for lv, w in parts), parent)
    label.setFont(theme.font("body"))
    return label


class LevelsPanel(QWidget):
    """Every level, each in the kind of place it is meant for. The
    throwaway panel the spacing audit is proven on, and what the
    maintainer sets the numbers by (gate G2)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("levels")
        outer = spacing.vbox(self, spacing.UNRELATED, spacing.EDGE)

        heading = QLabel("Spacing levels", self)
        heading.setFont(theme.font("heading"))
        outer.addWidget(heading)

        # Within one control: a label and its field.
        block = spacing.vbox(None, spacing.ROWS)
        block.addWidget(_caption(spacing.CONTROL,
                                 "a label and the field it names", self))
        row = spacing.hbox(None, spacing.CONTROL)
        row.addWidget(QLabel("Optimize for LVL", self))
        level = QSpinBox(self)
        level.setRange(1, 60)
        level.setValue(60)
        row.addWidget(level)
        row.addStretch(1)
        block.addLayout(row)
        outer.addLayout(block)

        # Items of one set, side by side: buttons, then checkboxes.
        block = spacing.vbox(None, spacing.ROWS)
        block.addWidget(_caption(spacing.SET, "items of one set across",
                                 self))
        for kind, texts in ((QPushButton, ("Optimize", "Cancel", "Compare")),
                            (QCheckBox, ("Slot IV", "Slot V", "Slot VI"))):
            row = spacing.hbox(None, spacing.SET)
            for text in texts:
                row.addWidget(kind(text, self))
            row.addStretch(1)
            block.addLayout(row)
        outer.addLayout(block)

        # Groups in one panel, side by side.
        block = spacing.vbox(None, spacing.ROWS)
        block.addWidget(_caption(spacing.GROUP, "groups side by side", self))
        row = spacing.hbox(None, spacing.GROUP)
        for names in (("ATK", "DEF", "HP"), ("CRate", "CDmg")):
            group = spacing.hbox(None, spacing.SET)
            for name in names:
                group.addWidget(QCheckBox(name, self))
            row.addLayout(group)
        row.addStretch(1)
        block.addLayout(row)
        outer.addLayout(block)

        outer.addLayout(_rows_panel(self))

        # A grid: label-field pairs.
        block = spacing.vbox(None, spacing.ROWS)
        block.addWidget(_caption(spacing.CONTROL, "a grid's columns", self,
                                 (spacing.ROWS, "its rows")))
        table = spacing.grid(None, spacing.CONTROL, spacing.ROWS)
        for r, (name, value) in enumerate((("Extra share", "20"),
                                           ("Agony share", "0"))):
            table.addWidget(QLabel(name, self), r, 0)
            field = QLineEdit(value, self)
            field.setMaximumWidth(60)
            table.addWidget(field, r, 1)
        table.setColumnStretch(2, 1)
        block.addLayout(table)
        outer.addLayout(block)

        # A list and the note under it.
        block = spacing.vbox(None, spacing.BLOCK)
        listed = QListWidget(self)
        listed.addItems(["Rei", "Nine", "Narja", "Haru"])
        listed.setMaximumHeight(90)
        block.addWidget(listed)
        note = QLabel(f"{spacing.BLOCK.name} -- a block to its note: "
                      f"{spacing.BLOCK.px}px", self)
        note.setEnabled(False)
        block.addWidget(note)
        outer.addLayout(block)
        outer.addStretch(1)


def _rows_panel(parent):
    """Rows of a set, a block to its buttons, inside a panel's edge: the
    layout, captioned, for `LevelsPanel`."""
    block = spacing.vbox(None, spacing.ROWS)
    block.addWidget(_caption(
        spacing.ROWS, "rows of a set", parent,
        (spacing.BLOCK, "to the block's buttons"),
        (spacing.EDGE, "inside the panel")))
    panel = QFrame(parent)
    panel.setObjectName("panel")
    panel.setFrameShape(QFrame.StyledPanel)
    # The rows in a column of their own, so BLOCK can be any number,
    # closer than ROWS included: `add_gap` cannot undercut a box's own
    # spacing, and raises where asked to.
    inner = spacing.vbox(panel, spacing.NONE, spacing.EDGE)
    rows = spacing.vbox(None, spacing.ROWS)
    for text in ("Force HP on Slot IV", "Force HP on Slot V",
                 "Force Ego on Slot VI"):
        rows.addWidget(QCheckBox(text, panel))
    inner.addLayout(rows)
    spacing.add_gap(inner, spacing.BLOCK)
    buttons = spacing.hbox(None, spacing.SET)
    buttons.addWidget(QPushButton("All", panel))
    buttons.addWidget(QPushButton("None", panel))
    buttons.addStretch(1)
    inner.addLayout(buttons)
    block.addWidget(panel)
    return block


class _Settings(dict):
    """A settings manager that remembers nothing past the mockup."""

    def get(self, key, default=None):
        return super().get(key, default)

    def set(self, key, value):
        self[key] = value


def canned_core():
    """What a window needs from an `AppCore` to be built and shown, and
    nothing more: no data, no files."""
    settings = _Settings(first_launch_done=True)
    return SimpleNamespace(settings_manager=settings, optimizer=None)


def _shell():
    from .main_window import MainWindow
    window = MainWindow(canned_core(), quiet=True)
    return window


def _tab(key):
    def build():
        from .main_window import PLACEHOLDERS
        page = PLACEHOLDERS[key](None)
        page.resize(shell.WINDOW_W, shell.WINDOW_H)
        return page
    return build


MOCKUPS = {"levels": LevelsPanel, "shell": _shell}
MOCKUPS.update({key: _tab(key) for key, _title in shell.TABS})


def build(name):
    """The mockup `name`'s top widget, not shown yet."""
    return MOCKUPS[name]()


def shoot(widget, path):
    """`widget` laid out and rendered to the PNG at `path`. Returns
    whether it was written."""
    from PySide6.QtWidgets import QApplication
    widget.show()
    QApplication.processEvents()
    return widget.grab().save(str(path), "PNG")
