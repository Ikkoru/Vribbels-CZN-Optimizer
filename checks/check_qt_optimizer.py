"""The Qt Optimizer tab, built over the parity fixture and driven as a
user would: through its widgets.

- **Every setting reaches the run.** Each per-combatant field and both
  global filters, set through its widget, is in the dict a run starts
  with, and comes back into the widget when the combatant is picked
  again. A field `_fresh_character_settings` gains with no widget here
  is a complaint too.
- **A run fills the results.** Start on the fixture, offscreen: the
  results model holds the run's builds, the same as `optimize()` with
  the same settings; the status says done; Start presses again. A late
  answer from a run Start superseded changes nothing.
- **A reload keeps the selected row.** The snapshot loaded again (new
  fragment objects, as a capture's equip event makes): the builds point
  at the new fragments and the same row is selected, Selected Build and
  Stats Comparison filled from it.
- **The Tk tab's assertions, by name** (`check_tabs_build`): each
  function below that carries one says what it holds in Qt.

The fixture captures one combatant. Where an assertion needs a roster,
known combatants are added to the loaded optimizer by name, wearing
nothing: their res_ids resolve through the game data.
"""

import tempfile

from ._harness import add_source_to_path
from ._qt_harness import in_qt, pump, require_qt, scratch_data, wait_until

NAME = "the Qt Optimizer tab: settings, a run, reloads"

RUN_WAIT_MS = 120_000


# ------------------------------------------------------------ the setup

def _build(work):
    """(core, tab, fixture path): an `AppCore` over a copy of the
    settings, the fixture loaded, the tab built and shown."""
    from app_core import AppCore
    from pathlib import Path

    from checks import _parity_fixture as fixture
    from ui_qt.optimizer_tab import OptimizerTab

    data, defaults = scratch_data(work)
    core = AppCore(data, defaults)
    snap = fixture.write(Path(work) / "fixture.json")
    core.load(snap)
    tab = OptimizerTab(core)
    tab.resize(1550, 976)
    tab.show()
    pump()
    tab.select(fixture.COMBATANT_NAME)
    pump()
    return core, tab, snap


def _with_roster(tab, count=6):
    """Known combatants added to the loaded optimizer, wearing nothing,
    so a list has a roster to order. Returns their names."""
    from game_data import CHARACTERS
    have = set(tab.optimizer.characters) | set(tab.optimizer.character_info)
    names = []
    for rid, data in sorted(CHARACTERS.items()):
        name = data.get("name") if isinstance(data, dict) else None
        if name and name not in have and int(rid) > 0:
            tab.optimizer.characters[name] = []
            names.append(name)
        if len(names) == count:
            break
    tab.refresh_after_load()
    return names


# ------------------------------------------------ every field to the run

def _fields(tab):
    """(settings key, set through the widget, read off the run dict,
    the value set): one row per field."""
    from PySide6.QtCore import Qt  # noqa: F401
    p = tab.parts
    rows = []
    for index, key in enumerate(("extra_pct", "dot_pct", "fracture_pct",
                                 "atk_def_split",
                                 "shielding_healing_weight")):
        value = 11 + index
        rows.append((key, lambda v=value, k=key:
                     p.important.sliders[k].setValue(v),
                     lambda run, k=key: run[k], value))
    for key, slot_key, stat in (("slot4_hp", "main_stat_4", "HP%"),
                                ("slot5_hp", "main_stat_5", "HP%"),
                                ("slot6_hp", "main_stat_6", "HP%"),
                                ("slot6_ego", "main_stat_6", "Ego")):
        rows.append((f"force_main.{key}",
                     lambda k=key: p.important.force[k].setChecked(True),
                     lambda run, s=slot_key, t=stat: t in (run[s] or []),
                     True))
    for index, stat in enumerate(p.have.fields):
        value = 3.5 + index if stat in ("CRate", "CDmg", "Extra DMG%",
                                        "DoT%") else 100 + index
        rows.append((f"have_at_least.{stat}",
                     lambda v=value, s=stat: p.have.fields[s].setValue(v),
                     lambda run, s=stat: run["have_at_least"].get(s),
                     value))
    rows.append(("max_flex_slots", lambda: p.sets.flex.setValue(3),
                 lambda run: run["max_flex_slots"], 3))
    for index, (_text, key, _default) in enumerate(
            __import__("views.optimizer", fromlist=["x"]).AVG_FIELDS):
        value = 21 + index
        rows.append((key, lambda v=value, k=key:
                     p.sets.averages[k].setValue(v),
                     lambda run, k=key: run[k], value))
    sids = sorted(p.sets.boxes)[:2]
    rows.append(("sets_selected",
                 lambda: [box.setChecked(s in sids)
                          for s, box in p.sets.boxes.items()],
                 lambda run: sorted(run["sets_selected"]), sorted(sids)))
    share = min(p.sets.shares)
    rows.append(("set_effect_pcts",
                 lambda: p.sets.shares[share].setValue(37),
                 lambda run: run["set_effect_pcts"].get(str(share)), 37))
    rows.append(("element_override",
                 lambda: (p.element.combo.setCurrentText("Void"),
                          p.element.combo.textActivated.emit("Void")),
                 lambda run: run["element_override"], "Void"))
    rows.append(("optimize_for_level",
                 lambda: p.combatant.level.setValue(61),
                 lambda run: run["optimize_for_level"], 61))
    rows.append(("min_gear_level (global)",
                 lambda: p.filters.min_level.setValue(2),
                 lambda run: run["min_gear_level"], 2))
    rows.append(("ignore_offelement (global)",
                 lambda: p.filters.offelement.setChecked(
                     not p.filters.offelement.isChecked()),
                 lambda run: run["ignore_offelement_slot5"],
                 None))
    return rows


def _widget_state(tab):
    """{widget: what it shows}, every settings widget of the tab."""
    p = tab.parts
    state = {f"slider {k}": s.value() for k, s in p.important.sliders.items()}
    state.update({f"force {k}": b.isChecked()
                  for k, b in p.important.force.items()})
    state.update({f"have {k}": f.value() for k, f in p.have.fields.items()})
    state.update({f"set {k}": b.isChecked() for k, b in p.sets.boxes.items()})
    state.update({f"share {k}": f.value() for k, f in p.sets.shares.items()})
    state.update({f"average {k}": f.value()
                  for k, f in p.sets.averages.items()})
    state.update({"flex": p.sets.flex.value(),
                  "element": p.element.combo.currentText(),
                  "level": p.combatant.level.text_value(),
                  "min level": p.filters.min_level.value(),
                  "offelement": p.filters.offelement.isChecked()})
    return state


