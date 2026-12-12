"""The look, set once on the application: Fusion, a palette from
`views.palette.COLORS`, the program's fonts, and a short style sheet for
what a palette cannot reach.

Fusion because the native Windows style cannot be themed dark
consistently; the palette carries most of the colour, and the style
sheet only the tab strip, the scrollbars and the tooltips. A style
sheet rule on a widget class switches that class to Qt's style-sheet
painter, which ignores parts of the palette, so the sheet stays short.

**Dark frames.** `apply` also tells Qt the colour scheme is dark, which
on Windows 11 makes Qt ask DWM for a dark title bar on every top-level
window, dialogs included, whatever the system's own app mode is.
`plan_qt_port.md` phase 1 records how that was verified.

Fonts are in POINTS, as `docs/ui_styles.md` lists them. Qt states
points at 96 logical dpi on Windows and scales logical pixels to device
pixels itself, per monitor, so nothing here knows the UI scale.
"""

import os
from dataclasses import dataclass, fields, replace

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (QApplication, QProxyStyle, QStyle,
                               QStyleFactory, QStyleOptionButton,
                               QStyleOptionHeader,
                               QStyleOptionSlider)

from views.palette import COLORS


@dataclass(frozen=True)
class Look:
    """What the shared look can vary, each a paint-only choice: none of
    them changes a widget's size, so the spacing levels and every fit a
    check holds stay where they are.

    `outline`: the frame line Fusion draws round fields, spin boxes,
    dropdowns, buttons and checkbox indicators, as a colour, or None for
    Fusion's own (the window colour darkened, near-invisible on this
    ground). `check_outline`: the same line round checkbox indicators
    alone, None for `outline`'s. `panel`: how a `widgets.Panel` sets
    its content off -- "line" a 1px border, "card" a filled ground with
    no line, "open" a rule under the title and nothing round the
    content. `panel_line`,
    `card`: their colours. `radius`: a panel's corners. `title_tone`,
    `title_bold`: a panel title's colour name and weight. `check`:
    "plain" for Fusion's tick, "accent" for a checked indicator filled
    in `accent`. `header`: a table header's ground. `base`: the ground
    of lists, tables and fields, None for `bg_light`."""

    outline: str = None
    check_outline: str = None
    base: str = None
    panel: str = "line"
    panel_line: str = "#363650"
    card: str = "#24243a"
    radius: int = 3
    title_tone: str = "accent"
    title_bold: bool = False
    check: str = "plain"
    header: str = "#363650"


# Each a whole look, to compare on screen: `--look NAME`, or
# `--look KEY=VALUE` on top of the one in use (`use_look`).
LOOKS = {
    # An unchecked box needs a line of its own: Fusion's, on this
    # ground, all but vanishes, where Tk's box has a light border.
    # Under a dark palette Fusion draws a checkbox's border as this
    # outline lightened 240%: #3a3a50 shows as #8b8bc0.
    "classic": Look(check_outline="#3a3a50"),
    "outlined": Look(outline="#45455f", panel_line="#45455f",
                     title_bold=True, check="accent", header="#2e2e46"),
    "cards": Look(outline="#45455f", panel="card", card="#2a2a3e",
                  base="#1f1f30", radius=6, title_bold=True,
                  check="accent", header="#33334c"),
    "open": Look(outline="#4f4f6e", panel="open", panel_line="#45455f",
                 title_tone="fg", title_bold=True, check="accent",
                 header="#191926"),
}
LOOK = LOOKS["classic"]
# The environment variable a `--look` reaches a check's child process
# through: `qt_shot.py` and the program's own flag both set it.
LOOK_ENV = "VRIBBELS_QT_LOOK"


def use_look(words=None):
    """The look `apply` paints with: `words` (a list, or one string
    split on ","), each a name in `LOOKS` or a `KEY=VALUE` laid over
    what came before; `LOOK_ENV` when `words` is None. Before `apply`.
    Returns the look."""
    global LOOK
    if words is None:
        words = os.environ.get(LOOK_ENV, "")
    if isinstance(words, str):
        words = [w for w in words.split(",") if w.strip()]
    look = LOOK
    kinds = {f.name: f.type for f in fields(Look)}
    for word in words:
        key, sep, value = word.strip().partition("=")
        if not sep:
            look = LOOKS[key]
            continue
        if key not in kinds:
            raise KeyError(f"no look setting {key!r}: {', '.join(kinds)}")
        current = getattr(look, key)
        if isinstance(current, bool):
            value = value.lower() in ("1", "true", "yes", "on")
        elif isinstance(current, int):
            value = int(value)
        elif value.lower() == "none":
            value = None
        look = replace(look, **{key: value})
    LOOK = look
    return look

