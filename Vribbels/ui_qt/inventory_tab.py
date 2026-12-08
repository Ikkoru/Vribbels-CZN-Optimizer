"""The Memory Fragments tab: every fragment held, filtered by slot, set,
main stat, level and rarity, with its Gear Score, its Potential, and
the best any preset makes of it.

**A refresh is skipped while the tab is hidden**, and caught up when it
is shown: scoring every fragment under every preset is the costliest
part of a snapshot load, a capture reloads after every save, and
nothing outside this tab reads what it works out.

**Middle-80% bands past `BAND_BUDGET_S` wait.** With the Upgrade Log's
middle 80% on, a fragment's bands are slow the first time; a refresh
works them out until its budget is spent, shows the rest as pending,
and finishes them a slice of `BAND_SLICE_S` at a time between events.
A later refresh takes over from an earlier one's leftovers.

**The list is brought to new rows in place** (`tables.KeyedTable`,
keyed by fragment id): a sort, a filter or a reload keeps the
selection and repaints only what changed.

The words, the filters' rules and every value shown are
`views.inventory`'s, shared with the Tk tab.
"""

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFontMetrics, QPalette
from PySide6.QtWidgets import QCheckBox, QComboBox, QSizePolicy, QWidget

import fragment_costs
import game_client
import item_amounts
from game_data import EQUIPMENT_SLOTS, RARITY_COLORS, SETS, set_bonus
from game_data.characters import ATTRIBUTE_COLORS
from game_data.constants import DISPLAY_NAMES, SLOT_MAIN_STATS
from game_data.sets import named_sets, set_named, set_pieces
from game_data.sets import set_name as set_name_of
from models.memory_fragment import (cached_potential_band,
                                    compute_fragment_potential_band)
from views import inventory as view
from views.palette import COLORS
from views.scoring import AppliedWeights

from . import spacing
from .tables import KeyedTable, KeyedTableView
from .widgets import (ClickLabel, Panel, all_none_row, colour, label,
                      paint_text, set_tip, struck)

# How long a refresh works out middle-80% bands before leaving the rest
# for later, and how long each later slice runs.
BAND_BUDGET_S = 0.1
BAND_SLICE_S = 0.015
# Columns of set filters.
SET_COLUMNS = 5
# The Slots grid: (slot, row, column), the game's order down each side.
SLOT_GRID = ((3, 0, 0), (4, 0, 1), (2, 1, 0), (5, 1, 1), (1, 2, 0),
             (6, 2, 1))
# Slots whose main stats the Main Stats filter does not list: theirs
# always pass.
FLAT_SLOTS = {1, 2, 3}
# The list's columns: (key, title, alignment).
COLUMNS = (("slot", "Slot", "w"), ("set", "Set", "w"), ("main", "Main", "w"),
           ("lvl", "Level", "c"), ("sub1", "Sub1", "w"),
           ("sub2", "Sub2", "w"), ("sub3", "Sub3", "w"),
           ("sub4", "Sub4", "w"), ("gs", "GS", "c"),
           ("potential", "Potential", "c"), ("equipped", "Equipped", "w"),
           ("highest_gs", "Highest GS", "c"),
           ("highest_potential", "Highest Potential", "w"))
KEYS = tuple(key for key, _title, _align in COLUMNS)
# What the numeric columns are sized for.
NUMBER_SAMPLES = {"lvl": ["15"], "gs": ["100"], "potential": ["100-100"],
                  "highest_gs": ["100"]}
LIKELY_KEY = "upgrade_log_likely_potential"


def _paint_disabled(widget, tone):
    """`widget`'s text when disabled in `tone`: `paint_text` paints
    every state alike."""
    pal = widget.palette()
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, colour(tone))
    widget.setPalette(pal)


