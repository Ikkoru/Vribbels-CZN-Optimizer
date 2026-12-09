"""The Qt Galactic Disaster tab, built in a window over a copy of the
settings and the newest snapshot, at the default size, offscreen, at
every UI scale.

**The Tk tab's assertions, by name** (`check_tabs_build`):
`_disaster_rows_light` with `_disaster_variants_drawn`, and
`_disaster_pages_move_when_finished`. Both draw hand-made `Board`s, so
they hold the drawing whatever the snapshot holds.

**What the Qt tab adds**: each open page its longest line wide and an
even share of the rest, and a refresh while the tab is hidden waits
for it to be shown.
"""

import tempfile

from ._harness import add_source_to_path, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "the Qt Galactic Disaster tab"

SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)

_SAID = []


def _build(work):
    import shutil
    from pathlib import Path

    from app_core import AppCore
    from ui_qt.main_window import MainWindow
    from views import shell

    from ._harness import newest_snapshot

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
    window.tabs.setCurrentWidget(window.slots["disaster"].holder)
    pump()
    return window, window.tab("disaster")


def _lines(text):
    doc = text.document()
    return [doc.findBlockByNumber(n).text() for n in range(doc.blockCount())]


def _format(text, line, column):
    """The character format at `column` of block `line`."""
    from PySide6.QtGui import QTextCursor
    block = text.document().findBlockByNumber(line)
    cursor = QTextCursor(text.document())
    cursor.setPosition(block.position() + column)
    cursor.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
    return cursor.charFormat()


def _ink(text, line, column):
    return _format(text, line, column).foreground().color().name().lower()


def _named(tone):
    from views.palette import COLORS
    return COLORS.get(tone, tone).lower()


def _top(text, line):
    return text.document().findBlockByNumber(line).blockFormat().topMargin()


# ------------------------------------------------------------ the checks

def _disaster_rows_light(window, tab):
    """A requirement's Equipment name is red, a combatant's purple and
    its button's words a green line of their own, lit or not; on its
    Event the rest of its words are orange under those, and its page
    scrolls to it, once."""
    import disaster_challenges as dc
    from views import disaster as view
    out = []
    words = "Obtain equipment Hammer with Nine, not Ninety"

    def draw(lit, extra=()):
        tab.draw(dc.Board("disaster_s09", (dc.Page(
            "disaster_ingame", "Page", 0, 3, False,
            (dc.Row("r1", "Clear it", None),
             dc.Row("r2", words, None, (dc.Option("Take it", "", None),
                                        dc.Option("Leave it", "", None)),
                    ("Hammer",), lit, ("Nine",)),
             dc.Row("r3", "Then this", None)) + extra, ()),), None))

    text = tab.columns["disaster_ingame"][3]
    seen = []
    real_see = text.see
    text.see = seen.append
    try:
        draw(False)
        lines = _lines(text)
        if lines != ["Clear it", words, "> Take it", "> Leave it",
                     "Then this"]:
            out.append(f"a requirement with options reads {lines}: each "
                       f"button's words take a line under its words")
            return out
        hammer, nine = words.index("Hammer"), words.index("Nine")
        if _ink(text, 1, hammer) != _named(view.EQUIPMENT_COLOUR):
            out.append("an Equipment name is not drawn red")
        if _ink(text, 1, 0) != _named("fg"):
            out.append("a requirement's other words are not the words' "
                       "own colour")
        if _ink(text, 1, nine) != _named(view.COMBATANT_COLOUR):
            out.append("a combatant name is not drawn purple")
        if _ink(text, 1, words.index("Ninety")) == _named(
                view.COMBATANT_COLOUR):
            out.append("a combatant name was coloured inside a longer word")
        for line in (2, 3):
            if _ink(text, line, 2) != _named(view.OPTION_COLOUR):
                out.append("a button's words are not drawn green")
            if _top(text, line):
                out.append("a button's line takes a requirement's pitch: "
                           "it reads as a requirement of its own")
        if seen:
            out.append("a requirement off its Event scrolled its page")
        draw(True)
        if _ink(text, 1, 0) != _named(view.LIT_COLOUR):
            out.append("a requirement on its Event is not lit")
        if _ink(text, 0, 0) == _named(view.LIT_COLOUR) \
                or _ink(text, 4, 0) == _named(view.LIT_COLOUR):
            out.append("a requirement off the Event lit with its neighbour")
        if _ink(text, 1, hammer) != _named(view.EQUIPMENT_COLOUR):
            out.append("a lit row's orange covers its Equipment name")
        if _ink(text, 1, nine) != _named(view.COMBATANT_COLOUR):
            out.append("a lit row's orange covers its combatant's name")
        if _ink(text, 2, 2) != _named(view.OPTION_COLOUR):
            out.append("a lit row's orange covers the button's green")
        if seen != [text.starts["r2"]]:
            out.append(f"a row just lit scrolled to {seen}, not its own "
                       f"start {text.starts['r2']}: a long page hides it "
                       f"below the window's foot")
        del seen[:]
        draw(True, extra=(dc.Row("r4", "One more", None),))
        if seen:
            out.append("a rewrite with the same row lit scrolled again: "
                       "the reader's place is lost every time a score moves")
        draw(False)
        if _ink(text, 1, 0) == _named(view.LIT_COLOUR):
            out.append("a requirement stayed lit off its Event")
        out.extend(_disaster_variants_drawn(tab, text, dc, view))
    finally:
        text.see = real_see
    return out


