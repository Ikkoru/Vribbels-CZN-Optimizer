"""The Epione tab: each combatant's counseling at the Epione Centre --
what is left to pick, and which option to pick next.

The list at the left holds every combatant held: its name in its
Element's colour, its options picked against its total in its state's,
the stress it may still take before a Chaos run's close breaks it down,
and the successful runs that comes to at its own average run
(`epione.runs_left`). Picking one shows its three scenarios to the
right, a row each: the scenario's title, how many of its options are
picked, the line the counseling opens on, then a card per opener, two
the game shows on the left and two on the right, each with its two
follow-ups and the cure result each leads to. A picked option is
dimmed, one whose reward waits to be claimed orange.

**Clicking an opener marks it as offered.** Mark the two the game
offers, one each side, and each card says how many whiffs --
counselings of this scenario offering nothing new -- are to come if it
is picked; the fewer is green, with the follow-up to take. A combatant
broken down in a Chaos run, and so counseled next, is red in the list,
and a newly broken one is selected for you.

**Drawn only while the tab shows**, and caught up when it is shown.

`epione.combatants` and `epione.advice` read and weigh,
`views.epione` words them; this only draws. `docs/epione.md` has both.
"""

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import (QFontMetrics, QPalette, QTextBlockFormat,
                           QTextCharFormat, QTextCursor, QTextOption)
from PySide6.QtWidgets import QSizePolicy, QWidget

import chaos_store
import epione
from game_data import ATTRIBUTE_COLORS
from game_data.characters import get_character
from views import epione as view
from views.epione import (BOLD_TAG, CARD_FILL, CENTRED_TAG, CURE_TAG,
                          FIRST_TAG, FOLLOW_UP_TAG, HANGING_TAG, INDENT_TAG,
                          LEFT_COLUMN, OFFERED_FILL, OPENER_TAG, OPTION_TAG,
                          ROW_COLOURS, RUNS_COLUMN, RUNS_TIP, STATE_COLOURS,
                          TIER_COLOURS, WHIFF_TAG, WHIFFS_TIP, WIDEST_RESULT)

from . import spacing, theme
from .tables import KeepTone, KeyedTable, KeyedTableView
from .widgets import TipText, colour, label, paint_text, tip_format

# The list's columns: (key, heading, alignment).
LIST_COLUMNS = (("name", "Combatant", "w"), (view.DONE_COLUMN, "Completed",
                                             "c"),
                (LEFT_COLUMN, "Stress left", "c"),
                (RUNS_COLUMN, "Apx. runs", "c"))
# The rows' face: the Checklist's; a scenario's count and opening line,
# and a follow-up's cure and label, a point over it.
ROW_FONT = "reading"
LINE_FONT = "status"
# How the game says a restart deals anew, after how to mark the offer.
RESTART = " Restarting the game rerolls the scenario."
# How many scenarios a combatant has at most: the rows built at the
# start, shown or hidden.
SCENARIOS = 3


def option_pitch():
    """One option above the next: each a block of wrapped lines, they
    part at a row's distance and a block's, as the Galactic Disaster
    tab's requirements do."""
    return spacing.ROWS.px + spacing.BLOCK.px


class Card(TipText):
    """One opener's card: its options, on a fill of its own. A click
    anywhere on it marks or unmarks the opener."""

    def __init__(self, on_click, parent=None):
        super().__init__(parent, inset=(spacing.EDGE.px, spacing.EDGE.px))
        self.on_click = on_click
        self.setFont(theme.font(ROW_FONT))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus)
        self.setTextInteractionFlags(Qt.NoTextInteraction)
        # The cards share the row's width and the column's height.
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.fill = None
        # Whether a click marks its opener offered: not where the game
        # always offers it.
        self.marks = True
        self.set_fill(CARD_FILL)

    def set_fill(self, name):
        if name != self.fill:
            self.fill = name
            pal = self.palette()
            pal.setColor(QPalette.Base, colour(name))
            self.setPalette(pal)
            # The viewport paints the fill, and once polished under the
            # window's style sheet it no longer takes its parent's
            # palette: set on the card alone, a new fill never showed.
            self.viewport().setPalette(pal)

    def lines(self):
        """The card's text, a line per block."""
        doc = self.document()
        return [doc.findBlockByNumber(n).text()
                for n in range(doc.blockCount())]

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.on_click()
            event.accept()
            return
        super().mousePressEvent(event)

    def viewportEvent(self, event):
        result = super().viewportEvent(event)
        if event.type() == QEvent.MouseMove and not self.tip_at(
                event.position().toPoint()):
            # A click marks the card: the pointer says so where no tip
            # takes it.
            self.viewport().setCursor(
                Qt.PointingHandCursor if self.marks else Qt.ArrowCursor)
        return result


