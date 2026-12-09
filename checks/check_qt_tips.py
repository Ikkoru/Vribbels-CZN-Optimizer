"""Everything in the Qt build that carries a tooltip says so: its words
underlined and the question-arrow pointer over it, as the Tk build's
`Tooltip.mark` does. A tip nobody knows about is a tip nobody reads,
and an unmarked one looks exactly like no tip at all.

**Two halves.** The source: no `setToolTip` in `ui_qt/` outside
`widgets.set_tip` and `widgets.tip_format`, which mark what they give a
tip to. The window: every tab built over a copy of the settings and
the newest snapshot, a combatant selected so the card's spans carry
their tips, and then

- every label and button with a tip underlined, `TIP_CURSOR` over it;
- no field (a spin box, a dropdown, a text field) with a tip of its
  own: its caption carries it;
- every span of a `TipText` with a tip underlined, and the pointer
  `TIP_CURSOR` over it and the text cursor off it;
- every table heading with a tip underlined, and the pointer
  `TIP_CURSOR` over it and the arrow over a heading without one.

**And the tip itself** (`ui_qt.tips`), timed and placed as Tk's
`Tooltip`: its figures are Tk's; the pointer onto a span or a heading
arms that part's tip, and moving within it does not restart the delay;
the pointer onto a tipped widget, again and again, arms the full delay
every time and puts the tip up every time, its bottom-right corner
above the pointer; leaving, a click and Escape take it down; and Qt's
own tooltip event never shows a `QToolTip`. The source half also holds
`ui_qt/` to no `QToolTip` at all.
"""

import ast
import tempfile
from pathlib import Path

from ._harness import SOURCE_ROOT, add_source_to_path, newest_snapshot, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "every Qt tooltip is marked, and shows as Tk's does"

# The functions allowed to call `setToolTip`: they mark what they tip.
MARKERS = {("widgets.py", "set_tip"), ("widgets.py", "tip_format")}


def _bare_tips():
    """What `ui_qt/`'s source does with tips that it should not, a
    complaint each: `setToolTip` outside `MARKERS`, and any use of
    `QToolTip`."""
    found = []
    for path in sorted((SOURCE_ROOT / "ui_qt").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        owners = {}
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for node in ast.walk(fn):
                    owners.setdefault(id(node), fn.name)
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "setToolTip"
                    and (path.name, owners.get(id(node))) not in MARKERS):
                found.append(f"{path.name}:{node.lineno} calls setToolTip: "
                             f"give tips with `widgets.set_tip` or "
                             f"`widgets.tip_format`, which mark them.")
            if (isinstance(node, ast.Name) and node.id == "QToolTip") or \
                    (isinstance(node, ast.alias) and node.name == "QToolTip"):
                found.append(f"{path.name}:{getattr(node, 'lineno', '?')} "
                             f"uses QToolTip: tips show through "
                             f"`ui_qt.tips`, timed and placed as Tk's.")
    return found


def _build(work):
    import shutil

    from app_core import AppCore
    from ui_qt.main_window import MainWindow
    from views import shell

    data, defaults = scratch_data(work)
    core = AppCore(data, defaults)
    newest = newest_snapshot()
    if newest is not None:
        copy = Path(work) / Path(newest).name
        shutil.copyfile(newest, copy)
        core.load(str(copy))
    window = MainWindow(core, quiet=True)
    window.show()
    window.resize(shell.WINDOW_W, shell.WINDOW_H)
    for key, slot in window.slots.items():
        window.tabs.setCurrentWidget(slot.holder)
        pump()
        window.build_tab(key)
        pump(20)
    return window


def _move(widget, point):
    """A mouse move with no button held, delivered to `widget`."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    event = QMouseEvent(QMouseEvent.Type.MouseMove, QPointF(point),
                        QPointF(widget.mapToGlobal(point)), Qt.NoButton,
                        Qt.NoButton, Qt.NoModifier)
    QApplication.sendEvent(widget, event)


def _armed(owner, tip, what):
    """The pointer has just moved onto `what`, a part of `owner`: its
    tip `tip` armed, or none of `owner`'s when it has none."""
    from ui_qt.tips import TIPS
    if tip:
        if TIPS.owner is not owner or TIPS.text != tip:
            return [f"the pointer onto {what} armed {TIPS.text!r}, not its "
                    f"tip."]
    elif TIPS.owner is owner:
        return [f"the pointer onto {what}, which has no tip, armed "
                f"{TIPS.text!r}."]
    return []