def _disaster_variants_drawn(tab, text, dc, view):
    """Where a requirement's buttons are on different variants of one
    Unidentified Area, each names its own in grey after its words, and
    while the player stands on one variant a button on another is
    grey."""
    out = []
    tab.draw(dc.Board("disaster_s09", (dc.Page(
        "disaster_ingame", "Page", 0, 1, False,
        (dc.Row("r1", "Obtain the pendant", None,
                (dc.Option("Agree", "Faith 1", True),
                 dc.Option("Show", "Faith 2", False)), (), True, ()),),
        ()),), None))
    lines = _lines(text)
    if lines != ["Obtain the pendant", "> Agree (Faith 1)",
                 "> Show (Faith 2)"]:
        return [f"a requirement whose buttons are on two variants reads "
                f"{lines}: each button names its variant after its words"]
    if _ink(text, 1, 2) != _named(view.OPTION_COLOUR):
        out.append("the button on the variant stood on is not green")
    if _ink(text, 2, 2) != _named("fg_dim"):
        out.append("the button on another variant than the one stood on "
                   "is not grey")
    if _ink(text, 1, lines[1].index("(")) != _named("fg_dim"):
        out.append("a button's variant is not drawn grey")
    return out


def _slack_even(tab, keys):
    """Each open page's column its longest line wide and an even share
    of the rest, so every page's words end the same distance short of
    the next column."""
    widths = [tab.columns[k][0].width() for k in keys]
    natural = [tab.natural_width(k) for k in keys]
    slack = [w - n for w, n in zip(widths, natural, strict=True)]
    if max(slack) - min(slack) > 2 or min(slack) < 0:
        return [f"the open pages are {widths}px wide for longest lines of "
                f"{natural}px: each its longest line and an even share of "
                f"the rest"]
    return []


