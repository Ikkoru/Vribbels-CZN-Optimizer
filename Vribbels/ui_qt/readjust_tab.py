"""The Substat Readjustment tab: which fully upgraded Legendary Memory
Fragments a Shuffling Quartz does most for.

A readjustment deals a fragment's upgrades out again and the player
keeps Before or After, so it can only gain; `readjust` works out what
it is expected to, plainly (1 Quartz) and with the best substat
excluded (2 Quartz), and the list ranks every fragment by the better of
the two per Quartz. `docs/readjust.md` has the model; the words, the
rows and their sort are `views.readjust`'s, shared with the Tk tab.

**The work is the window's** (`MainWindow.readjust_work`, a
`readjust_work.ReadjustWork`): it works out every combatant's readings
in worker processes from launch, and tells this tab when it has more.
The tab draws only while it shows, and catches up when shown; showing
it also reads again what another tab may have changed (a preset, an
Optimizer setting).

**The Memory Fragments list takes `UPPER_SHARE` of the height the
three lists share**, Details and Before / After the rest
(`SplitColumn`): each row is its panel's own height without its list,
plus that share.
"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox,
                               QPushButton, QSizePolicy, QWidget)

import item_amounts
import readjust as rj
from game_data import EQUIPMENT_SLOTS, SETS
from game_data.characters import ATTRIBUTE_COLORS
from game_data.sets import named_sets, set_named, set_pieces
from game_data.sets import set_name as set_name_of
from readjust_work import (BACKGROUND_KEY, COMBATANT_KEY, MEASURE_KEY, MIX,
                           MODE_KEY, WEIGHTS_KEY, ReadjustWork)
from views import readjust as view
from views.palette import COLORS
from views.readjust import (COUNT, DEAL_TIPS, DEAL_TITLE, DETAIL_TIPS,
                            DETAIL_TITLE, FAILED, HEAD_TIPS, HELD, LOADING,
                            MEASURES, MODES, NO_BUILD, NO_DATA, NO_DEAL,
                            NO_DETAIL, NO_PRESET, NO_PROGRESS, NOBODY, NOTE,
                            NOTE_FIRST, OWNER_KEY, OWNERS, VERDICT_COLOURS,
                            WEIGHT_MAX, WEIGHTED_ONLY, WEIGHTS_SORT_KEY,
                            _value, _words, best_readings, deal_verdict,
                            held_colour, progress_lines, shared_readings,
                            verdict_parts)

from . import spacing
from .tables import KeyedTable, KeyedTableView
from .widgets import Panel, all_none_row, label, paint_text, spin

# The list: (column, heading, alignment, the widest it holds). Sized
# off the heading and the samples in the list's own fonts.
COLUMNS = (
    ("slot", "Slot", "c", ("VI",)),
    ("set", "Set", "w", ("Offering of the Void",)),
    ("main", "Main", "w", ("Instinct DMG%",)),
    ("worn", "Equipped", "w", ("Heidemarie",)),
    ("subs", "Substats", "w",
     ("Extra DMG% 12.6% (+3)  CDmg 12.4% (+3)  DoT% 15.3% (+4)  "
      "Flat DEF 14 (+3)",)),
    ("for", "For", "w", ("Heidemarie",)),
    ("now", "Now", "e", ("-10.00%", "100.0")),
    ("avg", "Avg", "e", ("-10.00%", "100.0")),
    ("gain", "Reroll", "e", ("+10.00%",)),
    ("chance", "Chance", "e", ("100%",)),
    ("excl", "Exclude", "w", ("Extra DMG%",)),
    ("xgain", "Gain", "e", ("+10.00%",)),
    ("xchance", "Chance", "e", ("100%",)),
    ("best", "Best", "e", ("+10.00%", "+100.0")),
    ("use", "Use", "w", ("Exclude",)),
    ("per", "Per Quartz", "e", ("10.00%",)),
)
IDS = [c[0] for c in COLUMNS]
DEAL_COLUMNS = (
    ("name", "Combatant", "w", ("Heidemarie",)),
    ("weight", "Weight", "e", ("10",)),
    ("change", "Top Δ", "e", ("+10.00%",)),
    ("weighted", "Weighted", "e", ("+100.00%",)),
    ("gap_before", "Gap Before", "e", ("-10.00%",)),
    ("gap_after", "Gap After", "e", ("-10.00%",)),
    ("gs_before", "GS Before", "e", ("100.0",)),
    ("gs_after", "GS After", "e", ("100.0",)),
    ("in_top", "In Top", "w", ("Before",)),
)
DETAIL_COLUMNS = (
    ("name", "Combatant", "w", ("Heidemarie",)),
    ("weight", "Weight", "e", ("10",)),
    ("gain", "Gain", "e", ("-10.00%", "-100.0")),
    ("loss", "Loss", "e", ("100%",)),
    ("weighted", "Weighted", "e", ("-100.00%", "-1000.0")),
)
WEIGHT_COLUMNS = (
    ("name", "Combatant", "w", ("Heidemarie",)),
    ("weight", "Weight", "e", ("10",)),
)
# The share of the lists' summed height the Memory Fragments list
# takes; Details and Before / After under it share the rest.
UPPER_SHARE = 3 / 5
# The Sets panel's columns, as many as the Memory Fragments tab's.
SET_COLUMNS = 5
# How long the weight has to hold still before a new reading.
SETTLE_MS = 400
# The Slots grid: (slot, row, column), the Memory Fragments tab's order.
SLOT_GRID = ((3, 0, 0), (4, 0, 1), (2, 1, 0), (5, 1, 1), (1, 2, 0),
             (6, 2, 1))
# The key of the one row that says why the list is empty. Not named
# `*_KEY`: check_settings_roundtrip reads such a constant as a settings
# key.
WORDS_ROW = "__words__"


def _model(columns, tips):
    return KeyedTable([(key, title, align) for key, title, align, _s
                       in columns], tips=lambda key: tips.get(key))


def _view(model, columns, name, parent):
    table = KeyedTableView(model, parent, name=name, narrow=True)
    table.fit_columns({key: samples for key, _t, _a, samples in columns})
    # The list's height is the split's (`SplitColumn`), never its rows'.
    table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
    return table


def _plain(values):
    return [(str(v), None) for v in values]


class SplitColumn(QWidget):
    """The Memory Fragments panel over the Details and Before / After
    row, the lists' summed height shared `UPPER_SHARE` to the rest.

    Each part's stretch is set to the height it should have, so the
    layout, which shares the column by stretch, gives it exactly that;
    the lists ask for no height of their own (`_view`), so what a part
    asks for is its titles and pads alone."""

    def __init__(self, upper, lower, lists, parent=None):
        super().__init__(parent)
        self.upper, self.lower = upper, lower
        self.layout_ = spacing.vbox(self, spacing.UNRELATED)
        self.layout_.addWidget(upper, 1)
        self.layout_.addWidget(lower, 1)
        self.sizes = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.split()

    def split(self):
        height = self.height() - self.layout_.spacing()
        upper_over = self.upper.sizeHint().height()
        lower_over = self.lower.sizeHint().height()
        lists = max(0, height - upper_over - lower_over)
        top = round(lists * UPPER_SHARE)
        sizes = (upper_over + top, max(1, height - upper_over - top))
        if sizes != self.sizes and min(sizes) > 0:
            self.sizes = sizes
            self.layout_.setStretch(0, sizes[0])
            self.layout_.setStretch(1, sizes[1])


class ReadjustTab(QWidget):
    """The Substat Readjustment tab over `core`; `window` the main
    window, None for a tab built alone."""

    def __init__(self, core, window=None):
        super().__init__()
        self.setObjectName("readjust_tab")
        self.core = core
        self.window_ = window
        # The window's work; a tab built alone keeps one of its own that
        # never starts a worker (`ReadjustWork.enabled`).
        self.work = getattr(window, "readjust_work", None) \
            or ReadjustWork(core, lambda ms, fn: QTimer.singleShot(ms, fn))
        self.work.listeners.append(self._show_work)
        self._shown = None
        self._words = None              # see `_draw`
        self._sort = ("per", True)
        self._by_key = {}
        self._detail_memo = {}
        self._detail_widths = None
        self._deal_gs = (None, {})
        self.slot_boxes = {}
        self.set_boxes = {}
        self._sets_drawn = None
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(SETTLE_MS)
        self._settle.timeout.connect(self.refresh_readjust)
        self._build()
        if window is not None and hasattr(window, "data_loaded"):
            window.data_loaded.connect(self.refresh_readjust)
        self.refresh_readjust()

    # ------------------------------------------------------------ context

    @property
    def optimizer(self):
        return self.core.optimizer

    @property
    def settings_manager(self):
        return getattr(self.core, "settings_manager", None)

    # ------------------------------------------------------------ layout

    def _build(self):
        page = spacing.vbox(self, spacing.UNRELATED, spacing.EDGE)
        top = spacing.hbox(None, spacing.GROUP)
        top.addLayout(self._controls(), 0)
        # The Slots column and the Sets panel one height: the speed
        # buttons at the Slots column's foot stand on the Sets panel's.
        filters = spacing.hbox(None, spacing.GROUP)
        filters.addLayout(self._slots_column(), 0)
        filters.addWidget(self._sets_panel(), 0)
        top.addLayout(filters, 0)
        top.setAlignment(filters, Qt.AlignTop)
        top.addLayout(self._note(), 1)
        top.addLayout(self._status(), 0)
        page.addLayout(top)

        body = spacing.hbox(None, spacing.GROUP)
        self.weights_panel = Panel("Weights", self, framed=False,
                                   name="readjust_weights")
        self.weights_model = _model(WEIGHT_COLUMNS, {})
        self.weight_list = _view(self.weights_model, WEIGHT_COLUMNS,
                                 "readjust_weight_list", self)
        self.weight_list.narrow = False
        self.weight_list.heading.connect(self._sort_weights)
        self.weight_list.selectionModel().selectionChanged.connect(
            self._on_pick_weight)
        self.weights_panel.body.addWidget(self.weight_list, 1)
        body.addWidget(self.weights_panel, 0)

        upper = Panel("Memory Fragments", self, framed=False,
                      name="readjust_fragments")
        self.model = _model(COLUMNS, HEAD_TIPS)
        self.list = _view(self.model, COLUMNS, "readjust_list", self)
        self.list.heading.connect(self._sort_by)
        self.list.picked.connect(lambda _key: self._show_details())
        upper.body.addWidget(self.list, 1)

        lower = QWidget(self)
        lower.setObjectName("readjust_lower")
        row = spacing.hbox(lower, spacing.GROUP)
        row.addWidget(self._details_panel(lower), 0)
        row.addWidget(self._deal_panel(lower), 1)
        self.split = SplitColumn(upper, lower, self)
        body.addWidget(self.split, 1)
        page.addLayout(body, 1)
        self._show_mode()

    def _controls(self):
        """The dropdowns stacked, and at the foot of the row the weight
        of the combatant picked in the Weights list, over that list."""
        grid = spacing.grid(None, spacing.CONTROL, spacing.ROWS)
        sm = self.settings_manager

        def kept(key, default):
            value = sm.get(key) if sm is not None else None
            return default if value is None else value

        self.measure_box = self._dropdown(
            grid, 0, "Score:", MEASURES, _words(MEASURES, kept(MEASURE_KEY,
                                                               rj.GEAR)))
        self.mode_box = self._dropdown(
            grid, 1, "For:", MODES, _words(MODES, kept(MODE_KEY, "one")))
        self.combatant_box = QComboBox(self)
        self.combatant_box.setObjectName("readjust_combatant")
        self.combatant_box.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self._kept_combatant = kept(COMBATANT_KEY, "") or ""
        self.combatant_box.activated.connect(lambda _i: self._changed())
        grid.addWidget(self.combatant_box, 2, 1)
        self.owner_box = self._dropdown(
            grid, 3, "MFs:", OWNERS, _words(OWNERS, kept(OWNER_KEY, "all")))
        # Every dropdown as wide as the widest option of the three lists.
        widest = max(box.sizeHint().width() for box in
                     (self.measure_box, self.mode_box, self.owner_box))
        for box in (self.measure_box, self.mode_box, self.owner_box,
                    self.combatant_box):
            box.setMinimumWidth(widest)
        column = spacing.vbox(None, spacing.ROWS)
        column.addLayout(grid)
        column.addStretch(1)
        weight = spacing.hbox(None, spacing.CONTROL)
        self.weight_label = label("Set weight:", self)
        self.weight_spin = spin(0, WEIGHT_MAX, self, value=0)
        self.weight_spin.setObjectName("readjust_weight_spin")
        self.weight_spin.valueChanged.connect(lambda _v: self._on_weight())
        weight.addWidget(self.weight_label)
        weight.addWidget(self.weight_spin)
        weight.addStretch(1)
        column.addLayout(weight)
        return column

    def _dropdown(self, grid, row, words, pairs, chosen):
        grid.addWidget(label(words, self), row, 0)
        box = QComboBox(self)
        box.setObjectName("readjust_" + words.rstrip(":").lower())
        box.addItems([w for w, _v in pairs])
        box.setCurrentText(chosen)
        box.activated.connect(lambda _i: self._changed())
        grid.addWidget(box, row, 1)
        return box

    def _slots_column(self):
        """The Slots panel, and at the column's foot whether the work
        runs from launch and how fast."""
        column = spacing.vbox(None, spacing.BLOCK)
        panel = Panel("Slots", self, name="readjust_slots")
        grid = spacing.grid(None, spacing.SET, spacing.ROWS)
        for slot, row, col in SLOT_GRID:
            box = QCheckBox(EQUIPMENT_SLOTS[slot], panel.frame)
            box.setObjectName(f"readjust_slot_{slot}")
            box.setChecked(True)
            box.toggled.connect(lambda _on: self._filtered())
            self.slot_boxes[slot] = box
            grid.addWidget(box, row, col)
        panel.body.addLayout(grid)
        row, _every, _none = all_none_row(
            panel.frame, lambda: self._all(self.slot_boxes, True),
            lambda: self._all(self.slot_boxes, False))
        panel.body.addLayout(row)
        column.addWidget(panel, 0)
        column.addStretch(1)
        self.background_box = QCheckBox("Work in the background", self)
        self.background_box.setObjectName("readjust_background")
        self.background_box.setChecked(self.work.background())
        self.background_box.toggled.connect(self._on_background)
        column.addWidget(self.background_box)
        buttons = spacing.hbox(None, spacing.SET)
        self.full_button = QPushButton("Full speed", self)
        self.full_button.setObjectName("readjust_full")
        self.full_button.clicked.connect(self.work.full_speed)
        self.slow_button = QPushButton("Background", self)
        self.slow_button.setObjectName("readjust_slow")
        self.slow_button.clicked.connect(self.work.background_speed)
        buttons.addWidget(self.full_button)
        buttons.addWidget(self.slow_button)
        buttons.addStretch(1)
        column.addLayout(buttons)
        return column

    def _sets_panel(self):
        self.sets_panel = Panel("Sets", self, name="readjust_sets")
        self.set_grid = spacing.grid(None, spacing.SET, spacing.ROWS)
        self.sets_panel.body.addLayout(self.set_grid)
        row, _every, _none = all_none_row(
            self.sets_panel.frame, lambda: self._all(self.set_boxes, True),
            lambda: self._all(self.set_boxes, False))
        self.sets_panel.body.addLayout(row)
        self.sets_panel.body.addStretch(1)
        return self.sets_panel

    def _note(self):
        """How to use the tab, step by step; its first line in parts,
        each its own colour, at the font's own pitch with the rest."""
        note = spacing.vbox(None, spacing.NONE)
        first = spacing.hbox(None, spacing.NONE)
        self.note_first = []
        for words, tone in NOTE_FIRST:
            part = label(words, self, tone=tone or "fg_dim")
            first.addWidget(part)
            self.note_first.append(part)
        first.addStretch(1)
        note.addLayout(first)
        self.note_label = label(NOTE, self, tone="fg_dim", wrap=True)
        self.note_label.setObjectName("readjust_note")
        # It wraps inside the width the row leaves it rather than
        # widening the row.
        self.note_label.setSizePolicy(QSizePolicy.Ignored,
                                      QSizePolicy.Preferred)
        note.addWidget(self.note_label)
        note.addStretch(1)
        return note

    def _status(self):
        """The Quartz held and the count, stacked at the row's right
        end, and how far the work has got under them."""
        status = spacing.vbox(None, spacing.NONE)
        self.held_label = label("", self)
        self.held_label.setObjectName("readjust_held")
        self.count_label = label("", self, tone="fg_dim")
        self.count_label.setObjectName("readjust_count")
        self.progress_label = label("", self, tone="fg_dim")
        self.progress_label.setObjectName("readjust_progress")
        status.addWidget(self.held_label, 0, Qt.AlignRight)
        status.addWidget(self.count_label, 0, Qt.AlignRight)
        spacing.add_gap(status, spacing.BLOCK)
        status.addWidget(self.progress_label, 0, Qt.AlignRight)
        status.addStretch(1)
        return status

    def _details_panel(self, parent):
        """The picked MF over a list of what its readjustment does for
        every combatant worked out. The line names its slot, set, For and
        option, each in a column as wide as the widest it can hold, so
        each starts at the same place whatever the MF."""
        panel = Panel(DETAIL_TITLE, parent, framed=False,
                      name="readjust_details")
        line = spacing.hbox(None, spacing.SET)
        self.detail_parts = []
        for index in range(4):
            part = label("", parent, tone="accent")
            part.setObjectName(f"readjust_detail_{index}")
            line.addWidget(part)
            self.detail_parts.append(part)
        # In place of the title row's stretch: the line sits beside the
        # title.
        panel.header.insertLayout(1, line)
        self.detail_model = _model(DETAIL_COLUMNS, DETAIL_TIPS)
        self.detail_list = _view(self.detail_model, DETAIL_COLUMNS,
                                 "readjust_detail_list", parent)
        self.detail_list.narrow = False
        self.detail_list.setSelectionMode(QAbstractItemView.NoSelection)
        panel.body.addWidget(self.detail_list, 1)
        self._show_detail_line((NO_DETAIL, "", "", ""))
        return panel

    def _deal_panel(self, parent):
        """The verdict on the title's line, over every combatant's
        reading of the deal; the version it keeps in its own colour."""
        panel = Panel(DEAL_TITLE, parent, framed=False, name="readjust_deal")
        line = spacing.hbox(None, spacing.NONE)
        self.deal_parts = []
        for index in range(3):
            part = label("", parent, tone="accent")
            part.setObjectName(f"readjust_verdict_{index}")
            self.deal_parts.append(part)
        # A verdict longer than the panel is cut at its edge rather than
        # widening the row.
        self.deal_parts[2].setSizePolicy(QSizePolicy.Ignored,
                                         QSizePolicy.Preferred)
        line.addWidget(self.deal_parts[0])
        line.addWidget(self.deal_parts[1])
        line.addWidget(self.deal_parts[2], 1)
        panel.header.insertLayout(1, line, 1)
        self.deal_model = _model(DEAL_COLUMNS, DEAL_TIPS)
        self.deal_list = _view(self.deal_model, DEAL_COLUMNS,
                               "readjust_deal_list", parent)
        self.deal_list.setSelectionMode(QAbstractItemView.NoSelection)
        panel.body.addWidget(self.deal_list, 1)
        self._show_verdict(NO_DEAL)
        return panel

    # --------------------------------------------------------- settings

    def _save(self, key, value):
        sm = self.settings_manager
        if sm is not None:
            sm.set(key, value)

    def _weights(self):
        sm = self.settings_manager
        stored = sm.get(WEIGHTS_KEY) if sm is not None else None
        return dict(stored) if isinstance(stored, dict) else {}

    def measure(self):
        return _value(MEASURES, self.measure_box.currentText())

    def mode(self):
        return _value(MODES, self.mode_box.currentText())

    # ----------------------------------------------------------- events

    def _changed(self):
        self._save(MEASURE_KEY, self.measure())
        self._save(MODE_KEY, self.mode())
        self._kept_combatant = self.combatant_box.currentText()
        self._save(COMBATANT_KEY, self._kept_combatant)
        self._save(OWNER_KEY, _value(OWNERS, self.owner_box.currentText()))
        self.refresh_readjust()

    def _filtered(self):
        """A Slot or a Set ticked: the same answers, drawn again."""
        self._show_work()

    def _on_background(self, on):
        self._save(BACKGROUND_KEY, bool(on))
        self.work.refresh()

    def _all(self, boxes, on):
        for box in boxes.values():
            box.blockSignals(True)
            box.setChecked(on)
            box.blockSignals(False)
        self._filtered()

    def showEvent(self, event):
        super().showEvent(event)
        # Every time the tab is shown: a preset or an Optimizer setting
        # changed on another tab is read here, and a tab hidden through
        # a load caught up on.
        self.refresh_readjust()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.work.visible = False

    def _show_mode(self):
        """One combatant greys the weights out rather than hiding them,
        so the tab keeps its layout and shows what Several would use."""
        weighted = self.mode() == "weighted"
        self.combatant_box.setVisible(not weighted)
        paint_text(self.weights_panel.title,
                   "accent" if weighted else "fg_dim")
        paint_text(self.weight_label, "fg" if weighted else "fg_dim")
        self.weight_spin.setEnabled(weighted)
        self.weight_list.setSelectionMode(
            QAbstractItemView.ExtendedSelection if weighted
            else QAbstractItemView.NoSelection)
        if not weighted:
            self.weight_list.clearSelection()
        self._weights_dim = not weighted
        self._fill_weights()
        for index, key in enumerate(IDS):
            self.list.setColumnHidden(index,
                                      not weighted and key in WEIGHTED_ONLY)

    def _picked_weights(self):
        rows = self.weight_list.selectionModel().selectedRows()
        return [self.weights_model.keys[r.row()] for r in rows]

    def _on_pick_weight(self, *_args):
        """The spinbox shows the weight of the row last clicked, of
        those picked (Shift and Ctrl pick several)."""
        picked = self._picked_weights()
        if not picked:
            return
        current = self.weight_list.currentIndex()
        focus = self.weights_model.keys[current.row()] \
            if current.isValid() else None
        shown = focus if focus in picked else picked[0]
        self.weight_spin.blockSignals(True)
        self.weight_spin.setValue(self._weights().get(shown, 0))
        self.weight_spin.blockSignals(False)

    def _on_weight(self):
        """The spinbox's weight given to every combatant picked; read
        again once it holds still."""
        picked = self._picked_weights()
        if not picked:
            return
        weight = max(0, min(WEIGHT_MAX, int(self.weight_spin.value())))
        weights = self._weights()
        if all(weights.get(name, 0) == weight for name in picked):
            return
        for name in picked:
            if weight:
                weights[name] = weight
            else:
                weights.pop(name, None)
        self._save(WEIGHTS_KEY, weights)
        self._fill_weights()
        self._settle.start()

    def _sort_by(self, column):
        key, down = self._sort
        self._sort = (column, not down if key == column else True)
        self._draw(self._shown)

    # ------------------------------------------------------------- data

    def _names(self):
        optimizer = self.optimizer
        if optimizer is None:
            return []
        return sorted(set(optimizer.characters)
                      | set(optimizer.character_info))

    def _weights_sort(self):
        """(column, descending) the Weights list is sorted by, as kept."""
        sm = self.settings_manager
        kept = sm.get(WEIGHTS_SORT_KEY) if sm is not None else None
        if isinstance(kept, list) and len(kept) == 2 \
                and kept[0] in ("name", "weight"):
            return kept[0], bool(kept[1])
        return "name", False

    def _sort_weights(self, column):
        """A heading clicked: that column, the other way round where it
        is the column already; a new one starts heaviest or A first."""
        key, down = self._weights_sort()
        down = not down if key == column else column == "weight"
        self._save(WEIGHTS_SORT_KEY, [column, down])
        self._fill_weights()

    def _fill_weights(self):
        """The Weights list, sorted as kept; a row is dim at weight 0,
        and every row with one combatant chosen. Brought to its rows in
        place, so the pick and the current row survive."""
        weights = self._weights()
        key, down = self._weights_sort()
        names = sorted(self._names(), key=str.lower)
        if key == "weight":
            # Ties by name, A first whichever way the weights run.
            names.sort(key=lambda n: weights.get(n, 0), reverse=down)
        elif down:
            names.reverse()
        dim = getattr(self, "_weights_dim", False)
        rows = []
        for name in names:
            weight = weights.get(name, 0)
            tone = None if weight and not dim else "fg_dim"
            rows.append((name, [(name, tone), (str(weight), tone)]))
        self.weights_model.sync(rows)

    def _combatants(self):
        """{combatant: weight} the list is read for."""
        if self.mode() == "weighted":
            return self.work.weights()
        name = self.work.chosen()
        return {name: 1.0} if name else {}

    def _readjustable(self):
        return sorted((f for f in self.optimizer.fragments
                       if rj.readjustable(f)), key=lambda f: f.id)

    def refresh_readjust(self, *_args):
        """Read the controls and the loaded data again and have the work
        plan with them; it tells `_show_work` what it has."""
        self._settle.stop()
        names = self._names()
        box = self.combatant_box
        if [box.itemText(i) for i in range(box.count())] != names:
            box.blockSignals(True)
            box.clear()
            box.addItems(names)
            box.blockSignals(False)
        if names:
            chosen = self._kept_combatant if self._kept_combatant in names \
                else names[0]
            box.setCurrentText(chosen)
        self._show_mode()
        self.work.visible = self.isVisible()
        self.work.refresh()

    def _show_work(self):
        """Draw what the work has: the list once every combatant it is
        read for is worked out, and the progress under the counts.
        Drawn only while the tab shows; `showEvent` catches it up."""
        if not self.isVisible():
            return
        self._show_deal()
        optimizer = self.optimizer
        if optimizer is None or not optimizer.fragments:
            self._fill_sets([])
            self._show_status(None)
            self.progress_label.setText(NO_PROGRESS)
            self.full_button.setEnabled(False)
            self.slow_button.setEnabled(False)
            self._draw([], NO_DATA)
            return
        fragments = self._readjustable()
        self._fill_sets(fragments)
        self._show_progress()
        work = self.work
        if work.error is not None:
            error, work.error = work.error, None
            self._show_status(None)
            self._draw([], FAILED % error)
            return
        combatants = self._combatants()
        if not combatants:
            self._show_status(None)
            self._draw([], NOBODY)
            return
        statuses = {n: work.statuses.get(n) for n in combatants}
        if any(s is None or not s.complete for s in statuses.values()):
            self._show_status(None)
            self._draw(None, LOADING)
            return
        readable = {n: s for n, s in statuses.items() if s.reason is None}
        if not readable:
            self._show_status(None)
            words = NO_PRESET if self.measure() == rj.GEAR else NO_BUILD
            self._draw([], words % ", ".join(sorted(statuses)))
            return
        readings = {n: s.readings for n, s in readable.items()}
        if self.mode() == "weighted":
            mix = work.statuses.get(MIX)
            if mix is None or not mix.complete:
                self._show_status(None)
                self._draw(None, LOADING)
                return
            shown = shared_readings(self._passing(fragments), mix.readings,
                                    readings)
        else:
            shown = best_readings(self._passing(fragments), readings,
                                  {n: combatants[n] for n in readable})
        self._draw(shown)
        self._show_status(len(shown))

    def _show_progress(self):
        work = self.work
        self.progress_label.setText("\n".join(progress_lines(
            work.groups(), work.statuses, work.speed)))
        # Speed means nothing once all is in, or without the background.
        idle = all(s.complete for s in work.statuses.values()) \
            or not work.background()
        for button, speed in ((self.full_button, rj.FULL),
                              (self.slow_button, rj.BACKGROUND)):
            button.setEnabled(not (idle or work.speed == speed))

    def _passing(self, fragments):
        """The fragments the Slots, Sets and MFs filters let through."""
        def set_on(name):
            box = self.set_boxes.get(name)
            return None if box is None else box.isChecked()

        return view.passing(
            fragments,
            lambda slot: (self.slot_boxes[slot].isChecked()
                          if slot in self.slot_boxes else True),
            set_on, _value(OWNERS, self.owner_box.currentText()),
            set(self._combatants()))

    def _show_status(self, count):
        raw = getattr(self.optimizer, "raw_data", None)
        held = item_amounts.held(raw).get(rj.QUARTZ, 0) or 0
        self.held_label.setText(HELD % held)
        paint_text(self.held_label, held_colour(held))
        self.count_label.setText(COUNT % count if count is not None else "")

    def _fill_sets(self, fragments):
        """Every set a name is known for, 4-piece first then 2-piece,
        alphabetical within each, as the Memory Fragments tab lists
        them, each with how many fragments are listed for it. Rebuilt
        only when a name or a count changes; the ticks survive it."""
        counts = {}
        for fragment in fragments:
            counts[fragment.set_name] = counts.get(fragment.set_name, 0) + 1
        pieces = {set_name_of(sid): set_pieces(sid) for sid in named_sets()}
        names = sorted(pieces, key=lambda n: (-(pieces[n] or 0), n.lower()))
        names += sorted(n for n in counts if n not in pieces)
        drawn = tuple((n, counts.get(n, 0)) for n in names)
        if drawn == self._sets_drawn:
            return
        self._sets_drawn = drawn
        ticked = {n: b.isChecked() for n, b in self.set_boxes.items()}
        while self.set_grid.count():
            widget = self.set_grid.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self.set_boxes = {}
        four = [n for n in names if pieces.get(n) == 4]
        rest = [n for n in names if pieces.get(n) != 4]
        at = 0
        for group in (four, rest):
            if at:
                # The 2-piece sets start on a row of their own.
                at = -(-at // SET_COLUMNS) * SET_COLUMNS
            for name in group:
                elements = (SETS.get(set_named(name)) or {}).get(
                    "elements") or []
                box = QCheckBox("%s (%d)" % (name, counts.get(name, 0)),
                                self.sets_panel.frame)
                box.setObjectName(f"readjust_set_{name}")
                box.setChecked(ticked.get(name, True))
                paint_text(box, ATTRIBUTE_COLORS.get(
                    elements[0] if elements else None, COLORS["fg"]))
                box.toggled.connect(lambda _on: self._filtered())
                self.set_boxes[name] = box
                self.set_grid.addWidget(box, at // SET_COLUMNS,
                                        at % SET_COLUMNS)
                at += 1

    # --------------------------------------------------------- the list

    def _draw(self, readings, words=None):
        """Fill the list: `readings`, sorted as its heading says, or one
        row saying `words` -- `Loading...` while the workers are busy,
        else why there is nothing. None keeps what is drawn behind the
        words."""
        if words is not None:
            if readings is not None:
                self._shown = readings
            self.count_label.setText("")
            # Written once: the work tells the tab again every time a
            # job comes in while the workers are busy.
            if self._words == words:
                return
            self._words = words
            cells = [("", None)] * len(COLUMNS)
            # In the widest column, which shows the words whole.
            cells[IDS.index("subs")] = (words, None)
            self._by_key = {}
            self.model.sync([(WORDS_ROW, cells)])
            self._show_details()
            return
        self._words = None
        self._shown = readings
        rows = view.sorted_rows(readings, self.measure(), self._sort, IDS)
        # Each row by its fragment's id, so the pick outlives a redraw
        # and Details follows it.
        self._by_key = {}
        synced = []
        for reading, values in rows:
            key = str(reading.fragment.id)
            self._by_key[key] = reading
            synced.append((key, _plain(values)))
        self.model.sync(synced)
        self._show_details()

    # ------------------------------------------------------ the Details

    def _spreads(self, fragment, key):
        """{combatant: Spread} of `fragment`'s option `key` for every
        combatant worked out, and [combatant] it changes nothing for
        (cut, under the build score). Under the Gear Score each is
        sampled here, every combatant with a preset; under the build
        score they are the work's."""
        work = self.work
        if self.measure() == rj.GEAR:
            from optimizer.run_settings import weights_for
            dealt = rj.deals(fragment)
            spreads = {}
            for name in work.names():
                weights = weights_for(
                    getattr(self.core, "character_preset_manager", None),
                    getattr(self.core, "preset_manager", None), name)
                if weights:
                    spreads[name] = rj.gear_spread(
                        fragment, rj.GearValuer(weights), dealt, [key])
            return spreads, []
        spreads, still = {}, []
        for name, status in work.statuses.items():
            if name == MIX or status.reason is not None:
                continue
            got = status.readings.get(fragment.id)
            if got is not None:
                spreads[name] = got[3]
            elif status.complete:
                still.append(name)
        return spreads, still

    def _show_details(self):
        """The Details panel for the MF picked in the list: its
        readjustment by the option the list says to use, After kept as
        the list's combatant(s) would keep it, for every combatant
        worked out; the worst Weighted first."""
        picked = self.list.selected_key()
        reading = self._by_key.get(picked) if picked else None
        if reading is None:
            self.detail_model.sync([])
            self._show_detail_line((NO_DETAIL, "", "", ""))
            return
        fragment = reading.fragment
        key = rj.option_key(fragment, reading.best)
        scope = self._combatants()
        work = self.work
        weights = work.weights()
        # The build score's spreads come in as the work goes on; the
        # Gear Score's are sampled here whatever it has done.
        held = (rj.content(fragment), self.measure(), key,
                tuple(sorted(scope.items())), tuple(sorted(weights.items())),
                tuple((n, s.done) for n, s in sorted(work.statuses.items()))
                if self.measure() == rj.BUILD else None)
        rows = self._detail_memo.get(held)
        if rows is None:
            spreads, still = self._spreads(fragment, key)
            rows = view.detail_rows(spreads, still, scope, weights, key)
            if len(self._detail_memo) > 50:
                self._detail_memo.clear()
            self._detail_memo[held] = rows
        self.detail_model.sync([
            (values[0], _plain(values))
            for values in view.detail_values(rows, self.measure())])
        self._show_detail_line(view.detail_words(reading))

    def _show_detail_line(self, words):
        """The Details line's four columns, each held to the widest it
        can hold -- every slot, every set, every combatant, every option
        -- so a column starts at the same place for any MF. Words alone
        (no MF picked) take the four columns' width in the first."""
        names = tuple(self.work.names())
        if self._detail_widths is None or self._detail_widths[0] != names:
            metrics = QFontMetrics(self.detail_parts[0].font())
            widths = [max([metrics.horizontalAdvance(s) for s in group if s]
                          or [0])
                      for group in view.detail_samples(names)]
            self._detail_widths = (names, widths)
        widths = self._detail_widths[1]
        alone = not any(words[1:])
        span = sum(widths) + spacing.SET.px * (len(widths) - 1)
        for index, (part, text) in enumerate(zip(self.detail_parts, words,
                                                 strict=True)):
            part.setText(text)
            if index == 0:
                part.setFixedWidth(span if alone else widths[0])
            else:
                part.setFixedWidth(widths[index])
                part.setVisible(not alone)

    # ------------------------------------------------- the Before / After

    def _gs_of(self, name, versions):
        """(Before's, After's) Gear Score under `name`'s preset, kept for
        the deal in hand."""
        from optimizer.run_settings import weights_for
        token = self.work.deal["token"]
        held_token, held = self._deal_gs
        if held_token != token:
            held = {}
            self._deal_gs = (token, held)
        if name not in held:
            valuer = rj.GearValuer(weights_for(
                getattr(self.core, "character_preset_manager", None),
                getattr(self.core, "preset_manager", None), name) or {})
            held[name] = tuple(valuer.bind(v).reference(v)[0]
                               for v in versions)
        return held[name]

    def _show_deal(self):
        """The Before / After panel from the work's reading of the deal
        in hand, its rows by how much they change, the largest first."""
        work = self.work
        deal = work.deal
        if deal is None:
            self.deal_model.sync([])
            self._show_verdict(NO_DEAL)
            return
        versions = (deal["before"], deal["after"])
        self.deal_model.sync([
            (values[0], _plain(values)) for values in view.deal_values(
                work.deal_rows, work.weights(),
                lambda name: self._gs_of(name, versions))])
        self._show_verdict(deal_verdict(work.deal_rows, self._combatants(),
                                        len(work.names())))

    def _show_verdict(self, words):
        """`words` across the verdict's labels, the version it keeps in
        that version's colour."""
        parts = verdict_parts(words)
        tones = ("accent", VERDICT_COLOURS.get(parts[1]) or "accent",
                 "accent")
        for part, text, tone in zip(self.deal_parts, parts, tones,
                                    strict=True):
            part.setText(text)
            paint_text(part, tone)
