"""The Qt look's paint settings (`ui_qt.theme.Look`) reach what they
name and nothing else.

Fusion draws every control's frame line in one colour, so
`TightStyle` re-colours it per part: `outline` for every control,
`check_outline` for checkbox indicators alone. What fails quietly is
the reach: a checkbox outline that also lands on buttons and spin boxes
(or on none of them) paints, without an error, a look nobody picked.

Each part is drawn under classic (its checkbox line taken off), then
under a look whose setting is a
colour no control uses, and the two images compared.
"""

from ._harness import add_source_to_path
from ._qt_harness import in_qt, pump, require_qt

NAME = "the Qt look's outlines reach what they name"

# A colour no control draws, so its line cannot match classic's.
MARK = "#ff0000"


def _drawn(looks):
    """{look name: {part: image bytes}} for a checkbox, a button and a
    spin box, each drawn under each of `looks` ({name: Look})."""
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtWidgets import (QCheckBox, QPushButton, QSpinBox,
                                   QVBoxLayout, QWidget)
    from ui_qt import theme

    holder = QWidget()
    column = QVBoxLayout(holder)
    parts = {"checkbox": QCheckBox("Box", holder),
             "button": QPushButton("Button", holder),
             "spin box": QSpinBox(holder)}
    for widget in parts.values():
        column.addWidget(widget)
    holder.show()
    pump()
    kept = theme.LOOK
    drawn = {}
    try:
        for name, look in looks.items():
            theme.LOOK = look
            drawn[name] = {}
            for part, widget in parts.items():
                buffer = QBuffer()
                buffer.open(QIODevice.WriteOnly)
                widget.grab().toImage().save(buffer, "PNG")
                drawn[name][part] = bytes(buffer.data())
    finally:
        theme.LOOK = kept
        holder.close()
    return drawn


def _check():
    from dataclasses import replace

    from ui_qt import theme

    # Without classic's own checkbox line, so that `outline` alone
    # decides the checkbox's frame in the third drawing.
    classic = replace(theme.LOOKS["classic"], check_outline=None)
    drawn = _drawn({"classic": classic,
                    "check_outline": replace(classic, check_outline=MARK),
                    "outline": replace(classic, outline=MARK)})
    out = []
    for part, plain in drawn["classic"].items():
        if drawn["outline"][part] == plain:
            out.append(f"`outline` leaves the {part} as classic draws it: "
                       f"the setting no longer reaches its frame line "
                       f"(`TightStyle._outlined`), so no outline shows")
        moved = drawn["check_outline"][part] != plain
        if part == "checkbox" and not moved:
            out.append("`check_outline` leaves the checkbox as classic "
                       "draws it: the indicator is painted with `outline`'s "
                       "colour (`TightStyle.drawPrimitive`)")
        elif part != "checkbox" and moved:
            out.append(f"`check_outline` changes the {part} too: it is "
                       f"meant for checkbox indicators alone, and spreading "
                       f"it repaints every control's frame")
    return out


def run():
    require_qt()
    add_source_to_path()
    return in_qt("checks.check_qt_look:_check")


# Function faults: `drawPrimitive` calls `super()`, which a rewritten
# method cannot, so each fault swaps the colouring it calls instead.

def _outlined_by(make):
    from ui_qt import theme
    real = theme.TightStyle._outlined
    theme.TightStyle._outlined = staticmethod(make(real, theme))


def _check_outline_unread():
    _outlined_by(lambda real, _t: lambda option, outline=None: real(option))


def _check_outline_everywhere():
    _outlined_by(lambda real, theme: lambda option, outline=None: real(
        option, outline or theme.LOOK.check_outline))


def _no_outline():
    _outlined_by(lambda _r, _t: lambda option, outline=None: option)


FAULTS = [
    ("the checkbox outline unread", _check_outline_unread, None, None,
     "leaves the checkbox"),
    ("the checkbox outline on every control", _check_outline_everywhere,
     None, None, "changes the"),
    ("no outline painted", _no_outline, None, None, "no outline shows"),
]
