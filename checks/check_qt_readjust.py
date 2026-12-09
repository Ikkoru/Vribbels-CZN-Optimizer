"""The Qt Substat Readjustment tab, built in a window over a copy of the
settings and the newest snapshot, at the default size, offscreen, at
every UI scale.

The Tk tab has no assertions of its own in `check_tabs_build`; the
model and the work are `check_readjust`'s. What this one holds is the
tab's: the list draws what the work has read, sorted and narrowed
without working anything out again; Details follows the pick; a
weight goes to every combatant picked; one combatant greys the
Weights out and hides For; the verdict keeps its version's colour;
the lists share their height `UPPER_SHARE` to the rest; and nothing
is drawn while the tab is hidden.

**No worker starts.** The check's window leaves the work off, and the
readings are worked out here, in the check's own process, under the
Gear Score for one combatant and a handful of fragments, then laid in
the work's statuses as a finished job would leave them.
"""

import tempfile

from ._harness import add_source_to_path, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "the Qt Substat Readjustment tab"

SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)

# How many fragments the check reads: enough to sort and filter.
SAMPLE = 16

_SAID = []


def _say(text):
    _SAID.append(text)


def _build(work_dir):
    import shutil
    from pathlib import Path

    from app_core import AppCore
    from ui_qt.main_window import MainWindow
    from views import shell

    from ._harness import newest_snapshot

    data, defaults = scratch_data(work_dir)
    core = AppCore(data, defaults)
    newest = newest_snapshot()
    if newest is None:
        return None, None
    copy = Path(work_dir) / Path(newest).name
    shutil.copyfile(newest, copy)
    core.load(str(copy))
    window = MainWindow(core, quiet=True)
    window.rescore()
    window.show()
    window.resize(shell.WINDOW_W, shell.WINDOW_H)
    window.tabs.setCurrentWidget(window.slots["readjust"].holder)
    pump()
    return window, window.tab("readjust")


def _lay_readings(tab):
    """One combatant's Gear Score readings for `SAMPLE` fragments, laid
    in the work as a finished job would leave them; the work's own
    planning held off, so a refresh keeps them."""
    import readjust as rj
    from optimizer.run_settings import weights_for
    from readjust_work import Status

    work = tab.work
    core = tab.core
    name = next((n for n in work.names() if weights_for(
        core.character_preset_manager, core.preset_manager, n)), None)
    if name is None:
        return None
    valuer = rj.GearValuer(weights_for(core.character_preset_manager,
                                       core.preset_manager, name))
    fragments = tab._readjustable()[:SAMPLE]
    status = Status(len(fragments))
    for fragment in fragments:
        got = rj.read_gear(fragment, valuer, name)
        status.readings[fragment.id] = (got.now, got.plain, got.exclude)
    status.done = len(fragments)
    work.plan = list
    work.statuses = {name: status}
    work.later = []
    return name, fragments


def _one(tab, name):
    from views.readjust import MODES
    tab.mode_box.setCurrentText(MODES[0][0])
    tab._kept_combatant = name
    tab.combatant_box.setCurrentText(name)
    tab._changed()
    pump()


def _weighted(tab):
    from views.readjust import MODES
    tab.mode_box.setCurrentText(MODES[1][0])
    tab._changed()
    pump()


def _keys(tab):
    return list(tab.model.keys)


# ------------------------------------------------------------ the checks

def _list_draws_and_sorts(window, tab, name, fragments):
    """Every fragment read draws a row, best per Quartz first; the
    heading turns the order round."""
    out = []
    keys = _keys(tab)
    if sorted(keys) != sorted(str(f.id) for f in fragments):
        out.append(f"the list draws {len(keys)} rows for {len(fragments)} "
                   f"fragments read: {keys[:3]}")
        return out
    per = [tab._by_key[k].best.per_quartz for k in keys]
    if per != sorted(per, reverse=True):
        out.append(f"the list is not best per Quartz first: {per[:5]}")
    tab._sort_by("per")
    pump()
    again = [tab._by_key[k].best.per_quartz for k in _keys(tab)]
    if again != sorted(again):
        out.append("a click on Per Quartz did not turn the order round")
    tab._sort_by("per")
    pump()
    return out


