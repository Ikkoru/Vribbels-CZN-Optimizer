"""Hover tips: one popup for the whole window, timed and placed as the
Tk build's `ui.utils.tooltip.Tooltip` does it, in place of `QToolTip`.

**Why not `QToolTip`.** Its timing is the style's, and unlike Tk's: it
waits until the pointer has stood still (`SH_ToolTip_WakeUpDelay`,
restarted by every move), then for a while after a tip answers any
hover almost at once, so the same hover is slow one time and quick the
next. Where Windows' "fade tooltips" setting is on it fades in, which
reads as a blink, and a tip asked for while the last one is fading out
can be lost, so a few quick hovers in a row end with no tip. It sits
below and right of the pointer, over what the pointer moves onto next.

**How a tip is driven.** A tip target is a widget, or a part of one
(a span of text, a table heading, a run in a list row). Its owner calls
`TIPS.hover(owner, text, key)` as the pointer comes onto the part and
`TIPS.leave(owner)` as it goes; `track` does that for a whole widget
from its Enter and Leave. The tip goes up `DELAY_MS` after the pointer
came onto the part, wherever the pointer is by then, and stays put
until the pointer leaves the part, or a click, the wheel or Escape
dismisses it. Moving within the part changes nothing; moving onto
another part starts the delay again.

**Every owner eats `QEvent.ToolTip`.** Qt still sends it after its own
delay, and a widget left to answer it shows a `QToolTip` beside this
popup. `track`'s filter eats it for a widget; a widget that hovers its
parts eats it in its own event handler.
"""

import shiboken6
from PySide6 import QtGui
from PySide6.QtCore import QEvent, QObject, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import (QAbstractTextDocumentLayout, QColor, QCursor,
                           QPainter, QPalette, QTextDocument)
from PySide6.QtWidgets import QApplication, QWidget

from views.palette import COLORS

# The Tk build's `Tooltip` figures, which this matches: the hover delay,
# the width past which a tip's words wrap, how far the tip's corner sits
# from the pointer, and how far outside the window a tip may sit.
DELAY_MS = 400
WRAP_PX = 330
OFFSET_X = 0
OFFSET_Y = 10
EDGE = 1
# The tip's words against its border, on all four sides.
PAD = 4
BORDER = 1

# What dismisses a tip that is up or waiting, from anywhere in the app.
DISMISS = {QEvent.MouseButtonPress, QEvent.MouseButtonDblClick,
           QEvent.Wheel}


def place(size, pointer, client, frame):
    """Where a tip of `size` goes for the pointer at `pointer`: its
    BOTTOM-RIGHT corner `OFFSET_X`, `OFFSET_Y` above and left of the
    pointer, so it never covers what the pointer moves onto next.

    Held inside the window, `client` its inside and `frame` the whole of
    it: the title bar counts, so a tip beside the first row has
    somewhere to go above it. `EDGE` all round, so a tip beside a
    control at the very edge is not shoved back over it. A tip larger
    than the window keeps its top-left corner inside."""
    width, height = size.width(), size.height()
    x = pointer.x() - OFFSET_X - width
    y = pointer.y() - OFFSET_Y - height
    x = max(client.left() - EDGE,
            min(x, client.left() + client.width() - width + EDGE))
    y = max(frame.top() - EDGE,
            min(y, client.top() + client.height() - height + EDGE))
    return QPoint(x, y)


