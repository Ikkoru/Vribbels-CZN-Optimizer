"""The Qt shell's layouts make the distances they name, at every scale.

`ui_qt/spacing_audit.py` walks a laid-out window and holds each gap to
the level its layout names (`ui_qt/spacing.py`). This runs it, offscreen,
on the spacing-levels mockup and on the shell with every tab built, at
each UI scale -- one process per scale, since Qt reads the scale once.
A clean run says the window is laid out the way its code says; a level
off by a pixel at one scale only would show here and nowhere else.

The audit measures boxes, so it also holds a checkbox's box to what the
checkbox paints (`theme.TightStyle`): with Fusion's own sizes the same
level read several pixels wider at a checkbox than at a field.

The audit is proven on panels built wrong on purpose, each of which
must draw its own finding: a box with no stretch whose slack spreads
between its items, a layout made without the helpers, a spacer no
level names, a margin set by hand. An audit that stopped reading one
kind of gap would pass everything; these say it still reads each.
"""

from ._qt_harness import QtChildError, in_qt, pump, require_qt

NAME = "the Qt shell's spacing audit"

SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)


def _clean():
    """The audit's findings on the mockups this scale draws."""
    from ui_qt import mockups, spacing_audit
    from views import shell
    out = []
    for name in ("levels", "shell"):
        widget = mockups.build(name)
        widget.show()
        pump()
        if name != "shell":
            out.extend(f"{name}: {finding}"
                       for finding in spacing_audit.audit(widget))
            widget.close()
            continue
        # At the design size whatever the scale: the window is held to
        # the 1920x1080 offscreen screen, which from 1.5x is shorter
        # than the tabs' minimum, and a squeezed layout reads as wrong
        # margins.
        widget.resize(shell.WINDOW_W, shell.WINDOW_H)
        pump()
        # Each tab shown in turn: the audit reads only what is on
        # screen, and the window shows one page at a time.
        seen = set()
        for key, slot in widget.slots.items():
            widget.tabs.setCurrentWidget(slot.holder)
            pump()
            for finding in map(str, spacing_audit.audit(widget)):
                if finding not in seen:
                    seen.add(finding)
                    out.append(f"{name}, {key} shown: {finding}")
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


CHECKBOX_TEXTS = ("Force HP on Slot IV", "ATK", "HP", "Agony gyp", "")


def _checkbox_slack():
    """For each of `CHECKBOX_TEXTS`, the empty pixels between a
    checkbox's box and what it paints (any pixel unlike the ground), on
    each side: [text, left, top, right, bottom], in device pixels."""
    from PySide6.QtWidgets import QCheckBox, QWidget
    from ui_qt import spacing
    holder = QWidget()
    column = spacing.vbox(holder, spacing.ROWS)
    boxes = [QCheckBox(text, holder) for text in CHECKBOX_TEXTS]
    for box in boxes:
        # A stretch beside each, so its width is its own size hint.
        row = spacing.hbox(None, spacing.SET)
        row.addWidget(box)
        row.addStretch(1)
        column.addLayout(row)
    column.addStretch(1)
    holder.show()
    pump()
    ground = holder.palette().color(holder.backgroundRole()).rgb()
    out = []
    for box in boxes:
        image = box.grab().toImage()
        xs, ys = [], []
        for y in range(image.height()):
            for x in range(image.width()):
                if image.pixel(x, y) != ground:
                    xs.append(x)
                    ys.append(y)
        out.append([box.text(), min(xs), min(ys),
                    image.width() - 1 - max(xs),
                    image.height() - 1 - max(ys)])
    holder.close()
    return out


