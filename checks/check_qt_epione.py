"""The Qt Epione tab, built in a window over a copy of the settings and
the newest snapshot, at the default size, offscreen, at every UI scale.

**The Tk tab's assertions, by name** (`check_tabs_build`):
`_epione_marks_and_advises`, drawn from a hand-made snapshot and the
`check_epione` counseling, so it holds the drawing whatever the snapshot
holds. Left out with the Tk tab's measures they hold: the three lists'
joint insets (the Qt tab lists in one table) and each column's width
against `COLUMN_SPACE` (the Qt lists fit their columns by the shared
cell slack).

**What the Qt tab adds**: a refresh while the tab is hidden waits for it
to be shown; the note and the opening lines, cut at the column's edge,
still get the width that is left; a scenario of two openers shows two
cards across the row's width, advised on without a click, and the next
combatant of four has its four back.
"""

import tempfile
from types import SimpleNamespace

from ._harness import add_source_to_path, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "the Qt Epione tab"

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
    window.tabs.setCurrentWidget(window.slots["epione"].holder)
    pump()
    return window, window.tab("epione")


def _epione_marks_and_advises(window, tab):
    """A combatant newly broken down is selected and red in the list;
    clicking two openers, one each side, fills both cards and puts the
    advice on the better one; a second opener on one side takes that
    side's mark; a counseling since unmarks them; a combatant the client
    gives no counseling says so."""
    from PySide6.QtCore import Qt

    import epione
    from game_data import ATTRIBUTE_COLORS
    from game_data.characters import get_character
    from ui_qt.widgets import colour
    from views import epione as view

    from .check_epione import _held

    out = []
    first = "counseling_1003_01"
    raw = {"chaos_runs": [{"closed": 1, "stress": {"1": [25, 0, 0]}}],
           "characters": {
        "characters": [{"res_id": 1003, "psychosis_id": "psychosis_1",
                        "psychosis_exp": 10000},
                       {"res_id": 1, "psychosis_exp": 9100}],
        "counseling_archive": [{
            "res_id": 1003, "counseling_choice_list": [{
                "counseling_id": "1003_1", "counseling_story_choice_list": {
                    f"{first}_1": True, f"{first}_5": True}}]}]}}
    held = _held()
    real = epione.combatants
    core = tab.core
    kept = core.optimizer
    epione.combatants = lambda r, owned, counseling=None: real(
        r, owned, {1003: held})
    core.optimizer = SimpleNamespace(raw_data=raw, character_info={
        "Nia": SimpleNamespace(res_id=1003),
        "Nobody Of Any Name At All": SimpleNamespace(res_id=1)})
    model = tab.model

    def cell(res_id, column):
        row = model.row_of(res_id)
        return model.cells[row][column] if row is not None else (None, None)

    def card(slot, scenario=0):
        return tab.blocks[scenario][2][slot]

    def fill(slot, scenario=0):
        """The fill a card paints, by its colour's name: read off the
        drawn pixels, since a palette set where the viewport does not
        read it changes the name and nothing on screen."""
        image = card(slot, scenario).grab().toImage()
        painted = image.pixelColor(image.width() - 2,
                                   image.height() - 2).name()
        for name in (view.CARD_FILL, view.OFFERED_FILL):
            if colour(name).name() == painted:
                return name
        return painted

    try:
        tab.awaiting = set()
        tab.shown = 1
        tab.refresh_epione()
        if tab.shown != 1003 or tab.list.selected_key() != 1003:
            out.append(f"a combatant newly broken down was not selected "
                       f"(showing {tab.shown}, list on "
                       f"{tab.list.selected_key()})")
        if cell(1003, 1)[1] != view.ROW_COLOURS[view.ROW_AWAITING]:
            out.append(f"a combatant awaiting counseling has its count in "
                       f"{cell(1003, 1)[1]}, not red")
        element = get_character(1003).get("attribute")
        if cell(1003, 0)[1] != ATTRIBUTE_COLORS.get(element):
            out.append(f"a combatant's name is drawn in {cell(1003, 0)[1]}, "
                       f"not its Element's ({element}) colour")
        if cell(1, 1)[0] != view.NO_COUNSELING:
            out.append("a combatant the client gives no counseling is not "
                       "listed with nothing to count")
        got = ([cell(1003, 2)[0], cell(1003, 3)[0]],
               [cell(1, 2)[0], cell(1, 3)[0]])
        if got != (["0", "0"], ["45", "2"]):
            out.append(f"the Stress left and Apx. runs columns read {got}, "
                       f"not (0, 0) for a combatant broken down and (45, 2) "
                       f"for one at 9100 with one run of 25 stress filed")
        runs_at = [c[0] for c in model.columns].index(view.RUNS_COLUMN)
        if model.headerData(runs_at, Qt.Horizontal, Qt.ToolTipRole) \
                != view.RUNS_TIP:
            out.append("the Apx. runs heading lost its tip")
        widths = {title.minimumWidth() for _row, (title, _c, _l), _cards
                  in tab.blocks if _row.isVisibleTo(tab)}
        if len(widths) != 1 or not min(widths):
            out.append(f"the scenario titles' columns are held at "
                       f"{sorted(widths)}: one width, the widest title's, "
                       f"lines every count up")
        tab.list.select_key(1)
        if tab.shown != 1:
            out.append("picking a row in the list did not show it")
        tab._select(1003)
        # Opener 1's follow-ups cure 105 and 85: the best tier's colour on
        # the first's `100%`, the next tier's on the second's `85%`.
        doc = card(0).document()
        for needle, tier in (("100%", 0), ("85%", 1)):
            found = doc.find(needle)
            want = colour(view.TIER_COLOURS[tier]).name()
            if found.isNull() or found.charFormat().foreground().color() \
                    .name() != want:
                out.append(f"the cure {needle} is not in tier {tier}'s "
                           f"colour: a cure's colour says the Affinity it "
                           f"pays")
        block = doc.findBlockByNumber(1)
        if block.text() != "words1" or \
                block.blockFormat().alignment() & Qt.AlignHCenter == 0:
            out.append(f"a card's second line reads {block.text()!r}: the "
                       f"opener's words, centred, under its label")
        tab._on_card(0, 0)
        tab._on_card(0, 2)
        fills = [fill(s) for s in range(4)]
        if fills != [view.OFFERED_FILL, view.CARD_FILL, view.OFFERED_FILL,
                     view.CARD_FILL]:
            out.append(f"after marking openers 1 and 3 the cards are filled "
                       f"{fills}: the two marked take the offered fill")
        advised, other = card(2).lines()[-1], card(0).lines()[-1]
        lead = view.WHIFFS_ADVISED.split("%")[0]
        if not advised.startswith(lead) \
                or not other.endswith("whiffs to come") \
                or other.startswith(lead):
            out.append(f"the offered cards end {other!r} and {advised!r}: "
                       f"opener 3 is the pick, each card saying its whiffs "
                       f"to come")
        whiff = card(2).document().find("whiffs to come")
        if whiff.isNull() or whiff.charFormat().toolTip() != view.WHIFFS_TIP:
            out.append("a card's whiff line carries no tip saying what a "
                       "whiff is")
        tab._on_card(0, 1)
        if fill(0) != view.CARD_FILL or fill(1) != view.OFFERED_FILL:
            out.append("marking opener 2 left opener 1 marked too: the game "
                       "offers one opener a side")
        raw["characters"]["counseling_archive"][0][
            "counseling_choice_list"][0]["counseling_story_choice_list"] \
            .update({f"{first}_2": False, f"{first}_7": False})
        tab.refresh_epione()
        if any(fill(s) != view.CARD_FILL for s in range(4)) \
                or any("whiffs" in card(s).lines()[-1] for s in range(4)):
            out.append("a counseling since the openers were marked left "
                       "them marked: the next counseling deals anew")
        # The old marks gone, not just undrawn: marking one opener after
        # the counseling marks that one alone.
        tab._on_card(0, 3)
        fills = [fill(s) for s in range(4)]
        if fills != [view.CARD_FILL] * 3 + [view.OFFERED_FILL]:
            out.append(f"an opener marked after a counseling leaves the "
                       f"cards filled {fills}: the marks made before it "
                       f"came back, where the next counseling deals anew")
        tab._select(1)
        if tab.note.text() != view.NOT_KNOWN % "Nobody Of Any Name At All":
            out.append(f"a combatant the client gives no counseling reads "
                       f"{tab.note.text()!r}")
        if any(row.isVisibleTo(tab) for row, _h, _c in tab.blocks):
            out.append("a combatant the client gives no counseling still "
                       "shows scenarios")
    finally:
        epione.combatants = real
        core.optimizer = kept
        tab.refresh_epione()
    return out