class Popup(QWidget):
    """The tip itself: its words, plain or rich text, wrapped past
    `WRAP_PX`, on the tip ground inside a border. Painted from a text
    document, so a plain tip and a rich one (`checklist_tab.tip_html`'s
    two columns) are sized and drawn alike."""

    def __init__(self, colors=COLORS):
        # Input passes through: a tip held inside the window can land
        # under the pointer, and one that took it would make the owner
        # see Leave, drop the tip, see Enter and raise it again.
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint
                         | Qt.WindowTransparentForInput)
        self.setObjectName("tip_popup")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.ground = QColor(colors["bg_light"])
        self.border = QColor(colors["bg_lighter"])
        self.ink = QColor(colors["fg"])
        # The ground before the first paint, so a tip never shows the
        # window's default colour for a frame.
        pal = self.palette()
        pal.setColor(QPalette.Window, self.ground)
        self.setPalette(pal)
        self.setAutoFillBackground(True)
        self.doc = QTextDocument(self)
        self.doc.setDocumentMargin(0)
        self.text = ""

    def set_text(self, text):
        """Lay `text` out and size the tip to it."""
        self.text = text
        self.doc.setDefaultFont(QApplication.font())
        if QtGui.Qt.mightBeRichText(text):
            self.doc.setHtml(text)
        else:
            self.doc.setPlainText(text)
        self.doc.setTextWidth(-1)
        if self.doc.idealWidth() > WRAP_PX:
            self.doc.setTextWidth(WRAP_PX)
        inset = 2 * (PAD + BORDER)
        width = int(self.doc.idealWidth() + 0.999)
        height = int(self.doc.size().height() + 0.999)
        self.resize(QSize(width + inset, height + inset))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.ground)
        painter.setPen(self.border)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.translate(PAD + BORDER, PAD + BORDER)
        context = QAbstractTextDocumentLayout.PaintContext()
        context.palette.setColor(QPalette.Text, self.ink)
        self.doc.documentLayout().draw(painter, context)
        painter.end()


class Tips(QObject):
    """The one tip of the app: which part it is for, its delay, and the
    popup. `TIPS` is the instance; see the module's docstring."""

    def __init__(self):
        super().__init__()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(DELAY_MS)
        self.timer.timeout.connect(self.show_now)
        self.owner = None
        self.key = None
        self.text = None
        self.popup = None
        self.watching = False

    def hover(self, owner, text, key=None):
        """The pointer is on the part `key` of `owner`, whose tip is
        `text`: a string, or a callable answering one when the tip goes
        up. `key` defaults to `text`. An empty `text` is the pointer on
        a part with no tip, and takes down any tip of `owner`'s."""
        if not text:
            self.leave(owner)
            return
        key = text if key is None else key
        if self.owner is owner and self.key == key:
            return
        self.hide()
        self.owner, self.key, self.text = owner, key, text
        self._watch(True)
        self.timer.start()

    def leave(self, owner):
        """The pointer has left `owner`, or every part of it that tips."""
        if self.owner is owner:
            self.hide()

    def hide(self):
        """No tip, up or waiting."""
        self.timer.stop()
        self.owner = self.key = self.text = None
        if self.popup is not None:
            self.popup.hide()
        self._watch(False)

    def shown(self):
        """The text of the tip that is up, or ""."""
        if self.popup is None or not self.popup.isVisible():
            return ""
        return self.popup.text

    def show_now(self):
        """Put the waiting tip up now: what the delay ends in, public for
        a check, which has no pointer to wait with."""
        self.timer.stop()
        owner = self.owner
        if owner is None or not shiboken6.isValid(owner) or \
                not owner.isVisible():
            self.hide()
            return
        text = self.text() if callable(self.text) else self.text
        if not text:
            return
        if self.popup is None:
            self.popup = Popup()
        popup = self.popup
        popup.set_text(text)
        window = owner.window()
        popup.move(place(popup.size(), QCursor.pos(), window.geometry(),
                         window.frameGeometry()))
        popup.show()
        popup.raise_()

    def _watch(self, on):
        """The app-wide filter that dismisses a tip, only while there is
        one up or waiting: it sees every event while installed."""
        if on != self.watching:
            app = QApplication.instance()
            if on:
                app.installEventFilter(self)
            else:
                app.removeEventFilter(self)
            self.watching = on

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind in DISMISS or (kind == QEvent.KeyPress
                               and event.key() == Qt.Key_Escape):
            self.hide()
        return False


TIPS = Tips()


class _Track(QObject):
    """`track`'s filter: a widget's own tip (`toolTip()`) on Enter, gone
    on Leave, and Qt's `QToolTip` never."""

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Enter:
            TIPS.hover(watched, watched.toolTip, key=watched)
        elif kind == QEvent.Leave:
            TIPS.leave(watched)
        elif kind == QEvent.ToolTip:
            return True
        return False


_TRACK = _Track()


def track(widget):
    """Show `widget`'s `toolTip()` as its tip, read when the tip goes up.
    Installing it twice installs it once."""
    widget.installEventFilter(_TRACK)
    return widget
