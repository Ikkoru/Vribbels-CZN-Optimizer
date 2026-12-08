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
"""

import ast
import tempfile
from pathlib import Path

from ._harness import SOURCE_ROOT, add_source_to_path, newest_snapshot, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "every Qt tooltip is marked"

# The functions allowed to call `setToolTip`: they mark what they tip.
MARKERS = {("widgets.py", "set_tip"), ("widgets.py", "tip_format")}


def _bare_tips():
    """`setToolTip` calls in `ui_qt/` outside `MARKERS`, as
    "file:line" strings."""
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
                found.append(f"{path.name}:{node.lineno}")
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
    if seen and not hovered[0]:
        out.append("no heading with a tip was hovered, so the pointer over "
                   "one was not read.")
    return out, seen


def _check(work):
    window = _build(work)
    out, seen = [], {}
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
    notes = [f"no {name} with a tip were found, so their marks were not "
             f"read" for name, count in seen.items() if not count]
    window.close()
    return {"failures": out, "notes": notes}


def run():
    require_qt()
    add_source_to_path()
    out = [f"{at} calls setToolTip: give tips with `widgets.set_tip` or "
           f"`widgets.tip_format`, which mark them." for at in _bare_tips()]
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


FAULTS = [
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