class InventoryTab(QWidget):
    """The Memory Fragments tab over `core`; `window` the main window,
    None for a tab built alone."""

    def __init__(self, core, window=None):
        super().__init__()
        self.setObjectName("inventory_tab")
        self.core = core
        self.window_ = window
        # The window's applied weights; a tab built alone keeps its own.
        self.applied = getattr(window, "scoring", None) \
            or AppliedWeights(getattr(core, "preset_manager", None))
        self.slot_boxes = {}
        self.set_boxes = {}
        self.set_counts = {}
        self.set_order = ()
        self.main_boxes = {}
        self.unknown_boxes = {}
        self.sort_col, self.sort_reverse = "potential", True
        self.filtered = []
        self.no_presets = True
        self.generation = 0
        self.pending = []
        self.stale = False
        self._build()
        self.populate_set_filters()
        self._main_availability()
        self._fit_columns()
        if window is not None:
            for name in ("data_loaded",):
                if hasattr(window, name):
                    getattr(window, name).connect(self.after_load)
            for name in ("weights_applied", "presets_changed",
                         "log_settings_changed"):
                if hasattr(window, name):
                    getattr(window, name).connect(self.refresh_inventory)
        self.refresh_inventory()

    # ------------------------------------------------------------ context

    @property
    def optimizer(self):
        return self.core.optimizer

    @property
    def settings_manager(self):
        return getattr(self.core, "settings_manager", None)

    def _fragments(self):
        return list(getattr(self.optimizer, "fragments", None) or [])

    # ------------------------------------------------------------ layout

    def _build(self):
        page = spacing.vbox(self, spacing.UNRELATED, spacing.EDGE)
        filters = spacing.hbox(None, spacing.GROUP)
        filters.addLayout(self._slot_column(), 0)
        self.sets_panel = Panel("Sets", self, name="inv_sets")
        self.set_grid = spacing.grid(None, spacing.SET, spacing.ROWS)
        self.set_grid.setObjectName("inv_set_grid")
        self.sets_panel.body.addLayout(self.set_grid)
        row, _every, _none = all_none_row(
            self.sets_panel.frame, lambda: self._all_sets(True),
            lambda: self._all_sets(False))
        self.sets_panel.body.addLayout(row)
        self.sets_panel.body.addStretch(1)
        filters.addWidget(self.sets_panel, 0, Qt.AlignTop)
        filters.addLayout(self._right_column(), 0)
        filters.addStretch(1)
        page.addLayout(filters)
        self.model = KeyedTable(COLUMNS, self, tips=self._tip)
        self.list = KeyedTableView(self.model, self,
                                   stretch="highest_potential",
                                   name="inv_list")
        self.list.heading.connect(self.sort_inventory)
        page.addWidget(self.list, 1)

    def _slot_column(self):
        column = spacing.vbox(None, spacing.BLOCK)
        panel = Panel("Slots", self, name="inv_slots")
        grid = spacing.grid(None, spacing.SET, spacing.ROWS)
        for slot, row, col in SLOT_GRID:
            box = QCheckBox(EQUIPMENT_SLOTS[slot], panel.frame)
            box.setObjectName(f"inv_slot_{slot}")
            box.setChecked(True)
            box.toggled.connect(self._slots_changed)
            self.slot_boxes[slot] = box
            grid.addWidget(box, row, col)
        panel.body.addLayout(grid)
        row, _every, _none = all_none_row(
            panel.frame, lambda: self._all_slots(True),
            lambda: self._all_slots(False))
        panel.body.addLayout(row)
        column.addWidget(panel)
        under = spacing.hbox(None, spacing.GROUP)
        self.preset_caption = label(view.PRESET_CAPTION % "Default", self,
                                    tone="fg_dim", wrap=True)
        self.preset_caption.setObjectName("inv_preset_caption")
        under.addWidget(self.preset_caption, 1, Qt.AlignTop)
        level = spacing.vbox(None, spacing.BLOCK)
        level.addWidget(label("Level:", self), 0, Qt.AlignRight)
        self.level_combo = QComboBox(self)
        self.level_combo.setObjectName("inv_level")
        self.level_combo.addItems(view.LEVEL_CHOICES)
        self.level_combo.currentTextChanged.connect(
            lambda _text: self.refresh_inventory())
        level.addWidget(self.level_combo, 0, Qt.AlignRight)
        under.addLayout(level, 0)
        column.addLayout(under)
        column.addStretch(1)
        # The caption wraps inside the width the panel above gives the
        # column, rather than widening it.
        self.preset_caption.setSizePolicy(QSizePolicy.Ignored,
                                          QSizePolicy.Preferred)
        self._slot_panel = panel
        return column

    def _right_column(self):
        grid = spacing.grid(None, spacing.GROUP, spacing.UNRELATED)
        panel = Panel("Main Stats", self, name="inv_mains")
        mains = spacing.grid(None, spacing.SET, spacing.ROWS)
        canonical = dict(view.MAIN_STAT_DISPLAY)
        for row, labels in enumerate(view.MAIN_STAT_LAYOUT):
            for col, text in enumerate(labels):
                box = self._main_box(text, panel.frame)
                box.setObjectName(f"inv_main_{canonical[text]}")
                self.main_boxes[text] = box
                mains.addWidget(box, row, col)
        self.unknown_row = spacing.hbox(None, spacing.SET)
        self.unknown_holder = QWidget(panel.frame)
        self.unknown_holder.setObjectName("inv_unknown_mains")
        self.unknown_holder.setLayout(self.unknown_row)
        self.unknown_holder.hide()
        mains.addWidget(self.unknown_holder, len(view.MAIN_STAT_LAYOUT), 0,
                        1, max(len(r) for r in view.MAIN_STAT_LAYOUT))
        panel.body.addLayout(mains)
        row, _every, _none = all_none_row(
            panel.frame, lambda: self._all_mains(True),
            lambda: self._all_mains(False))
        panel.body.addLayout(row)
        grid.addWidget(panel, 0, 0, Qt.AlignTop)

        options = spacing.vbox(None, spacing.ROWS)

        def option(text, name, on=False):
            box = QCheckBox(text, self)
            box.setObjectName(name)
            box.setChecked(on)
            options.addWidget(box)
            return box

        self.unequipped = option("Unequipped Only", "inv_unequipped")
        self.unequipped.toggled.connect(lambda _on: self.refresh_inventory())
        self.uncommon = option("Include Uncommon", "inv_uncommon")
        self.uncommon.toggled.connect(lambda _on: self.refresh_inventory())
        self.assigned_only = option(
            "Highest GS/Potential:\nAssigned Presets Only", "inv_assigned")
        self.assigned_only.toggled.connect(
            lambda _on: self.refresh_inventory())
        sm = self.settings_manager
        self.log_settings = option(
            "Highest GS/Potential:\nUpgrade Log Settings", "inv_log_settings",
            bool(sm.get(view.INV_USE_LOG_FILTERS_KEY, False)) if sm else False)
        self.log_settings.toggled.connect(self._log_settings_toggled)
        options.addStretch(1)
        grid.addLayout(options, 0, 1, 2, 1)
        self._sync_assigned_only()

        units = spacing.grid(None, spacing.CONTROL, spacing.ROWS)
        units.setObjectName("inv_units")
        self.units_needed = label("", self)
        self.units_spare = label("", self)
        words = spacing.hbox(None, spacing.NONE)
        self.units_needed_words = label("", self)
        self.units_core_words = label(
            "", self, tone=RARITY_COLORS[view.UNITS_CORE_RARITY])
        words.addWidget(self.units_needed_words)
        words.addWidget(self.units_core_words)
        words.addStretch(1)
        self.units_spare_words = label("", self)
        units.addWidget(self.units_needed, 0, 0, Qt.AlignRight)
        units.addLayout(words, 0, 1)
        units.addWidget(self.units_spare, 1, 0, Qt.AlignRight)
        units.addWidget(self.units_spare_words, 1, 1)
        units.setColumnStretch(1, 1)
        grid.addLayout(units, 1, 0, Qt.AlignTop)
        return grid

    def _main_box(self, text, parent):
        box = QCheckBox(text, parent)
        box.setChecked(True)
        paint_text(box, ATTRIBUTE_COLORS.get(text.rstrip("%"), COLORS["fg"]))
        _paint_disabled(box, "fg_dim")
        box.toggled.connect(lambda _on: self.refresh_inventory())
        return box

    # ------------------------------------------------------------ sets

    def populate_set_filters(self):
        """Every set the game has, 4-piece first, then 2-piece, each
        alphabetical, and after them a set the data holds that nothing
        names, by its number; each with how many are held. A redraw
        with the same sets changes the counts in place and replaces no
        box, so each keeps its tick; a set new to the list starts
        ticked."""
        held = {}
        for f in self._fragments():
            held[f.set_name] = held.get(f.set_name, 0) + 1
        pieces = {set_name_of(sid): set_pieces(sid) for sid in named_sets()}
        names = sorted(pieces, key=lambda n: (-(pieces[n] or 0), n.lower()))
        names += sorted((n for n in held if n not in pieces and n.isdigit()),
                        key=int)
        if tuple(names) == self.set_order:
            for name, (_box, count) in self.set_boxes.items():
                count.setText(f"({held.get(name, 0)})")
        else:
            self._draw_sets(names, pieces, held)
        self.populate_unknown_mains()

    def _draw_sets(self, names, pieces, held):
        ticked = {name: box.isChecked()
                  for name, (box, _count) in self.set_boxes.items()}
        grid = self.set_grid
        while grid.count():
            item = grid.takeAt(0)
            layout = item.layout()
            if layout is not None:
                while layout.count():
                    child = layout.takeAt(0).widget()
                    if child is not None:
                        child.deleteLater()
            elif item.widget() is not None:
                item.widget().deleteLater()
        self.set_boxes = {}
        four = [n for n in names if pieces.get(n) == 4]
        rest = [n for n in names if pieces.get(n) != 4]
        at = 0
        parent = self.sets_panel.frame
        for group in (four, rest):
            if at:
                # The 2-piece sets start on a row of their own.
                at = -(-at // SET_COLUMNS) * SET_COLUMNS
            for name in group:
                grid.addLayout(self._set_cell(name, held.get(name, 0),
                                              parent, ticked),
                               at // SET_COLUMNS, at % SET_COLUMNS)
                at += 1
        self.set_order = tuple(names)

    def _set_cell(self, name, count, parent, ticked):
        sid = set_named(name)
        elements = (SETS.get(sid) or {}).get("elements") or []
        left = ATTRIBUTE_COLORS.get(elements[0] if elements else None,
                                    COLORS["fg"])
        right = ATTRIBUTE_COLORS.get(elements[-1] if elements else None,
                                     COLORS["fg"])
        cell = spacing.hbox(None, spacing.CONTROL)
        box = QCheckBox(name, parent)
        box.setObjectName(f"inv_set_{name}")
        box.setChecked(ticked.get(name, True))
        paint_text(box, left)
        tip = set_bonus(sid) if sid is not None else ""
        if tip:
            set_tip(box, tip)
        box.toggled.connect(lambda _on: self.refresh_inventory())
        number = ClickLabel(f"({count})", parent)
        paint_text(number, right)
        number.clicked.connect(box.toggle)
        cell.addWidget(box)
        cell.addStretch(1)
        cell.addWidget(number)
        self.set_boxes[name] = (box, number)
        return cell

    def populate_unknown_mains(self):
        """A box for each main stat the loaded fragments carry that the
        filter has no place for, by its raw name; the row hidden with
        none. Each keeps its tick across a reload."""
        known = {c for _label, c in view.MAIN_STAT_DISPLAY}
        known.update({"Flat ATK", "Flat DEF", "Flat HP"})
        seen = sorted({f.main_stat.name for f in self._fragments()
                       if f.main_stat and f.main_stat.name not in known})
        if seen == list(self.unknown_boxes):
            return
        ticked = {n: b.isChecked() for n, b in self.unknown_boxes.items()}
        for box in self.unknown_boxes.values():
            self.unknown_row.removeWidget(box)
            box.deleteLater()
        self.unknown_boxes = {}
        for name in seen:
            box = self._main_box(name, self.unknown_holder)
            box.setChecked(ticked.get(name, True))
            self.unknown_boxes[name] = box
            self.unknown_row.addWidget(box)
        self.unknown_holder.setVisible(bool(seen))

    # ------------------------------------------------------------ filters

    def _blocked(self, boxes, on):
        for box in boxes:
            box.blockSignals(True)
            box.setChecked(on)
            box.blockSignals(False)

    def _all_slots(self, on):
        self._blocked(self.slot_boxes.values(), on)
        self._slots_changed()

    def _all_sets(self, on):
        self._blocked([box for box, _count in self.set_boxes.values()], on)
        self.refresh_inventory()

    def _all_mains(self, on):
        boxes = [b for b in self.main_boxes.values() if b.isEnabled() or not on]
        self._blocked([*boxes, *self.unknown_boxes.values()], on)
        self.refresh_inventory()

    def _slots_changed(self, _on=None):
        self._main_availability()
        self.refresh_inventory()

    def _main_availability(self):
        """A main stat's box enabled where a slot ticked among IV to VI
        (or all three, with no slot ticked) can carry it, struck through
        and off where none can. One that comes back comes back ticked.
        Read each time: the game client's options land after import."""
        ticked = {s for s, b in self.slot_boxes.items() if b.isChecked()}
        slots = (ticked & {4, 5, 6}) if ticked else {4, 5, 6}
        available = set()
        for slot in slots:
            available.update(SLOT_MAIN_STATS.get(slot, []))
        for text, canonical in view.MAIN_STAT_DISPLAY:
            box = self.main_boxes[text]
            box.blockSignals(True)
            if canonical in available:
                if not box.isEnabled():
                    box.setChecked(True)
                box.setEnabled(True)
                box.setFont(self.font())
            else:
                box.setChecked(False)
                box.setEnabled(False)
                box.setFont(struck(self.font()))
            box.blockSignals(False)

    def _log_on(self):
        return self.log_settings.isChecked()

    def _log_settings_toggled(self, on):
        sm = self.settings_manager
        if sm is not None:
            sm.set(view.INV_USE_LOG_FILTERS_KEY, bool(on))
        self._sync_assigned_only()
        self.refresh_inventory()

    def _sync_assigned_only(self):
        """Assigned Presets Only greyed while Upgrade Log Settings is
        on, whose Log Presets are assigned ones already; its tick stays,
        and counts again once that is off."""
        self.assigned_only.setEnabled(not self._log_on())

    def _likely(self):
        sm = self.settings_manager
        return self._log_on() and bool(sm is not None
                                       and sm.get(LIKELY_KEY, False))

    def _scope(self):
        return view.highest_scope(self._log_on(),
                                  self.assigned_only.isChecked())

    def _tip(self, column):
        return view.column_tip(column, self._scope())

    def _passing(self):
        slots = {s for s, b in self.slot_boxes.items() if b.isChecked()} \
            or set(range(1, 7))
        sets = {n for n, (b, _c) in self.set_boxes.items() if b.isChecked()}
        if len(sets) == len(self.set_boxes):
            sets = None
        canonical = dict(view.MAIN_STAT_DISPLAY)
        checked, every = set(), True
        for text, box in self.main_boxes.items():
            if not box.isEnabled():
                continue
            if box.isChecked():
                checked.add(canonical[text])
            else:
                every = False
        for name, box in self.unknown_boxes.items():
            if box.isChecked():
                checked.add(name)
            else:
                every = False
        mains = checked if checked and not every else None
        return view.passing(
            self._fragments(), 2 if self.uncommon.isChecked() else 3,
            slots, sets, self.unequipped.isChecked(),
            view.level_test(self.level_combo.currentText()), mains)

    # ------------------------------------------------------------ refresh

    def after_load(self):
        self.populate_set_filters()
        self._fit_columns()
        self.refresh_inventory()

    def refresh_inventory(self, *_args):
        """The filters applied, every fragment shown scored, the list
        brought to them. Skipped while the tab is hidden, and caught up
        when it is shown."""
        if not self.isVisible():
            self.stale = True
            return
        self.stale = False
        self._refresh_units()
        self.preset_caption.setText(view.PRESET_CAPTION
                                    % self.applied.name())
        self.filtered = self._passing()
        self._score()
        self.show_sorted()

    def showEvent(self, event):
        super().showEvent(event)
        if self.stale:
            # After the show completes: the tab is visible by then.
            QTimer.singleShot(0, self.refresh_inventory)

    def _score(self):
        likely = self._likely()
        self.generation += 1
        deadline = time.perf_counter() + BAND_BUDGET_S

        def band(f, weights, bounds):
            if time.perf_counter() < deadline:
                return compute_fragment_potential_band(f, weights, bounds)
            return cached_potential_band(f, weights, bounds)

        core = self.core
        log_on = self._log_on()
        presets = view.presets_for_highest(
            getattr(core, "preset_manager", None),
            getattr(core, "character_preset_manager", None),
            self.assigned_only.isChecked() and not log_on)
        self.no_presets = not presets
        allowed = view.log_filter(core) if log_on else None
        applied = dict(self.applied.weights) if likely else {}
        self.pending = view.score_rows(self.filtered, presets, allowed,
                                       likely, applied, band)
        if self.pending:
            generation = self.generation
            QTimer.singleShot(1, lambda: self._finish(applied, generation))

    def _finish(self, applied, generation):
        """A slice of the bands left pending, then the rest later; the
        list redrawn once none is left. A later refresh's generation
        stops an earlier one's."""
        if generation != self.generation:
            return
        stop = time.perf_counter() + BAND_SLICE_S
        while self.pending and time.perf_counter() < stop:
            view.finish_band(self.pending.pop(), applied)
        if self.pending:
            QTimer.singleShot(1, lambda: self._finish(applied, generation))
        elif not self.isVisible():
            self.stale = True
        else:
            self.show_sorted()

    def show_sorted(self):
        """The filtered fragments, in the sort's order, as many as the
        list shows, brought to the list in place."""
        rows = []
        for f in view.sorted_rows(self.filtered, self.sort_col,
                                  self.sort_reverse):
            key = getattr(f, "id", None)
            if key is None:
                key = id(f)
            tone = RARITY_COLORS.get(f.rarity_num)
            rows.append((key, [(text, tone) for text
                               in view.row_values(f, self.no_presets)]))
        self.model.sync(rows)

    def sort_inventory(self, column):
        if column == self.sort_col:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_col = column
            self.sort_reverse = view.first_reverse(column)
        self.show_sorted()

    def _fit_columns(self):
        """Each column as wide as what any loaded fragment shows in it,
        not only those shown now: a filter does not move the columns."""
        samples = {key: list(NUMBER_SAMPLES.get(key, ())) for key in KEYS}
        for f in self._fragments():
            samples["slot"].append(f.slot_name)
            samples["set"].append(f"{f.set_name} ({f.get_set_pieces()})")
            if f.main_stat:
                samples["main"].append(
                    f"{DISPLAY_NAMES.get(f.main_stat.name, f.main_stat.name)}"
                    f" {f.main_stat.format_value()}")
            for index, s in enumerate(f.substats[:4]):
                samples[f"sub{index + 1}"].append(
                    f"{DISPLAY_NAMES.get(s.name, s.name)} "
                    f"{s.format_value()}")
            samples["equipped"].append(f.equipped_to or "")
        widest = {key: [max(texts, key=QFontMetrics(self.font())
                            .horizontalAdvance)] if texts else []
                  for key, texts in samples.items()}
        self.list.fit_columns(widest)

    def _refresh_units(self):
        """The two rows under Main Stats, off every fragment held,
        whatever the filters show; blank with none."""
        fragments = [(f.rarity_num, f.level) for f in self._fragments()]
        labels = (self.units_needed, self.units_needed_words,
                  self.units_core_words, self.units_spare,
                  self.units_spare_words)
        if not fragments:
            for each in labels:
                each.setText("")
            return
        read = fragment_costs.reading(
            fragments, item_amounts.held(self.optimizer.raw_data),
            game_client.known_fragment_costs(),
            game_client.known_limits().get("unit_drop"))
        needed, spare, tone, words = view.units_lines(read)
        self.units_needed.setText(needed)
        self.units_needed_words.setText(view.UNITS_NEEDED_WORDS)
        self.units_core_words.setText(view.UNITS_CORE_WORDS)
        self.units_spare.setText(spare)
        paint_text(self.units_spare, tone)
        self.units_spare_words.setText(words)
