"""The Qt Materials tab, built in a window over a copy of the settings
and the newest snapshot, at the default size, offscreen, at every UI
scale.

**The Tk tab's assertions, by name** (`check_tabs_build`):
`_materials_rows_each_register` (a figures block per row under its own
key, each column's box its own, the rows held by their right edge so
the tiers stand in columns), `_materials_figures_fit` (no figure
painted past its block or onto its label) and
`_materials_catches_up_when_shown`.

**What the Qt tab adds**: every item's place holds its art once the
tab has been shown, and the reserved column's rows stand level with
the rows beside them.

The box it ticks is in the check's copy of the settings.
"""

import tempfile

from ._harness import add_source_to_path, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "the Qt Materials tab"

SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)

_SAID = []


def _say(text):
    _SAID.append(text)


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
    else:
        _say("no snapshot: the figures are checked at their dashes")
    window = MainWindow(core, quiet=True)
    window.show()
    window.resize(shell.WINDOW_W, shell.WINDOW_H)
    window.tabs.setCurrentWidget(window.slots["materials"].holder)
    pump()
    return window, window.tab("materials")


def _x(widget, top):
    """`widget`'s left edge in `top`'s coordinates."""
    from PySide6.QtCore import QPoint
    return widget.mapTo(top, QPoint(0, 0)).x()


# ------------------------------------------------------------ the checks

def _materials_rows_each_register(window, tab):
    """A figures block per row under its own (column, row name) key; a
    promotion row takes the generic, an EXP row never; each column's box
    writes its own setting; and every row of a column ends on one right
    edge, so its icons stand in tier columns."""
    from views.materials import COLUMNS, TOTAL_LABEL, include_generic_key

    out = []
    want = sum(len(spec.names) + (1 if spec.levelling else 0)
               for spec in COLUMNS)
    if len(tab.material_stats) != want:
        out.append(f"{len(tab.material_stats)} figure blocks registered for "
                   f"{want} rows. Keys are (column, row name), and a "
                   f"collision loses a row silently: it still draws, it "
                   f"just stops updating.")
    for index, spec in enumerate(COLUMNS):
        for name in spec.names:
            row = tab.material_stats.get((index, name))
            if row is None:
                out.append(f"no figures registered for {(index, name)}")
                continue
            drawn = [label for label, _values in row[0].rows]
            wanted = [TOTAL_LABEL] + [w for w, _c in spec.targets]
            if drawn != wanted:
                out.append(f"{(index, name)} carries figures {drawn}, not "
                           f"{wanted}")
            if not row[6]:
                out.append(f"{(index, name)} refuses the column's generic, "
                           f"which IS that family's bottom tier")
        if spec.levelling:
            row = tab.material_stats.get((index, spec.levelling[0]))
            if row is not None and row[6]:
                out.append(f"the {spec.key} column's EXP row takes the "
                           f"generic: a Certificate buys no exp")

    # Each box its own setting.
    sm = tab.settings_manager
    before = {spec.key: bool(sm.get(include_generic_key(spec.key), False))
              for spec in COLUMNS}
    last = len(COLUMNS) - 1
    box = tab.include_generic[last]
    box.setChecked(not box.isChecked())
    pump()
    after = {spec.key: bool(sm.get(include_generic_key(spec.key), False))
             for spec in COLUMNS}
    moved = [k for k in after if after[k] != before[k]]
    if moved != [COLUMNS[last].key]:
        out.append(f"ticking the {COLUMNS[last].key} column's box moved the "
                   f"settings of {moved or 'no column'}, not its own")
    box.setChecked(not box.isChecked())
    pump()

    # Rows held by the right edge: each row's last icon ends where every
    # other row's in the column does.
    for index, rows in tab.rows.items():
        rights = {}
        for widget in rows:
            places = getattr(widget, "places", ())
            if places:
                rights[widget.objectName()] = (_x(places[-1], tab)
                                               + places[-1].width())
        if len(set(rights.values())) > 1:
            out.append(f"column {index}'s rows end at {sorted(set(rights.values()))}"
                       f"px, not one edge: a row held any other way than by "
                       f"its right edge puts its icons off the tier column. "
                       f"{rights}")
    return out