def _disaster_pages_move_when_finished(window, tab):
    """A finished page's heading leaves its column for the one at the
    right, green, its count blinking while a reward waits; an open page
    keeps its column, its count orange with a reward waiting, its words
    and locked lines in its text, a list's items on a tip; the open
    pages take their longest line and an even share of the rest."""
    import disaster_challenges as dc
    from ui_qt.disaster_tab import requirement_pitch
    from views import disaster as view
    from views.checklist import WARN_BLINK_COLOURS
    out = []

    def page(key, done, total, unclaimed, rows=(), locked=()):
        return dc.Page(key, key.title(), done, total, unclaimed, rows,
                       locked)

    tab.draw(dc.Board("disaster_s09", tuple(
        page(key, 0, 1, False) for key in dc.PAGES), None))
    pump()
    tab.draw(dc.Board("disaster_s09", (
        page("disaster_collection", 1, 3, True,
             rows=(dc.Row("a1", "Do the first thing", None),
                   dc.Row("a2", "Collect them all", ("Owl", "Bat"))),
             locked=("1 Part 2 achievement",)),
        page("disaster_ingame", 2, 4, False,
             rows=(dc.Row("c1", "Clear it", None),)),
        page("disaster_battle", 5, 5, True),
        page("penalty", 30, 30, False)), None))
    pump()
    orange = {_named(n) for n in WARN_BLINK_COLOURS}
    for key in ("disaster_battle", "penalty"):
        if tab.columns[key][0].isVisible():
            out.append(f"the finished page {key!r} kept its column")
        if not tab.finished[key][0].isVisible():
            out.append(f"the finished page {key!r} has no heading in the "
                       f"column of finished pages")
    for half in tab.finished["disaster_battle"][1:]:
        ink = half.palette().windowText().color().name().lower()
        if half not in tab.blinking or ink not in orange:
            out.append("a finished page with a reward waiting does not "
                       "blink its count orange")
    for half in tab.finished["penalty"][1:]:
        ink = half.palette().windowText().color().name().lower()
        if half in tab.blinking or ink != _named(view.FINISHED_COLOUR):
            out.append("a finished page with nothing waiting is not green")
    halves = [w.text() for w in tab.finished["disaster_battle"][1:]]
    if halves != ["5", "/5"]:
        out.append(f"a finished page's count reads {halves}, not the done "
                   f"figure and `/total` in a column each")
    tops = [tab.finished[k][0].mapTo(tab, tab.finished[k][0].rect()
                                     .topLeft()).y()
            for k in ("disaster_battle", "penalty")]
    if tops != sorted(tops) or len(set(tops)) != 2:
        out.append("the finished pages do not stack in the game's order")
    slashes = {tab.finished[k][2].mapTo(tab, tab.finished[k][2].rect()
                                        .topLeft()).x()
               for k in ("disaster_battle", "penalty")}
    if len(slashes) != 1:
        out.append(f"the finished pages' slashes start at {sorted(slashes)}"
                   f", not in one column")
    out.extend(_slack_even(tab, ("disaster_collection", "disaster_ingame")))
    count = tab.columns["disaster_collection"][2]
    if count.palette().windowText().color().name().lower() != _named(
            view.UNCLAIMED_COLOUR):
        out.append("an open page with a reward waiting does not show its "
                   "count in orange")
    text = tab.columns["disaster_collection"][3]
    lines = _lines(text)
    if lines != ["Do the first thing", "Collect them all",
                 "1 Part 2 achievement"]:
        out.append(f"the open page's text reads {lines}")
    else:
        if _format(text, 1, 0).toolTip() != "Owl\nBat":
            out.append("a list achievement's words carry no tip")
        if _ink(text, 2, 0) != _named("fg_dim"):
            out.append("a locked line is not drawn dim")
        if _top(text, 0) != 0 or _top(text, 1) != requirement_pitch():
            out.append(f"a page's first line sits {_top(text, 0)}px under "
                       f"the heading's gap, the next {_top(text, 1)}px "
                       f"under the line above, not 0 and "
                       f"{requirement_pitch()}")
    tab.draw(dc.Board("disaster_s09", (
        page("disaster_collection", 1, 3, False),), None))
    pump()
    if tab.finished_holder.isVisible():
        out.append("the column of finished pages shows with no page "
                   "finished")
    # A page of long lines beside one of short ones, the case that
    # showed: the short one's column must not keep the room.
    tab.draw(dc.Board("disaster_s09", (
        page("disaster_collection", 1, 3, False,
             rows=(dc.Row("a1", "Short", None),)),
        page("disaster_ingame", 2, 4, False,
             rows=(dc.Row("c1", "A requirement of many words " * 4,
                          None),)),
        page("disaster_battle", 5, 5, False),), None))
    pump()
    out.extend(_slack_even(tab, ("disaster_collection", "disaster_ingame")))
    return out