def _every_field_reaches_the_run(tab):
    """Each field set through its widget is in the run's dict, and is
    back in the widget when the combatant is picked again."""
    from optimizer_settings_manager import _fresh_character_settings
    out = []
    flip = not tab.parts.filters.offelement.isChecked()
    rows = _fields(tab)
    for key, set_it, read, want in rows:
        set_it()
        got = read(tab.run_settings())
        want = flip if want is None else want
        if got != want:
            out.append(f"{key} set to {want!r} through its widget reaches "
                       f"the run as {got!r}: the widget's edit is not "
                       f"saved, or saved under another key.")
    # Another combatant picked between, so every widget is filled anew.
    from game_data import CHARACTERS
    shown = _widget_state(tab)
    name = tab.current
    other = next(c["name"] for c in CHARACTERS.values()
                 if isinstance(c, dict) and c.get("name")
                 and c["name"] != name)
    tab.select(other)
    tab.select(name)
    moved = sorted(k for k in shown if shown[k] != _widget_state(tab)[k])
    if moved:
        out.append(f"picking {other} and {name} again shows {moved} "
                   f"otherwise than they were set: the panels do not load "
                   f"what they saved.")
    covered = {key.split(".")[0] for key, *_rest in rows}
    unread = sorted(set(_fresh_character_settings("probe"))
                    - covered - {"name_hint"})
    if unread:
        out.append(f"the per-combatant settings hold {unread}, which no "
                   f"widget here sets: add each to `_fields`, or a "
                   f"setting the tab never edits goes unchecked.")
    return out


# ----------------------------------------------------- a run, offscreen

def _fixture_settings(tab):
    """The parity fixture's run, set through the widgets."""
    from checks import _parity_fixture as fixture
    p = tab.parts
    s = fixture.SETTINGS
    for sid, box in p.sets.boxes.items():
        box.setChecked(sid in s["sets_selected"])
    for sid, field in p.sets.shares.items():
        field.setValue(int(s["set_effect_pcts"].get(str(sid), 0)))
    p.sets.flex.setValue(s["max_flex_slots"])
    p.important.sliders["extra_pct"].setValue(s["extra_pct"])
    for stat, field in p.have.fields.items():
        field.setValue(s["have_at_least"].get(stat, 0))
    for box in p.important.force.values():
        box.setChecked(False)
    p.combatant.level.setValue(s["optimize_for_level"])
    p.filters.min_level.setValue(0)
    p.element.combo.textActivated.emit("")


def _run(tab):
    """Start pressed; True once the results are in."""
    finished = []
    tab.run_finished.connect(lambda: finished.append(True))
    tab.parts.buttons.start.click()
    return wait_until(lambda: finished, ms=RUN_WAIT_MS, step=20)


def _a_run_fills_the_results(tab):
    from views import optimizer as view
    out = []
    _fixture_settings(tab)
    settings = tab.run_settings()
    if not _run(tab):
        return [f"a run on the fixture did not finish within "
                f"{RUN_WAIT_MS // 1000}s: the worker's `done` never "
                f"reached the tab."]
    table = tab.parts.results.table
    shown = table.model_.rowCount()
    if not tab.results or shown != min(len(tab.results),
                                       view.RESULTS_SHOWN):
        out.append(f"the run found {len(tab.results)} builds and the "
                   f"results show {shown} rows.")
    direct = tab.optimizer.optimize(tab.current, settings)
    ids = [sorted(f.id for f in gear) for gear, _s, _st in direct[:10]]
    got = [sorted(f.id for f in gear) for gear, _s, _st in tab.results[:10]]
    if ids != got:
        out.append("the tab's first ten builds differ from optimize() "
                   "with the settings the tab ran: the run was started "
                   "with other settings than its widgets show.")
    if not tab.parts.buttons.start.isEnabled() or tab.optimizing:
        out.append("after a run, Start stays disabled: `done` must "
                   "re-enable it.")
    status = tab.parts.results.status.text()
    if not status.startswith(view.done_text(tab.results, {})[:4]):
        out.append(f"after a run the status reads {status!r}.")
    first = table.row_values(0)
    if first[0] != view.result_values(
            *tab.results[0][:2],
            view.augment_stats(tab.results[0][2], tab.results[0][0],
                               tab.attribute()),
            set(settings["sets_selected"]), frozenset())[0]:
        out.append(f"the first row reads {first[:2]}, not the first "
                   f"build's score.")
    # A straggler: the answer of a run Start has since superseded.
    rows = table.model_.rowCount()
    tab._done(tab.run_id - 1, [], {})
    if table.model_.rowCount() != rows:
        out.append("a `done` from a superseded run replaced the results: "
                   "each message must carry its run's id and be dropped "
                   "when it is not the latest.")
    return out


def _a_reload_keeps_the_selected_row(tab, core, snap):
    out = []
    if len(tab.results) < 4:
        return ["fewer than four results to select among."]
    table = tab.parts.results.table
    table.selectRow(3)
    pump()
    core.load(snap)
    tab.refresh_after_load()
    pump()
    if table.selected_row() != 3:
        out.append(f"after a reload the selected row is "
                   f"{table.selected_row()}, not 3: a capture's every "
                   f"equip event would lose the user's place.")
    fresh = {id(f) for f in tab.optimizer.fragments}
    stale = sum(1 for gear, _s, _st in tab.results for f in gear
                if id(f) not in fresh)
    if stale:
        out.append(f"after a reload {stale} result fragments are the old "
                   f"objects: the builds were not remapped by id, so an "
                   f"upgraded fragment shows its old substats.")
    detail = tab.parts.detail.table
    owners = [detail.row_values(r)[-1] for r in range(detail.model_.rowCount())]
    if len(owners) != 6 or "(deleted)" in owners:
        out.append(f"after a reload Selected Build shows {owners}, not "
                   f"the six fragments of the row selected again.")
    stats = tab.parts.stats.table
    if stats.model_.rowCount() < 2 or stats.row_values(1)[2] == "-":
        out.append("after a reload Stats Comparison has no New column: "
                   "the selected row's build was not compared again.")
    return out


# -------------------------------------- check_tabs_build's, by name