def _no_restart(owner, at, what):
    """Moving within `what`, armed at `at` of `owner`, keeps the delay
    running rather than starting it again, as Tk's does: Tk arms on the
    way in and not on each move."""
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    from ui_qt.tips import DELAY_MS, TIPS
    QTest.qWait(150)
    _move(owner, at + QPoint(1, 0))
    left = TIPS.timer.remainingTime()
    if TIPS.owner is owner and TIPS.timer.isActive() and \
            left > DELAY_MS - 100:
        return [f"moving within {what} started its tip's delay again "
                f"({left} ms to go of {DELAY_MS})."]
    return []


def _no_qtooltip(widget, at, what):
    """Qt's own tooltip event at `at` of `widget` shows no QToolTip."""
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtWidgets import QApplication, QToolTip
    QToolTip.hideText()
    QApplication.sendEvent(widget, QHelpEvent(QEvent.ToolTip, at,
                                              widget.mapToGlobal(at)))
    pump()
    shown = QToolTip.text()
    QToolTip.hideText()
    if shown:
        return [f"Qt's tooltip event over {what} showed a QToolTip "
                f"({shown[:40]!r}) beside the tip."]
    return []


def _figures():
    """The tip's figures are Tk's, and `place` puts its corner where
    Tk's `_place` does, inside the window."""
    from PySide6.QtCore import QPoint, QRect, QSize

    from ui.utils import tooltip as tk_tip
    from ui_qt import tips
    out = []
    for name, qt, tk in (("delay", tips.DELAY_MS, tk_tip.Tooltip.DELAY_MS),
                         ("wrap", tips.WRAP_PX, tk_tip.Tooltip.WRAP_PX),
                         ("offset across", tips.OFFSET_X, tk_tip.OFFSET_X),
                         ("offset down", tips.OFFSET_Y, tk_tip.OFFSET_Y),
                         ("edge", tips.EDGE, tk_tip.EDGE)):
        if qt != tk:
            out.append(f"the tip's {name} is {qt}, where the Tk build's is "
                       f"{tk}.")
    client, frame = QRect(100, 130, 800, 600), QRect(92, 100, 816, 638)
    for size, pointer, want, case in (
            (QSize(200, 50), QPoint(500, 400),
             QPoint(500 - tips.OFFSET_X - 200, 400 - tips.OFFSET_Y - 50),
             "in the open"),
            (QSize(200, 50), QPoint(110, 135),
             QPoint(100 - tips.EDGE, 100 - tips.EDGE),
             "by the window's top-left corner, the title bar counted"),
            (QSize(200, 50), QPoint(2000, 2000),
             QPoint(900 - 200 + tips.EDGE, 730 - 50 + tips.EDGE),
             "past the window's bottom-right corner")):
        got = tips.place(size, pointer, client, frame)
        if got != want:
            out.append(f"a tip {case} goes at ({got.x()}, {got.y()}), not "
                       f"({want.x()}, {want.y()}).")
    return out


