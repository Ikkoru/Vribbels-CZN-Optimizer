"""The spacing audit: every gap a window's layouts make, read off the
laid-out widgets and held to the level its layout names
(`ui_qt/spacing.py`).

Runs on any widget tree that has been laid out -- under
`QT_QPA_PLATFORM=offscreen` nothing reaches the screen and every
geometry is real. No registry: the audit walks the layouts, and each
layout says what it is meant to make.

What it reads, per layout:

- **A box layout**: from the layout's edge to its first item, and from
  its last item to the far edge, against the margins' levels; between
  neighbouring items, against the layout's spacing level, or a gap's
  own level (`spacing.add_gap`). A stretch item between two items
  means "whatever is left", and that gap is not held. Across the box,
  each item that fills it is held to the margins on both sides.
- **A grid**: between neighbouring occupied columns and rows, by their
  cell rectangles, against its two levels; and its margins.
- **Anything else** (a form layout, a layout the program made without
  the helpers) is a finding of its own: a distance nothing names.

Space nobody asked for is a finding: a box whose items cannot fill it
spreads the rest between them, and a gap wider than its level is read
as such. Give the box a stretch where the slack should go.

What it cannot derive is a gap no single layout makes: two widgets in
different layouts whose margins meet. The shell has none; when a tab
first does, it gets a short hand-written list here, each entry the two
widgets and the level between them.

All distances are LOGICAL pixels: Qt lays out in logical pixels at
every scale factor and rounds only when it paints, so a gap of a level
reads the level at 125% as at 100%. What a scale changes is text, and
with it a widget's size hint, which is what can squeeze a box into
spreading or clipping at one scale and not another.
"""

from dataclasses import dataclass
from itertools import pairwise

from PySide6.QtCore import QRect
from PySide6.QtWidgets import (QBoxLayout, QGridLayout, QLayout,
                               QSizePolicy, QStackedLayout, QWidget)

from . import spacing


@dataclass
class Finding:
    """One gap off its level, or one distance nothing names."""

    where: str          # the layout's path from the audited widget
    what: str           # which gap: "margin left", "items 2-3", ...
    measured: int | None
    wanted: int | None
    level: str          # the level's name, or why there is none

    def __str__(self):
        if self.measured is None:
            return f"{self.where}: {self.what}: {self.level}"
        return (f"{self.where}: {self.what} is {self.measured}px, "
                f"{self.level} wants {self.wanted}px")


def _name(obj):
    name = obj.objectName()
    return f"{type(obj).__name__}({name})" if name else type(obj).__name__


def _path(layout, root):
    parts = [_name(layout)]
    widget = layout.parentWidget()
    while widget is not None:
        parts.append(_name(widget))
        if widget is root:
            break
        widget = widget.parentWidget()
    return "/".join(reversed(parts))


def _shown(item, root):
    """Whether a layout item takes up room: a visible widget, a
    non-empty layout, a spacer."""
    widget = item.widget()
    if widget is not None:
        return widget.isVisibleTo(root) and not widget.isHidden()
    layout = item.layout()
    if layout is not None:
        return any(_shown(layout.itemAt(i), root)
                   for i in range(layout.count()))
    return item.spacerItem() is not None


def _span(rect: QRect, across: bool):
    """(start, end) of `rect` along an axis, end exclusive."""
    if across:
        return rect.x(), rect.x() + rect.width()
    return rect.y(), rect.y() + rect.height()


def _grows(policy, across, flag=QSizePolicy.PolicyFlag.GrowFlag):
    """Whether a size policy has `flag` along an axis. PySide6's
    `Policy` and `PolicyFlag` are separate enums, so the flag is tested
    on their integer values."""
    grow = (policy.horizontalPolicy() if across
            else policy.verticalPolicy())
    return bool(grow.value & flag.value)


def _stretches(item, across):
    """A stretch (`addStretch`): a spacer that EXPANDS. A spacer that
    can merely grow, `QSpacerItem`'s default, is a distance someone
    meant, and must name its level."""
    spacer = item.spacerItem()
    return spacer is not None and _grows(
        spacer.sizePolicy(), across, QSizePolicy.PolicyFlag.ExpandFlag)


