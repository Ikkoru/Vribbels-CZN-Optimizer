"""The Qt Memory Fragments tab, built in a window over a copy of the
settings and the newest snapshot, at the default size, offscreen.

**The Tk tab's assertions, by name** (`check_tabs_build`): each function
below carries one over and says what it holds in Qt. The band scene,
three stand-in fragments and two presets whose every number is known,
is `check_tabs_build`'s, imported from it.

- `_set_filters_redraw_replaces_nothing` read widget identity; here the
  same, and a change in what is held changes the count where it stands;
- `_inventory_catches_up_when_shown` and
  `_bands_left_over_are_finished_later` drove Tk's notebook and `after`
  by hand; here the window's tab switch and Qt's own timers run them.

**What the Qt tab adds**: the weights the Gear Score tab applies reach
the list through `weights_applied`.

One UI scale: nothing here is a distance.
"""

import tempfile
from types import SimpleNamespace

from ._harness import add_source_to_path, newest_snapshot, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data, wait_until

NAME = "the Qt Memory Fragments tab"

_SAID = []


def _say(text):
    _SAID.append(text)


def _build(work):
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
    window.rescore()
    window.show()
    window.resize(shell.WINDOW_W, shell.WINDOW_H)
    _show(window, "inventory")
    tab = window.tab("inventory")
    tab.log_settings.setChecked(False)
    wait_until(lambda: not tab.pending)
    return window, tab


def _show(window, key):
    window.tabs.setCurrentWidget(window.slots[key].holder)
    pump()
    pump(20)


def _cell(tab, key, column):
    from ui_qt.inventory_tab import KEYS
    row = tab.model.row_of(key)
    return None if row is None else tab.model.cells[row][KEYS.index(column)][0]


class _Staged:
    """The tab scoring against the band scene's presets and applied
    weights, with no Upgrade Log filter; `stage(box, likely)` sets the
    Upgrade Log Settings box and the middle 80%. Everything goes back on
    leaving."""

    def __init__(self, tab, scene):
        self.tab, self.scene = tab, scene

    def __enter__(self):
        from ui_qt import inventory_tab
        tab, scene = self.tab, self.scene
        view = inventory_tab.view
        sm = tab.settings_manager
        self.before = (tab.log_settings.isChecked(),
                       sm.get(inventory_tab.LIKELY_KEY, False),
                       view.presets_for_highest, view.log_filter,
                       tab.applied.weights, tab.applied.preset,
                       tab.sort_col, tab.sort_reverse)
        view.presets_for_highest = lambda *_a: list(scene.presets)
        view.log_filter = lambda _core: None
        tab.applied.apply(dict(scene.applied))
        return self.stage

    def stage(self, box, likely):
        from ui_qt.inventory_tab import LIKELY_KEY
        self.tab.log_settings.blockSignals(True)
        self.tab.log_settings.setChecked(box)
        self.tab.log_settings.blockSignals(False)
        self.tab.settings_manager.set(LIKELY_KEY, likely)

    def __exit__(self, *_exc):
        from ui_qt import inventory_tab
        tab, view = self.tab, inventory_tab.view
        (box, likely, view.presets_for_highest, view.log_filter, weights,
         preset, tab.sort_col, tab.sort_reverse) = self.before
        self.stage(box, likely)
        tab.applied.apply(weights, preset)
        tab.refresh_inventory()
        wait_until(lambda: not tab.pending)
        return False


def _score_scene(tab, frags):
    tab.filtered = list(frags)
    tab._score()
    wait_until(lambda: not tab.pending)
    tab.show_sorted()


# ------------------------------------------------------------ the checks