def _hover_behaves(holder, window):
    """A tipped widget hovered again and again, as the maintainer does:
    each time the full delay, then the tip, its corner above-left of the
    pointer; gone when the pointer leaves, on a click and on Escape; and
    no QToolTip from Qt's own tooltip event."""
    import time

    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QCursor, QKeyEvent, QMouseEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import (QAbstractButton, QApplication, QLabel,
                                   QWidget)

    from ui_qt import tips
    from ui_qt.tips import TIPS
    out = []
    room = tips.WRAP_PX + 2 * (tips.PAD + tips.BORDER) + 20
    tipped = [w for w in holder.findChildren(QWidget)
              if isinstance(w, (QLabel, QAbstractButton)) and w.toolTip()
              and w.isVisible()]
    if not tipped:
        return ["no visible widget with a tip to hover."], 0
    client = window.geometry()

    def open_(widget):
        at = widget.mapToGlobal(widget.rect().center())
        return at.x() - client.left() > room and \
            at.y() - client.top() > 120
    target = next((w for w in tipped if open_(w)), tipped[0])
    who = _who(target)
    centre = target.rect().center()
    bar = window.tabs.tabBar()
    for turn in range(1, 6):
        QTest.mouseMove(bar, QPoint(2, 2))
        pump()
        if TIPS.shown() or TIPS.timer.isActive():
            out.append(f"hover {turn}: the tip of {who} stayed up or armed "
                       f"after the pointer left it.")
            break
        QTest.mouseMove(target, centre)
        pump()
        if TIPS.owner is not target or not TIPS.timer.isActive():
            out.append(f"hover {turn}: the pointer onto {who} armed no tip.")
            break
        left = TIPS.timer.remainingTime()
        if TIPS.shown() or left < tips.DELAY_MS - 100:
            out.append(f"hover {turn}: the tip of {who} was due in {left} "
                       f"ms, not after the full {tips.DELAY_MS}.")
        start = time.perf_counter()
        while not TIPS.shown() and time.perf_counter() - start < 3:
            QTest.qWait(10)
        if TIPS.shown() != target.toolTip():
            out.append(f"hover {turn}: the tip of {who} did not go up "
                       f"(showing {TIPS.shown()!r}).")
            break
        if open_(target):
            box = TIPS.popup.geometry()
            corner = QPoint(box.right() + 1, box.bottom() + 1)
            want = QCursor.pos() - QPoint(tips.OFFSET_X, tips.OFFSET_Y)
            if corner != want:
                out.append(f"hover {turn}: the tip's bottom-right corner "
                           f"sat at ({corner.x()}, {corner.y()}), not "
                           f"({want.x()}, {want.y()}), above-left of the "
                           f"pointer.")
    for name, dismiss in (
            ("a click", lambda: QApplication.sendEvent(holder, QMouseEvent(
                QEvent.MouseButtonPress, QPointF(1, 1),
                QPointF(holder.mapToGlobal(QPoint(1, 1))), Qt.LeftButton,
                Qt.LeftButton, Qt.NoModifier))),
            ("Escape", lambda: QApplication.sendEvent(window, QKeyEvent(
                QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier)))):
        QTest.mouseMove(bar, QPoint(2, 2))
        QTest.mouseMove(target, centre)
        pump()
        TIPS.show_now()
        dismiss()
        pump()
        if TIPS.shown():
            out.append(f"{name} left the tip of {who} up.")
    out.extend(_no_qtooltip(target, centre, who))
    QTest.mouseMove(bar, QPoint(2, 2))
    TIPS.hide()
    return out, 1


def _who(widget):
    return (f"{type(widget).__name__} {widget.objectName() or ''}"
            f"{' ' + repr(widget.text()[:30]) if hasattr(widget, 'text') else ''}"
            ).strip()


def _widgets_marked(window):
    from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView,
                                   QLabel, QWidget)

    from ui_qt.widgets import TIP_CURSOR, TipText
    out, seen = [], 0
    for widget in window.findChildren(QWidget):
        if not widget.toolTip() or isinstance(widget, TipText):
            continue
        seen += 1
        if isinstance(widget, (QLabel, QAbstractButton)):
            words = bool(getattr(widget, "text", lambda: "")())
            if words and not widget.font().underline():
                out.append(f"{_who(widget)} carries a tip and is not "
                           f"underlined.")
            if widget.cursor().shape() != TIP_CURSOR:
                out.append(f"{_who(widget)} carries a tip and the pointer "
                           f"over it is {widget.cursor().shape()}, not the "
                           f"question arrow.")
        elif not isinstance(widget, QAbstractItemView):
            out.append(f"{_who(widget)} carries a tip of its own: a field's "
                       f"caption carries it.")
    return out, seen