def _percent_fields_are_clamped(tab):
    """Typed text never puts a value outside a field's range: Qt's
    validator refuses the keystroke that would ("500" stops at "50",
    "-7" reads "7"), and text that is no number changes nothing. Over
    CRate, CDmg, Max Flex, Avg Card DMG% and the first set's share. The
    saved value is the one shown."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from views import optimizer as view
    p = tab.parts
    # Each field and the range the Tk tab gives it.
    fields = {"CRate": (p.have.fields["CRate"], view.hal_range("CRate")),
              "CDmg": (p.have.fields["CDmg"], view.hal_range("CDmg")),
              "Max Flex": (p.sets.flex, (0, 6)),
              "Avg Card DMG%": (p.sets.averages["avg_card_dmg_pct"],
                                (-9999, 9999)),
              "first share": (p.sets.shares[min(p.sets.shares)],
                              (0, 100))}
    out = []
    for label, (field, (lo, hi)) in fields.items():
        field.setValue(lo + 1)
        for typed in ("500", "-7", "abc"):
            before = field.value()
            field.lineEdit().selectAll()
            QTest.keyClicks(field, typed)
            QTest.keyClick(field, Qt.Key_Return)
            value = field.value()
            if not lo <= value <= hi:
                out.append(f"typing {typed!r} into {label} left {value}, "
                           f"outside {lo}..{hi}.")
            if typed == "abc" and value != before:
                out.append(f"typing 'abc' into {label} changed it from "
                           f"{before} to {value}.")
    run = tab.run_settings()
    saved = {"CRate": run["have_at_least"].get("CRate"),
             "CDmg": run["have_at_least"].get("CDmg"),
             "Max Flex": run["max_flex_slots"],
             "Avg Card DMG%": run["avg_card_dmg_pct"],
             "first share": run["set_effect_pcts"].get(
                 str(min(p.sets.shares)), 0)}
    for label, (field, _range) in fields.items():
        if saved[label] != field.value():
            out.append(f"{label} shows {field.value()} and the run takes "
                       f"{saved[label]}: what is saved is not what shows.")
    return out


def _level_stepper_offers_auto(tab):
    """Auto is the stepper's first stop, reached by stepping below 60,
    stored as None; the stepper does not wrap; typed '55' becomes Auto,
    '99' becomes 62 and 'nonsense' goes back; a fresh entry is Auto; the
    level sync leaves an entry on Auto alone."""
    from optimizer_settings_manager import _fresh_character_settings
    from views import optimizer as view
    spin = tab.parts.combatant.level
    out = []
    spin.setValue(spin.minimum())
    stops = [spin.text()]
    while spin.value() < spin.maximum():
        spin.stepUp()
        stops.append(spin.text())
    if tuple(stops) != tuple(view.LEVEL_CHOICES):
        out.append(f"the level stepper's stops read {stops}, not "
                   f"{list(view.LEVEL_CHOICES)}: Auto has to be a stop of "
                   f"its own, below 60, and every level one too.")
    spin.set_text_value("60")
    spin.stepDown()
    if spin.text_value() != view.LEVEL_AUTO or spin.text() != view.LEVEL_AUTO:
        out.append(f"stepping below 60 reads {spin.text()!r}, not "
                   f"{view.LEVEL_AUTO!r}: Auto has no other way in from "
                   f"the arrows.")
    if tab.run_settings()["optimize_for_level"] is not None:
        out.append("the stepper on Auto reaches the run as a level, not "
                   "None: the optimizer would not read the combatant's "
                   "own level.")
    spin.stepDown()
    if spin.text_value() != view.LEVEL_AUTO:
        out.append(f"stepping below Auto wrapped to {spin.text_value()!r}.")
    spin.set_text_value("62")
    spin.stepUp()
    if spin.text_value() != "62":
        out.append(f"stepping above 62 reads {spin.text_value()!r}.")
    for typed, want in (("55", view.LEVEL_AUTO), ("99", "62"),
                        ("nonsense", "61")):
        spin.set_text_value("61")
        spin.lineEdit().setText(typed)
        spin.commit()
        if spin.text_value() != want:
            out.append(f"typing {typed!r} into the level stepper left "
                       f"{spin.text_value()!r}, not {want!r}.")
    if _fresh_character_settings("probe")["optimize_for_level"] is not None:
        out.append("a fresh entry carries a level rather than None.")
    settings = tab.opt_settings
    characters = settings.data.setdefault("characters", {})
    probe_rid, probe_name = "999999", "_probe_combatant_"
    characters[probe_rid] = _fresh_character_settings(probe_name)
    tab.optimizer.character_info[probe_name] = type(
        "_Info", (), {"level": 62})()
    try:
        view.sync_optimize_level(tab.optimizer, settings, probe_rid,
                                 probe_name)
        if characters[probe_rid]["optimize_for_level"] is not None:
            out.append("the level sync wrote a level over an entry on Auto.")
    finally:
        characters.pop(probe_rid, None)
        tab.optimizer.character_info.pop(probe_name, None)
        settings.data.get("optimize_level_seen", {}).pop(probe_rid, None)
    return out


def _p7_fill_says_auto_where_priced(tab):
    """A combatant whose Potential 7 the score prices in full: ` Auto`
    on the fill caption and struck-through buttons that still press;
    an unpriced one: neither."""
    from game_data import CHARACTERS
    from game_data.potential_7 import (POTENTIAL_7, potential_7_minimums,
                                       priced_in_full)
    from views import optimizer as view
    out = []
    have = tab.parts.have
    for priced in (True, False):
        rid = next((r for r in POTENTIAL_7 if priced_in_full(r) == priced
                    and potential_7_minimums(r)
                    and (CHARACTERS.get(r) or {}).get("name")), None)
        if rid is None:
            out.append(f"no {'priced' if priced else 'unpriced'} "
                       f"Potential 7 to try the caption on.")
            continue
        tab.select(CHARACTERS[rid]["name"])
        caption = have.caption.text()
        struck = {b.font().strikeOut() for b in have.p7_buttons.values()}
        enabled = {b.isEnabled() for b in have.p7_buttons.values()}
        want = view.P7_FILL_CAPTION + (view.P7_AUTO_SUFFIX if priced else "")
        if caption != want or struck != {priced} or enabled != {True}:
            out.append(f"for {CHARACTERS[rid]['name']} the caption reads "
                       f"{caption!r}, the buttons struck {struck} and "
                       f"enabled {enabled}: not {want!r}, struck "
                       f"{priced}, enabled.")
    return out


def _a_missing_pick_reads_its_own(tab, name):
    from game_data import CHARACTERS
    from game_data.potential_7 import potential_7_minimums
    want = next(int(rid) for rid, c in CHARACTERS.items()
                if isinstance(c, dict) and c.get("name") == name)
    out = []
    if tab.res_id != want:
        out.append(f"{name}, not obtained, is filed under {tab.res_id!r}, "
                   f"not {want}.")
    pressable = bool(potential_7_minimums(want))
    states = {b.isEnabled() for b in tab.parts.have.p7_buttons.values()}
    if states != {pressable}:
        out.append(f"{name}'s fill buttons are enabled {states} where the "
                   f"game data {'knows' if pressable else 'lacks'} its "
                   f"checks.")
    return out


def _optimizer_lists_missing_when_shown(tab):
    """The combatant list takes the Combatants tab's `Show missing
    characters`; a combatant not obtained can be picked and reads its
    own settings."""
    from game_data import CHARACTERS
    from views.heroes import HERO_SHOW_MISSING_KEY
    sm = tab.settings_manager
    owned = set(tab.optimizer.characters) | set(tab.optimizer.character_info)
    missing = sorted({c["name"] for c in CHARACTERS.values()
                      if isinstance(c, dict) and c.get("name")} - owned)
    if not missing:
        return []
    out = []
    was, picked = sm.get(HERO_SHOW_MISSING_KEY, False), tab.current
    try:
        sm.set(HERO_SHOW_MISSING_KEY, False)
        tab.refresh_hero_list()
        off = set(tab.parts.combatant.names())
        sm.set(HERO_SHOW_MISSING_KEY, True)
        tab.refresh_hero_list()
        on = set(tab.parts.combatant.names())
        if missing[0] in off or missing[0] not in on:
            out.append(f"{missing[0]}, not obtained, is listed "
                       f"{missing[0] in off} with Show missing off and "
                       f"{missing[0] in on} with it on.")
        tab.select(missing[0])
        out.extend(_a_missing_pick_reads_its_own(tab, missing[0]))
    finally:
        sm.set(HERO_SHOW_MISSING_KEY, was)
        tab.select(picked)
        tab.refresh_hero_list()
    return out


def _exclude_keeps_a_row_when_empty(tab):
    """With nobody captured, the Exclude list keeps one name's room."""
    optimizer = tab.optimizer
    listing = tab.parts.exclude.list
    tab.refresh_exclude()
    pump()
    if not listing.count():
        return ["the Exclude list is empty with the fixture loaded."]
    one = listing.height() if listing.count() == 1 else None
    kept = optimizer.characters, optimizer.character_info
    optimizer.characters, optimizer.character_info = {}, {}
    try:
        tab.refresh_exclude()
        pump()
        empty = listing.height()
    finally:
        optimizer.characters, optimizer.character_info = kept
        tab.refresh_exclude()
        pump()
    if empty < listing.fontMetrics().height() or (one and empty != one):
        return [f"with nobody captured the Exclude list is {empty}px tall, "
                f"not one name's row ({one}px): an empty list closes up "
                f"and the buttons sit under the title."]
    return []


def _laid_out_height(listing):
    """The Exclude list's height as Qt lays out its names: the last
    row's bottom, the spacing under it, the viewport's top margin and
    the frame."""
    listing.doItemsLayout()
    bottom = max((listing.visualItemRect(listing.item(i)).bottom() + 1
                  for i in range(listing.count())), default=0)
    return (bottom + listing.verticalOffset() + listing.spacing()
            + listing.viewportMargins().top() + 2 * listing.frameWidth())


def _exclude_rows_fit_from_the_first_paint(work):
    """A fresh tab's Exclude list is shown, and painted, only at its
    rows' height: fitted once shown, the panel showed tall for a frame,
    then closed up. Read at the show as well as at each paint: the
    offscreen platform paints only after a zero-delay timer has run,
    where Windows paints first, so a list fitted by such a timer is
    caught by its height when shown. Then, at widths from narrow to
    wide, its height is the rows' as Qt lays them out:
    `heightForWidth` packs the names as the view packs them, or names
    are cut off or a row's room left empty."""
    from pathlib import Path

    from PySide6.QtCore import QEvent, QObject

    from checks import _parity_fixture as fixture
    from app_core import AppCore
    from ui_qt.optimizer_tab import OptimizerTab

    data, defaults = scratch_data(Path(work) / "first_paint")
    core = AppCore(data, defaults)
    core.load(fixture.write(Path(work) / "first_paint" / "fixture.json"))
    tab = OptimizerTab(core)
    _with_roster(tab, count=14)
    listing = tab.parts.exclude.list
    painted = []

    class Painted(QObject):
        def eventFilter(self, _watched, event):
            if event.type() in (QEvent.Show, QEvent.Paint):
                painted.append((event.type().name, listing.height(),
                                listing.heightForWidth(listing.width())))
            return False

    watcher = Painted()
    listing.installEventFilter(watcher)
    listing.viewport().installEventFilter(watcher)
    out = []
    try:
        tab.resize(1550, 976)
        tab.show()
        pump(200)
        wrong = [seen for seen in painted if seen[1] != seen[2]]
        if not any(kind == "Paint" for kind, _h, _w in painted):
            out.append("the Exclude list was never painted.")
        elif wrong:
            kind, height, want = wrong[0]
            seen = "shown" if kind == "Show" else "painted"
            out.append(f"the Exclude list was {seen} {height}px "
                       f"tall where its rows take {want}px ({len(wrong)} "
                       f"of {len(painted)} shows and paints): the panel "
                       f"shows the wrong height for a frame.")
        for width in (1550, 1300, 1100, 900, 1700):
            tab.resize(width, 976)
            pump(50)
            laid = _laid_out_height(listing)
            if listing.height() != laid:
                out.append(f"at a {width}px tab the Exclude list is "
                           f"{listing.height()}px tall where Qt lays its "
                           f"{listing.count()} names out in {laid}px "
                           f"(`FlowList.heightForWidth`).")
    finally:
        listing.removeEventFilter(watcher)
        listing.viewport().removeEventFilter(watcher)
        tab.close()
    return out


def _exclude_names_meet_the_panel_edge(tab):
    """The Exclude list's first checkbox, and in Order Mode its first
    name, start at the list's left edge, as the panel's other words do,
    and the first row stands `ITEM_TEXT_RISE` below the list's top:
    the view places names `spacing()` in, and the style draws each
    inside its item margin. The rise is what puts an item's words where
    a label's stand at 100% on Windows; the offscreen platform draws
    the two alike, so the row's place is held, not its words'."""
    from PySide6.QtCore import QPoint, QRect, Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    from ui_qt.optimizer_panels import ITEM_TEXT_RISE

    panel = tab.parts.exclude
    listing = panel.list
    settings = tab.opt_settings
    was = settings.get_exclude_order_mode()
    out = []

    def first_ink():
        """The first inked column of the list's top row, from the
        list's left edge, against the panel's ground."""
        image = panel.grab().toImage()
        at = listing.mapTo(panel, QPoint(0, 0))
        ground = image.pixelColor(at.x() + listing.width() - 2, at.y() + 1)
        rows = range(at.y(), at.y() + listing.fontMetrics().height())
        for x in range(max(at.x() - 4, 0), at.x() + 40):
            for y in rows:
                c = image.pixelColor(x, y)
                if sum(abs(a - b) for a, b in zip(
                        c.getRgb()[:3], ground.getRgb()[:3],
                        strict=True)) > 60:
                    return x - at.x()
        return None

    def bearing(text, font):
        """The empty columns before `text`'s ink, drawn at 0."""
        image = QImage(200, 40, QImage.Format_RGB32)
        image.fill(QColor("black"))
        painter = QPainter(image)
        painter.setFont(font)
        painter.setPen(QColor("white"))
        painter.drawText(QRect(0, 0, 200, 40), Qt.AlignLeft | Qt.AlignVCenter,
                         text)
        painter.end()
        return next(x for x in range(200) for y in range(40)
                    if image.pixelColor(x, y).red() > 128)

    try:
        for ordered in (False, True):
            panel.order_box.setChecked(ordered)
            pump(50)
            first = listing.item(0)
            ink = first_ink()
            want = bearing(first.text(), first.font()) if ordered else 0
            what = "name" if ordered else "checkbox"
            if ink != want:
                out.append(f"with Order Mode {'on' if ordered else 'off'} "
                           f"the first {what} starts {ink}px from the "
                           f"list's left edge, not {want}px "
                           f"(`FlowList._inset`).")
            row = listing.visualItemRect(first).top() + \
                listing.viewport().y()
            if row != ITEM_TEXT_RISE:
                out.append(f"the Exclude list's first row stands {row}px "
                           f"below the list's top, not ITEM_TEXT_RISE "
                           f"{ITEM_TEXT_RISE}px (`FlowList._inset`).")
                break
    finally:
        panel.order_box.setChecked(was)
        pump()
    return out


def _fields_under_captions(tab):
    """As in the Tk tab: the combatant picker under "Combatant:" and
    the level stepper under "Optimize for LVL:", each starting where
    its caption starts; Start and Stop on the fields' row."""
    from PySide6.QtWidgets import QLabel
    block = tab.parts.combatant
    out = []

    def box(widget):
        return widget.geometry().translated(
            widget.parentWidget().mapTo(block, widget.parentWidget()
                                        .rect().topLeft()))
    captions = {w.text(): w for w in block.findChildren(QLabel)}
    for text, field in (("Combatant:", block.combo),
                        ("Optimize for LVL:", block.level)):
        caption = captions.get(text)
        if caption is None:
            out.append(f"no {text!r} caption in the run bar.")
            continue
        above, below = box(caption), box(field)
        if below.top() < above.bottom() or below.left() != above.left():
            out.append(f"{text!r} spans {above.getCoords()} and its field "
                       f"{below.getCoords()}: the field is not under it, "
                       f"from its left edge.")
    start, combo = box(tab.parts.buttons.start), box(block.combo)
    if abs(start.center().y() - combo.center().y()) > 2:
        out.append(f"Start is centred at y {start.center().y()}, the "
                   f"combatant picker at {combo.center().y()}: not on the "
                   f"fields' row.")
    return out


def _drag_from(listing, row):
    """Press on the name at `row` and move the mouse past the drag
    distance, through the window system as a real mouse would, then
    release. Returns the names the list's `startDrag` carried, None if
    no drag started."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from ui_qt import optimizer_panels
    carried = []
    real = optimizer_panels.FlowList.startDrag

    def record(self, _actions):
        carried.append([i.data() for i in self.selectedIndexes()])

    view = listing.viewport()
    window = listing.window()
    handle = window.windowHandle()
    start = listing.visualItemRect(listing.item(row)).center()
    far = QPoint(QApplication.startDragDistance() + 5, 0)
    at = lambda p: view.mapTo(window, p)  # noqa: E731
    optimizer_panels.FlowList.startDrag = record
    try:
        QTest.mousePress(handle, Qt.LeftButton, Qt.NoModifier, at(start))
        QTest.mouseMove(handle, at(start + far))
        QTest.mouseMove(handle, at(start + far * 2))
        QTest.mouseRelease(handle, Qt.LeftButton, Qt.NoModifier,
                           at(start + far * 2))
        pump()
    finally:
        optimizer_panels.FlowList.startDrag = real
    return carried[0] if carried else None


def _order_mode_ranks_the_roster(tab):
    """Order Mode: alphabetical with nothing arranged; no name marked
    with none selected; All and None give way to Reset Sort Order; a
    move is saved; Reset asks only where an arranged order would be
    lost; the names before the selected one are kept from its search,
    struck through, the selected one bold; off again, the ticks and the
    buttons come back."""
    from PySide6.QtCore import QModelIndex, Qt
    settings = tab.opt_settings
    panel = tab.parts.exclude
    listing = panel.list
    out = []
    roster = tab.roster()
    if len(roster) < 4:
        return [f"only {len(roster)} combatants to order."]
    saved = (settings.get_exclude_order_mode(), settings.get_exclude_order(),
             tab.current)
    rid = lambda name: str(tab.res_id_of(name))  # noqa: E731

    def fonts():
        return {listing.item(i).text(): listing.item(i).font()
                for i in range(listing.count())}

    try:
        # From the box unticked, whatever the settings copy held.
        panel.order_box.setChecked(False)
        tab.set_order_mode(False)
        settings.set_excluded_gear_chars([rid(roster[1]), rid(roster[-1])])
        settings.set_exclude_order([])
        tab.current, tab.res_id = "", None
        panel.order_box.setChecked(True)
        pump()
        if listing.texts() != sorted(roster):
            out.append(f"Order Mode, nothing arranged, starts "
                       f"{listing.texts()[:4]}, not alphabetical.")
        marked = [n for n, f in fonts().items()
                  if f.strikeOut() or f.bold()]
        if marked:
            out.append(f"with none selected Order Mode marks {marked[:3]}.")
        if (panel.all_button.isVisible() or panel.none_button.isVisible()
                or not panel.reset_button.isVisible()):
            out.append("Order Mode leaves All and None up or Reset Sort "
                       "Order hidden.")
        checkable = [listing.item(i).text() for i in range(listing.count())
                     if listing.item(i).data(Qt.CheckStateRole) is not None]
        if checkable:
            out.append(f"Order Mode leaves {checkable[:3]} with a tick box.")

        dragged = _drag_from(listing, 1)
        if dragged != [listing.item(1).text()]:
            out.append(f"in Order Mode a press on {listing.item(1).text()} "
                       f"and a move drag {dragged}: no drag starts unless "
                       f"the press selects the name.")
        if listing.selectedIndexes():
            out.append("after a drag the name stays selected, drawn lit.")

        # A drop, as the list makes one: its model moves the row. The
        # offscreen platform ends every drag at once, so the drop
        # itself is not driven.
        last = listing.texts()[-1]
        listing.model().moveRow(QModelIndex(), listing.count() - 1,
                                QModelIndex(), 0)
        pump()
        if listing.texts()[0] != last or \
                settings.get_exclude_order()[:1] != [rid(last)]:
            out.append(f"{last}, dropped at the front, stands at "
                       f"{listing.texts().index(last)} and is saved "
                       f"{settings.get_exclude_order()[:2]}.")

        asked = []
        real = tab.ask
        try:
            arranged = listing.texts()
            tab.ask = lambda *a: asked.append(a) or False
            tab.reset_order()
            refused = listing.texts()
            tab.ask = lambda *a: asked.append(a) or True
            tab.reset_order()
            accepted = (listing.texts(), settings.get_exclude_order())
            tab.reset_order()
        finally:
            tab.ask = real
        if (len(asked) != 2 or refused != arranged
                or accepted != (sorted(roster), [])):
            out.append(f"Reset Sort Order asked {len(asked)} time(s) over "
                       f"a refusal, an acceptance and a sorted order; "
                       f"refused it left {refused[:3]}, accepted "
                       f"{accepted[0][:3]} saved {accepted[1][:3]}.")

        order = listing.texts()
        wearing = [n for n in order if n in tab.optimizer.characters]
        at = order.index(wearing[2]) if len(wearing) > 2 else 2
        pick = order[at]
        tab.select(pick)
        pump()
        got = sorted(tab.run_settings()["excluded_heroes"])
        expected = sorted(n for n in order[:at]
                          if n in tab.optimizer.characters)
        if got != expected:
            out.append(f"with {pick} at {at} the search excludes {got}, "
                       f"not those before it ({expected}).")
        marks = fonts()
        around = [marks[n] for n in order[at - 1:at + 2]]
        if not (around[0].strikeOut() and around[1].bold()
                and not around[1].strikeOut() and not around[2].bold()
                and not around[2].strikeOut()):
            out.append(f"around {pick} the names are drawn struck "
                       f"{[f.strikeOut() for f in around]} and bold "
                       f"{[f.bold() for f in around]}: the one before "
                       f"struck, the selected one bold, the next plain.")

        panel.order_box.setChecked(False)
        pump()
        boxed = [listing.item(i).data(Qt.CheckStateRole) is not None
                 for i in range(listing.count())]
        if (not all(boxed) or not panel.all_button.isVisible()
                or panel.reset_button.isVisible()):
            out.append("off again, Order Mode leaves names without tick "
                       "boxes, All and None hidden or Reset up.")
    finally:
        settings.set_exclude_order_mode(saved[0])
        settings.set_exclude_order(saved[1])
        panel.show_ordering(saved[0])
        tab.select(saved[2])
    return out


def _exclude_click_saves(tab):
    """A click on a name ticks it and saves the exclusion; All and None
    tick every name; a combatant with no name in the list keeps its
    saved exclusion."""
    from PySide6.QtCore import Qt
    settings = tab.opt_settings
    listing = tab.parts.exclude.list
    out = []
    hidden = "424242"
    settings.set_excluded_gear_chars([hidden])
    tab.set_order_mode(False)
    item = next(listing.item(i) for i in range(listing.count())
                if listing.item(i).text() != tab.current)
    listing.itemClicked.emit(item)
    rid = str(tab.res_id_of(item.text()))
    if rid not in settings.get_excluded_gear_chars() \
            or item.checkState() != Qt.Checked:
        out.append(f"a click on {item.text()} did not tick and save it: "
                   f"{settings.get_excluded_gear_chars()}.")
    tab.parts.exclude.none_button.click()
    if settings.get_excluded_gear_chars() != [hidden]:
        out.append(f"None left {settings.get_excluded_gear_chars()}: "
                   f"every shown name unticked, the unshown exclusion "
                   f"kept.")
    tab.parts.exclude.all_button.click()
    shown = {str(tab.res_id_of(listing.item(i).text()))
             for i in range(listing.count())}
    if set(settings.get_excluded_gear_chars()) != shown | {hidden}:
        out.append("All did not tick every name.")
    return out


def _flex_slots_rise_to_what_the_sets_need(tab):
    """One 2-piece set under Max Flex 2 locks at most two slots: a Start
    raises Max Flex to 4, saves it, shows it and says so. Enough flex
    already, nothing moves."""
    from game_data import SETS
    from views import optimizer as view
    p = tab.parts
    two = next(sid for sid, s in SETS.items() if s["pieces"] == 2)
    for sid, box in p.sets.boxes.items():
        box.setChecked(sid == two)
    p.sets.flex.setValue(2)
    told = len(tab.told)
    out = []
    if not _run(tab):
        return ["a run with one 2-piece set did not finish."]
    said = [t for t, _text in tab.told[told:]]
    if (p.sets.flex.value(), tab.run_settings()["max_flex_slots"]) \
            != (4, 4) or view.FLEX_BUMPED_TITLE not in said:
        out.append(f"one 2-piece set under Max Flex 2: Start left Max "
                   f"Flex showing {p.sets.flex.value()}, saved "
                   f"{tab.run_settings()['max_flex_slots']}, and said "
                   f"{said}. It should raise both to 4 and say so, or no "
                   f"build can meet the sets.")
    if tab._bump_flex() is not None:
        out.append("with Max Flex already enough, Start bumps it again.")
    return out


def _own_fragments_read_green(tab):
    """In Selected Build a fragment the selected combatant wears reads
    green, every other its rarity's colour."""
    import copy

    from game_data import RARITY_COLORS
    from ui_qt.widgets import colour
    frags = [copy.copy(f) for f in tab.optimizer.fragments[:6]]
    mine = tab.current
    for index, frag in enumerate(frags):
        frag.equipped_to = mine if index < 3 else "Someone Else"
    tab.fill_detail(frags)
    table = tab.parts.detail.table
    out = []
    green = colour("green").name()
    for row in range(table.model_.rowCount()):
        owner = table.row_values(row)[-1]
        shown = table.model_.item(row, 0).foreground().color().name()
        frag = next(f for f in frags if f.slot_name == table.row_values(
            row)[0])
        want = green if owner == mine else \
            colour(RARITY_COLORS[frag.rarity_num]).name()
        if shown != want:
            out.append(f"a Selected Build row owned by {owner!r} with "
                       f"{mine!r} selected reads {shown}, not {want}.")
            break
    return out


def _conditional_rows_swap(tab):
    """A Stats Comparison row a conditional set moves swaps between its
    values without and with the effect, marked while the effect is in;
    every other row holds still; with nothing to swap no timer runs."""
    from views.optimizer import COND_MARK
    plain = {"ATK": 1000, "CRate": 20.0, "CDmg": 150.0}
    cond = dict(plain, CDmg=162.0)
    table = tab.parts.stats.table
    out = []
    tab.fill_stats(plain, plain, cond, cond)
    rows = {table.row_values(r)[0]: r for r in range(table.model_.rowCount())}
    swapping = sorted(table.row_values(r)[0] for r in tab.cond_rows)
    if swapping != ["CDMG%"] or not tab.swap.isActive():
        out.append(f"with only CDMG% moved, rows {swapping} swap and the "
                   f"timer is {'' if tab.swap.isActive() else 'not '}"
                   f"running.")
        return out
    tab._swap_step()
    crit, atk = (table.row_values(rows[k]) for k in ("CDMG%", "ATK"))
    if crit[0] != "CDMG%" + COND_MARK or crit[1] != "162.0" \
            or atk[0] != "ATK":
        out.append(f"one swap shows {crit} and {atk}.")
    tab._swap_step()
    if table.row_values(rows["CDMG%"])[0] != "CDMG%":
        out.append("a second swap leaves CDMG% marked.")
    tab.hide()
    if tab.swap.isActive():
        out.append("the swap runs on with the tab hidden.")
    tab.show()
    pump()
    if not tab.swap.isActive():
        out.append("shown again, the swap does not restart.")
    tab.fill_stats(plain, None, plain, None)
    if tab.cond_rows or tab.swap.isActive():
        out.append("with nothing conditional the swap keeps rows or a "
                   "timer.")
    return out


def _the_breakdown_fits_and_closes(tab):
    """The stat contributions popup shows the selected build's
    breakdown whole, in a fixed-pitch face, every line inside the
    window; Escape closes it. With no row selected it says so instead.
    """
    import shiboken6
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFontMetrics
    from PySide6.QtTest import QTest
    out = []
    table = tab.parts.results.table
    table.clearSelection()
    told = len(tab.told)
    if tab.show_breakdown(True) is not None or len(tab.told) != told + 1:
        out.append("with no result selected the breakdown opened anyway, "
                   "or said nothing.")
    table.selectRow(0)
    popup = tab.show_breakdown(True)
    if popup is None:
        return out + [f"no breakdown for the selected build: "
                      f"{tab.told[-1:]}"]
    popup.show()
    pump()
    text = popup.text.toPlainText()
    metrics = QFontMetrics(popup.text.font())
    widest = max(metrics.horizontalAdvance(line) for line in text.split("\n"))
    room = popup.text.viewport().width()
    if widest > room or popup.text.horizontalScrollBar().maximum() > 0:
        out.append(f"the breakdown's widest line is {widest}px in a "
                   f"{room}px field: it is clipped or scrolls.")
    if popup.text.verticalScrollBar().maximum() > 0:
        out.append(f"the breakdown's {text.count(chr(10)) + 1} lines "
                   f"scroll in a {popup.text.viewport().height()}px field: "
                   f"the window is not as tall as its text.")
    if not popup.text.font().fixedPitch() and \
            metrics.horizontalAdvance("i") != metrics.horizontalAdvance("W"):
        out.append("the breakdown is in a proportional face: its columns "
                   "no longer line up.")
    QTest.keyClick(popup, Qt.Key_Escape)
    pump()
    if shiboken6.isValid(popup) and popup.isVisible():
        out.append("Escape does not close the breakdown popup.")
    # Again, over the one closed: the tab keeps its popups' wrappers.
    table.selectRow(1)
    again = tab.show_breakdown(True)
    if again is not None:
        again.close()
    return out


# ------------------------------------------------------------ the child

def _exclude_list_closes_quietly():
    """The names' list taken apart raises nothing: an error there goes
    into the user's error log at every close."""
    import sys

    import shiboken6
    from ui_qt.optimizer_panels import FlowList
    raised, held = [], sys.excepthook
    sys.excepthook = lambda *said: raised.append(said[1])
    try:
        listing = FlowList()
        listing.addItems(["Ama", "Bel"])
        shiboken6.delete(listing)
    finally:
        sys.excepthook = held
    return [f"closing the Exclude list raised {error}" for error in raised]


def _check(work):
    core, tab, snap = _build(work)
    out = [f"_exclude_list_closes_quietly: {c}"
           for c in _exclude_list_closes_quietly()]
    for name, step in (
            ("_fields_under_captions", _fields_under_captions),
            ("_every_field_reaches_the_run", _every_field_reaches_the_run),
            ("_percent_fields_are_clamped", _percent_fields_are_clamped),
            ("_level_stepper_offers_auto", _level_stepper_offers_auto),
            ("_p7_fill_says_auto_where_priced",
             _p7_fill_says_auto_where_priced),
            ("_optimizer_lists_missing_when_shown",
             _optimizer_lists_missing_when_shown),
            ("_conditional_rows_swap", _conditional_rows_swap)):
        out.extend(f"{name}: {c}" for c in step(tab))
    # A fresh tab for the run: the steps above saved odd values.
    from checks import _parity_fixture as fixture
    tab.select(fixture.COMBATANT_NAME)
    out.extend(f"_a_run_fills_the_results: {c}"
               for c in _a_run_fills_the_results(tab))
    out.extend(f"_a_reload_keeps_the_selected_row: {c}"
               for c in _a_reload_keeps_the_selected_row(tab, core, snap))
    out.extend(f"_the_breakdown_fits_and_closes: {c}"
               for c in _the_breakdown_fits_and_closes(tab))
    out.extend(f"_own_fragments_read_green: {c}"
               for c in _own_fragments_read_green(tab))
    out.extend(f"_flex_slots_rise_to_what_the_sets_need: {c}"
               for c in _flex_slots_rise_to_what_the_sets_need(tab))
    _with_roster(tab)
    for name, step in (
            ("_exclude_keeps_a_row_when_empty",
             _exclude_keeps_a_row_when_empty),
            ("_exclude_names_meet_the_panel_edge",
             _exclude_names_meet_the_panel_edge),
            ("_exclude_click_saves", _exclude_click_saves),
            ("_order_mode_ranks_the_roster", _order_mode_ranks_the_roster)):
        out.extend(f"{name}: {c}" for c in step(tab))
    tab.close()
    out.extend(f"_exclude_rows_fit_from_the_first_paint: {c}"
               for c in _exclude_rows_fit_from_the_first_paint(work))
    return out


def run():
    require_qt()
    add_source_to_path()
    return in_qt("checks.check_qt_optimizer:_check",
                 args=(tempfile.mkdtemp(prefix="qt_optimizer_"),))


# Faults in methods that call zero-argument `super()`, which a text
# fault cannot recompile: each wraps the method instead.

def _level_without_auto():
    from ui_qt import widgets
    made = widgets.LevelSpin.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.setRange(self.levels[0], self.levels[-1])

    widgets.LevelSpin.__init__ = init


def _level_wraps():
    from ui_qt import widgets
    made = widgets.LevelSpin.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.setWrapping(True)

    widgets.LevelSpin.__init__ = init


def _drop_not_saved():
    from ui_qt import optimizer_panels
    made = optimizer_panels.FlowList.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.model().rowsMoved.disconnect(self._moved)

    optimizer_panels.FlowList.__init__ = init


def _fitted_once_shown():
    """The Exclude list as it was: no height for a width, fitted by a
    timer after the first paint."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QSizePolicy

    from ui_qt import optimizer_panels
    flow = optimizer_panels.FlowList
    made = flow.__init__
    laid = flow.heightForWidth

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.fit = QTimer(self)
        self.fit.setSingleShot(True)
        self.fit.timeout.connect(
            lambda: self.setFixedHeight(laid(self, self.width())))
        self.model().rowsInserted.connect(lambda *_a: self.fit.start(0))

    def resized(self, event):
        optimizer_panels.QListWidget.resizeEvent(self, event)
        self.fit.start(0)

    flow.__init__ = init
    flow.resizeEvent = resized


def _names_not_inset():
    from ui_qt import optimizer_panels
    optimizer_panels.FlowList._inset = lambda self: None


def _list_refitted_by_a_lambda():
    from ui_qt import optimizer_panels
    made = optimizer_panels.FlowList.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.model().modelReset.connect(lambda: self.updateGeometry())

    optimizer_panels.FlowList.__init__ = init


def _level_beside_its_caption():
    from PySide6.QtCore import Qt

    from ui_qt import optimizer_panels
    made = optimizer_panels.CombatantBlock.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.fields.removeWidget(self.level)
        self.fields.addWidget(self.level, 0, 2, Qt.AlignLeft)

    optimizer_panels.CombatantBlock.__init__ = init


def _selection_left_lit():
    from PySide6.QtWidgets import QListWidget

    from ui_qt import optimizer_panels
    optimizer_panels.FlowList.mouseReleaseEvent = (
        QListWidget.mouseReleaseEvent)


def _own_fragments_plain():
    from ui_qt import optimizer_panels
    from views.optimizer import OWN_FRAGMENT_TAG
    made = optimizer_panels.DetailPanel.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.table.tags[OWN_FRAGMENT_TAG] = "fg"

    optimizer_panels.DetailPanel.__init__ = init


def _swap_runs_hidden():
    from PySide6.QtWidgets import QWidget
    from ui_qt import optimizer_tab
    optimizer_tab.OptimizerTab.hideEvent = \
        lambda self, event: QWidget.hideEvent(self, event)


FAULTS = [
    ("the Exclude list refitted once it is gone",
     _list_refitted_by_a_lambda, None, None,
     "closing the Exclude list raised"),
    ("an Important Settings edit not saved",
     "ui_qt.optimizer_tab:OptimizerTab._wire",
     "p.important.edited.connect(lambda k, v: self._save(k, int(v)))",
     "p.important.edited.connect(lambda k, v: None)",
     "through its widget reaches the run"),
    ("Max Flex not loaded from the settings",
     "ui_qt.optimizer_panels:SetsPanel.load",
     'self.flex.setValue(int(settings.get("max_flex_slots", 6)))',
     "self.flex.setValue(6)",
     "the panels do not load what they saved"),
    ("Start left disabled after a run",
     "ui_qt.optimizer_tab:OptimizerTab._done",
     "        self.parts.buttons.start.setEnabled(True)\n",
     "",
     "Start stays disabled"),
    ("a superseded run's answer taken",
     "ui_qt.optimizer_tab:OptimizerTab._done",
     "        if run_id != self.run_id:\n            return\n",
     "",
     "a `done` from a superseded run"),
    ("the run started with other settings than shown",
     "ui_qt.optimizer_tab:OptimizerTab.run",
     "                    name, settings,\n",
     "                    name, dict(settings, extra_pct=0,\n"
     "                               have_at_least={}),\n",
     "differ from optimize()"),
    ("a reload loses the selected row",
     "ui_qt.optimizer_tab:OptimizerTab.refresh_after_load",
     "self.display_results(keep=kept)",
     "self.display_results()",
     "after a reload the selected row is"),
    ("a reload keeps the old fragments",
     "ui_qt.optimizer_tab:OptimizerTab.refresh_after_load",
     "view.remap_results(self.results, fragments)",
     "self.results",
     "are the old objects"),
    ("a whole-number field's range widened",
     "ui_qt.widgets:spin",
     "made.setRange(lo, hi)",
     "made.setRange(lo - 100, hi * 10)",
     "typing '500' into Max Flex"),
    ("the level stepper without Auto", _level_without_auto, None, None,
     "the level stepper's stops read"),
    ("the level stepper wraps", _level_wraps, None, None,
     "stepping below Auto wrapped"),
    ("a level typed below 60 snaps to 60",
     "views.optimizer:snap_level",
     "    if level < int(LEVEL_CHOICES[1]):\n        return LEVEL_AUTO\n",
     "    if level < int(LEVEL_CHOICES[1]):\n"
     "        return LEVEL_CHOICES[1]\n",
     "typing '55' into the level stepper"),
    ("the level sync writes over Auto",
     "views.optimizer:sync_optimize_level",
     'if not isinstance(entry, dict) or entry.get("optimize_for_level") '
     "is None:",
     "if not isinstance(entry, dict):",
     "the level sync wrote a level over an entry on Auto"),
    ("the fill buttons never struck through",
     "ui_qt.optimizer_panels:HavePanel.set_p7",
     "button.setFont(struck(self._plain_font) if priced\n"
     "                           else self._plain_font)",
     "button.setFont(self._plain_font)",
     "the caption reads"),
    ("Show missing characters ignored",
     "ui_qt.optimizer_tab:OptimizerTab.refresh_hero_list",
     "missing = bool(sm.get(HERO_SHOW_MISSING_KEY, False)) if sm else False",
     "missing = False",
     "not obtained, is listed"),
    ("a combatant not obtained filed under no res_id",
     "ui_qt.optimizer_tab:OptimizerTab._load_settings",
     "self.res_id = self.res_id_of(name)",
     "self.res_id = getattr(self.optimizer.character_info.get(name), "
     "'res_id', None)",
     "not obtained, is filed under"),
    ("the swap paints the plain values every step",
     "ui_qt.optimizer_tab:OptimizerTab._swap_paint",
     "values, tags = phases[self.cond_phase]",
     "values, tags = phases[0]",
     "one swap shows"),
    ("the swap runs on while the tab is hidden", _swap_runs_hidden,
     None, None, "the swap runs on with the tab hidden"),
    ("an empty Exclude list closes up",
     "ui_qt.optimizer_panels:FlowList.heightForWidth",
     "bottom = self.fontMetrics().height() + 2 * gap + 4 + gap",
     "bottom = 0",
     "with nobody captured the Exclude list is"),
    ("the Exclude list fitted only once shown", _fitted_once_shown,
     None, None, "the panel shows the wrong height for a frame"),
    ("the Exclude rows packed without the gap between names",
     "ui_qt.optimizer_panels:FlowList.heightForWidth",
     "            x += gap + step\n", "            x += step\n",
     "where Qt lays its"),
    ("the Exclude names left where the view puts them", _names_not_inset,
     None, None, "from the list's left edge"),
    ("a toggle drops the unshown exclusions",
     "views.optimizer:excluded_after_toggle",
     "return [rid for rid in saved if rid not in shown] + ticked",
     "return ticked",
     "None left"),
    ("Order Mode marks names with none selected",
     "views.optimizer:order_marks",
     "    cut = (order.index(current) if current in order\n"
     "           else len(order) if current else 0)\n",
     "    cut = order.index(current) if current in order else len(order)\n",
     "with none selected Order Mode marks"),
    ("a dropped name's order not saved", _drop_not_saved, None, None,
     "dropped at the front"),
    ("Order Mode's names not selectable",
     "ui_qt.optimizer_panels:ExcludePanel.show_names",
     "flags |= Qt.ItemIsDragEnabled | Qt.ItemIsSelectable",
     "flags |= Qt.ItemIsDragEnabled",
     "no drag starts unless"),
    ("Order Mode's list selecting nothing",
     "ui_qt.optimizer_panels:FlowList.set_ordering",
     "QAbstractItemView.SingleSelection if on",
     "QAbstractItemView.NoSelection if on",
     "no drag starts unless"),
    ("a dragged name left selected", _selection_left_lit, None, None,
     "stays selected"),
    ("the level stepper beside its caption", _level_beside_its_caption,
     None, None, "the field is not under it"),
    ("Start and Stop above the fields' row",
     "ui_qt.optimizer_panels:CombatantBlock.beside_fields",
     "self.fields.addWidget(widget, 1, 2,",
     "self.fields.addWidget(widget, 0, 2,",
     "not on the fields' row"),
    ("Reset Sort Order asks over a sorted order",
     "ui_qt.optimizer_tab:OptimizerTab.reset_order",
     "if names != sorted(names) and not self.ask(",
     "if not self.ask(",
     "Reset Sort Order asked"),
    ("Max Flex left under what the sets need",
     "ui_qt.optimizer_tab:OptimizerTab._bump_flex",
     "        if floor is None:\n            return None\n",
     "        return None\n",
     "Start left Max Flex showing"),
    ("own fragments drawn in the plain colour", _own_fragments_plain,
     None, None, "with 'Diana' selected reads"),
    ("the breakdown's field keeps its scroll bars",
     "ui_qt.optimizer_tab:TextPopup._fit",
     "            self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)\n"
     "            self.text.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)\n",
     "            pass\n",
     "the breakdown's"),
]