def _filters_narrow(window, tab, name, fragments):
    """A slot unticked takes its fragments out of the list; All puts
    them back. Nothing is worked out again."""
    out = []
    slot = fragments[0].slot_num
    tab.slot_boxes[slot].setChecked(False)
    pump()
    left = [tab._by_key[k].fragment.slot_num for k in _keys(tab)]
    if slot in left:
        out.append(f"slot {slot} unticked, the list still draws its "
                   f"fragments")
    tab._all(tab.slot_boxes, True)
    pump()
    if len(_keys(tab)) != len(fragments):
        out.append(f"All drew {len(_keys(tab))} rows, not "
                   f"{len(fragments)}")
    return out


def _details_follow_the_pick(window, tab, name, fragments):
    """Picking a row reads its readjustment for every combatant with a
    preset, and the line names its slot; the pick outlives a sort."""
    from game_data import EQUIPMENT_SLOTS
    out = []
    key = _keys(tab)[1]
    tab.list.select_key(key)
    pump()
    fragment = tab._by_key[key].fragment
    slot = EQUIPMENT_SLOTS[fragment.slot_num].split()[0]
    if tab.detail_parts[0].text() != slot:
        out.append(f"Details names {tab.detail_parts[0].text()!r} for an "
                   f"MF in slot {slot!r}")
    if not tab.detail_model.keys:
        out.append("Details lists no combatant for the picked MF")
    tab._sort_by("set")
    pump()
    if tab.list.selected_key() != key:
        out.append("a sort lost the pick")
    tab._sort = ("per", True)
    tab._draw(tab._shown)
    pump()
    return out


def _one_combatant_greys_the_weights(window, tab, name, fragments):
    """One combatant: the Weights can be neither picked nor set, and
    For is hidden; several: both back."""
    from views.readjust import WEIGHTED_ONLY
    out = []
    from ui_qt.readjust_tab import IDS
    hidden = [IDS[i] for i in range(len(IDS)) if tab.list.isColumnHidden(i)]
    if hidden != list(WEIGHTED_ONLY):
        out.append(f"with one combatant the list hides {hidden}, not "
                   f"{list(WEIGHTED_ONLY)}")
    if tab.weight_spin.isEnabled():
        out.append("with one combatant Set weight is still on")
    _weighted(tab)
    if any(tab.list.isColumnHidden(i) for i in range(len(IDS))):
        out.append("with several weighted, a column is still hidden")
    if not tab.weight_spin.isEnabled():
        out.append("with several weighted, Set weight is off")
    _one(tab, name)
    return out


def _weight_goes_to_every_pick(window, tab, name, fragments):
    """Two combatants picked, one weight: both take it."""
    from PySide6.QtCore import QItemSelectionModel
    from readjust_work import WEIGHTS_KEY
    out = []
    _weighted(tab)
    model = tab.weights_model
    picks = model.keys[:2]
    selection = tab.weight_list.selectionModel()
    selection.clearSelection()
    for key in picks:
        selection.select(model.index(model.row_of(key), 0),
                         QItemSelectionModel.Select
                         | QItemSelectionModel.Rows)
    pump()
    before = dict(tab.core.settings_manager.get(WEIGHTS_KEY) or {})
    want = 3 if before.get(picks[0]) != 3 else 4
    tab.weight_spin.setValue(want)
    pump()
    after = tab.core.settings_manager.get(WEIGHTS_KEY) or {}
    got = {k: after.get(k) for k in picks}
    if got != dict.fromkeys(picks, want):
        out.append(f"Set weight {want} with {picks} picked left {got}")
    tab.core.settings_manager.set(WEIGHTS_KEY, before)
    _one(tab, name)
    return out


def _verdict_keeps_its_colour(window, tab, name, fragments):
    from views.palette import COLORS
    from views.readjust import VERDICT_COLOURS
    out = []
    for version, tone in VERDICT_COLOURS.items():
        tab._show_verdict(f"Keep {version}: +1.00% for {name}")
        got = tab.deal_parts[1].palette().windowText().color().name()
        if got.lower() != COLORS[tone].lower():
            out.append(f"Keep {version} is drawn {got}, not {tone}")
    tab._show_verdict("No readjustment")
    return out


def _lists_share_their_height(window, tab, name, fragments):
    """The Memory Fragments list takes `UPPER_SHARE` of the height it
    shares with the lists under it, to a pixel."""
    from ui_qt.readjust_tab import UPPER_SHARE
    upper = tab.list.height()
    lower = tab.detail_list.height()
    if tab.deal_list.height() != lower:
        return [f"Details is {lower}px tall, Before / After "
                f"{tab.deal_list.height()}px: the two share a row"]
    want = round((upper + lower) * UPPER_SHARE)
    if abs(upper - want) > 2:
        return [f"the Memory Fragments list is {upper}px of the "
                f"{upper + lower}px the lists share, not {want}px "
                f"({UPPER_SHARE:.0%})"]
    return []


