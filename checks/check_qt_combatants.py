"""The Qt Combatants tab, built in a window over a copy of the settings
and the newest snapshot, at the default size, offscreen, at every UI
scale.

**The Tk tab's assertions, by name** (`check_tabs_build`): each function
below carries one over and says what it holds in Qt.

- `_character_card_lines_fit` measured the node block's columns against
  its stops; here the same, in the card's own font, and every line the
  card shows is inside its width and height, which in Tk was
  `check_character_card_scales`;
- `_hero_columns_line_up` checked three tuples zipped together and a
  sort map in the tab's source; the Qt list's columns are one tuple
  (`views.heroes.HERO_COL_IDS` with its titles), and the sort is
  `views.heroes.SORT_KEYS`, so here every column has a sort key and
  every row as many cells as there are columns;
- `_gear_cells_take_the_stated_width` read the cells off a mapped Tk
  window; here off the rendered Qt one.

`_a_set_only_the_client_names_shows_by_it` has no successor here: it
holds `views.heroes.sets_text`, which both tabs call, and
`check_tabs_build` runs it.

With no snapshot the roster is empty, and what that leaves unchecked is
noted.
"""

import tempfile

from ._harness import add_source_to_path, newest_snapshot, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "the Qt Combatants tab"

SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)

_SAID = []


def _say(text):
    _SAID.append(text)


def _build(work):
    """(window, tab): a `MainWindow` over a copy of the settings and of
    the newest snapshot, at the default size, Combatants shown."""
    import shutil
    from pathlib import Path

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
    window.tabs.setCurrentWidget(window.slots["heroes"].holder)
    pump()
    tab = window.tab("heroes")
    pump(50)
    return window, tab


def _names(tab):
    return list(tab.model.keys)


def _select(tab, name):
    tab.list.select_key(name)
    pump()


def _card_lines(tab):
    return tab.card.toPlainText().split("\n")


# ------------------------------------------------------------ the checks

def _character_card_lines_fit(tab):
    """The node block keeps its columns, and the card shows every line
    of every combatant inside its width and height.

    A node line is tab-stopped, so its width is its last STOP plus what
    follows. The level stop is a RIGHT one, so the pair that has to
    clear it is a real row's label and value together. And an
    unwrapped line wider than the card clips at the card's edge, a
    taller card loses its last lines under the panel's foot."""
    from PySide6.QtGui import QFontMetrics

    from game_data.characters import POTENTIAL_NODES
    from ui_qt.heroes_tab import CHAR_NODE_TAB_DESC, CHAR_NODE_TAB_LEVEL
    from views.heroes import (CHAR_NODE_TAKEN, CHAR_NODE_UNTAKEN,
                              CHAR_SUBLIST_INDENT)

    out = []
    measure = QFontMetrics(tab.card.font()).horizontalAdvance
    pair = ("", 0)
    for node in POTENTIAL_NODES:
        label = f"{CHAR_SUBLIST_INDENT}Node {node.shown}:"
        levels = ((CHAR_NODE_TAKEN, CHAR_NODE_UNTAKEN)
                  if node.max_level == 1
                  else tuple(str(v) for v in range(node.max_level + 1)))
        for level in levels:
            width = measure(label) + measure(level)
            if width > pair[1]:
                pair = (f"{label}{level}", width)
    if pair[1] > CHAR_NODE_TAB_LEVEL:
        out.append(f"the node block's widest name-and-level row is "
                   f"{pair[1]}px ({pair[0]!r}) against the level column's "
                   f"right stop at {CHAR_NODE_TAB_LEVEL}: that line comes "
                   f"out of the columns.")
    if CHAR_NODE_TAB_DESC <= CHAR_NODE_TAB_LEVEL:
        out.append(f"the description stop is at {CHAR_NODE_TAB_DESC}, not "
                   f"past the level stop at {CHAR_NODE_TAB_LEVEL}.")

    names = _names(tab)
    if not names:
        _say("no roster, so the card's lines were not measured against it")
        return out
    card = tab.card
    room_w = card.viewport().width()
    room_h = card.viewport().height()
    widest, tallest = ("", 0), ("", 0)
    for name in names:
        _select(tab, name)
        document = card.document()
        if document.idealWidth() > widest[1]:
            widest = (name, document.idealWidth())
        if document.size().height() > tallest[1]:
            tallest = (name, document.size().height())
    if widest[1] > room_w:
        out.append(f"{widest[0]}'s Character card is {widest[1]:.0f}px "
                   f"wide in a {room_w}px card: its widest line clips. "
                   f"See `char_content_px` and `CharacterCard`.")
    if tallest[1] > room_h:
        out.append(f"{tallest[0]}'s Character card is {tallest[1]:.0f}px "
                   f"tall in a {room_h}px card: its last lines are not "
                   f"shown.")
    return out