def _two_openers(window, tab):
    """A scenario of two openers: two cards sharing the row, the pick said
    unasked, nothing to mark."""
    import epione
    from views import epione as view

    from .check_epione import _held

    out = []
    short = _held()
    scenario = short["scenarios"][0]
    kept_ids = {1: (1, 0), 3: (2, 0), 5: (3, 1), 6: (4, 1), 9: (5, 2),
                10: (6, 2)}
    scenario["choices"] = [[*kept_ids[c[0]], *c[2:]]
                           for c in scenario["choices"] if c[0] in kept_ids]
    short["scenarios"] = [scenario]
    counseling = {1003: short, 1004: _held()}
    real, core = epione.combatants, tab.core
    kept = core.optimizer
    epione.combatants = lambda r, owned, counseling_=None: real(
        r, owned, counseling)
    core.optimizer = SimpleNamespace(raw_data={}, character_info={
        "Nia": SimpleNamespace(res_id=1003),
        "Other": SimpleNamespace(res_id=1004)})
    cards = tab.blocks[0][2]

    def shown():
        return [n for n, card in enumerate(cards) if card.isVisibleTo(tab)]

    try:
        tab.refresh_epione()
        tab._select(1003)
        pump()
        if shown() != [0, 2]:
            out.append(f"two openers show on cards {shown()}, not the first "
                       f"of each side")
        ends = [cards[n].lines()[-1] for n in (0, 2)]
        if view.PICK_THIS not in ends or tab.note.text().startswith("Click"):
            out.append(f"the two cards end on {ends} under the note "
                       f"{tab.note.text()!r}: the pick is told without a "
                       f"click")
        left, right = (cards[n].geometry() for n in (0, 2))
        if abs(left.width() - right.width()) > 1 \
                or right.right() < cards[0].parentWidget().width() - 2:
            out.append(f"two cards are {left.width()}px and "
                       f"{right.width()}px of "
                       f"{cards[0].parentWidget().width()}px: they share the "
                       f"row")
        before = [card.fill for card in cards]
        tab._on_card(0, 0)
        if tab.offered or [card.fill for card in cards] != before:
            out.append("a click marked an opener the game always offers")
        tab._select(1004)
        pump()
        if shown() != [0, 1, 2, 3] or not all(card.marks for card in cards):
            out.append(f"after a scenario of two openers one of four shows "
                       f"on cards {shown()}")
    finally:
        epione.combatants = real
        core.optimizer = kept
        tab.refresh_epione()
    return out