def _nothing_drawn_while_hidden(window, tab, name, fragments):
    """A redraw while another tab shows draws nothing; showing the tab
    catches it up."""
    out = []
    window.tabs.setCurrentWidget(window.slots["optimizer"].holder)
    pump()
    slot = fragments[0].slot_num
    box = tab.slot_boxes[slot]
    box.blockSignals(True)
    box.setChecked(False)
    box.blockSignals(False)
    before = _keys(tab)
    tab._show_work()
    if _keys(tab) != before:
        out.append("the list redrew while another tab was showing")
    window.tabs.setCurrentWidget(window.slots["readjust"].holder)
    pump()
    shown = [tab._by_key[k].fragment.slot_num for k in _keys(tab)]
    if slot in shown:
        out.append("shown again, the tab did not catch up on what changed "
                   "while it was hidden")
    tab._all(tab.slot_boxes, True)
    pump()
    return out


STEPS = (_list_draws_and_sorts, _filters_narrow, _details_follow_the_pick,
         _one_combatant_greys_the_weights, _weight_goes_to_every_pick,
         _verdict_keeps_its_colour, _lists_share_their_height,
         _nothing_drawn_while_hidden)


def _check(work_dir):
    window, tab = _build(work_dir)
    if window is None:
        return {"failures": [], "notes": ["no snapshot: nothing to read"]}
    laid = _lay_readings(tab)
    if laid is None:
        window.close()
        return {"failures": [], "notes": ["no combatant has a preset"]}
    name, fragments = laid
    _one(tab, name)
    out = []
    for step in STEPS:
        out.extend(f"{step.__name__}: {c}"
                   for c in step(window, tab, name, fragments))
    window.close()
    return {"failures": out, "notes": list(_SAID)}


def run():
    require_qt()
    add_source_to_path()
    out, said = [], []
    for scale in SCALES:
        got = in_qt("checks.check_qt_readjust:_check", scale=scale,
                    args=(tempfile.mkdtemp(prefix="qt_readjust_"),))
        out.extend(f"at {scale:g}x: {c}" for c in got["failures"])
        said.extend(n for n in got["notes"] if n not in said)
    for text in said:
        note(text)
    return out


FAULTS = [
    ("the split the other way round",
     "ui_qt.readjust_tab:SplitColumn.split",
     "        top = round(lists * UPPER_SHARE)\n",
     "        top = round(lists * (1 - UPPER_SHARE))\n",
     "lists share"),
    ("a redraw while hidden",
     "ui_qt.readjust_tab:ReadjustTab._show_work",
     "        if not self.isVisible():\n",
     "        if False:\n",
     "another tab was showing"),
    ("the Slots filter ignored",
     "ui_qt.readjust_tab:ReadjustTab._passing",
     "            lambda slot: (self.slot_boxes[slot].isChecked()\n",
     "            lambda slot: (True\n",
     "still draws"),
    ("a weight for the first pick alone",
     "ui_qt.readjust_tab:ReadjustTab._on_weight",
     "        for name in picked:\n",
     "        for name in picked[:1]:\n",
     "Set weight"),
    ("For shown with one combatant",
     "ui_qt.readjust_tab:ReadjustTab._show_mode",
     "                                      not weighted and key in WEIGHTED_ONLY)\n",
     "                                      False)\n",
     "hides"),
    ("the kept version uncoloured",
     "ui_qt.readjust_tab:ReadjustTab._show_verdict",
     "        tones = (\"accent\", VERDICT_COLOURS.get(parts[1]) or \"accent\",\n",
     "        tones = (\"accent\", \"accent\",\n",
     "is drawn"),
    ("Details deaf to the pick",
     "ui_qt.readjust_tab:ReadjustTab._build",
     "        self.list.picked.connect(lambda _key: self._show_details())\n",
     "        pass\n",
     "Details names"),
    ("a sort that loses the pick",
     "ui_qt.readjust_tab:ReadjustTab._draw",
     "        self.model.sync(synced)\n",
     "        self.model.sync([])\n        self.model.sync(synced)\n",
     "lost the pick"),
]
