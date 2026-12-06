"""The Qt shell's layouts make the distances they name, at every scale.

`ui_qt/spacing_audit.py` walks a laid-out window and holds each gap to
the level its layout names (`ui_qt/spacing.py`). This runs it, offscreen,
on the spacing-levels mockup and on the shell with every tab built, at
each UI scale -- one process per scale, since Qt reads the scale once.
A clean run says the window is laid out the way its code says; a level
off by a pixel at one scale only would show here and nowhere else.

The audit is proven on panels built wrong on purpose, each of which
must draw its own finding: a box with no stretch whose slack spreads
between its items, a layout made without the helpers, a spacer no
level names, a margin set by hand. An audit that stopped reading one
kind of gap would pass everything; these say it still reads each.
"""

from ._qt_harness import in_qt, pump, require_qt

NAME = "the Qt shell's spacing audit"

SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)


def _clean():
    """The audit's findings on the mockups this scale draws."""
    from ui_qt import mockups, spacing_audit
    out = []
    for name in ("levels", "shell"):
        widget = mockups.build(name)
        widget.show()
        pump()
        if name == "shell":
            for key in widget.slots:
                widget.build_tab(key)
            pump()
        out.extend(f"{name}: {finding}"
                   for finding in spacing_audit.audit(widget))
        widget.close()
    # A gap in a layout with spacing of its own, which the box puts on
    # both sides of the gap's spacer.
    panel = _spaced_gap()
    panel.show()
    pump()
    out.extend(f"a gap among ROWS: {finding}"
               for finding in spacing_audit.audit(panel))
    panel.close()
    return out


def _spaced_gap():
    from PySide6.QtWidgets import QLabel, QWidget
    from ui_qt import spacing
    panel = QWidget()
    panel.setObjectName("spaced_gap")
    column = spacing.vbox(panel, spacing.ROWS)
    column.addWidget(QLabel("one group", panel))
    spacing.add_gap(column, spacing.UNRELATED)
    column.addWidget(QLabel("the next", panel))
    column.addStretch(1)
    panel.resize(200, 120)
    return panel


def _bad_panels():
    """Each wrong panel's findings, by panel."""
    from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton,
                                   QSizePolicy, QSpacerItem, QWidget)
    from ui_qt import spacing, spacing_audit

    found = {}

    def audit(name, widget, size):
        widget.resize(*size)
        widget.show()
        pump()
        found[name] = [str(f) for f in spacing_audit.audit(widget)]
        widget.close()

    # A row with room to spare and no stretch: its slack spreads.
    spread = QWidget()
    row = spacing.hbox(spread, spacing.SET)
    for text in ("One", "Two"):
        button = QPushButton(text, spread)
        button.setMaximumWidth(60)
        row.addWidget(button)
    audit("spread", spread, (600, 40))

    # A layout made by hand.
    hand = QWidget()
    QHBoxLayout(hand).addWidget(QLabel("by hand", hand))
    audit("by hand", hand, (200, 40))

    # A spacer no level names.
    unnamed = QWidget()
    column = spacing.vbox(unnamed, spacing.NONE)
    column.addWidget(QLabel("above", unnamed))
    column.addItem(QSpacerItem(0, 7))   # qt-spacing: exception -- a wrong panel the audit must report
    column.addWidget(QLabel("below", unnamed))
    column.addStretch(1)
    audit("unnamed spacer", unnamed, (200, 120))

    # Margins set by hand under a layout that names others.
    margins = QWidget()
    column = spacing.vbox(margins, spacing.ROWS, spacing.EDGE)
    column.addWidget(QLabel("inside", margins))
    column.addStretch(1)
    column.setContentsMargins(9, 9, 9, 9)  # qt-spacing: exception -- a wrong panel the audit must report
    audit("margin", margins, (200, 120))

    # A gap's level, made one pixel short.
    gap = QWidget()
    column = spacing.vbox(gap, spacing.NONE)
    column.addWidget(QLabel("block", gap))
    spacer = spacing.add_gap(column, spacing.BLOCK)
    # qt-spacing: exception -- a wrong panel the audit must report
    spacer.changeSize(0, spacing.BLOCK.px - 1, QSizePolicy.Minimum,
                      QSizePolicy.Fixed)
    column.addWidget(QLabel("its note", gap))
    column.addStretch(1)
    audit("gap", gap, (200, 120))
    return found


# What each wrong panel's findings must say.
WANTED = {
    "spread": "give the box a stretch",
    "by hand": "made without ui_qt.spacing's helpers",
    "unnamed spacer": "a spacer no level names",
    "margin": "leading margin is 9px, EDGE wants",
    "gap": "BLOCK wants",
}


def run():
    require_qt()
    failures = []
    for scale in SCALES:
        failures.extend(f"at {scale:g}x: {finding}"
                        for finding in in_qt(
                            "checks.check_qt_spacing_audit:_clean",
                            scale=scale))
    found = in_qt("checks.check_qt_spacing_audit:_bad_panels")
    for name, says in WANTED.items():
        if not any(says in f for f in found.get(name, [])):
            failures.append(
                f"the audit did not report the wrong panel {name!r} "
                f"(wanted a finding saying {says!r}; it found "
                f"{found.get(name)}): it has stopped reading that kind "
                f"of gap, and a window with one passes")
    return failures


def _placeholder_by_hand():
    """The placeholder page's margins set by hand over the level its
    layout names. A function, not a text fault: `Placeholder.__init__`
    calls `super()`, which a definition compiled outside its class
    cannot."""
    from ui_qt import main_window

    class ByHand(main_window.Placeholder):
        def __init__(self, key, parent=None):
            super().__init__(key, parent)
            self.layout().setContentsMargins(12, 12, 12, 12)  # qt-spacing: exception -- the fault

    main_window.Placeholder = ByHand


FAULTS = [
    ("a layout's spacing off its level",
     "ui_qt.spacing:set_spacing",
     "layout.setSpacing(level.px)",
     "layout.setSpacing(level.px + 1)",
     "its spacing is"),
    ("a gap's spacer ignoring the layout's spacing",
     "ui_qt.spacing:add_gap",
     "extra = level.px - max(layout.spacing(), 0)",
     "extra = level.px",
     "a gap among ROWS"),
    ("a gap's spacer a pixel short",
     "ui_qt.spacing:add_gap",
     "extra = level.px - max(layout.spacing(), 0)",
     "extra = level.px - max(layout.spacing(), 0) - 1",
     "BLOCK wants"),
    ("the placeholder's margins set by hand", _placeholder_by_hand,
     None, None, "leading margin is 12px, EDGE wants"),
    ("the audit not reading neighbours",
     "ui_qt.spacing_audit:_box",
     "                    if got != want.px:\n"
     "                        out.append(Finding(\n",
     "                    if False:\n"
     "                        out.append(Finding(\n",
     "the wrong panel 'gap'"),
    ("the audit not reading margins",
     "ui_qt.spacing_audit:_box",
     "        if got != lead.px:",
     "        if False:",
     "the wrong panel 'margin'"),
    ("unnamed spacers read as the layout's level",
     "ui_qt.spacing_audit:_box",
     "                if any(g is None for g in gaps):",
     "                if False:",
     "the wrong panel 'unnamed spacer'"),
]