def _hero_columns_line_up(tab):
    """Every column sorts by itself, and every row has a cell under
    every heading."""
    from views.heroes import HERO_COL_IDS, HERO_COL_TITLES, SORT_KEYS
    out = []
    if len(HERO_COL_IDS) != len(HERO_COL_TITLES):
        out.append(f"the combatant list has {len(HERO_COL_IDS)} column ids "
                   f"and {len(HERO_COL_TITLES)} titles.")
    if [c[0] for c in tab.model.columns] != list(HERO_COL_IDS):
        out.append(f"the list's columns are "
                   f"{[c[0] for c in tab.model.columns]}, not "
                   f"{list(HERO_COL_IDS)}")
    unsorted = [c for c in HERO_COL_IDS if c not in SORT_KEYS]
    if unsorted:
        out.append(f"columns {unsorted} have no sort key, so their "
                   f"heading sorts by name: a heading that does not sort.")
    short = [k for k, cells in zip(tab.model.keys, tab.model.cells,
                                   strict=True)
             if len(cells) != len(HERO_COL_IDS)]
    if short:
        out.append(f"rows {short[:3]} carry a cell count other than the "
                   f"{len(HERO_COL_IDS)} columns'.")
    return out


def _show_missing_adds_rather_than_replaces(tab):
    """`Show missing characters` ADDS to the roster, never swaps it; a
    missing row says `-` for what there is no capture behind, and is
    its Element's colour faded, for every Element."""
    from game_data.characters import ATTRIBUTE_COLORS
    from models.character_info import CharacterInfo
    from ui_qt.heroes_tab import row_colour
    from views.heroes import HERO_TAG_MISSING, HERO_TAG_UNKNOWN

    out = []
    for element in [*ATTRIBUTE_COLORS, HERO_TAG_UNKNOWN]:
        if row_colour(HERO_TAG_MISSING + element) == row_colour(element):
            out.append(f"a missing {element!r} row is the colour of an "
                       f"owned one, not faded: nothing tells the two "
                       f"apart. See `row_colour`.")
    unknown = "<uncaptured probe>"
    was = tab.show_missing.isChecked()
    tab.optimizer.character_info[unknown] = CharacterInfo(res_id=0,
                                                          name=unknown)
    try:
        tab.show_missing.setChecked(False)
        tab.refresh_heroes()
        owned = set(_names(tab))
        if len(owned) <= 1:
            _say("no roster, so Show missing characters was not checked "
                 "against one")
            return out
        tab.show_missing.setChecked(True)
        shown = set(_names(tab))
        if not owned <= shown:
            out.append(f"turning it on DROPPED {sorted(owned - shown)}: the "
                       f"roster is the union of the capture's with "
                       f"CHARACTERS.")
        missing = [k for k in _names(tab) if tab.rows[k].get("missing")]
        if not missing:
            _say("every combatant is owned, so a missing row was not read")
            return out
        cells = tab.model.cells[tab.model.row_of(missing[0])]
        wrong = [cells[c][0] for c in (4, 5, 6) if cells[c][0] != "-"]
        if wrong:
            out.append(f"{missing[0]} is missing but reads {wrong} for "
                       f"Level/Nodes/Ego: a number there reads as an owned "
                       f"combatant at rock bottom.")
    finally:
        tab.optimizer.character_info.pop(unknown, None)
        tab.show_missing.setChecked(was)
        tab.refresh_heroes()
    return out


