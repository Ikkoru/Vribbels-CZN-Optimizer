"""The Optimizer tab: the parts of `optimizer_panels`, placed by
`optimizer_layouts.CHOSEN`, wired to the per-combatant settings, the
global candidacy filters and the optimizer.

**Every edit saves at once**, through `OptimizerSettingsManager` for the
selected combatant's own settings and `SettingsManager` for the two
global filters. Filling the panels from the settings says nothing back
(the panels block their own signals), so loading never writes.

**A run is a worker thread that reports through signals.** Each Start
replaces the cancel flag (the old one is set first) and numbers the
run; a message from any run but the latest is dropped, so a cancelled
worker's late answer cannot overwrite the current run's. A crashed
worker still reports `done`: that is what lets Start press again.

**A reload keeps the results.** A capture's every equip event reloads
the snapshot; the builds are remapped onto the new fragments by id and
re-blended (`views.optimizer.remap_results`,
`GearOptimizer.reblend_results_for_display`), and the row that was
selected is selected again by its index.

The words, the rules and every value shown are `views.optimizer`'s,
shared with the Tk tab.
"""

import math
import threading

import shiboken6
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import (QDialog, QMessageBox, QPlainTextEdit,
                               QPushButton, QWidget)

from optimizer.core import parse_set_effect_shares
from optimizer.run_settings import (exclude_order, resolve_res_id,
                                    run_settings, weights_for)
from views import optimizer as view

from . import notices, spacing
from .optimizer_layouts import ARRANGEMENTS, CHOSEN
from .optimizer_panels import Parts

MIN_LEVEL_KEY = "optimizer_min_gear_level"
OFFELEMENT_KEY = "optimizer_ignore_offelement"
BREAKDOWN_FONT = ("Consolas", 10)


class _RunSignals(QObject):
    """A run's reports, emitted on the worker and delivered on the
    window's thread."""

    progress = Signal(int, int, int, int)
    done = Signal(int, object, object)


