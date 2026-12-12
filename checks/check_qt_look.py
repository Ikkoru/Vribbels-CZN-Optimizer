"""The Qt look's changes to Fusion's drawing land where they are meant
to and nowhere else.

Outlines: Fusion draws every control's frame line in one colour, so
`TightStyle` re-colours it per part: `outline` for every control,
`check_outline` for checkbox indicators alone. What fails quietly is
the reach: a checkbox outline that also lands on buttons and spin boxes
(or on none of them) paints, without an error, a look nobody picked.
Each part is drawn under classic (its checkbox line taken off), then
under a look whose setting is a colour no control uses, and the two
images compared.

The slider: its groove's filled and unfilled looks swap sides, and its
handle stays Fusion's to the pixel; held against plain Fusion.

Table headings: each one's words stand `theme.HEADER_GAP` from the
border on the side they align to, the last column's against the frame;
measured off a drawn table.
"""

from ._harness import add_source_to_path
from ._qt_harness import in_qt, pump, require_qt

NAME = "the Qt look: outlines, the slider swapped, headings off their lines"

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


# A heading table's columns: (key, title, alignment), the last
# right-aligned as a table's last number column is.
HEADINGS = (("name", "Name", "w"), ("mid", "HP", "c"), ("atk", "ATK", "e"),
            ("tail", "Name", "w"), ("ego", "HP", "e"))
# A pixel counts as ink this far (summed over R, G, B) from the ground.
INK = 60


def _ink(image, rows, columns, ground):
    """The columns of `columns` holding ink in `rows` of `image`, against
    `ground` ({row: colour})."""
    def inked(x):
        return any(sum(abs(a - b) for a, b in zip(
            image.pixelColor(x, y).getRgb()[:3], ground[y].getRgb()[:3],
            strict=True)) > INK for y in rows)
    return [x for x in columns if inked(x)]


def _bearings(text, font, ground, pen):
    """(left, right): the empty pixels between `text`'s box and its ink
    in `font`, the side bearings a heading's gap is read past."""
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QImage, QPainter

    out = []
    for align in (Qt.AlignLeft, Qt.AlignRight):
        image = QImage(400, 40, QImage.Format_RGB32)
        image.fill(ground)
        painter = QPainter(image)
        painter.setFont(font)
        painter.setPen(pen)
        box = QRect(100, 0, 200, 40)
        painter.drawText(box, align | Qt.AlignVCenter, text)
        painter.end()
        ink = _ink(image, range(40), range(400),
                   dict.fromkeys(range(40), ground))
        out.append(ink[0] - box.left() if align == Qt.AlignLeft
                   else box.right() - ink[-1])
    return tuple(out)


def header_gaps(headings=HEADINGS):
    """[(title, alignment, last, left gap, right gap)] for a `RowsTable`
    of `headings` as drawn: the pixels between a heading's text box and
    the border beside it, the line closing the section before (the
    frame, for the first) and its own line (the frame past the last).
    Read off the ink, less the title's side bearing in the header's
    font, so the figure is the same in any face."""
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QPalette

    from ui_qt import theme
    from ui_qt.widgets import RowsTable

    table = RowsTable(headings, samples={k: "MMMMMMMMMM"
                                         for k, _t, _a in headings})
    table.resize(table.sizeHint().width() + 40, 120)
    table.show()
    pump()
    image = table.grab().toImage()
    header = table.horizontalHeader()
    origin = header.viewport().mapTo(table, QPoint(0, 0))
    top, height = origin.y(), header.height()
    rows = range(top + 3, top + height - 3)
    pen = header.palette().color(QPalette.ButtonText)
    out = []
    for index, (_key, title, align) in enumerate(headings):
        left = origin.x() + header.sectionViewportPosition(index)
        right = left + header.sectionSize(index) - 1
        last = index == len(headings) - 1
        line = 0 if last else theme.HEADER_LINE
        ground = {y: image.pixelColor(left, y) for y in rows}
        ink = _ink(image, rows, range(left + 1, right + 1 - line), ground)
        if not ink:
            out.append((title, align, last, None, None))
            continue
        before, after = _bearings(title, header.font(),
                                  ground[rows[len(rows) // 2]], pen)
        # The border before is the pixel at `left - 1`; after, the
        # section's line at `right - line + 1`, or the frame at
        # `right + 1` past the last.
        out.append((title, align, last, ink[0] - left - before,
                    right - line - ink[-1] - after))
    table.close()
    return out


def _headings_keep_their_gap():
    """Each heading's words `theme.HEADER_GAP` from the border on the
    side they align to."""
    from ui_qt import theme
    out = []
    for title, align, last, before, after in header_gaps():
        side, gap = (("left", before) if align == "w"
                     else ("right", after) if align == "e" else (None, None))
        where = "the last" if last else "a"
        if side and gap != theme.HEADER_GAP:
            out.append(f"{where} {align}-aligned heading {title!r} stands "
                       f"{gap}px from the border on its {side}, not "
                       f"HEADER_GAP {theme.HEADER_GAP}px "
                       f"(`theme._header_label`)")
        if align == "c" and before is not None and abs(before - after) > 1:
            out.append(f"a centred heading {title!r} stands {before}px "
                       f"from the border on its left and {after}px on its "
                       f"right: off the middle between them")
    return out


def _check():
    from dataclasses import replace

    from ui_qt import theme

    # Without classic's own checkbox line, so that `outline` alone
    # decides the checkbox's frame in the "outline" drawing.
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
    return out + _slider_swapped() + _headings_keep_their_gap()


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


def _headings_where_fusion_puts_them():
    from ui_qt import theme
    theme._header_label = lambda option, _margin: option


FAULTS = [
    ("headings where Fusion puts them", _headings_where_fusion_puts_them,
     None, None, "not HEADER_GAP"),
    ("the section line left out of the right gap",
     "ui_qt.theme:_header_label",
     "    line = 0 if last else HEADER_LINE\n", "    line = 0\n",
     "stands 1px"),
    ("the last section given a line", "ui_qt.theme:_header_label",
     "    line = 0 if last else HEADER_LINE\n", "    line = HEADER_LINE\n",
     "the last e-aligned"),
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
