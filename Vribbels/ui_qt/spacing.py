"""The distances between things, by how related they are.

A few levels per axis, each a named constant in logical pixels, and
the layout helpers every layout is made with. A layout made here
records which level each of its distances is, and the offscreen audit
(`ui_qt/spacing_audit.py`) holds the rendered geometry to it: the
layout tree is the registry.

Which level? Ask, in order:

1. Is it within ONE control -- a label and the field it names, a
   checkbox and its text? `CONTROL` across.
2. Are they items of ONE set -- buttons in a row, label-value pairs, a
   list's rows of controls? `SET` across, `ROWS` down.
3. Is it a block and what belongs to it -- its buttons, its note?
   `BLOCK` down.
4. Are they separate groups in one panel? `GROUP` across, `UNRELATED`
   down.
5. Is it a panel's edge to its content? `EDGE`, both ways.

`NONE` is flush: two parts drawn as one.

**What a level measures is the widgets' boxes**, and the boxes are
held to what the widgets paint, so a level measured to the visible
pixels reads the same within a pixel or two. A button, a field, a spin
box and a list paint to their box's edge (their frame line is part of
them, dark as it is). A checkbox's box is its indicator and its text,
nothing around them (`theme.TightStyle`). Text is the exception: a
label's box is its line, about 4 logical px above the capitals and 3
below the baseline, so a level beside text reads wider by that, and
letters such as `l` and `k` rise a pixel above the capitals. Where the
eye disagrees with a level, the place gets an exception, never a new
level: `# qt-spacing: exception -- <why>` on the line, which
`check_qt_spacing_names` reads.

The maintainer sets each number on the mockups (`plan_qt_port.md`,
gate G2). Change the number here and every layout follows.

**No literal distance anywhere else.** A number in a `setSpacing`,
`setContentsMargins`, `addSpacing` or `QSpacerItem` outside this file
is what `check_qt_spacing_names` refuses, so the levels stay the only
distances there are.
"""

from dataclasses import dataclass

from PySide6.QtWidgets import (QBoxLayout, QGridLayout, QHBoxLayout,
                               QSizePolicy, QSpacerItem, QVBoxLayout)


@dataclass(frozen=True)
class Level:
    """One level: its name, the axes it is meant for ("h", "v" or
    "hv"), and its distance in logical pixels."""

    name: str
    axes: str
    px: int


# Across.
CONTROL = Level("CONTROL", "h", 5)
SET = Level("SET", "h", 4)
GROUP = Level("GROUP", "h", 12)
# Down.
ROWS = Level("ROWS", "v", 4)
BLOCK = Level("BLOCK", "v", 4)
UNRELATED = Level("UNRELATED", "v", 20)
# Both.
EDGE = Level("EDGE", "hv", 4)
NONE = Level("NONE", "hv", 0)

LEVELS = (CONTROL, SET, GROUP, ROWS, BLOCK, UNRELATED, EDGE, NONE)
BY_NAME = {level.name: level for level in LEVELS}


def override(name, px):
    """Set level `name` to `px` for this run, before anything is laid
    out: `--level SET=6` on the command line, to try a number on a
    mockup before writing it above. The helpers look a level up when
    called, so every layout made afterwards takes it."""
    old = BY_NAME[name]
    new = Level(old.name, old.axes, int(px))
    BY_NAME[name] = new
    globals()[name] = new
    global LEVELS
    LEVELS = tuple(BY_NAME[level.name] for level in LEVELS)
    return new


# The environment variable `--level` reaches a check's child process
# through ("EDGE=8,GROUP=16"): `qt_shot.py` and the program's own flag
# both set it, and `app.make_application` reads it.
LEVELS_ENV = "VRIBBELS_QT_LEVELS"


def override_from_env():
    """Each `NAME=PX` of `LEVELS_ENV`, through `override`."""
    import os
    for pair in os.environ.get(LEVELS_ENV, "").split(","):
        name, sep, px = pair.partition("=")
        if sep:
            override(name.strip().upper(), int(px))


def _level(given, default):
    """`given`, or the level named `default` as it stands now; a level
    passed by value is looked up again by name, so one bound before an
    `override` takes the overridden number."""
    level = given if given is not None else BY_NAME[default]
    return BY_NAME.get(level.name, level)