def _hidden_waits(window, tab):
    """A refresh while another tab shows draws nothing; showing the tab
    draws it."""
    out = []
    window.tabs.setCurrentWidget(window.slots["optimizer"].holder)
    pump()
    drawn = []
    real = tab._fill_list
    tab._fill_list = lambda: (drawn.append(1), real())
    try:
        tab.refresh_epione()
        if drawn:
            out.append("the tab drew while another tab was showing")
        window.tabs.setCurrentWidget(window.slots["epione"].holder)
        pump()
        if len(drawn) != 1:
            out.append(f"shown again, the tab drew {len(drawn)} times, not "
                       f"once")
    finally:
        del tab._fill_list
    return out


def _fits_the_window(window, tab):
    """The tab asks no more width than the window's minimum: the note
    and the scenarios' opening lines are cut at the column's edge."""
    from views import shell
    wide = tab.minimumSizeHint().width()
    if wide > shell.WINDOW_MIN_W:
        return [f"the tab asks {wide}px across, past the window's "
                f"{shell.WINDOW_MIN_W}px minimum: a line of words held "
                f"whole"]
    return []


def _lines_are_shown(window, tab):
    """The note and every shown scenario's opening line get the width
    their words need, or all that is left to the column's edge: a line
    that ignores its size hint gets only what its row's stretch gives
    it, and with the stretch after it, nothing."""
    lines = [("the note", tab.note)]
    lines += [(f"scenario {index + 1}'s opening line", words)
              for index, (row, (_t, _c, words), _cards)
              in enumerate(tab.blocks) if row.isVisibleTo(tab)]
    out = []
    for what, line in lines:
        if not line.text():
            continue
        need = line.fontMetrics().horizontalAdvance(line.text())
        left = (tab.width() - line.mapTo(tab, line.rect().topLeft()).x()
                - tab.contentsMargins().right())
        if line.width() < min(need, left) - 2:
            out.append(f"{what} is {line.width()}px wide, where its words "
                       f"need {need}px and {left}px are left: it shows "
                       f"{'nothing' if line.width() <= 0 else 'cut'}")
    if len(lines) < 2:
        _SAID.append("no scenario shown, so their opening lines went "
                     "unchecked")
    return out