def _spans_marked(window):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QTextCursor

    from ui_qt.widgets import TIP_CURSOR, TipText
    out, seen = [], 0
    for text in window.findChildren(TipText):
        if not text.isVisible():
            continue
        block = text.document().begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                fmt = fragment.charFormat()
                if fmt.toolTip():
                    seen += 1
                    words = fragment.text()
                    if not fmt.fontUnderline():
                        out.append(f"the span {words[:30]!r} carries a tip "
                                   f"and is not underlined.")
                    cursor = QTextCursor(text.document())
                    cursor.setPosition(fragment.position()
                                       + len(words) // 2)
                    at = text.cursorRect(cursor).center()
                    _move(text.viewport(), at)
                    if text.viewport().cursor().shape() != TIP_CURSOR:
                        out.append(f"the pointer over the span "
                                   f"{words[:30]!r} is not the question "
                                   f"arrow.")
                    out.extend(_armed(text.viewport(), fmt.toolTip(),
                                      f"the span {words[:30]!r}"))
                    if seen == 1:
                        out.extend(_no_restart(text.viewport(), at,
                                               f"the span {words[:30]!r}"))
                        out.extend(_no_qtooltip(text.viewport(), at,
                                                f"the span {words[:30]!r}"))
                it += 1
            block = block.next()
        if seen:
            _move(text.viewport(), text.viewport().rect().bottomRight())
            if text.viewport().cursor().shape() != Qt.IBeamCursor:
                out.append("the pointer off a TipText's tips stays the "
                           "question arrow.")
    return out, seen


def _headings_marked(window):
    from PySide6.QtCore import QPoint, Qt

    from ui_qt.tables import KeyedTableView
    from ui_qt.widgets import TIP_CURSOR
    out, seen, hovered = [], 0, [0]
    for view in window.findChildren(KeyedTableView):
        model, header = view.model(), view.horizontalHeader()
        if not header.isVisible():
            continue
        for section in range(model.columnCount()):
            title = model.headerData(section, Qt.Horizontal, Qt.DisplayRole)
            tipped = bool(model.headerData(section, Qt.Horizontal,
                                           Qt.ToolTipRole))
            font = model.headerData(section, Qt.Horizontal, Qt.FontRole)
            underlined = bool(font is not None and font.underline())
            if tipped:
                seen += 1
            if tipped != underlined:
                out.append(f"the heading {title!r} "
                           f"{'carries a tip and is not' if tipped else 'is'}"
                           f" underlined.")
            x = header.sectionViewportPosition(section) + \
                header.sectionSize(section) // 2
            if not 0 <= x < header.viewport().width():
                # Scrolled into view: the tipped headings may sit past
                # the view's right edge.
                header.setOffsetToSectionPosition(section)
                pump()
                x = header.sectionViewportPosition(section) + \
                    min(header.sectionSize(section),
                        header.viewport().width()) // 2
            if not 0 <= x < header.viewport().width():
                out.append(f"the heading {title!r} could not be scrolled "
                           f"into view to read the pointer over it.")
                continue
            if tipped:
                hovered[0] += 1
            _move(header.viewport(), QPoint(x, header.height() // 2))
            shape = header.viewport().cursor().shape()
            if tipped and shape != TIP_CURSOR:
                out.append(f"the pointer over the heading {title!r} is not "
                           f"the question arrow.")
            if not tipped and shape == TIP_CURSOR:
                out.append(f"the pointer over the heading {title!r}, which "
                           f"has no tip, is the question arrow.")
            tip = model.headerData(section, Qt.Horizontal, Qt.ToolTipRole)
            out.extend(_armed(header.viewport(), tip,
                              f"the heading {title!r}"))
            if tipped and hovered[0] == 1:
                out.extend(_no_qtooltip(
                    header.viewport(), QPoint(x, header.height() // 2),
                    f"the heading {title!r}"))
    if seen and not hovered[0]:
        out.append("no heading with a tip was hovered, so the pointer over "
                   "one was not read.")
    return out, seen


def _check(work):
    window = _build(work)
    out, seen = _figures(), {}
    # Each tab shown in turn: a span's place and a heading's pointer
    # are read off a laid-out, visible page.
    for key, slot in window.slots.items():
        window.tabs.setCurrentWidget(slot.holder)
        pump(20)
        if key == "heroes":
            heroes = window.tab("heroes")
            if heroes is not None and heroes.model.rowCount():
                heroes.list.selectRow(0)
                pump(50)
        for name, step in (("widgets", _widgets_marked),
                           ("TipText spans", _spans_marked),
                           ("table headings", _headings_marked)):
            found, count = step(slot.holder)
            out.extend(f"{key}: {text}" for text in found)
            seen[name] = seen.get(name, 0) + count
        if key == "setup":
            found, _count = _hover_behaves(slot.holder, window)
            out.extend(f"{key}: {text}" for text in found)
    from ui_qt.tips import TIPS
    TIPS.hide()
    notes = [f"no {name} with a tip were found, so their marks were not "
             f"read" for name, count in seen.items() if not count]
    window.close()
    return {"failures": out, "notes": notes}


def run():
    require_qt()
    add_source_to_path()
    out = _bare_tips()
    got = in_qt("checks.check_qt_tips:_check",
                args=(tempfile.mkdtemp(prefix="qt_tips_"),))
    for text in got["notes"]:
        note(text)
    return out + got["failures"]


# A fault in a method that calls zero-argument `super()`, which a text
# fault cannot recompile: it wraps the method instead.

def _span_pointer_left():
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QTextEdit

    from ui_qt import widgets

    def viewport_event(self, event):
        if event.type() == QEvent.MouseMove:
            return QTextEdit.viewportEvent(self, event)
        return made(self, event)

    made = widgets.TipText.viewportEvent
    widgets.TipText.viewportEvent = viewport_event


def _heading_pointer_left():
    from PySide6.QtCore import QEvent, Qt

    from ui_qt import tables

    def event_filter(self, watched, event):
        handled = made(self, watched, event)
        if watched is self.horizontalHeader().viewport() and \
                event.type() == QEvent.MouseMove:
            watched.setCursor(Qt.ArrowCursor)
        return handled

    made = tables.KeyedTableView.eventFilter
    tables.KeyedTableView.eventFilter = event_filter


def _span_tip_left():
    from PySide6.QtCore import QEvent

    from ui_qt import widgets
    from ui_qt.tips import TIPS

    def viewport_event(self, event):
        handled = made(self, event)
        if event.type() == QEvent.MouseMove:
            TIPS.leave(self.viewport())
        return handled

    made = widgets.TipText.viewportEvent
    widgets.TipText.viewportEvent = viewport_event


def _span_qtooltip():
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QTextEdit

    from ui_qt import widgets

    def viewport_event(self, event):
        if event.type() == QEvent.ToolTip:
            return QTextEdit.viewportEvent(self, event)
        return made(self, event)

    made = widgets.TipText.viewportEvent
    widgets.TipText.viewportEvent = viewport_event


def _heading_tip_left():
    from PySide6.QtCore import QEvent

    from ui_qt import tables
    from ui_qt.tips import TIPS

    def event_filter(self, watched, event):
        handled = made(self, watched, event)
        if watched is self.horizontalHeader().viewport() and \
                event.type() == QEvent.MouseMove:
            TIPS.leave(watched)
        return handled

    made = tables.KeyedTableView.eventFilter
    tables.KeyedTableView.eventFilter = event_filter


def _heading_qtooltip():
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QTableView

    from ui_qt import tables

    def event_filter(self, watched, event):
        if watched is self.horizontalHeader().viewport() and \
                event.type() == QEvent.ToolTip:
            return QTableView.eventFilter(self, watched, event)
        return made(self, watched, event)

    made = tables.KeyedTableView.eventFilter
    tables.KeyedTableView.eventFilter = event_filter


FAULTS = [
    ("the tip's delay is not Tk's",
     "ui_qt.tips:DELAY_MS",
     "DELAY_MS = 400", "DELAY_MS = 700",
     "where the Tk build's is"),
    ("the tip below-right of the pointer",
     "ui_qt.tips:place",
     "    x = pointer.x() - OFFSET_X - width\n"
     "    y = pointer.y() - OFFSET_Y - height\n",
     "    x = pointer.x() + OFFSET_X\n"
     "    y = pointer.y() + OFFSET_Y\n",
     "goes at"),
    ("the live tip placed off the pointer",
     "ui_qt.tips:Tips.show_now",
     "        popup.move(place(popup.size(), QCursor.pos(), "
     "window.geometry(),\n",
     "        popup.move(place(popup.size(), QCursor.pos() + QPoint(0, 40), "
     "window.geometry(),\n",
     "above-left of the pointer"),
    ("a recent tip shortens the delay, as QToolTip's does",
     "ui_qt.tips:Tips.hover",
     "        self.timer.start()\n",
     "        self.timer.start(20 if self.popup is not None else DELAY_MS)\n",
     "not after the full"),
    ("moving within a part restarts the delay",
     "ui_qt.tips:Tips.hover",
     "        if self.owner is owner and self.key == key:\n"
     "            return\n", "",
     "started its tip's delay again"),
    ("the tip stays when the pointer leaves",
     "ui_qt.tips:Tips.leave",
     "        if self.owner is owner:\n            self.hide()\n",
     "        pass\n",
     "stayed up or armed"),
    ("a click and Escape leave the tip up",
     "ui_qt.tips:Tips.eventFilter",
     "            self.hide()\n", "            pass\n",
     "left the tip"),
    ("set_tip gives no hover",
     "ui_qt.widgets:set_tip",
     "    track(widget)\n", "",
     "armed no tip"),
    ("a widget shows Qt's QToolTip",
     "ui_qt.tips:_Track.eventFilter",
     "        elif kind == QEvent.ToolTip:\n            return True\n", "",
     "showed a QToolTip"),
    ("the pointer onto a span arms nothing", _span_tip_left, None, None,
     "the pointer onto the span"),
    ("a span shows Qt's QToolTip", _span_qtooltip, None, None,
     "over the span"),
    ("the pointer onto a heading arms nothing", _heading_tip_left, None,
     None, "the pointer onto the heading"),
    ("a heading shows Qt's QToolTip", _heading_qtooltip, None, None,
     "over the heading"),
    ("set_tip leaves the words plain",
     "ui_qt.widgets:set_tip",
     "    if font.underline() != bool(text):\n",
     "    if False:\n",
     "is not underlined"),
    ("set_tip leaves the pointer",
     "ui_qt.widgets:set_tip",
     "        widget.setCursor(TIP_CURSOR)\n",
     "        pass\n",
     "not the question arrow"),
    ("a span's tip not underlined",
     "ui_qt.widgets:tip_format",
     "    fmt.setFontUnderline(bool(text))\n", "",
     "carries a tip and is not underlined"),
    ("the pointer over a span unchanged", _span_pointer_left, None, None,
     "pointer over the span"),
    ("a heading's tip not underlined",
     "ui_qt.tables:KeyedTable.headerData",
     "        if role == Qt.FontRole and self.tips(self.columns[section][0]):\n",
     "        if False:\n",
     "carries a tip and is not underlined"),
    ("the pointer over a heading unchanged", _heading_pointer_left, None,
     None, "pointer over the heading"),
    ("a tab's tip given bare",
     "ui_qt.setup_tab:SetupTab._restore_panel",
     "        set_tip(self.follow, FOLLOW_TIP)\n",
     "        self.follow.setToolTip(FOLLOW_TIP)\n",
     "carries a tip and is not underlined"),
    ("a field given a tip",
     "ui_qt.setup_tab:SetupTab._settings_panel",
     "        left.addWidget(label(SCALE_NOTE, frame, tone=\"fg_dim\"))\n",
     "        left.addWidget(label(SCALE_NOTE, frame, tone=\"fg_dim\"))\n"
     "        self.scale_box.setToolTip(\"probe\")\n",
     "a field's caption carries it"),
]