def _combatant_selection_survives_a_rebuild(tab):
    """A rebuilt or re-sorted list comes back to the same combatant,
    found by name."""
    tab.refresh_heroes()
    names = _names(tab)
    if len(names) < 2:
        _say("fewer than two combatants, so the selection was not moved")
        return []
    out = []
    target = names[len(names) // 2]
    _select(tab, target)
    tab.refresh_heroes()
    pump()
    got = tab.list.selected_key()
    if got != target or tab.current != target:
        out.append(f"a rebuild moved the selection from {target!r} to "
                   f"{got!r} (card: {tab.current!r}).")
    tab.sort_heroes("gs")
    pump()
    got = tab.list.selected_key()
    if got != target or tab.current != target:
        out.append(f"re-sorting moved the selection from {target!r} to "
                   f"{got!r} (card: {tab.current!r}).")
    tab.sort_heroes("name")
    if tab.sort_reverse:
        tab.sort_heroes("name")
    return out


def _node_lines_carry_the_games_words(tab):
    """Node 7's and Node 5.1's description on the Character card carries
    the client's words as its tip, from just past the level to the
    line's end, and starts on the description stop; the level carries
    none, and the tip is the shown combatant's."""
    from PySide6.QtGui import QTextCursor

    import game_client
    from game_data import POTENTIAL_NODES
    from game_data.potential_7 import node_words
    from ui_qt.heroes_tab import CHAR_NODE_TAB_DESC, TEXT_INSET
    from views import heroes as ht

    infos = tab.optimizer.character_info
    names = _names(tab)
    worded = [n for n in names if infos.get(n)
              and game_client.potential_text(infos[n].res_id, 70)]
    if not worded:
        _say("no combatant the client has node words for, so the card's "
             "node tips were not read")
        return []
    out = []
    name = worded[0]
    _select(tab, name)
    rid = infos[name].res_id
    if tab.card.res_id != rid:
        out.append(f"the card's tips are for res_id {tab.card.res_id}, not "
                   f"{name}'s {rid}.")
    document = tab.card.document()
    for node in POTENTIAL_NODES:
        if node.wire not in ht.CHAR_NODE_WORDS:
            continue
        prefix = f"{ht.CHAR_SUBLIST_INDENT}Node {node.shown}:\t"
        block = document.begin()
        while block.isValid() and not block.text().startswith(prefix):
            block = block.next()
        if not block.isValid():
            out.append(f"{name}'s card has no Node {node.shown} line.")
            continue
        text = block.text()
        start = text.find("\t", len(prefix)) + 1
        want = node_words(rid, node.wire) or ""
        tips = []
        cursor = QTextCursor(document)
        for at in range(len(text)):
            cursor.setPosition(block.position() + at + 1)
            tips.append(cursor.charFormat().toolTip())
        if any(tips[:start]):
            out.append(f"Node {node.shown}'s level carries a tip: only the "
                       f"description does.")
        if not start or any(tip != want for tip in tips[start:]):
            out.append(f"Node {node.shown}'s description on {name}'s card "
                       f"does not carry the client's words all along it.")
        cursor.setPosition(block.position() + start)
        x = tab.card.cursorRect(cursor).x() + tab.card.horizontalScrollBar(
        ).value()
        if abs(x - (TEXT_INSET[0] + CHAR_NODE_TAB_DESC)) > 2:
            out.append(f"Node {node.shown}'s description starts at {x}px, "
                       f"not on the description stop at "
                       f"{TEXT_INSET[0] + CHAR_NODE_TAB_DESC}px: the node "
                       f"lines lost their stops.")
    return out


def _an_unequipped_combatant_shows_its_stats(tab):
    """A combatant wearing no Memory Fragments shows its stats on the
    card, not a dash for each."""
    from views import heroes as ht
    names = _names(tab)
    bare = [n for n in names if n in tab.optimizer.character_info
            and not tab.optimizer.characters.get(n)
            and not tab.rows[n].get("missing")]
    if not bare:
        _say("no combatant without Memory Fragments in the snapshot, so "
             "the card's stats without them were not checked")
        return []
    _select(tab, bare[0])
    card = _card_lines(tab)
    out = []
    for stat in ("ATK", "DEF", "HP", "CRate"):
        label = ht.HERO_STAT_DISPLAY[stat] + "\t"
        line = next((ln for ln in card if label in ln), "")
        value = line.split(label, 1)[1].split("\t", 1)[0] \
            if label in line else None
        if not value or value == "-":
            out.append(f"{bare[0]}, wearing no Memory Fragments, shows "
                       f"{stat} as {value!r} on the card.")
    return out


def _gear_cells_take_the_stated_width(tab):
    """Every Equipped Memory Fragments cell is `GEAR_CELL_W` wide, and
    the two columns of cells sit a SET apart."""
    from ui_qt import spacing
    from ui_qt.heroes_tab import GEAR_CELL_W
    out = []
    widths = {slot: cell.width() for slot, cell in tab.cells.items()}
    off = {slot: w for slot, w in sorted(widths.items()) if w != GEAR_CELL_W}
    if off:
        out.append(f"gear cells by slot are {off} px wide, not "
                   f"GEAR_CELL_W's {GEAR_CELL_W}.")
    left, right = tab.cells[3], tab.cells[4]
    gap = right.mapTo(tab, right.rect().topLeft()).x() \
        - left.mapTo(tab, left.rect().topRight()).x() - 1
    if gap != spacing.SET.px:
        out.append(f"the gear cells' columns are {gap}px apart, not SET's "
                   f"{spacing.SET.px}.")
    return out


def _every_set_description_shows_whole(tab):
    """A cell's text ends inside it whatever set the fragment is of:
    the vertical scrollbar is off, so the rows past the cell are cut
    with nothing said."""
    from game_data.sets import named_sets, set_name
    out = []
    piece = next((p for gear in tab.optimizer.characters.values()
                  for p in gear if len(p.substats) == 4), None)
    if piece is None:
        _say("no fragment of four substats is worn, so whether each set's "
             "description fits its cell was not measured")
        return out
    cell = tab.cells[piece.slot_num]
    was = piece.set_id
    try:
        for set_id in sorted(named_sets()):
            piece.set_id = set_id
            cell.show_piece(piece.slot_num, piece, [piece], 50.0)
            over = cell._overflow()
            if over > 0:
                out.append(f"{set_name(set_id)}'s description runs "
                           f"{over:.0f}px past its gear cell, cut off.")
    finally:
        piece.set_id = was
        tab.show_details(tab.current)
    return out


STEPS = (_character_card_lines_fit, _hero_columns_line_up,
         _every_set_description_shows_whole,
         _show_missing_adds_rather_than_replaces,
         _combatant_selection_survives_a_rebuild,
         _node_lines_carry_the_games_words,
         _an_unequipped_combatant_shows_its_stats,
         _gear_cells_take_the_stated_width)


def _check(work):
    window, tab = _build(work)
    out = []
    for step in STEPS:
        out.extend(f"{step.__name__}: {c}" for c in step(tab))
    window.close()
    return {"failures": out, "notes": list(_SAID)}


def run():
    require_qt()
    add_source_to_path()
    out, said = [], []
    for scale in SCALES:
        got = in_qt("checks.check_qt_combatants:_check", scale=scale,
                    args=(tempfile.mkdtemp(prefix="qt_combatants_"),))
        out.extend(f"at {scale:g}x: {c}" for c in got["failures"])
        said.extend(n for n in got["notes"] if n not in said)
    for text in said:
        note(text)
    return out


# Faults in `__init__`s that call zero-argument `super()`, which a text
# fault cannot recompile: each wraps the method instead.

def _card_narrowed():
    from ui_qt import heroes_tab
    made = heroes_tab.CharacterCard.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.setFixedWidth(self.width() - 40)

    heroes_tab.CharacterCard.__init__ = init


def _cell_narrowed():
    from ui_qt import heroes_tab
    made = heroes_tab.GearCell.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.setFixedWidth(heroes_tab.GEAR_CELL_W - 10)

    heroes_tab.GearCell.__init__ = init


FAULTS = [
    ("a rebuild selects by place, not by name",
     "ui_qt.heroes_tab:HeroesTab.refresh_heroes",
     "        keep = self.current\n",
     "        keep = None\n",
     "moved the selection"),
    ("a missing row in its owned colour",
     "ui_qt.heroes_tab:row_colour",
     "        return view._fade(tone, COLORS[\"fg_dim\"], "
     "view.HERO_MISSING_FADE) \\\n            if missing else tone\n",
     "        return tone\n",
     "not faded"),
    ("the node words left off the card",
     "ui_qt.heroes_tab:CharacterCard.show_card",
     "            tip_format(fmt, node_words(res_id, wires[tag]) or \"\")\n",
     "            tip_format(fmt, \"\")\n",
     "does not carry the client's words"),
    ("the node lines on the stat block's stops",
     "ui_qt.heroes_tab:CharacterCard.show_card",
     "            fmt.setTabPositions(nodes if tag == view.CHAR_NODE_TAG\n"
     "                                else stats)\n",
     "            fmt.setTabPositions(stats)\n",
     "lost their stops"),
    ("the card narrower than its widest line", _card_narrowed, None, None,
     "widest line clips"),
    ("the card's blocks spaced past its height",
     "ui_qt.heroes_tab:CharacterCard.show_card",
     "                fmt.setTopMargin(half)\n",
     "                fmt.setTopMargin(half * 12)\n",
     "last lines are not"),
    ("an unequipped combatant's stats left out",
     "ui_qt.heroes_tab:HeroesTab.show_details",
     "        if info is not None:\n            values = view.stat_values(",
     "        if info is not None and gear:\n            values = "
     "view.stat_values(",
     "wearing no Memory Fragments"),
    ("a long set description cut off",
     "ui_qt.heroes_tab:GearCell.show_piece",
     "        if over > 0:\n", "        if False:\n",
     "past its gear cell, cut off"),
    ("a gear cell short of its width", _cell_narrowed, None, None,
     "not GEAR_CELL_W"),
]