def _set_filters_redraw_replaces_nothing(window, tab):
    """A reload holding the same sets replaces no set box and no
    unknown-main box; a change in what is held changes the count beside
    its set, in place."""
    out = []
    before = [id(box) for box, _count in tab.set_boxes.values()]
    tab.populate_set_filters()
    after = [id(box) for box, _count in tab.set_boxes.values()]
    if before != after:
        out.append("reloading with the same fragments replaced the Sets "
                   "filters' boxes: every capture save does, and each box's "
                   "tick and the panel blink with it.")
    held = list(getattr(tab.optimizer, "fragments", None) or [])
    if not held:
        _say("no fragments loaded, so the set counts and the unknown "
             "mains were not read against any")
        return out
    odd = SimpleNamespace(set_name=held[0].set_name,
                          main_stat=SimpleNamespace(name="Nothing Names This%"))
    tab.optimizer.fragments = [*held, odd]
    try:
        tab.populate_set_filters()
        first = [id(b) for b in tab.unknown_boxes.values()]
        tab.populate_set_filters()
        second = [id(b) for b in tab.unknown_boxes.values()]
    finally:
        tab.optimizer.fragments = held
    if not first:
        out.append("a fragment whose main nothing names got no box in the "
                   "unknown mains row.")
    elif first != second:
        out.append("reloading with the same fragments replaced the unknown "
                   "mains row's boxes.")
    tab.populate_set_filters()
    name = held[0].set_name
    if name in tab.set_boxes:
        was = tab.set_boxes[name][1].text()
        tab.optimizer.fragments = held[1:]
        try:
            tab.populate_set_filters()
            now = tab.set_boxes[name][1].text()
        finally:
            tab.optimizer.fragments = held
            tab.populate_set_filters()
        if now == was:
            out.append(f"dropping a fragment of {name} left its count at "
                       f"{was}: the panel states a number no longer true.")
    return out


def _a_set_only_the_client_names_is_listed(window, tab):
    """A set the program has no entry for is in the Sets filter by the
    client's name: with any set unticked, a name it does not list hides
    every fragment of it."""
    from game_data import SETS
    from game_data.sets import named_sets, set_name
    lone = sorted(sid for sid in named_sets() if sid not in SETS)
    if not lone:
        _say("every set the client names has an entry in sets.py, so the "
             "Sets filter's listing of one only the client names was not "
             "looked for")
        return []
    missing = [set_name(s) for s in lone if set_name(s) not in tab.set_boxes]
    if missing:
        return [f"{', '.join(missing)}, named only by the client, is not in "
                f"the Sets filter."]
    return []


def _units_rows_read(window, tab):
    """The two rows under Main Stats say what `fragment_costs` works out,
    the figures right-aligned in a column they share; green and spare,
    or red with a minus and the runs; blank with nothing loaded; and
    every list refresh reads them."""
    import fragment_costs as fc
    import game_client
    from game_data import RARITY_COLORS
    from PySide6.QtGui import QPalette
    from views import inventory as inv_view
    from views.palette import COLORS

    out = []
    calls = []
    real = tab._refresh_units
    tab._refresh_units = lambda: calls.append(1)
    try:
        tab.refresh_inventory()
    finally:
        tab._refresh_units = real
    if not calls:
        out.append("a list refresh does not read the Units rows: they keep "
                   "the first load's figures all session.")
    cost = sum(step[0] for step in
               game_client.known_fragment_costs()[4][:fc.LEVEL_FLOOR])

    def tone(widget):
        return widget.palette().color(QPalette.WindowText).name().lower()

    core = window.core
    optimizer = core.optimizer

    def show(units):
        core.optimizer = SimpleNamespace(
            fragments=[SimpleNamespace(rarity_num=4, level=0)],
            raw_data={"characters": {"currencies": {
                str(fc.UNITS): {"amount": units}}}})
        tab._refresh_units()
        pump()

    try:
        show(cost + 500)
        if tab.units_needed.text() != f"{cost:,}":
            out.append(f"the upper row reads {tab.units_needed.text()!r}, "
                       f"not {cost:,}.")
        if (tab.units_needed_words.text(), tab.units_core_words.text()) != (
                inv_view.UNITS_NEEDED_WORDS, inv_view.UNITS_CORE_WORDS):
            out.append("the upper row's words are missing.")
        if tone(tab.units_core_words) != RARITY_COLORS[3].lower():
            out.append("Core of Memory is not in the Rare rarity's blue.")
        if (tab.units_spare.text(), tone(tab.units_spare),
                tab.units_spare_words.text()) != (
                "500", COLORS["green"].lower(), inv_view.UNITS_SPARE_WORDS):
            out.append("Units over the sum do not read green and spare.")
        right = {w.mapTo(tab, w.rect().topRight()).x()
                 for w in (tab.units_needed, tab.units_spare)}
        if len(right) != 1:
            out.append(f"the two figures end at {sorted(right)}px: they are "
                       f"not right-aligned in the column they share, and "
                       f"the last digits part.")
        show(0)
        if (tab.units_spare.text(), tone(tab.units_spare)) != (
                f"-{cost:,}", COLORS["red"].lower()):
            out.append(f"a shortfall reads {tab.units_spare.text()!r}, not "
                       f"red with a minus.")
        if tab.units_spare_words.text() != inv_view.UNITS_RUNS_WORDS % "1":
            out.append(f"a shortfall's words read "
                       f"{tab.units_spare_words.text()!r}.")
        core.optimizer = SimpleNamespace(fragments=[], raw_data={})
        tab._refresh_units()
        if tab.units_needed.text() or tab.units_spare_words.text():
            out.append("the rows read figures with nothing loaded.")
    finally:
        core.optimizer = optimizer
        tab._refresh_units()
    return out