STEPS = (_epione_marks_and_advises, _two_openers, _hidden_waits,
         _fits_the_window,
         _lines_are_shown)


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
        got = in_qt("checks.check_qt_epione:_check", scale=scale,
                    args=(tempfile.mkdtemp(prefix="qt_epione_"),))
        out.extend(f"at {scale:g}x: {c}" for c in got["failures"])
        said.extend(n for n in got["notes"] if n not in said)
    for text in said:
        note(text)
    return out


FAULTS = [
    ("a new breakdown not selected",
     "ui_qt.epione_tab:EpioneTab.refresh_epione",
     "        if newly:\n",
     "        if False:\n",
     "newly broken down"),
    ("names not in their Element's colour",
     "ui_qt.epione_tab:EpioneTab._fill_list",
     "(name, ATTRIBUTE_COLORS.get(element))",
     "(name, None)",
     "Element"),
    ("a cure's tier colour lost",
     "ui_qt.epione_tab:_char_format",
     "            tone = name\n",
     "            pass\n",
     "tier"),
    ("the opener's words not centred",
     "ui_qt.epione_tab:_block_format",
     "        fmt.setAlignment(Qt.AlignHCenter)\n",
     "        pass\n",
     "centred"),
    ("a marked card left on the plain fill",
     "ui_qt.epione_tab:EpioneTab._fill_card",
     "        card.set_fill(fill)\n",
     "        card.set_fill(CARD_FILL)\n",
     "offered fill"),
    ("the whiff line without its tip",
     "ui_qt.epione_tab:_char_format",
     "        tip_format(fmt, WHIFFS_TIP)\n",
     "        pass\n",
     "no tip"),
    ("the fill set where the viewport never reads it",
     "ui_qt.epione_tab:Card.set_fill",
     "            self.viewport().setPalette(pal)\n",
     "            pass\n",
     "offered fill"),
    ("marks kept across a counseling",
     "ui_qt.epione_tab:EpioneTab._offered_pair",
     "            self.offered = {}\n",
     "            pass\n",
     "deals anew"),
    ("titles' columns not held",
     "ui_qt.epione_tab:EpioneTab._draw",
     "            title.setMinimumWidth(widest)\n",
     "            title.setMinimumWidth(0)\n",
     "titles' columns"),
    ("the note held whole",
     "ui_qt.epione_tab:EpioneTab._build",
     "        self.note.setSizePolicy(QSizePolicy.Ignored, "
     "QSizePolicy.Preferred)\n",
     "        pass\n",
     "minimum"),
    ("the note behind the row's stretch",
     "ui_qt.epione_tab:EpioneTab._build",
     "        head.addWidget(self.note, 1, Qt.AlignBottom)\n",
     "        head.addWidget(self.note, 0, Qt.AlignBottom)\n"
     "        head.addStretch(1)\n",
     "the note is"),
    ("opening lines behind the row's stretch",
     "ui_qt.epione_tab:EpioneTab._build",
     "            line.addWidget(words, 1, Qt.AlignBottom)\n",
     "            line.addWidget(words, 0, Qt.AlignBottom)\n"
     "            line.addStretch(1)\n",
     "opening line is"),
    ("two openers' empty cards left showing",
     "ui_qt.epione_tab:EpioneTab._draw",
     "card.setVisible(opener is not None)", "card.setVisible(True)",
     "not the first of each side"),
    ("a click marking an only pair",
     "views.epione:markable",
     "or epione.only_pair(scenario) is not None", "",
     "a click marked an opener"),
    ("a hidden tab drawing",
     "ui_qt.epione_tab:EpioneTab.refresh_epione",
     "        if not self.isVisible():\n",
     "        if False:\n",
     "another tab was showing"),
]