def _hidden_waits(window, tab):
    """A refresh while another tab shows draws nothing; showing the tab
    draws it."""
    out = []
    window.tabs.setCurrentWidget(window.slots["optimizer"].holder)
    pump()
    drawn = []
    real = tab.draw
    tab.draw = drawn.append
    try:
        tab.refresh_disaster()
        if drawn:
            out.append("the tab drew while another tab was showing")
        window.tabs.setCurrentWidget(window.slots["disaster"].holder)
        pump()
        if len(drawn) != 1:
            out.append(f"shown again, the tab drew {len(drawn)} times, not "
                       f"once")
    finally:
        tab.draw = real
    return out


STEPS = (_disaster_rows_light, _disaster_pages_move_when_finished,
         _hidden_waits)


def _check(work):
    window, tab = _build(work)
    out = []
    for step in STEPS:
        out.extend(f"{step.__name__}: {c}" for c in step(window, tab))
    window.close()
    return {"failures": out, "notes": list(_SAID)}


def run():
    require_qt()
    add_source_to_path()
    out, said = [], []
    for scale in SCALES:
        got = in_qt("checks.check_qt_disaster:_check", scale=scale,
                    args=(tempfile.mkdtemp(prefix="qt_disaster_"),))
        out.extend(f"at {scale:g}x: {c}" for c in got["failures"])
        said.extend(n for n in got["notes"] if n not in said)
    for text in said:
        note(text)
    return out


FAULTS = [
    ("the pages' width shared evenly, whatever their lines",
     "ui_qt.disaster_tab:DisasterTab.share",
     "            widths = [n + spare / len(shown) for n in natural]\n",
     "            widths = [room / len(shown) for n in natural]\n",
     "longest lines"),
    ("whole-word colouring dropped",
     "ui_qt.disaster_tab:DisasterTab._colour_words",
     "        for found in re.finditer(r\"\\b%s\\b\" % re.escape(name), words):\n",
     "        for found in re.finditer(re.escape(name), words):\n",
     "longer word"),
    ("lit orange over the names",
     "ui_qt.disaster_tab:DisasterTab._write",
     "            cursor.movePosition(QTextCursor.End)\n",
     "            cursor.movePosition(QTextCursor.End)\n"
     "            if row.lit:\n"
     "                cursor.setPosition(start)\n"
     "                cursor.movePosition(QTextCursor.End,"
     " QTextCursor.KeepAnchor)\n"
     "                cursor.setCharFormat(_char(LIT_COLOUR))\n"
     "                cursor.movePosition(QTextCursor.End)\n",
     "covers"),
    ("a lit row scrolled to every time",
     "ui_qt.disaster_tab:DisasterTab._write",
     "            if row.lit and row.id not in was_lit and newly_lit is None:\n",
     "            if row.lit and newly_lit is None:\n",
     "scrolled again"),
    ("a button's line at a requirement's pitch",
     "ui_qt.disaster_tab:DisasterTab._write",
     "                        _block(cursor, 0)\n",
     "                        _block(cursor, requirement_pitch())\n",
     "pitch"),
    ("a finished page kept in its column",
     "ui_qt.disaster_tab:DisasterTab._lay_out",
     "            self.columns[key][0].setVisible(key in open_pages)\n",
     "            self.columns[key][0].setVisible(True)\n",
     "kept its column"),
    ("a waiting reward that does not blink",
     "ui_qt.disaster_tab:DisasterTab.draw",
     "                self.blinking.extend((done, total))\n",
     "                pass\n",
     "blink"),
    ("the slashes out of line",
     "ui_qt.disaster_tab:DisasterTab._build",
     "            grid.addWidget(total, index, 2, Qt.AlignLeft | Qt.AlignBottom)\n",
     "            grid.addWidget(total, index, 2, Qt.AlignRight | Qt.AlignBottom)\n",
     "slashes"),
    ("a list's tip dropped",
     "ui_qt.disaster_tab:DisasterTab._write",
     "            tip = view.tip_words(row) if row.tip else None\n",
     "            tip = None\n",
     "tip"),
    ("a draw while hidden",
     "ui_qt.disaster_tab:DisasterTab.refresh_disaster",
     "        if not self.isVisible():\n",
     "        if False:\n",
     "another tab was showing"),
]