def _slack_findings(scale):
    """`_checkbox_slack` held to what a checkbox's own drawing leaves:
    nothing on the left, where the indicator is; at most a logical
    pixel above and below, the antialiased edge of the indicator's
    line against the text's; at most two on the right, the last glyph's
    side bearing. Fusion's own sizes leave three to eleven device
    pixels on those sides, which is what reads as a level a few pixels
    wider at a checkbox than anywhere else."""
    import math
    limits = {"left": 0, "top": math.ceil(scale),
              "right": math.ceil(2 * scale), "bottom": math.ceil(scale)}
    out = []
    for text, *sides in in_qt("checks.check_qt_spacing_audit:"
                              "_checkbox_slack", scale=scale):
        for (side, limit), got in zip(limits.items(), sides, strict=True):
            if got > limit:
                out.append(f"the checkbox {text!r} has {got} empty pixels "
                           f"inside its box on the {side}, more than "
                           f"{limit}: a level reads that much wider at a "
                           f"checkbox (ui_qt.theme.TightStyle)")
    return out


# Numbers a maintainer may try with `--level` (`spacing.override`):
# every level at zero, and each level far from the others, BLOCK and
# GROUP closer than ROWS and SET. The levels mockup must build at each
# and lay out what it names.
TRIED_LEVELS = (
    dict.fromkeys(("CONTROL", "SET", "GROUP", "ROWS", "BLOCK",
                   "UNRELATED", "EDGE"), 0),
    {"CONTROL": 12, "SET": 12, "GROUP": 0, "ROWS": 12, "BLOCK": 0,
     "UNRELATED": 0, "EDGE": 12},
)


def _levels_at(pairs):
    """The audit's findings on the levels mockup with `pairs` (name:
    px) overridden first."""
    from ui_qt import mockups, spacing, spacing_audit
    for name, px in pairs.items():
        spacing.override(name, px)
    widget = mockups.build("levels")
    widget.show()
    pump()
    found = [str(f) for f in spacing_audit.audit(widget)]
    widget.close()
    return found


def _tried_findings():
    out = []
    for pairs in TRIED_LEVELS:
        tried = " ".join(f"{k}={v}" for k, v in pairs.items())
        try:
            found = in_qt("checks.check_qt_spacing_audit:_levels_at",
                          args=(pairs,))
        except QtChildError as exc:
            last = str(exc).strip().splitlines()[-1]
            out.append(f"the levels mockup did not build with {tried}: "
                       f"{last}")
            continue
        out.extend(f"the levels mockup with {tried}: {finding}"
                   for finding in found)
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
        failures.extend(f"at {scale:g}x: {finding}"
                        for finding in _slack_findings(scale))
    failures.extend(_tried_findings())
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


def _fusion_checkbox_size():
    """`TightStyle` passing Fusion's checkbox size through. A function,
    not a text fault: `sizeFromContents` calls `super()`."""
    from PySide6.QtWidgets import QProxyStyle
    from ui_qt import theme

    def fusion(self, kind, option, contents, widget=None):
        return QProxyStyle.sizeFromContents(self, kind, option, contents,
                                            widget)

    theme.TightStyle.sizeFromContents = fusion


FAULTS = [
    ("the tight style not installed",
     "ui_qt.theme:apply",
     "app.setStyle(TightStyle(QStyleFactory.create(\"Fusion\")))",
     "app.setStyle(QStyleFactory.create(\"Fusion\"))",
     "empty pixels"),
    ("Fusion's checkbox size kept", _fusion_checkbox_size,
     None, None, "empty pixels"),
    ("the mockup's block gap inside the rows' column",
     "ui_qt.mockups:_rows_panel",
     "    inner = spacing.vbox(panel, spacing.NONE, spacing.EDGE)\n"
     "    rows = spacing.vbox(None, spacing.ROWS)\n",
     "    inner = spacing.vbox(panel, spacing.ROWS, spacing.EDGE)\n"
     "    rows = inner\n",
     "did not build with"),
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
    ("a grid's cells read from a stale distribution",
     "ui_qt.spacing_audit:_grid",
     "    layout.invalidate()\n    layout.setGeometry(placed)\n",
     "",
     "optimizer_tab"),
]
