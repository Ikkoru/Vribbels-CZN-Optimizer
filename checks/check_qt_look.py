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

NAME = "the Qt look: outlines reach what they name, the slider swapped"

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


def _slider_swapped():
    """A slider at half, drawn by the program's style and by plain
    Fusion: the groove's two looks swap sides (a column left of the
    handle reads as Fusion's right of it, and the reverse), and the
    handle is Fusion's to the pixel.

    Drawn by grabbing the sliders, as the window paints them: a style
    reached through `QApplication.style()` from Python is a bare
    wrapper, whose calls skip `TightStyle`'s overrides."""
    from PySide6.QtWidgets import (QStyle, QStyleFactory,
                                   QStyleOptionSlider, QVBoxLayout, QWidget)
    from ui_qt.widgets import StepSlider

    holder = QWidget()
    column_box = QVBoxLayout(holder)
    fusion_style = QStyleFactory.create("Fusion")
    sliders = {}
    for name in ("program", "fusion"):
        slider = StepSlider(holder)
        slider.setFixedWidth(200)
        slider.setValue(50)
        if name == "fusion":
            slider.setStyle(fusion_style)
        column_box.addWidget(slider)
        sliders[name] = slider
    holder.show()
    pump()
    program, fusion = (sliders[n].grab().toImage()
                       for n in ("program", "fusion"))
    option = QStyleOptionSlider()
    sliders["fusion"].initStyleOption(option)
    handle = fusion_style.subControlRect(
        QStyle.CC_Slider, option, QStyle.SC_SliderHandle, sliders["fusion"])
    holder.close()
    rows = range(program.height())

    def column(image, x):
        return [image.pixelColor(x, y).name() for y in rows]

    out = []
    left = handle.left() // 2
    right = (handle.right() + program.width()) // 2
    if column(program, left) != column(fusion, right) \
            or column(program, right) != column(fusion, left):
        out.append(f"the slider's groove is not Fusion's swapped: at x "
                   f"{left} it reads {column(program, left)} where Fusion "
                   f"right of the handle reads {column(fusion, right)} "
                   f"(`TightStyle._swapped_groove`): the part up to the "
                   f"handle takes Fusion's unfilled look, the rest its "
                   f"filled one")
    inside = range(handle.left() + 2, handle.right() - 1)
    off = [x for x in inside if column(program, x) != column(fusion, x)]
    if off:
        out.append(f"the slider's handle differs from Fusion's in "
                   f"{len(off)} of its columns: drawn apart from the "
                   f"groove it needs the groove's half-pixel shift "
                   f"replayed (`TightStyle.drawComplexControl`), or it "
                   f"sits blurred and outlined in another colour")
    return out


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
    return out + _slider_swapped()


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


def _handle_unshifted():
    """The groove's half-pixel shift undone before the handle is drawn,
    as if the replay were left out."""
    from ui_qt import theme
    real = theme.TightStyle._swapped_groove

    def swapped(self, option, painter, widget):
        real(self, option, painter, widget)
        painter.translate(-0.5, -0.5)
    theme.TightStyle._swapped_groove = swapped


def _groove_unswapped():
    """The groove drawn as Fusion draws it."""
    from PySide6.QtWidgets import QStyle, QStyleOptionSlider
    from ui_qt import theme

    def plain(self, option, painter, widget):
        groove = QStyleOptionSlider(option)
        groove.subControls = QStyle.SC_SliderGroove
        painter.save()
        theme.QProxyStyle.drawComplexControl(self, QStyle.CC_Slider, groove,
                                             painter, widget)
        painter.restore()
    theme.TightStyle._swapped_groove = plain


FAULTS = [
    ("the slider's handle drawn unshifted", _handle_unshifted, None, None,
     "handle differs"),
    ("the slider's groove left as Fusion draws it", _groove_unswapped,
     None, None, "not Fusion's swapped"),
    ("the checkbox outline unread", _check_outline_unread, None, None,
     "leaves the checkbox"),
    ("the checkbox outline on every control", _check_outline_everywhere,
     None, None, "changes the"),
    ("no outline painted", _no_outline, None, None, "no outline shows"),
]