class OptimizerTab(QWidget):
    """The Optimizer over `core` (an `AppCore`, or the mockups' canned
    one with no managers); `window` the main window, None for a tab
    built alone."""

    # A run's results are shown: for a check waiting on one.
    run_finished = Signal()

    def __init__(self, core, window=None, arrangement=CHOSEN):
        super().__init__()
        self.setObjectName("optimizer_tab")
        self.core = core
        self.window_ = window
        self.parts = Parts(self)
        ARRANGEMENTS[arrangement](self.parts, self)

        # The combatant shown and its res_id, the key of its settings.
        self.current = ""
        self.res_id = None
        self.results = []
        self.sort_col, self.sort_reverse = "score", False
        self.cancel_flag = [False]
        self.run_id = 0
        self.optimizing = False
        self.signals = _RunSignals(self)
        self.signals.progress.connect(self._progress)
        self.signals.done.connect(self._done)
        # The Stats Comparison rows that swap: {row: (plain, cond)},
        # each (values, tags); which shows.
        self.cond_rows = {}
        self.cond_phase = 0
        self.swap = QTimer(self)
        self.swap.setInterval(view.COND_SWAP_MS)
        self.swap.timeout.connect(self._swap_step)
        # What a check's window was told and would have been asked.
        self.told = []
        self.popups = []

        self._wire()
        sm = self.settings_manager
        self.parts.filters.load(
            _int(sm.get(MIN_LEVEL_KEY, 4), 4) if sm else 4,
            bool(sm.get(OFFELEMENT_KEY, True)) if sm else True)
        settings = self.opt_settings
        order_mode = bool(settings and settings.get_exclude_order_mode())
        self.parts.exclude.show_ordering(order_mode)
        if window is not None and hasattr(window, "data_loaded"):
            window.data_loaded.connect(self.refresh_after_load)
        self.refresh_after_load()

    # ------------------------------------------------------------ context

    @property
    def optimizer(self):
        return self.core.optimizer

    @property
    def opt_settings(self):
        return getattr(self.core, "optimizer_settings_manager", None)

    @property
    def settings_manager(self):
        return getattr(self.core, "settings_manager", None)

    def _fragments(self):
        optimizer = self.optimizer
        return list(getattr(optimizer, "fragments", None) or [])

    def res_id_of(self, name):
        return resolve_res_id(self.optimizer, name) \
            if self.optimizer is not None else None

    def _quiet(self):
        return self.window_ is None or getattr(self.window_, "quiet", False)

    def tell(self, title, text, icon=QMessageBox.Information):
        """A message over the window; under a check, only kept."""
        self.told.append((title, text))
        if self._quiet():
            return None
        return notices.message(self, title, text, icon)

    def ask(self, title, text):
        """A Yes/No question, No the default; under a check, No."""
        self.told.append((title, text))
        if self._quiet():
            return False
        return QMessageBox.question(
            self, title, text, QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No) == QMessageBox.Yes

    # ------------------------------------------------------------ wiring

    def _wire(self):
        p = self.parts
        p.combatant.picked.connect(self.select)
        p.combatant.level_edited.connect(self._save_level)
        p.buttons.start.clicked.connect(self.run)
        p.buttons.stop.clicked.connect(self.cancel)
        p.filters.min_level_edited.connect(
            lambda v: self._save_global(MIN_LEVEL_KEY, max(0, min(5, v))))
        p.filters.offelement_edited.connect(
            lambda on: self._save_global(OFFELEMENT_KEY, bool(on)))
        p.important.edited.connect(lambda k, v: self._save(k, int(v)))
        p.important.force_edited.connect(self._save_force)
        p.have.edited.connect(self._save_have)
        p.have.fill.connect(self.fill_potential_7)
        p.sets.edited.connect(lambda k, v: self._save(k, int(v)))
        p.sets.sets_edited.connect(self._save_sets)
        p.sets.shares_edited.connect(
            lambda shares: self._save("set_effect_pcts", {
                sid: min(100, int(v)) for sid, v in shares.items()}))
        p.element.edited.connect(self._save)
        p.exclude.toggled_name.connect(lambda _n, _on: self._save_excluded())
        p.exclude.all_none.connect(self._all_none)
        p.exclude.order_mode.connect(self.set_order_mode)
        p.exclude.reordered.connect(self._reordered)
        p.exclude.reset_order.connect(self.reset_order)
        p.results.table.picked.connect(self.on_result_select)
        p.results.table.heading.connect(self.sort_results)
        p.stats.breakdown.connect(self.show_breakdown)

    # ------------------------------------------------------------ saving

    def _save(self, field, value):
        if self.opt_settings is None or self.res_id is None:
            return
        self.opt_settings.set(self.res_id, field, value)

    def _save_level(self, stored):
        if stored is not ...:
            self._save("optimize_for_level", stored)

    def _save_force(self, key, on):
        if self.opt_settings is None or self.res_id is None:
            return
        self.opt_settings.set_force_main(self.res_id, key, bool(on))

    def _save_have(self, stat, value):
        if self.opt_settings is None or self.res_id is None:
            return
        self.opt_settings.set_have_at_least(self.res_id, stat,
                                            max(0, value))

    def _save_sets(self, ids):
        if self.opt_settings is None or self.res_id is None:
            return
        self.opt_settings.set_sets_selected(self.res_id, list(ids))

    def _save_global(self, key, value):
        if self.settings_manager is not None:
            self.settings_manager.set(key, value)

    def _save_excluded(self):
        settings = self.opt_settings
        if settings is None:
            return
        settings.set_excluded_gear_chars(view.excluded_after_toggle(
            self.parts.exclude.ticks(), self.res_id_of,
            settings.get_excluded_gear_chars()))
        self.refresh_exclude()

    def _all_none(self, on):
        settings = self.opt_settings
        if settings is None:
            return
        checks = dict.fromkeys(self.parts.exclude.ticks(), on)
        settings.set_excluded_gear_chars(view.excluded_after_toggle(
            checks, self.res_id_of, settings.get_excluded_gear_chars()))
        self.refresh_exclude()

    def min_level(self):
        return max(0, min(5, self.parts.filters.min_level.value()))

    def ignore_offelement(self):
        return self.parts.filters.offelement.isChecked()

    def fill_potential_7(self, full):
        """The Have-at-least minimums Potential 7 checks set to where it
        switches on, or with `full` to where it tops out. SET, not
        raised: the button says what each becomes. Each field saves."""
        self.parts.have.set_values(view.potential_7_fill(self.res_id, full))

    # ------------------------------------------------------------ loading

    def refresh_after_load(self):
        """After a snapshot loads: the counts, the lists, every
        captured combatant's settings, the results remapped onto the
        new fragments, and the selected row selected again."""
        fragments = self._fragments()
        self.parts.filters.set_loaded(len(fragments))
        if self.optimizer is not None:
            view.ensure_captured_settings(self.optimizer, self.opt_settings,
                                          self.res_id_of)
        self.refresh_hero_list()
        table = self.parts.results.table
        kept = table.selected_row() if self.results else None
        if self.results:
            self.results = self.optimizer.reblend_results_for_display(
                view.remap_results(self.results, fragments), self.current,
                self.run_settings())
        if self.current and self.current in self.parts.combatant.names():
            self.select(self.current)
        else:
            self.current, self.res_id = "", None
            self.parts.combatant.set_names(self.parts.combatant.names(), "")
            self.refresh_exclude()
        if self.results:
            self.display_results(keep=kept)
        else:
            table.set_rows([])
            self.parts.detail.table.set_rows([])
            if not self.current:
                self.parts.stats.table.set_rows([])
            self.parts.results.set_status(view.READY_TEXT)
        self.parts.combatant.combo.setEnabled(bool(fragments))

    def refresh_hero_list(self):
        """The combatant list: every captured combatant, and with the
        Combatants tab's `Show missing characters` on, every one the
        game has."""
        if self.optimizer is None:
            return
        from views.heroes import HERO_SHOW_MISSING_KEY
        sm = self.settings_manager
        missing = bool(sm.get(HERO_SHOW_MISSING_KEY, False)) if sm else False
        self.parts.combatant.set_names(
            view.hero_choices(self.optimizer, missing), self.current)

    def select(self, name):
        """Show `name`: its settings into the panels, its stats now, its
        preset, and the Exclude list's marks."""
        if not name:
            return
        self.current = name
        self.parts.combatant.set_names(self.parts.combatant.names(), name)
        self._load_settings(name)
        self.show_current_stats()
        self.update_preset()
        self.parts.stats.menu_enabled = True
        self.refresh_exclude()

    def _load_settings(self, name):
        settings = self.opt_settings
        self.res_id = self.res_id_of(name)
        if settings is None:
            stored = {}
        elif self.res_id is None:
            # Defaults, unsaved: there is no key to file them under.
            stored = settings.get_character_data(0)
        else:
            settings.ensure_character(self.res_id, name=name)
            stored = settings.get_character_data(self.res_id)
        p = self.parts
        p.combatant.set_level(stored.get("optimize_for_level"))
        p.important.load(stored)
        p.have.load(stored.get("have_at_least", {}) or {})
        p.sets.load(stored)
        p.element.load(stored.get("element_override"))
        p.element.setVisible(view.is_unknown_attribute(name))
        p.have.set_p7(*view.potential_7_state(self.res_id))

    def _stored(self):
        settings = self.opt_settings
        if settings is None or self.res_id is None:
            return {}
        return settings.get_character_data(self.res_id)

    def update_preset(self):
        cpm = getattr(self.core, "character_preset_manager", None)
        assigned = None
        if cpm is not None and self.current:
            try:
                assigned = cpm.get_preset_for(self.current)
            except Exception:                            # noqa: BLE001
                assigned = None
        self.parts.combatant.preset.setText(view.preset_text(assigned))

    # ------------------------------------------------------ Exclude list

    def roster(self):
        return view.captured(self.optimizer) if self.optimizer else []

    def order(self):
        """Order Mode's order over the roster, names."""
        settings = self.opt_settings
        return exclude_order(settings.get_exclude_order() if settings
                             else [], self.roster(), self.res_id_of)

    def refresh_exclude(self):
        """The Exclude list as the settings stand: ticks and the
        selected combatant struck through, or in Order Mode the names
        in order, marked around the selected one."""
        panel = self.parts.exclude
        if panel.ordered:
            order = self.order()
            rows = []
            marks = view.order_marks(order, self.current)
            for name, mark in zip(order, marks, strict=True):
                tone = "fg_dim" if mark == "kept" else view.name_colour(name)
                rows.append((name, None, tone, mark))
            panel.show_names(rows)
            return
        settings = self.opt_settings
        excluded = set(settings.get_excluded_gear_chars()) if settings \
            else set()
        rows = []
        for name in self.roster():
            rid = self.res_id_of(name)
            ticked = rid is not None and str(rid) in excluded
            if name == self.current:
                # The selected combatant's MFs are always its own to use;
                # its tick stays for when another is picked.
                rows.append((name, ticked, "fg_dim", "kept"))
            else:
                rows.append((name, ticked, view.name_colour(name), "plain"))
        panel.show_names(rows)

    def set_order_mode(self, on):
        if self.opt_settings is not None:
            self.opt_settings.set_exclude_order_mode(bool(on))
        self.parts.exclude.show_ordering(bool(on))
        self.refresh_exclude()

    def move_in_order(self, name, index):
        """`name` moved to `index` of the order as it stands, saved."""
        self._reordered(view.moved_in_order(self.order(), name, index))

    def _reordered(self, names):
        settings = self.opt_settings
        if settings is not None:
            settings.set_exclude_order(view.saved_order(
                names, self.res_id_of, settings.get_exclude_order()))
        self.refresh_exclude()

    def reset_order(self):
        """Order Mode's names back in alphabetical order, after asking
        where an arranged order would be lost."""
        names = self.order()
        if names != sorted(names) and not self.ask(
                view.RESET_ORDER_LABEL, view.RESET_ORDER_WARNING):
            return
        if self.opt_settings is not None:
            self.opt_settings.set_exclude_order([])
        self.refresh_exclude()

    # ------------------------------------------------------------ a run

    def run_settings(self):
        """The dict `optimize()` takes for the shown combatant."""
        return run_settings(
            self.optimizer, self.opt_settings, self.current, self.res_id,
            order_mode=self.parts.exclude.ordered,
            min_gear_level=self.min_level(),
            ignore_offelement=self.ignore_offelement(),
            weights=self.weights())

    def weights(self):
        return weights_for(getattr(self.core, "character_preset_manager",
                                   None),
                           getattr(self.core, "preset_manager", None),
                           self.current)

    def _bump_flex(self):
        """Max Flex Slots raised to the least the chosen sets leave a
        build under, saved and shown; the new value, or None."""
        stored = self._stored()
        if not stored:
            return None
        floor = view.flex_floor(stored.get("sets_selected", []),
                                stored.get("max_flex_slots", 6))
        if floor is None:
            return None
        self._save("max_flex_slots", floor)
        self.parts.sets.load(self._stored())
        return floor

    def run(self):
        if not self.current:
            self.tell("Warning", "Please select a hero", QMessageBox.Warning)
            return
        if not self._fragments():
            self.tell("Warning", view.NO_DATA_TEXT, QMessageBox.Warning)
            return
        if self.optimizing:
            return
        self.cancel_flag[0] = True
        self.cancel_flag = flag = [False]
        self.run_id += 1
        run_id = self.run_id
        bumped = self._bump_flex()
        settings = self.run_settings()
        # The slot pre-filter keeps fragments by gear score once the
        # legacy priorities are zeroed; the score itself is the damage
        # and healing formula.
        optimizer = self.optimizer
        for name in optimizer.priorities:
            optimizer.priorities[name] = 0
        optimizer.recalculate_scores()
        self.parts.results.set_status(view.STARTING_TEXT)
        self.parts.results.table.set_rows([])
        name, signals = self.current, self.signals

        def work():
            try:
                found = optimizer.optimize(
                    name, settings,
                    lambda checked, total, count: signals.progress.emit(
                        run_id, checked, total, count),
                    flag)
                stats = getattr(optimizer, "last_optimize_stats", {}) or {}
            except Exception:                            # noqa: BLE001
                import error_log
                error_log.note(f"optimizing {name}")
                found, stats = [], {}
            signals.done.emit(run_id, found, stats)

        self.optimizing = True
        self.parts.buttons.start.setEnabled(False)
        threading.Thread(target=work, daemon=True, name="optimize").start()
        if bumped is not None:
            self.tell(view.FLEX_BUMPED_TITLE, view.flex_bumped_text(bumped))

    def cancel(self):
        self.cancel_flag[0] = True
        self.parts.results.set_status(view.CANCELLING_TEXT)

    def _progress(self, run_id, checked, total, _found):
        if run_id == self.run_id:
            self.parts.results.set_status(view.progress_text(checked, total))

    def _done(self, run_id, results, stats):
        if run_id != self.run_id:
            return
        self.optimizing = False
        self.parts.buttons.start.setEnabled(True)
        self.results = list(results)
        self.display_results()
        import perf_log
        perf_log.log("optimize", char=self.current,
                     fragments=len(self._fragments()),
                     min_gear_level=self.min_level(),
                     ignore_offelement=self.ignore_offelement(),
                     **dict(stats.items()))
        self.parts.results.set_status(view.done_text(results, stats))
        if not results:
            self.tell(view.NO_BUILDS_TITLE, view.no_builds_message(
                stats, self.min_level() > 0, self.ignore_offelement()))
        self.run_finished.emit()

    # ------------------------------------------------------------ results

    def attribute(self):
        return view.attribute_of(self.current,
                                 self._stored().get("element_override"))

    def display_results(self, keep=None):
        """The results, the first `RESULTS_SHOWN`; `keep` the row to
        select again."""
        selected = set(self._stored().get("sets_selected", []))
        equipped = frozenset(getattr(p, "id", None) for p in
                             self.optimizer.characters.get(self.current, []))
        attribute = self.attribute()
        rows = [(view.result_values(gear, score,
                                    view.augment_stats(stats, gear, attribute),
                                    selected, equipped), "")
                for gear, score, stats in self.results[:view.RESULTS_SHOWN]]
        self.parts.results.table.set_rows(rows, keep=keep)

    def sort_results(self, col):
        if not self.results:
            return
        if col == self.sort_col:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_col, self.sort_reverse = col, False
        self.results = view.sorted_results(self.results, col,
                                           self.sort_reverse,
                                           self.attribute())
        self.display_results()

    def _level(self):
        """The level a build is read at: the stepper's, None for Auto."""
        stored = self._stored()
        if stored:
            return stored.get("optimize_for_level")
        level = view.level_setting(
            self.parts.combatant.level.text_value())
        return None if level is ... else level

    def _shares(self):
        return parse_set_effect_shares({"set_effect_pcts": {
            str(sid): v for sid, v in self.parts.sets.share_values().items()}})

    def on_result_select(self, index):
        if not 0 <= index < len(self.results):
            return
        gear, _score, new_stats = self.results[index]
        name, optimizer = self.current, self.optimizer
        worn = optimizer.characters.get(name, [])
        level = self._level()
        plain, cond = (optimizer.calculate_build_stats(
            worn, name, effective_level=level, set_effect_shares=s)
            for s in (None, self._shares()))
        new_plain = optimizer.calculate_build_stats(gear, name,
                                                    effective_level=level)
        attribute = self.attribute()
        self.fill_stats(view.augment_stats(plain, worn, attribute),
                        view.augment_stats(new_plain, gear, attribute),
                        view.augment_stats(cond, worn, attribute),
                        view.augment_stats(new_stats, gear, attribute))
        self.fill_detail(gear)

    def show_current_stats(self):
        if self.optimizer is None or not self.current:
            return
        name, optimizer = self.current, self.optimizer
        worn = optimizer.characters.get(name, [])
        attribute = self.attribute()
        plain, cond = (view.augment_stats(optimizer.calculate_build_stats(
            worn, name, effective_level=self._level(), set_effect_shares=s),
            worn, attribute) for s in (None, self._shares()))
        self.fill_stats(plain, None, cond, None)

    def fill_detail(self, gear):
        """Selected Build: GS through the combatant's own preset, a
        fragment it already wears in green."""
        current = {getattr(f, "id", None) for f in self._fragments()}
        self.parts.detail.table.set_rows(view.detail_rows(
            gear, self.weights(), current, self.current))

    # --------------------------------------- Stats Comparison and its swap

    def fill_stats(self, current, new, current_cond=None, new_cond=None):
        """The Stats Comparison: without any conditional set's effect,
        and with each one's share of it. A row the two disagree on swaps
        between them every `COND_SWAP_MS` while the tab shows."""
        self._swap_stop(paint=False)
        self.cond_rows = {}
        rows = view.stats_compare(current, new, current_cond, new_cond)
        self.parts.stats.table.set_rows(
            [(plain[0], _tag(plain[1])) for plain, _cond in rows])
        for index, (plain, cond) in enumerate(rows):
            if cond is not None:
                self.cond_rows[index] = (plain, cond)
        self._swap_restart()

    def _swap_restart(self):
        self._swap_stop()
        if self.cond_rows and self.isVisible():
            self.swap.start()

    def _swap_stop(self, paint=True):
        self.swap.stop()
        self.cond_phase = 0
        if paint:
            self._swap_paint()

    def _swap_step(self):
        if not self.isVisible():
            self._swap_stop()
            return
        self.cond_phase = 1 - self.cond_phase
        self._swap_paint()

    def _swap_paint(self):
        """Only the swapping rows, from what was worked out when the
        comparison was filled: nothing is recomputed per step."""
        table = self.parts.stats.table
        for row, phases in self.cond_rows.items():
            values, tags = phases[self.cond_phase]
            if row < table.model_.rowCount():
                table.set_row(row, values, _tag(tags))

    def showEvent(self, event):
        """Catch up on what changed while another tab showed: a preset
        reassigned, `Show missing characters`, and the swap a hidden tab
        stops."""
        super().showEvent(event)
        self.update_preset()
        self.refresh_hero_list()
        self._swap_restart()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._swap_stop()

    # ------------------------------------------------ the breakdown popup

    def show_breakdown(self, use_selected):
        """Every source of each stat, for the selected build or the
        combatant's own gear, in a window fitted to the text."""
        name = self.current
        if not name:
            return None
        if use_selected:
            row = self.parts.results.table.selected_row()
            if row is None or row >= len(self.results):
                self.tell("Stat Contributions (selected build)",
                          "No optimizer result is currently selected. Pick "
                          "a row\nfrom the Results list, or use the "
                          "'currently equipped'\noption from the right-click "
                          "menu.")
                return None
            gear, label = self.results[row][0], "selected build"
        else:
            gear = self.optimizer.characters.get(name, [])
            label = "currently equipped"
            if not gear:
                self.tell("Stat Contributions (currently equipped)",
                          f"{name} has no Memory Fragments equipped.")
                return None
        try:
            breakdown = self.optimizer.compute_build_breakdown(
                gear, name, settings=self.run_settings())
        except Exception as exc:                         # noqa: BLE001
            self.tell("Stat Contributions",
                      f"Could not compute the breakdown:\n\n{exc}",
                      QMessageBox.Critical)
            return None
        popup = TextPopup(f"Stat Contributions ({label}) - {name}",
                          view.breakdown_text(name, use_selected, breakdown),
                          self)
        # A closed popup deletes itself: its wrapper is left holding
        # nothing, which any call on it raises over.
        self.popups = [p for p in self.popups
                       if shiboken6.isValid(p)] + [popup]
        if not self._quiet():
            popup.show()
        return popup