class EpioneTab(QWidget):
    """Each combatant's counseling, over `core`; `window` the main
    window, None for a tab built alone."""

    def __init__(self, core, window=None):
        super().__init__()
        self.setObjectName("epione_tab")
        self.core = core
        self.window_ = window
        # {res_id: Combatant}, and {res_id: name} for the combatants the
        # client gives no counseling; the list's rows, in its order.
        self.people = {}
        self.bare = {}
        self.gauges = {}
        self.averages = {}
        self.order = []
        self.sort = view.FIRST_SORT
        self.shown = None
        # The res_ids broken down at the last refresh: one appearing
        # since is selected.
        self.awaiting = set()
        # The openers marked offered, and the shown combatant's options
        # picked when they were: `views.epione`'s `mark`.
        self.offered = {}
        self.marked_at = None
        self.stale = False
        self.quiet = False
        self.widest = None
        self._build()
        if window is not None:
            for name in ("data_loaded", "client_applied"):
                if hasattr(window, name):
                    getattr(window, name).connect(self.refresh_epione)
        self.refresh_epione()

    @property
    def optimizer(self):
        return self.core.optimizer

    # ------------------------------------------------------------ build

    def _build(self):
        page = spacing.hbox(self, spacing.GROUP, spacing.EDGE)
        self.model = KeyedTable(LIST_COLUMNS, tips=lambda key: (
            RUNS_TIP if key == RUNS_COLUMN else None))
        self.list = KeyedTableView(self.model, self, name="epione_list")
        self.list.setItemDelegate(KeepTone(self.list))
        self.list.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.list.heading.connect(self._sort_by)
        self.list.picked.connect(self._on_pick)
        page.addWidget(self.list)

        detail = spacing.vbox(None, spacing.UNRELATED)
        head = spacing.hbox(None, spacing.GROUP)
        self.heading = label("", self, font="heading")
        self.heading.setObjectName("tab_heading")
        self.count = label("", self, font=ROW_FONT)
        self.status = label("", self, tone="fg_dim", font=ROW_FONT)
        self.note = label("", self, tone="fg_dim", font=ROW_FONT)
        # The note, and a scenario's opening line, cut at the column's
        # edge as the Tk tab's were: whole, they would hold the window
        # wider than its minimum. Ignoring its size hint, a line gets
        # only what the row's stretch gives it, so it takes the stretch
        # itself: a stretch after it would leave it no width at all.
        self.note.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        for part in (self.heading, self.count, self.status):
            head.addWidget(part, 0, Qt.AlignBottom)
        head.addWidget(self.note, 1, Qt.AlignBottom)
        detail.addLayout(head)

        # A row a scenario: (row widget, (title, count, line), cards).
        self.blocks = []
        for index in range(SCENARIOS):
            row = QWidget(self)
            row.setObjectName(f"epione_scenario_{index}")
            column = spacing.vbox(row, spacing.BLOCK)
            line = spacing.hbox(None, spacing.GROUP)
            title = label("", row, font="heading")
            count = label("", row, font=LINE_FONT)
            words = label("", row, font=LINE_FONT)
            words.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            for part in (title, count):
                line.addWidget(part, 0, Qt.AlignBottom)
            line.addWidget(words, 1, Qt.AlignBottom)
            column.addLayout(line)
            cards = spacing.hbox(None, spacing.SET)
            made = []
            for slot in range(view.CARDS):
                if slot == 2:
                    # The two the game shows on the right stand apart
                    # from the two on the left.
                    spacing.add_gap(cards, spacing.GROUP)
                card = Card(lambda s=index, c=slot: self._on_card(s, c), row)
                card.setObjectName(f"epione_card_{index}_{slot}")
                cards.addWidget(card, 1)
                made.append(card)
            column.addLayout(cards, 1)
            detail.addWidget(row, 1)
            self.blocks.append((row, (title, count, words), made))
        self.empty = QWidget(self)
        detail.addWidget(self.empty, 1)
        page.addLayout(detail, 1)

    # ------------------------------------------------------------ update

    def refresh_epione(self, *_args):
        """Read the loaded snapshot and draw it. Called after every load,
        after the game client is read, and whenever the tab is shown.
        Nothing here records, so a hidden tab waits to be shown."""
        if not self.isVisible():
            self.stale = True
            return
        self.stale = False
        raw = getattr(self.optimizer, "raw_data", None) or {}
        owned = {name: info.res_id for name, info in (getattr(
            self.optimizer, "character_info", None) or {}).items()
            if getattr(info, "res_id", None)}
        people = epione.combatants(raw, owned)
        self.people = {c.res_id: c for c in people}
        self.gauges = epione.gauges(raw)
        # The runs' own file, and any a snapshot from before it carries.
        self.averages = epione.average_gains(chaos_store.merged(
            self._runs(), raw.get("chaos_runs")))
        self.bare = {res_id: name for name, res_id in owned.items()
                     if res_id not in self.people}
        awaiting = {c.res_id for c in people if c.awaiting}
        newly = sorted(awaiting - self.awaiting,
                       key=lambda r: self.people[r].name)
        self.awaiting = awaiting
        self._fill_list()
        if newly:
            self._select(newly[0])
        elif self.shown not in self.people and self.shown not in self.bare:
            self._select(self.order[0] if self.order else None)
        else:
            self._draw()

    def _runs(self):
        data = getattr(self.core, "data_dir", None)
        return chaos_store.runs(Path(data) / "snapshots") if data else []

    def showEvent(self, event):
        super().showEvent(event)
        if self.stale:
            self.refresh_epione()
            # Laid out now: the rows shown or hidden above would otherwise
            # take their places an event after the tab first paints.
            QCoreApplication.sendPostedEvents(None, QEvent.LayoutRequest)
            self.layout().activate()

    def _fill_list(self):
        listed = view.list_rows(self.people, self.bare, self.sort,
                                self.gauges, self.averages)
        rows = []
        for res_id, name, done, total, tag, left, runs in listed:
            element = get_character(res_id).get("attribute")
            tone = ROW_COLOURS.get(tag)
            gauge = tone if tag == view.ROW_AWAITING else None
            rows.append((res_id, [
                (name, ATTRIBUTE_COLORS.get(element)),
                (view.done_words(done, total), tone),
                (view.number_words(left), gauge),
                (view.number_words(runs), gauge)]))
        # Rows removed or moved carry the selection with them, which
        # says `picked` through the selection model, past any signal
        # block on the view: `_on_pick` ignores it while this runs.
        self.quiet = True
        try:
            self.model.sync(rows)
            self.list.fit_columns({key: [cells[at][0] for _r, cells in rows]
                                   for at, (key, _t, _a)
                                   in enumerate(LIST_COLUMNS)})
            self.order = [r[0] for r in listed]
            if self.shown is not None:
                self.list.select_key(self.shown)
        finally:
            self.quiet = False

    def _on_pick(self, res_id):
        """A row picked in the list, by the user."""
        if not self.quiet:
            self._show(res_id)

    def _sort_by(self, key):
        self.sort = view.next_sort(self.sort, key)
        self._fill_list()

    def _select(self, res_id):
        if res_id is not None:
            self.quiet = True
            try:
                self.list.select_key(res_id)
            finally:
                self.quiet = False
        self._show(res_id)

    def _show(self, res_id):
        if res_id != self.shown:
            self.offered = {}
            self.marked_at = None
        self.shown = res_id
        self._draw()

    def _on_card(self, scenario, slot):
        """Mark or unmark the opener a card shows as one the game
        offers. Under `ONE_PER_SIDE` it takes its side's mark."""
        person = self.people.get(self.shown)
        if person is None or scenario >= len(person.scenarios):
            return
        option = view.markable(person.scenarios[scenario], slot)
        if option is None:
            return
        self.offered = view.mark(self.offered, scenario, option)
        self.marked_at = person.done
        self._draw()

    def _offered_pair(self, person):
        """(scenario index, (opener, opener)) once two are marked, else
        None. A counseling since they were marked unmarks them."""
        pair, standing = view.offered_pair(self.offered, self.marked_at,
                                           person)
        if not standing:
            self.offered = {}
        return pair

    # ------------------------------------------------------------ draw

    def _draw(self):
        person = self.people.get(self.shown)
        if person is None:
            name = self.bare.get(self.shown)
            self.heading.setText(name or "")
            self.count.setText("")
            self.status.setText("")
            self.note.setText(view.bare_note(name, self.order))
            for row, _head, _cards in self.blocks:
                row.hide()
            self.empty.show()
            return
        self.heading.setText(person.name)
        self.count.setText("%d/%d" % (person.done, person.total))
        paint_text(self.count, view.count_colour(person))
        words, tone = view.status(person)
        self.status.setText(words)
        paint_text(self.status, tone)
        self.note.setText(view.note(person) + RESTART)
        pair = self._offered_pair(person)
        widest = self._widest_title()
        for index, (row, (title, count, line), cards) in enumerate(
                self.blocks):
            if index >= len(person.scenarios):
                row.hide()
                continue
            scenario = person.scenarios[index]
            row.show()
            # Every title's column as wide as the widest title, so the
            # counts stand in one column whoever is shown.
            title.setMinimumWidth(widest)
            title.setText(scenario.title)
            count.setText("%d/%d" % (scenario.done, scenario.total))
            line.setText(scenario.line)
            advice = view.advice_for(scenario, index, pair)
            for slot, (card, opener) in enumerate(zip(
                    cards, view.carded(scenario), strict=True)):
                # A card with no opener leaves its width to the others.
                card.setVisible(opener is not None)
                if opener is not None:
                    card.marks = view.markable(scenario, slot) is not None
                    self._fill_card(card, person, opener, advice,
                                    not card.marks)
        self.empty.setVisible(not person.scenarios)

    def _widest_title(self):
        """The widest scenario title any combatant has, in the title's
        face: the whole client's, worked out again only once the
        client's facts are read anew (`game_client.generation`)."""
        import game_client
        key = game_client.generation()
        if self.widest is None or self.widest[0] != key:
            metrics = QFontMetrics(theme.font("heading"))
            self.widest = (key, max(
                (metrics.horizontalAdvance(s["title"])
                 for held in game_client.known_counseling().values()
                 for s in held["scenarios"]), default=0))
        return self.widest[1]

    def _fill_card(self, card, person, opener, advice, only):
        """One card's options, and its whiff line where its opener is
        marked offered, or is one of its scenario's `only` two. Touched
        only where it changed."""
        lines, offered = view.card_lines(person, opener, advice, only)
        fill = OFFERED_FILL if offered or view.is_marked(
            self.offered, self.marked_at, person, opener) else CARD_FILL
        drawn = (tuple(lines), fill)
        if getattr(card, "drawn", None) == drawn:
            return
        card.drawn = drawn
        card.set_fill(fill)
        # Every follow-up's label starts on one stop past the widest
        # result, and its wrapped lines and its words hang there.
        words_at = (QFontMetrics(theme.font(LINE_FONT)).horizontalAdvance(
            WIDEST_RESULT) + spacing.CONTROL.px)
        doc = card.document()
        doc.clear()
        option = QTextOption(doc.defaultTextOption())
        option.setTabStopDistance(words_at)
        option.setWrapMode(QTextOption.WordWrap)
        doc.setDefaultTextOption(option)
        card.apply_inset()
        cursor = QTextCursor(doc)
        for index, (runs, line_tags) in enumerate(lines):
            block = _block_format(line_tags, words_at)
            if index:
                cursor.insertBlock(block)
            else:
                cursor.setBlockFormat(block)
            for words, tags in runs:
                cursor.insertText(words, _char_format(tags + line_tags))