# The interface face: Windows 11's Segoe UI Variable at its text
# optical size. Where it is missing (Windows 10, and the offscreen
# platform the checks render on, which cannot read a variable font)
# every face falls back to `FALLBACK`, the face the Tk program draws.
TEXT_FACE = "Segoe UI Variable Text"
FALLBACK = "Segoe UI"

# (face, points, bold). `docs/ui_styles.md`, *Fonts in use*.
FONTS = {
    # Body text everywhere, the application's default.
    "body": (TEXT_FACE, 9, False),
    # Panels of running prose: the Capture Log, Setup Instructions,
    # How Gear Score Works, the settings notice.
    "prose": ("Segoe UI Variable Small", 11, False),
    # A tab's heading.
    "heading": (TEXT_FACE, 14, True),
    # Rows read rather than scanned: the Checklist, Galactic Disaster,
    # Epione.
    "reading": (TEXT_FACE, 10, False),
    # Setup Status; Capture's `Ready`.
    "status": (TEXT_FACE, 11, False),
    # ASCII tables where each character is one cell.
    "mono": ("Consolas", 10, False),
}

# Every scrollbar's thickness, arrows included, in logical pixels: the
# Tk shell's `SCROLLBAR_WIDTH`.
SCROLLBAR_WIDTH = 12

# A table heading's words to the line beside them, either side, in
# logical pixels (`_header_label`). `HEADER_LINE` is Fusion's: the
# line between two header sections fills a section's last two pixels.
HEADER_GAP = 3
HEADER_LINE = 2


def make_font(face, points, bold=False):
    """`face` at `points`, falling back to `FALLBACK` where the system
    has no such face."""
    made = QFont()
    made.setFamilies([face, FALLBACK])
    made.setPointSize(points)
    made.setBold(bold)
    return made


def font(name):
    """The named font of `FONTS` as a QFont."""
    return make_font(*FONTS[name])


def palette(colors=COLORS):
    """The application's QPalette, from the colour names."""
    c = {name: QColor(value) for name, value in colors.items()}
    pal = QPalette()
    roles = {
        QPalette.Window: c["bg"],
        QPalette.WindowText: c["fg"],
        # Lists, tables and text fields: a step lighter than the window,
        # as the Tk lists stand on it.
        QPalette.Base: QColor(LOOK.base) if LOOK.base else c["bg_light"],
        QPalette.AlternateBase: c["bg_lighter"],
        QPalette.Text: c["fg"],
        QPalette.PlaceholderText: c["fg_dim"],
        QPalette.Button: c["bg_lighter"],
        QPalette.ButtonText: c["fg"],
        QPalette.BrightText: c["red"],
        # A selected row keeps its own colour on a dark ground, as in the
        # Tk lists: rarity and warnings still read on it.
        QPalette.Highlight: c["select"],
        QPalette.HighlightedText: c["fg"],
        QPalette.ToolTipBase: c["bg_light"],
        QPalette.ToolTipText: c["fg"],
        QPalette.Link: c["accent"],
        QPalette.LinkVisited: c["purple"],
        # Fusion draws bevels and frame lines from these.
        QPalette.Light: c["bg_lighter"],
        QPalette.Midlight: c["bg_lighter"],
        QPalette.Mid: c["bg_light"],
        QPalette.Dark: c["bg_strip"],
        QPalette.Shadow: c["bg_strip"],
    }
    for role, colour in roles.items():
        pal.setColor(QPalette.All, role, colour)
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText,
                 QPalette.HighlightedText):
        pal.setColor(QPalette.Disabled, role, c["fg_dim"])
    return pal


# The group bar along a tab's top edge (`main_window.GroupTabBar`): its
# height, the room between it and the title, and its distance from the
# tab's left edge, which parts one tab's bar from the next.
TAB_BAR_PX = 4
TAB_BAR_SPACE_PX = 4
TAB_BAR_LEFT_PX = 1


def style_sheet(colors=COLORS):
    """What the palette cannot reach: the tab strip's ground and the
    selected tab, the scrollbars' thickness and colours, the tooltips'
    border."""
    c = colors
    return f"""
QTabWidget::pane {{ border: none; }}
QTabBar {{ background: {c['bg_strip']}; }}
QTabBar::tab {{
    background: {c['bg_strip']}; color: {c['fg_dim']};
    padding: {TAB_BAR_PX + TAB_BAR_SPACE_PX}px 10px 4px 10px; border: none;
}}
QTabBar::tab:selected {{
    background: {c['bg']}; color: {c['fg']};
    border-bottom: 2px solid {c['accent']};
}}
QTabBar::tab:hover:!selected {{ color: {c['fg']}; }}
QScrollBar:vertical {{
    width: {SCROLLBAR_WIDTH}px; background: {c['bg']}; margin: 0;
}}
QScrollBar:horizontal {{
    height: {SCROLLBAR_WIDTH}px; background: {c['bg']}; margin: 0;
}}
QScrollBar::handle {{ background: {c['bg_lighter']}; border-radius: 3px; }}
QScrollBar::handle:hover {{ background: {c['fg_dim']}; }}
QScrollBar::handle:vertical {{ min-height: 20px; }}
QScrollBar::handle:horizontal {{ min-width: 20px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QToolTip {{
    color: {c['fg']}; background: {c['bg_light']};
    border: 1px solid {c['bg_lighter']};
}}
QPushButton#link {{ text-align: left; padding: 0 10px; }}
{_panel_rule(LOOK)}
"""