class TextPopup(QDialog):
    """`text` in a monospace face, unwrapped, the window fitted to it
    and a Close button under it; Escape closes it too (a dialog's own).

    Monospace and unwrapped: the breakdown's columns are set by the
    formatting that built the string, which a proportional face or a
    wrapped line would undo. `views.optimizer.breakdown_text` is ASCII
    so every character is a Consolas cell wide."""

    def __init__(self, title, text, parent=None):
        super().__init__(parent)
        self.setObjectName("text_popup")
        self.setWindowTitle(title)
        self.setAttribute(Qt.WA_DeleteOnClose)
        column = spacing.vbox(self, spacing.BLOCK, spacing.EDGE)
        self.text = QPlainTextEdit(self)
        self.text.setObjectName("popup_text")
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.setFont(QFont(*BREAKDOWN_FONT))
        self.text.setPlainText(text)
        column.addWidget(self.text, 1)
        close = QPushButton("Close", self)
        close.clicked.connect(self.close)
        column.addWidget(close, 0, Qt.AlignHCenter)
        self._fit(text)

    def _fit(self, text):
        """The field as large as its text, every line showing, with no
        scroll bars; where the screen is smaller, as large as it allows
        and scrolling.

        The scroll bars are off while the text fits because each one
        takes room from the other's direction: a field the exact size
        of its text, given a scroll bar for a pixel's doubt, grows the
        other one too and clips both ways."""
        metrics = QFontMetrics(self.text.font())
        widest = max((metrics.horizontalAdvance(line)
                      for line in text.split("\n")), default=0)
        document = self.text.document()
        layout = document.documentLayout()
        tall = 0.0
        block = document.begin()
        while block.isValid():
            tall += layout.blockBoundingRect(block).height()
            block = block.next()
        inset = 2 * (self.text.frameWidth()
                     + math.ceil(document.documentMargin()))
        width = widest + inset + self.text.cursorWidth()
        height = math.ceil(tall) + inset
        screen = self.screen()
        room = screen.availableGeometry() if screen is not None else None
        if room is not None and (width > room.width() - 80
                                 or height > room.height() - 160):
            width = min(width, room.width() - 80)
            height = min(height, room.height() - 160)
        else:
            self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.text.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.text.setMinimumSize(width, height)
        self.adjustSize()


def _tag(tags):
    return tags[0] if tags else ""


def _int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