def _inventory_catches_up_when_shown(window, tab):
    """A refresh while another tab shows draws nothing, and the list is
    drawn once when this tab is shown."""
    drawn = []
    real = tab.show_sorted

    def spy():
        drawn.append(tab.isVisible())
        real()

    tab.show_sorted = spy
    try:
        _show(window, "setup")
        tab.refresh_inventory()
        hidden = len(drawn)
        _show(window, "inventory")
        wait_until(lambda: not tab.pending)
        shown = len(drawn) - hidden
    finally:
        tab.show_sorted = real
    out = []
    if hidden:
        out.append("the Memory Fragments list redrew while another tab was "
                   "showing: that redraw sits in every capture reload.")
    if shown != 1:
        out.append(f"the list redrew {shown} times when shown after a "
                   f"skipped refresh, not once.")
    return out


def _potential_columns_take_the_middle_80(window, tab):
    """The Potential columns show the middle 80% exactly while the
    Upgrade Log Settings box is on and the Upgrade Log asks for it; the
    Highest Potential column the band of the preset it names."""
    from checks.check_tabs_build import (_band_scene, _scene_cells,
                                         _scene_expected, _scored)
    scene = _band_scene()
    out = []
    with _Staged(tab, scene) as stage:
        for box, likely in ((True, True), (True, False), (False, True)):
            stage(box, likely)
            _score_scene(tab, scene.frags)
            want = _scene_expected(scene, box and likely)
            state = (f"with the Upgrade Log Settings box "
                     f"{'on' if box else 'off'} and the middle 80% "
                     f"{'on' if likely else 'off'}")
            for f in scene.frags:
                got = _scored(f)[1:]
                if got != want[f.id]:
                    out.append(f"{state}, a fragment's Potential and Highest "
                               f"Potential work out as {got}, not "
                               f"{want[f.id]}.")
                    continue
                shown = (_cell(tab, f.id, "potential"),
                         _cell(tab, f.id, "highest_potential"))
                if shown != _scene_cells(*want[f.id]):
                    out.append(f"{state}, a fragment's row shows {shown}, "
                               f"not {_scene_cells(*want[f.id])}.")
    return out


def _bands_left_over_are_finished_later(window, tab):
    """Bands a refresh has no time for are worked out between events: a
    fragment with levels to roll shows `PENDING_CELL` meanwhile, every
    one is finished and the list redrawn, slices finishing while another
    tab shows leave the tab to catch up, and a superseded refresh's
    slice writes nothing."""
    import models.memory_fragment as mf
    from checks.check_tabs_build import (_band_scene, _scene_cells,
                                         _scene_expected, _scored)
    from ui_qt import inventory_tab as inv
    from views import inventory as inv_view

    scene = _band_scene()
    want = _scene_expected(scene, True)
    rolling = {f.id for f in scene.frags if f.level < 5}
    budget = inv.BAND_BUDGET_S
    out = []
    with _Staged(tab, scene) as stage:
        stage(True, True)
        inv.BAND_BUDGET_S = 0
        try:
            _show(window, "setup")
            mf._BAND_CACHE.clear()
            tab.stale = False
            tab.filtered = list(scene.frags)
            tab._score()
            wait_until(lambda: not tab.pending)
            if not tab.stale:
                out.append("slices finishing while another tab shows leave "
                           "the tab showing `PENDING_CELL` when next "
                           "opened: `_finish` must mark it stale.")
            _show(window, "inventory")
            wait_until(lambda: not tab.pending)
            mf._BAND_CACHE.clear()
            tab.filtered = list(scene.frags)
            tab._score()
            tab.show_sorted()
            for f in scene.frags:
                waiting = _cell(tab, f.id, "potential") \
                    == inv_view.PENDING_CELL
                if waiting != (f.id in rolling):
                    out.append(f"with no time for bands, a fragment "
                               f"{'with' if f.id in rolling else 'without'} "
                               f"levels left to roll shows "
                               f"{_cell(tab, f.id, 'potential')!r} for its "
                               f"Potential.")
            old = tab.generation
            tab._score()
            before = [_scored(f) for f in scene.frags]
            tab._finish(dict(tab.applied.weights), old)
            if [_scored(f) for f in scene.frags] != before:
                out.append("a slice of a superseded refresh still wrote its "
                           "bands: `_finish`'s generation test.")
            wait_until(lambda: not tab.pending)
            pump(20)
            for f in scene.frags:
                if _scored(f) != (False, *want[f.id]):
                    out.append(f"once every slice has run, a fragment reads "
                               f"{_scored(f)}, not {(False, *want[f.id])}.")
                    continue
                shown = (_cell(tab, f.id, "potential"),
                         _cell(tab, f.id, "highest_potential"))
                if shown != _scene_cells(*want[f.id]):
                    out.append(f"once every slice has run, a fragment's row "
                               f"shows {shown}, not "
                               f"{_scene_cells(*want[f.id])}: the slices "
                               f"finished without a redraw.")
        finally:
            inv.BAND_BUDGET_S = budget
    return out