def _materials_figures_fit(window, tab):
    """No figure painted past its block's right edge or onto the label
    beside it. Checked with each value at its widest -- `400%`, or a
    total as many digits as its column reserves -- so the structural
    case is caught however few items are held."""
    from PySide6.QtGui import QFontMetrics

    from ui_qt import materials_tab as mt

    out = []
    blocks = [(key, row[0]) for key, row in tab.material_stats.items()]
    blocks += [(("advanced", i), b) for i, (b, _ids)
               in tab.advanced_stats.items()]
    if tab.gacha_figures is not None:
        blocks.append((("gacha",), tab.gacha_figures))
    gap = mt.spacing.CONTROL.px
    for key, block in blocks:
        kept = block.rows
        digits = (mt.EXP_VALUE_DIGITS
                  if key in {(i, s.levelling[0]) for i, s
                             in enumerate(mt.COLUMNS) if s.levelling}
                  else mt.VALUE_DIGITS)
        # Measured in the stat face, which is what the block paints in.
        metrics = QFontMetrics(block.stat_font)
        widest = [(label, tuple(max(("0" * digits, mt.VALUE_WIDEST),
                                    key=metrics.horizontalAdvance)
                                for _v in values))
                  for label, values in kept]
        block.rows = tuple(widest)
        try:
            for index in range(len(block.rows)):
                label = block.label_rect(index)
                values = block.value_rects(index)
                if label.left() < 0:
                    out.append(f"{key} line {index}'s label starts at "
                               f"{label.left()}px, outside its block")
                edge = label.right() + 1
                for rect in values:
                    if rect.left() < edge + (gap if edge == label.right() + 1
                                             else mt.spacing.SET.px):
                        out.append(f"{key} line {index}: a value at "
                                   f"{rect.left()}px runs onto what is "
                                   f"left of it, ending at {edge}px")
                    if rect.right() + 1 > block.width():
                        out.append(f"{key} line {index}: a value ends at "
                                   f"{rect.right() + 1}px inside a "
                                   f"{block.width()}px block, so it is "
                                   f"clipped")
                    edge = rect.right() + 1
        finally:
            block.rows = kept
    return out


def _materials_catches_up_when_shown(window, tab):
    """A redraw skipped while another tab shows, and made once when the
    tab is shown again."""
    out = []
    if not tab.optimizer.raw_data:
        return out
    other = window.slots["optimizer"].holder
    window.tabs.setCurrentWidget(other)
    pump()
    before = tab.draws
    tab.refresh_materials()
    pump()
    if tab.draws != before:
        out.append("the tab redrew while another tab was showing. That "
                   "redraw sits in every capture reload.")
    window.tabs.setCurrentWidget(window.slots["materials"].holder)
    pump()
    if tab.draws - before != 1:
        out.append(f"the tab redrew {tab.draws - before} times when shown "
                   f"after a skipped refresh, not once. It would show the "
                   f"counts of whenever it was last visible.")
    return out


def _art_in_every_place(window, tab):
    """Every item's place holds its art once the tab has been shown."""
    places = list(tab.icons.values()) + tab.reserved_tiles + [
        p for p, _h, _c in tab.module_icons]
    bare = [p for p in places if p.shown is None or p.shown[0] != "art"]
    if bare:
        return [f"{len(bare)} of {len(places)} item places show no art "
                f"after the tab was shown"]
    return []


def _reserved_rows_level(window, tab):
    """The reserved column's first item stands level with the rows
    beside it: its blank heading is the headings' height."""
    from PySide6.QtCore import QPoint

    from ui_qt.item_icons import ItemIcon
    first = next(iter(tab.rows[0][0].places), None)
    holder = [w for w in tab.findChildren(ItemIcon)
              if w.parent().objectName() == "materials_reserved"]
    if not holder or first is None:
        return ["no reserved column or no first row to compare"]
    top = min(w.mapTo(tab, QPoint(0, 0)).y() for w in holder)
    want = first.mapTo(tab, QPoint(0, 0)).y()
    if top != want:
        return [f"the reserved column starts at {top}px, the rows beside "
                f"it at {want}px"]
    return []


STEPS = (_materials_rows_each_register, _materials_figures_fit,
         _materials_catches_up_when_shown, _art_in_every_place,
         _reserved_rows_level)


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
        got = in_qt("checks.check_qt_materials:_check", scale=scale,
                    args=(tempfile.mkdtemp(prefix="qt_materials_"),))
        out.extend(f"at {scale:g}x: {c}" for c in got["failures"])
        said.extend(n for n in got["notes"] if n not in said)
    for text in said:
        note(text)
    return out


FAULTS = [
    ("every row under one key",
     "ui_qt.materials_tab:MaterialsTab._row",
     "        self.material_stats[(index, shown)] = (\n",
     "        self.material_stats[(index, 0)] = (\n",
     "figure blocks registered"),
    ("rows held by their centre",
     "ui_qt.materials_tab:MaterialsTab._column",
     "            rows.addWidget(widget, 0, Qt.AlignRight)\n",
     "            rows.addWidget(widget, 0, Qt.AlignHCenter)\n",
     "not one edge"),
    ("one setting for every box",
     "ui_qt.materials_tab:MaterialsTab._generic_toggled",
     "            sm.set(include_generic_key(COLUMNS[index].key), bool(on))\n",
     "            sm.set(include_generic_key(COLUMNS[0].key), bool(on))\n",
     "not its own"),
    ("no gap between label and value",
     "ui_qt.materials_tab:column_stops",
     "    return stop, stop + gap + value\n",
     "    return stop, stop + value\n",
     "runs onto"),
    ("a redraw while hidden",
     "ui_qt.materials_tab:MaterialsTab.refresh_materials",
     "        if not self.isVisible():\n",
     "        if False:\n",
     "while another tab"),
    ("no catch-up when shown",
     "ui_qt.materials_tab:MaterialsTab.showEvent",
     "        if self.stale or not self.drawn:\n",
     "        if not self.drawn:\n",
     "not once"),
    ("the reserved column without its blank heading",
     "ui_qt.materials_tab:MaterialsTab._reserved_column",
     "        layout.addWidget(blank)\n",
     "        blank.hide()\n",
     "reserved column starts"),
]