def _whole(layout):
    """The rectangle a layout lays out in, its margins included. A
    widget's own layout reads an empty `geometry()`; its area is the
    widget's contents rectangle. Without this every top-level layout
    would be skipped as empty, and read as clean."""
    owner = layout.parentWidget()
    if owner is not None and owner.layout() is layout:
        return owner.contentsRect()
    return layout.geometry()


def _margin_levels(layout):
    """The four margin levels a layout names, or None."""
    named = layout.property(spacing.MARGINS_PROPERTY)
    if not named:
        return None
    try:
        return [spacing.BY_NAME[n] for n in str(named).split(",")]
    except KeyError:
        return None


def _fills(item, across_box):
    """Whether an item is stretched across the box's other axis rather
    than aligned within it, so both its sides meet the margins."""
    if item.alignment():
        return False
    widget = item.widget()
    if widget is None:
        return True
    return _grows(widget.sizePolicy(), not across_box)


def _box(layout, root, out):
    where = _path(layout, root)
    across = layout.direction() in (QBoxLayout.LeftToRight,
                                    QBoxLayout.RightToLeft)
    named = layout.property(spacing.SPACING_PROPERTY)
    margins = _margin_levels(layout)
    if not named or margins is None:
        out.append(Finding(where, "the layout", None, None,
                           "names no spacing level: made without "
                           "ui_qt.spacing's helpers"))
        return
    level = spacing.BY_NAME.get(str(named))
    if level is None:
        out.append(Finding(where, "the layout", None, None,
                           f"names an unknown level {named!r}"))
        return
    if layout.spacing() != level.px:
        out.append(Finding(where, "its spacing", layout.spacing(),
                           level.px, level.name))
    items = [layout.itemAt(i) for i in range(layout.count())]
    items = [item for item in items if _shown(item, root)]
    if layout.direction() in (QBoxLayout.RightToLeft,
                              QBoxLayout.BottomToTop):
        items.reverse()
    whole = _whole(layout)
    if not items or whole.isEmpty():
        return
    left, top, right, bottom = margins
    lead, trail = (left, right) if across else (top, bottom)
    side_a, side_b = (top, bottom) if across else (left, right)
    start, end = _span(whole, across)
    # Leading and trailing margins, unless a stretch takes the end.
    first = next((i for i in items if i.spacerItem() is None), None)
    last = next((i for i in reversed(items)
                 if i.spacerItem() is None), None)
    if first is not None and not _stretches(items[0], across):
        got = _span(first.geometry(), across)[0] - start
        if got != lead.px:
            out.append(Finding(where, "leading margin", got, lead.px,
                               lead.name))
    if last is not None and not _stretches(items[-1], across):
        got = end - _span(last.geometry(), across)[1]
        if got != trail.px:
            out.append(Finding(
                where, "trailing margin", got, trail.px,
                f"{trail.name} (give the box a stretch where its slack "
                f"should go)" if got > trail.px else trail.name))
    # Across the box, every item that fills it.
    cross_start, cross_end = _span(whole, not across)
    for index, item in enumerate(items):
        if item.spacerItem() is not None or not _fills(item, across):
            continue
        a, b = _span(item.geometry(), not across)
        for got, want, what in ((a - cross_start, side_a, "before"),
                                (cross_end - b, side_b, "after")):
            if got != want.px:
                out.append(Finding(where, f"item {index + 1} margin {what}",
                                   got, want.px, want.name))
    # Between neighbours.
    previous, between = None, []
    for item in items:
        if item.spacerItem() is not None:
            between.append(item)
            continue
        if previous is not None:
            if any(_stretches(s, across) for s in between):
                pass
            else:
                gaps = [getattr(s, spacing.GAP_ATTRIBUTE, None)
                        for s in between]
                if any(g is None for g in gaps):
                    out.append(Finding(
                        where, f"before {_name(item.widget() or item)}",
                        None, None, "a spacer no level names (use "
                        "spacing.add_gap)"))
                else:
                    want = (spacing.BY_NAME.get(gaps[-1], level) if gaps
                            else level)
                    got = (_span(item.geometry(), across)[0]
                           - _span(previous.geometry(), across)[1])
                    if got != want.px:
                        out.append(Finding(
                            where,
                            f"{_name(previous.widget() or previous.layout() or previous)}"
                            f" -> {_name(item.widget() or item.layout() or item)}",
                            got, want.px, want.name))
        previous, between = item, []