def _level_filter_keeps_one_level(window, tab):
    """The Level filter offers `All` and every level, starts on `All`,
    and a level keeps exactly the fragments at it."""
    from views import inventory as inv_view
    combo = tab.level_combo
    out = []
    offered = [combo.itemText(i) for i in range(combo.count())]
    if offered != list(inv_view.LEVEL_CHOICES):
        out.append(f"the Level filter offers {offered}, not "
                   f"{inv_view.LEVEL_CHOICES}.")
    if combo.currentText() != inv_view.LEVEL_ALL:
        out.append(f"the Level filter starts on {combo.currentText()!r}.")
    every = list(tab.filtered)
    if not every:
        _say("no fragments listed, so the Level filter was not read")
        return out
    levels = {f.level for f in every}
    try:
        for level in sorted({min(levels), max(levels)}):
            combo.setCurrentText(str(level))
            got = tab.filtered
            expected = [f for f in every if f.level == level]
            if any(f.level != level for f in got) \
                    or len(got) != len(expected):
                out.append(f"Level {level} keeps {len(got)} fragment(s), "
                           f"where {len(expected)} of the unfiltered list "
                           f"are at it.")
    finally:
        combo.setCurrentText(inv_view.LEVEL_ALL)
    return out


def _assigned_only_steps_aside_for_log_settings(window, tab):
    """Assigned Presets Only is greyed out while Upgrade Log Settings is
    on, keeps its tick, and narrows the Highest columns' presets again
    once that box is off."""
    from ui_qt import inventory_tab
    view = inventory_tab.view
    real = view.presets_for_highest
    asked = []

    def spy(pm, cpm, assigned):
        asked.append(bool(assigned))
        return real(pm, cpm, assigned)

    view.presets_for_highest = spy
    was = (tab.log_settings.isChecked(), tab.assigned_only.isChecked())
    out = []
    try:
        tab.assigned_only.setChecked(True)
        for box, enabled, narrowed in ((True, False, False),
                                       (False, True, True)):
            tab.log_settings.setChecked(box)
            del asked[:]
            tab.refresh_inventory()
            said = f"with Upgrade Log Settings {'on' if box else 'off'}"
            if tab.assigned_only.isEnabled() != enabled:
                out.append(f"{said}, Assigned Presets Only is "
                           f"{'enabled' if tab.assigned_only.isEnabled() else 'greyed out'}.")
            if not tab.assigned_only.isChecked():
                out.append(f"{said}, Assigned Presets Only lost its tick.")
            if asked and asked[-1] != narrowed:
                out.append(f"{said} and Assigned Presets Only ticked, the "
                           f"Highest columns "
                           f"{'choose among assigned presets only' if asked[-1] else 'choose among every preset'}.")
    finally:
        view.presets_for_highest = real
        tab.log_settings.setChecked(was[0])
        tab.assigned_only.setChecked(was[1])
    return out


def _every_column_sorts_by_itself(window, tab):
    """Every column has its own sort key, and a Sub column groups its
    rows by stat, the highest roll first, a fragment without one last."""
    from checks.check_tabs_build import _band_scene, _stand_in_fragment
    from ui_qt.inventory_tab import KEYS
    from views import inventory as inv
    out = []
    missing = [c for c in KEYS if c not in inv.SORT_KEYS]
    if missing:
        out.append(f"the columns {missing} have no sort key, so their "
                   f"heading sorts by GS.")
    frags = [
        _stand_in_fragment(9011, 5, [("S_CRI_INC_ADD", 1.6)]),
        _stand_in_fragment(9012, 5, [("S_CRI_INC_ADD", 2.0)]),
        _stand_in_fragment(9013, 5, [("S_ATK_INC_RATE_OUT", 1.0)]),
        _stand_in_fragment(9014, 5, []),
    ]
    with _Staged(tab, _band_scene()) as stage:
        stage(False, False)
        _score_scene(tab, frags)
        tab.sort_col = None
        tab.sort_inventory("sub1")
        order = list(tab.model.keys)
    want = [9013, 9012, 9011, 9014]
    if order != want:
        out.append(f"sorting by Sub1 lists the rows {order}, not {want}.")
    return out