def _panel_rule(look):
    """The style sheet's rule for a `widgets.Panel`'s frame, by
    `look.panel`. Every kind keeps the 1px border's room, so a panel's
    content sits where it does under any look."""
    if look.panel == "card":
        return (f"QFrame#panel {{ background: {look.card}; "
                f"border: 1px solid {look.card}; "
                f"border-radius: {look.radius}px; }}")
    if look.panel == "open":
        return ("QFrame#panel { border: 1px solid transparent; "
                f"border-top-color: {look.panel_line}; }}")
    return (f"QFrame#panel {{ border: 1px solid {look.panel_line}; "
            f"border-radius: {look.radius}px; }}")


class TightStyle(QProxyStyle):
    """Fusion, with a checkbox's box no larger than what it paints.

    Fusion sizes a checkbox a few pixels wider than its indicator and
    text and several taller than its indicator, all empty. A spacing
    level is held between boxes (`spacing.py`), so that empty margin
    read as extra distance on a checkbox and on nothing else: one ROWS
    looked twice as far between checkbox rows as between fields. Here
    the box is the indicator, the label spacing and the text, as tall as
    the taller of the indicator and the text's line.

    A size hint rather than a layout-item rectangle, because a widget
    asks its style for the hint again whenever its text changes, and
    for the rectangle only once, at construction."""

    def sizeFromContents(self, kind, option, contents, widget=None):
        size = super().sizeFromContents(kind, option, contents, widget)
        if kind != QStyle.CT_CheckBox or not isinstance(
                option, QStyleOptionButton):
            return size
        # `contents` is the text's size; the rest is the indicator.
        width = self.pixelMetric(QStyle.PM_IndicatorWidth, option, widget)
        if option.text:
            width += self.pixelMetric(QStyle.PM_CheckBoxLabelSpacing,
                                      option, widget) + contents.width()
        height = max(self.pixelMetric(QStyle.PM_IndicatorHeight, option,
                                      widget), contents.height())
        return QSize(width, height)

    # Painting, by `LOOK`. Fusion draws every frame line in its
    # `outline`, the palette's Window darkened by 140, one colour for
    # every control, and offers no other lever for it: so a part is
    # painted with an option whose Window darkens to `LOOK.outline`
    # (`_outlined`), a checkbox indicator to `LOOK.check_outline` where
    # that is set. Sizes are not touched.

    @staticmethod
    def _outlined(option, outline=None):
        outline = outline or LOOK.outline
        if option is None or outline is None:
            return option
        made = type(option)(option)
        pal = QPalette(made.palette)
        pal.setColor(QPalette.Window, _undarken(outline))
        made.palette = pal
        return made

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == QStyle.PE_IndicatorCheckBox:
            if (LOOK.check == "accent" and option is not None
                    and option.state & QStyle.State_On):
                _accent_tick(option, painter)
                return
            option = self._outlined(option, LOOK.check_outline)
        else:
            option = self._outlined(option)
        super().drawPrimitive(element, option, painter, widget)

    def drawControl(self, element, option, painter, widget=None):
        if (element == QStyle.CE_HeaderLabel and option is not None
                and option.orientation == Qt.Horizontal):
            option = _header_label(option, self.pixelMetric(
                QStyle.PM_HeaderMargin, option, widget))
        if element in (QStyle.CE_HeaderSection, QStyle.CE_Header) \
                and option is not None:
            made = type(option)(option)
            pal = QPalette(made.palette)
            pal.setColor(QPalette.Button, QColor(LOOK.header))
            made.palette = pal
            option = made
        super().drawControl(element, self._outlined(option), painter,
                            widget)

    def drawComplexControl(self, element, option, painter, widget=None):
        option = self._outlined(option)
        if (element == QStyle.CC_Slider and option is not None
                and option.orientation == Qt.Horizontal
                and not option.upsideDown
                and option.subControls & QStyle.SC_SliderGroove):
            self._swapped_groove(option, painter, widget)
            rest = QStyleOptionSlider(option)
            rest.subControls = option.subControls & ~QStyle.SC_SliderGroove
            # Load-bearing: in one call Fusion's groove leaves the
            # painter shifted half a pixel, and the handle adds its own
            # half, landing on whole pixels. Drawn without the groove,
            # the handle sits half a pixel off, blurred and outlined
            # differently; this replays the groove's shift.
            painter.save()
            painter.translate(0.5, 0.5)
            super().drawComplexControl(element, rest, painter, widget)
            painter.restore()
            return
        super().drawComplexControl(element, option, painter, widget)

    def _swapped_groove(self, option, painter, widget):
        """A left-to-right slider's groove with its two parts' looks
        swapped: the part up to the handle in Fusion's unfilled look,
        the rest in its filled one, the handle left as Fusion draws it.

        Fusion fills from the Highlight colour and leaves the rest in
        one made from Button, which the handle is drawn from too, so no
        palette change swaps the two alone. Instead the groove is drawn
        twice, each time with the handle at its start, so that the
        drawing runs the whole length in one look: as it is, all
        unfilled; reversed, all filled. Each is shown on the other's
        side of where Fusion splits them, the handle's near edge. The
        handle is drawn after, over the split."""
        handle = self.subControlRect(QStyle.CC_Slider, option,
                                     QStyle.SC_SliderHandle, widget)
        split = handle.left() + 1
        whole = option.rect
        start = QRect(whole.left(), whole.top(), split - whole.left(),
                      whole.height())
        end = QRect(split, whole.top(), whole.right() - split + 1,
                    whole.height())
        # Reversed, the start is the maximum's place and the fill runs
        # from the handle's far edge to the groove's end.
        for reverse, side in ((False, start), (True, end)):
            look = QStyleOptionSlider(option)
            look.subControls = QStyle.SC_SliderGroove
            look.upsideDown = reverse
            look.sliderPosition = look.sliderValue = (
                option.maximum if reverse else option.minimum)
            painter.save()
            painter.setClipRect(side, Qt.IntersectClip)
            super().drawComplexControl(QStyle.CC_Slider, look, painter,
                                       widget)
            painter.restore()