def _grid(layout, root, out):
    where = _path(layout, root)
    names = [layout.property(p) for p in spacing.GRID_PROPERTIES]
    margins = _margin_levels(layout)
    if not all(names) or margins is None:
        out.append(Finding(where, "the grid", None, None,
                           "names no spacing level: made without "
                           "ui_qt.spacing's helpers"))
        return
    across, down = (spacing.BY_NAME.get(str(n)) for n in names)
    occupied = set()
    for i in range(layout.count()):
        item = layout.itemAt(i)
        if not _shown(item, root) or item.spacerItem() is not None:
            continue
        row, col, rows, cols = layout.getItemPosition(i)
        occupied.update((r, c) for r in range(row, row + rows)
                        for c in range(col, col + cols))
    if not occupied:
        return
    # Load-bearing: `cellRect` is the grid's last distribution, and a
    # size query since (a sizeHint of the grid or of a layout holding it,
    # which every re-activation makes) resets the rows' sizes without
    # placing them again, so it reads rows 0 px tall though every widget
    # sits right. Placed again at its own rect, the grid distributes
    # afresh and nothing moves. Without it the Optimizer tab's body grid
    # reads as overlapping rows (check_qt_spacing_audit's faults).
    placed = layout.geometry()
    layout.invalidate()
    layout.setGeometry(placed)
    cols = sorted({c for _, c in occupied})
    rows = sorted({r for r, _ in occupied})
    any_row, any_col = rows[0], cols[0]
    for one, two in pairwise(cols):
        got = (layout.cellRect(any_row, two).x()
               - (layout.cellRect(any_row, one).x()
                  + layout.cellRect(any_row, one).width()))
        if got != across.px:
            out.append(Finding(where, f"columns {one}-{two}", got,
                               across.px, across.name))
    for one, two in pairwise(rows):
        got = (layout.cellRect(two, any_col).y()
               - (layout.cellRect(one, any_col).y()
                  + layout.cellRect(one, any_col).height()))
        if got != down.px:
            out.append(Finding(where, f"rows {one}-{two}", got, down.px,
                               down.name))
    whole = _whole(layout)
    first = layout.cellRect(rows[0], cols[0])
    left, top = margins[0], margins[1]
    for got, want, what in ((first.x() - whole.x(), left, "left margin"),
                            (first.y() - whole.y(), top, "top margin")):
        if got != want.px:
            out.append(Finding(where, what, got, want.px, want.name))


def _layout(layout, root, out):
    if isinstance(layout, QStackedLayout):
        pass                     # pages over one another: no gaps
    elif isinstance(layout, QBoxLayout):
        _box(layout, root, out)
    elif isinstance(layout, QGridLayout):
        _grid(layout, root, out)
    else:
        out.append(Finding(_path(layout, root), "the layout", None, None,
                           f"a {type(layout).__name__}, which the audit "
                           f"cannot read: use a box or a grid"))
    for i in range(layout.count()):
        child = layout.itemAt(i).layout()
        if child is not None:
            _layout(child, root, out)


# Widgets whose layouts are Qt's own, made inside the widget: what the
# audit holds is the program's layouts, not the library's. So are the
# parts Qt makes inside a widget, which it names "qt_..." (a scroll
# area's scroll-bar container, for one).
QT_INTERNAL = ("QMainWindow", "QTabBar", "QScrollBar",
               "QAbstractScrollArea", "QComboBox", "QAbstractSpinBox",
               "QLineEdit")


def _ours(widget):
    return not (widget.objectName().startswith("qt_")
                or any(widget.inherits(name) for name in QT_INTERNAL))


def audit(root: QWidget):
    """Every finding in `root`'s laid-out tree: a list of `Finding`.
    `root` must have been shown or laid out (`QLayout.activate`) at the
    size to be read."""
    out = []
    widgets = [root] + root.findChildren(QWidget)
    for widget in widgets:
        if widget is not root and not widget.isVisibleTo(root):
            continue
        if not _ours(widget):
            continue
        layout = widget.layout()
        if isinstance(layout, QLayout):
            _layout(layout, root, out)
    return out