# The dynamic properties a layout made here carries, which the audit
# reads: the level between its items (a grid: across and down), and
# its four margins, left, top, right, bottom.
SPACING_PROPERTY = "spacing_level"
GRID_PROPERTIES = ("spacing_level_h", "spacing_level_v")
MARGINS_PROPERTY = "margin_levels"
# The attribute a gap's spacer carries: its level.
GAP_ATTRIBUTE = "spacing_level"


def _margins(margins):
    """Four levels from one or from (left, top, right, bottom)."""
    if margins is None or isinstance(margins, Level):
        return (_level(margins, "NONE"),) * 4
    margins = tuple(margins)
    if len(margins) != 4 or not all(isinstance(m, Level) for m in margins):
        raise TypeError("margins are one Level or four")
    return tuple(_level(m, "NONE") for m in margins)


def set_margins(layout, margins=None):
    """`layout`'s margins, one level or (left, top, right, bottom);
    `NONE` by default."""
    four = _margins(margins)
    layout.setContentsMargins(*(level.px for level in four))
    layout.setProperty(MARGINS_PROPERTY,
                       ",".join(level.name for level in four))
    return layout


def set_spacing(layout, level):
    """The distance between `layout`'s items: a box layout's along its
    direction, a grid's both ways (see `set_grid_spacing`)."""
    if isinstance(layout, QGridLayout):
        return set_grid_spacing(layout, level, level)
    level = _level(level, "NONE")
    layout.setSpacing(level.px)
    layout.setProperty(SPACING_PROPERTY, level.name)
    return layout


def set_grid_spacing(layout, across, down):
    """A grid's distance between columns (`across`) and between rows
    (`down`)."""
    across, down = _level(across, "NONE"), _level(down, "NONE")
    layout.setHorizontalSpacing(across.px)
    layout.setVerticalSpacing(down.px)
    layout.setProperty(GRID_PROPERTIES[0], across.name)
    layout.setProperty(GRID_PROPERTIES[1], down.name)
    return layout


def hbox(parent=None, spacing=None, margins=None):
    """A row, its items `spacing` apart (`SET` by default), inside
    `margins` (`NONE`)."""
    layout = QHBoxLayout(parent) if parent is not None else QHBoxLayout()
    set_spacing(layout, _level(spacing, "SET"))
    return set_margins(layout, margins)


def vbox(parent=None, spacing=None, margins=None):
    """A column, its items `spacing` apart (`ROWS` by default), inside
    `margins` (`NONE`)."""
    layout = QVBoxLayout(parent) if parent is not None else QVBoxLayout()
    set_spacing(layout, _level(spacing, "ROWS"))
    return set_margins(layout, margins)


def grid(parent=None, across=None, down=None, margins=None):
    """A grid, its columns `across` apart (`CONTROL`) and its rows
    `down` (`ROWS`), inside `margins` (`NONE`)."""
    layout = QGridLayout(parent) if parent is not None else QGridLayout()
    set_grid_spacing(layout, _level(across, "CONTROL"),
                     _level(down, "ROWS"))
    return set_margins(layout, margins)


def add_gap(layout, level):
    """Make the distance between the item added last to the box
    `layout` and the next one `level`, in place of the layout's own.

    A box layout puts its spacing once between an item and the spacer
    after it, and none between the spacer and the next item (measured:
    the gap is the spacing plus the spacer), so the spacer is the level
    less the layout's spacing. A level closer than that spacing cannot
    be made this way and raises: put the items in a layout of their own.
    """
    if not isinstance(layout, QBoxLayout):
        raise TypeError("a gap goes in a box layout")
    level = _level(level, "NONE")
    extra = level.px - max(layout.spacing(), 0)
    if extra < 0:
        raise ValueError(
            f"{level.name} ({level.px}) is closer than this layout's "
            f"spacing ({layout.spacing()}): nest the items")
    across = layout.direction() in (QBoxLayout.LeftToRight,
                                    QBoxLayout.RightToLeft)
    spacer = QSpacerItem(extra if across else 0, 0 if across else extra,
                         QSizePolicy.Fixed if across else QSizePolicy.Minimum,
                         QSizePolicy.Minimum if across else QSizePolicy.Fixed)
    # Read back by the audit through `itemAt`, which hands back this
    # same wrapper while the layout holds the spacer.
    setattr(spacer, GAP_ATTRIBUTE, level.name)
    layout.addItem(spacer)
    return spacer