def _block_format(tags, words_at):
    """A line's pitch, alignment and margins, from its own tags."""
    fmt = QTextBlockFormat()
    pitch = {FIRST_TAG: 0, OPTION_TAG: option_pitch()}
    fmt.setTopMargin(next((pitch[t] for t in tags if t in pitch), 0))
    if CENTRED_TAG in tags:
        fmt.setAlignment(Qt.AlignHCenter)
    if HANGING_TAG in tags:
        fmt.setLeftMargin(words_at)
        fmt.setTextIndent(-words_at)
    if INDENT_TAG in tags:
        fmt.setLeftMargin(words_at)
    return fmt


def _char_format(tags):
    """A run's face and colour from its tags: its state's colour, a
    cure's tier over it; the opener's label in the headings' face."""
    fmt = QTextCharFormat()
    face = theme.font(ROW_FONT)
    if OPENER_TAG in tags:
        face = theme.font("heading")
    elif CURE_TAG in tags:
        face = theme.font(LINE_FONT)
    elif FOLLOW_UP_TAG in tags:
        face = theme.font(LINE_FONT)
        face.setBold(True)
    elif BOLD_TAG in tags:
        face.setBold(True)
    fmt.setFont(face)
    tone = next((STATE_COLOURS[t] for t in tags if t in STATE_COLOURS),
                "fg")
    for index, name in enumerate(TIER_COLOURS):
        if view.TIER_TAG % index in tags:
            tone = name
    fmt.setForeground(colour(tone))
    if WHIFF_TAG in tags:
        tip_format(fmt, WHIFFS_TIP)
    return fmt