def _header_label(option, margin):
    """A horizontal header label's option, its words `HEADER_GAP` from
    the lines either side.

    Fusion insets the label `margin` on every side of its section and
    draws the line between sections in a section's last
    `HEADER_LINE` pixels, inside that margin: words came `margin` from
    the line before them and touched their own. The last section has
    no line; the frame past its edge is the border there. Set here, on
    the label's own drawing, because `CE_Header` asks Fusion's own
    `subElementRect` for the label's place, past the proxy."""
    made = type(option)(option)
    last = option.position in (QStyleOptionHeader.End,
                               QStyleOptionHeader.OnlyOneSection)
    line = 0 if last else HEADER_LINE
    made.rect = option.rect.adjusted(HEADER_GAP - margin, 0,
                                     margin - HEADER_GAP - line, 0)
    return made


def _undarken(outline):
    """The Window colour Fusion darkens (by 140) into `outline`."""
    c = QColor(outline)
    h, s, v, _a = c.getHsv()
    return QColor.fromHsv(max(h, 0), s, min(255, round(v * 1.4)))


def _accent_tick(option, painter):
    """A checked checkbox's indicator as a box filled in `accent` with
    the tick in the window's colour; dimmed when disabled."""
    rect = QRectF(option.rect).adjusted(0.5, 0.5, -0.5, -0.5)
    fill = QColor(COLORS["accent"])
    if not option.state & QStyle.State_Enabled:
        fill = QColor(COLORS["fg_dim"])
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(QPen(fill, 1))
    painter.setBrush(fill)
    painter.drawRoundedRect(rect, 2, 2)
    pen = QPen(QColor(COLORS["bg"]), max(1.5, rect.width() / 7))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    w, h, x, y = rect.width(), rect.height(), rect.x(), rect.y()
    tick = QPainterPath(QPointF(x + w * 0.24, y + h * 0.52))
    tick.lineTo(QPointF(x + w * 0.43, y + h * 0.71))
    tick.lineTo(QPointF(x + w * 0.77, y + h * 0.31))
    painter.drawPath(tick)
    painter.restore()


def apply(app: QApplication, colors=COLORS):
    """Fusion (as `TightStyle`), the palette, the body font, the style
    sheet and the dark colour scheme, on `app`. Once, before the first
    window. The look is `LOOK`, once `use_look` has read `LOOK_ENV`."""
    use_look()
    app.setStyle(TightStyle(QStyleFactory.create("Fusion")))
    app.setPalette(palette(colors))
    app.setFont(font("body"))
    app.setStyleSheet(style_sheet(colors))
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):
        hints.setColorScheme(Qt.ColorScheme.Dark)
