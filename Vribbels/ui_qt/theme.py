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

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import (QApplication, QProxyStyle, QStyle,
                               QStyleFactory, QStyleOptionButton)

from views.palette import COLORS

# (face, points, bold). `docs/ui_styles.md`, *Fonts in use*.
FONTS = {
    # Body text everywhere, the application's default.
    "body": ("Segoe UI", 9, False),
    # Panels of running prose: the Capture Log, Setup Instructions,
    # How Gear Score Works, the settings notice.
    "prose": ("Segoe UI Variable Small", 11, False),
    # A tab's heading.
    "heading": ("Segoe UI", 14, True),
    # Rows read rather than scanned: the Checklist, Galactic Disaster,
    # Epione.
    "reading": ("Segoe UI", 10, False),
    # Setup Status; Capture's `Ready`.
    "status": ("Segoe UI", 11, False),
    # ASCII tables where each character is one cell.
    "mono": ("Consolas", 10, False),
}

# Every scrollbar's thickness, arrows included, in logical pixels: the
# Tk shell's `SCROLLBAR_WIDTH`.
SCROLLBAR_WIDTH = 12


def font(name):
    """The named font of `FONTS` as a QFont."""
    face, points, bold = FONTS[name]
    made = QFont(face, points)
    made.setBold(bold)
    return made


def palette(colors=COLORS):
    """The application's QPalette, from the colour names."""
    c = {name: QColor(value) for name, value in colors.items()}
    pal = QPalette()
    roles = {
        QPalette.Window: c["bg"],
        QPalette.WindowText: c["fg"],
        # Lists, tables and text fields: a step lighter than the window,
        # as the Tk lists stand on it.
        QPalette.Base: c["bg_light"],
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
QFrame#panel {{ border: 1px solid {c['bg_lighter']}; border-radius: 3px; }}
"""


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


def apply(app: QApplication, colors=COLORS):
    """Fusion (as `TightStyle`), the palette, the body font, the style
    sheet and the dark colour scheme, on `app`. Once, before the first
    window."""
    app.setStyle(TightStyle(QStyleFactory.create("Fusion")))
    app.setPalette(palette(colors))
    app.setFont(font("body"))
    app.setStyleSheet(style_sheet(colors))
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):
        hints.setColorScheme(Qt.ColorScheme.Dark)