def _applied_weights_reach_the_list(window, tab):
    """Weights the Gear Score tab applies are on the list: a row's GS
    is its fragment's, rescored."""
    fragments = list(getattr(tab.optimizer, "fragments", None) or [])
    if not tab.model.keys or not fragments:
        _say("no fragments listed, so an apply was not read off the list")
        return []
    weights, preset = dict(window.scoring.weights), window.scoring.preset
    try:
        only = next(iter(weights))
        window.scoring.apply({s: (1.0 if s == only else 0.0)
                              for s in weights})
        window.rescore()
        window.weights_applied.emit()
        wait_until(lambda: not tab.pending)
        key = tab.model.keys[0]
        f = next(f for f in fragments if f.id == key)
        shown = _cell(tab, key, "gs")
        if shown != f"{f.gear_score:.0f}":
            return [f"after an apply the list's GS reads {shown!r} for a "
                    f"fragment now scored {f.gear_score:.0f}: "
                    f"weights_applied did not redraw it."]
    finally:
        window.scoring.apply(weights, preset)
        window.rescore()
        window.weights_applied.emit()
    return []


STEPS = (_set_filters_redraw_replaces_nothing,
         _a_set_only_the_client_names_is_listed, _units_rows_read,
         _inventory_catches_up_when_shown,
         _potential_columns_take_the_middle_80,
         _bands_left_over_are_finished_later, _level_filter_keeps_one_level,
         _assigned_only_steps_aside_for_log_settings,
         _every_column_sorts_by_itself, _applied_weights_reach_the_list)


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
    got = in_qt("checks.check_qt_fragments:_check",
                args=(tempfile.mkdtemp(prefix="qt_fragments_"),))
    for text in got["notes"]:
        note(text)
    return got["failures"]


# A fault in an `__init__` that calls zero-argument `super()`, which a
# text fault cannot recompile: it wraps the method instead.

def _deaf_to_applies():
    from ui_qt import inventory_tab
    made = inventory_tab.InventoryTab.__init__

    def init(self, core, window=None):
        made(self, core, window)
        if window is not None:
            window.weights_applied.disconnect(self.refresh_inventory)

    inventory_tab.InventoryTab.__init__ = init


FAULTS = [
    ("a redraw replaces every set box",
     "ui_qt.inventory_tab:InventoryTab.populate_set_filters",
     "        if tuple(names) == self.set_order:\n",
     "        if False:\n",
     "replaced the Sets"),
    ("a list refresh skips the Units rows",
     "ui_qt.inventory_tab:InventoryTab.refresh_inventory",
     "        self._refresh_units()\n",
     "        pass\n",
     "does not read the Units rows"),
    ("a hidden refresh draws",
     "ui_qt.inventory_tab:InventoryTab.refresh_inventory",
     "        if not self.isVisible():\n",
     "        if False:\n",
     "while another tab was"),
    ("the middle 80% shown with the box off",
     "ui_qt.inventory_tab:InventoryTab._likely",
     "        return self._log_on() and bool(",
     "        return bool(",
     "box off and the middle 80% on"),
    ("bands finished hidden leave nothing stale",
     "ui_qt.inventory_tab:InventoryTab._finish",
     "            self.stale = True\n",
     "            self.show_sorted()\n",
     "must mark it stale"),
    ("a superseded slice still writes",
     "ui_qt.inventory_tab:InventoryTab._finish",
     "        if generation != self.generation:\n            return\n",
     "",
     "superseded refresh"),
    ("finished bands left undrawn",
     "ui_qt.inventory_tab:InventoryTab._finish",
     "        else:\n            self.show_sorted()\n",
     "",
     "without a redraw"),
    ("Assigned Presets Only live under the log settings",
     "ui_qt.inventory_tab:InventoryTab._sync_assigned_only",
     "        self.assigned_only.setEnabled(not self._log_on())\n",
     "        self.assigned_only.setEnabled(True)\n",
     "Assigned Presets Only is enabled"),
    ("an apply that redraws nothing", _deaf_to_applies, None, None,
     "did not redraw"),
]
