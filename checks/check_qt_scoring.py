"""The Qt Gear Score tab, built in a window over a copy of the settings
and the newest snapshot, at the default size, offscreen, at every UI
scale.

**The Tk tab's assertion, by name** (`check_tabs_build`):
`_weight_fields_are_clamped`, here a typed value into a `WeightSpin`.

**What the Qt tab adds**: a weight field holds a preset's three
decimals rather than rounding them; the weights in effect are the
window's, so an
apply has to reach the loaded fragments and tell the tabs that show
scores; a saved or deleted preset has to reach every list of presets;
and the explanation's two aligned blocks sit each on its own stop.

The presets it saves and deletes are in the check's copy of the
settings.
"""

import tempfile

from ._harness import add_source_to_path, newest_snapshot, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "the Qt Gear Score tab"

SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)

# A preset name no shipped preset has.
PROBE = "zz qt check probe"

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
    window.tabs.setCurrentWidget(window.slots["scoring"].holder)
    pump()
    return window, window.tab("scoring")


def _type(spin, text):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    spin.setFocus()
    spin.lineEdit().selectAll()
    QTest.keyClicks(spin, text)
    QTest.keyClick(spin, Qt.Key_Return)
    pump()


# ------------------------------------------------------------ the checks

def _weight_fields_are_clamped(window, tab):
    """A weight holds a TYPED value in range: a negative one marks a
    stat harmful and stays; the far ends and text that is not a number
    do not get in."""
    stat, spin = next(iter(tab.spins.items()))
    out = []
    if spin.minimum() >= 0:
        out.append(f"the {stat} weight's floor is {spin.minimum()}, so a "
                   f"NEGATIVE weight, which marks a stat harmful, cannot "
                   f"be entered.")
    _type(spin, "-3")
    if spin.value() != -3.0:
        out.append(f"the {stat} weight holds {spin.value()} after -3 was "
                   f"typed.")
    _type(spin, "999999999")
    if spin.value() > spin.maximum() or spin.maximum() > 1e6:
        out.append(f"the {stat} weight holds {spin.value()} after 999999999 "
                   f"was typed, against its {spin.maximum()} ceiling.")
    spin.setValue(1.5)
    _type(spin, "abc")
    if spin.value() != 1.5:
        out.append(f"the {stat} weight holds {spin.value()} after 'abc' was "
                   f"typed: text that is not a number leaves it as it was.")
    spin.setValue(1.0)
    return out


def _weight_fields_keep_a_presets_decimals(window, tab):
    """A preset's weights put in the fields come back out unrounded,
    and read as written: a spin box rounds the value it HOLDS to its
    decimals, so at one decimal 0.229 became 0.2, and an apply or a
    save from the fields took that."""
    out = []
    weights = {stat: round(0.229 + index * 0.011, 3)
               for index, stat in enumerate(tab.spins)}
    tab._set_fields(weights)
    held = tab.field_weights()
    off = {s: (w, held.get(s)) for s, w in weights.items()
           if held.get(s) != w}
    if off:
        stat, (want, got) = next(iter(off.items()))
        out.append(f"{len(off)} weight fields round what they are given: "
                   f"{stat} {want} reads back as {got}.")
    stat, spin = next(iter(tab.spins.items()))
    if spin.text() != f"{weights[stat]:g}":
        out.append(f"the {stat} field shows {spin.text()!r} for "
                   f"{weights[stat]}.")
    spin.setValue(1.0)
    if spin.text() != "1.0":
        out.append(f"the {stat} field shows {spin.text()!r} for 1.0, "
                   f"where a whole weight reads with one decimal.")
    tab._set_fields(window.scoring.weights)
    return out


def _an_apply_reaches_the_fragments(window, tab):
    """Apply Current Weights puts the fields' weights in the window's
    hands, every loaded fragment rescored with them, and says so with
    `weights_applied`."""
    fragments = list(getattr(window.core.optimizer, "fragments", None) or [])
    told = []
    window.weights_applied.connect(lambda: told.append(1))
    out = []
    only = next(iter(tab.spins))
    for stat, spin in tab.spins.items():
        spin.setValue(1.0 if stat == only else 0.0)
    before = [f.gear_score for f in fragments]
    tab.apply_current()
    if window.scoring.weights.get(only) != 1.0 or any(
            window.scoring.weights.get(s) for s in tab.spins if s != only):
        out.append("Apply Current Weights left the window's weights as "
                   "they were.")
    if not told:
        out.append("Apply Current Weights did not emit weights_applied: "
                   "the Memory Fragments list keeps the old scores.")
    if fragments:
        after = [f.gear_score for f in fragments]
        if after == before:
            out.append("Apply Current Weights left every fragment's Gear "
                       "Score as it was: nothing rescored them.")
    else:
        _say("no fragments loaded, so an apply's rescoring was not read")
    tab.reset_current()
    return out


def _a_saved_preset_reaches_every_list(window, tab):
    """A preset saved here is listed here and in the Combatants tab's
    dropdown; deleted, it leaves both, and a double-click applies one."""
    out = []
    heroes = window.build_tab("heroes")
    tab.preset_name.setText(PROBE)
    tab.save_preset()
    pump()
    if tab.presets.row_of(PROBE) is None:
        out.append("a saved preset is not listed in the Gear Score tab's "
                   "presets.")
    if heroes.current is not None and heroes.preset_combo.findText(
            PROBE) < 0:
        out.append("a saved preset is not listed in the Combatants tab's "
                   "dropdown: presets_changed did not reach it.")
    other = next((k for k in tab.presets.keys if k != PROBE), None)
    if other is not None:
        tab.preset_list.doubleClicked.emit(
            tab.presets.index(tab.presets.row_of(other), 1))
        pump()
        if window.scoring.preset != other:
            out.append(f"a double-click on {other!r} did not apply it.")
    tab.preset_list.select_key(PROBE)
    tab.answers.append(True)
    tab.delete_selected()
    pump()
    if tab.presets.row_of(PROBE) is not None:
        out.append("a deleted preset is still listed.")
    if heroes.current is not None and heroes.preset_combo.findText(
            PROBE) >= 0:
        out.append("a deleted preset is still in the Combatants tab's "
                   "dropdown.")
    return out


def _explanation_blocks_take_their_own_stops(window, tab):
    """The roll table's values line up after its widest label, and the
    two Potential lines' after theirs: each block on its own stop."""
    from PySide6.QtGui import QFontMetrics, QTextCursor

    from ui_qt.scoring_tab import POTENTIAL_LABELS, ROLL_LABELS, _stop

    text = tab.explanation
    metrics = QFontMetrics(text.font())
    margin = text.document().rootFrame().frameFormat().leftMargin()
    wants = {"rolls": _stop(metrics, ROLL_LABELS),
             "potential": _stop(metrics, POTENTIAL_LABELS)}
    seen = {"rolls": set(), "potential": set()}
    block = text.document().begin()
    cursor = QTextCursor(text.document())
    while block.isValid():
        line = block.text()
        if "\t" in line:
            kind = "potential" if line.lstrip().startswith(
                tuple(f"- {lab}:" for lab in POTENTIAL_LABELS)) else "rolls"
            cursor.setPosition(block.position() + line.index("\t") + 1)
            seen[kind].add(text.cursorRect(cursor).x()
                           + text.horizontalScrollBar().value())
        block = block.next()
    out = []
    for kind, xs in seen.items():
        want = round(margin + wants[kind])
        if not xs:
            out.append(f"the explanation has no {kind} block.")
        elif len(xs) != 1 or abs(next(iter(xs)) - want) > 1:
            out.append(f"the {kind} block's values start at {sorted(xs)}px, "
                       f"not all on its own stop at {want}px.")
    return out


STEPS = (_weight_fields_are_clamped, _weight_fields_keep_a_presets_decimals,
         _an_apply_reaches_the_fragments,
         _a_saved_preset_reaches_every_list,
         _explanation_blocks_take_their_own_stops)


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
        got = in_qt("checks.check_qt_scoring:_check", scale=scale,
                    args=(tempfile.mkdtemp(prefix="qt_scoring_"),))
        out.extend(f"at {scale:g}x: {c}" for c in got["failures"])
        said.extend(n for n in got["notes"] if n not in said)
    for text in said:
        note(text)
    return out


# A fault in an `__init__` that calls zero-argument `super()`, which a
# text fault cannot recompile: it wraps the method instead.

def _floor_at_zero():
    from ui_qt import scoring_tab
    made = scoring_tab.WeightSpin.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.setMinimum(0.0)

    scoring_tab.WeightSpin.__init__ = init


def _one_decimal():
    from ui_qt import scoring_tab
    made = scoring_tab.WeightSpin.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.setDecimals(1)

    scoring_tab.WeightSpin.__init__ = init


FAULTS = [
    ("the weights' floor at 0", _floor_at_zero, None, None, "NEGATIVE"),
    ("weights held to one decimal", _one_decimal, None, None,
     "round what they are given"),
    ("whole weights shown bare",
     "ui_qt.scoring_tab:WeightSpin.textFromValue",
     "        return text + \"0\" if text.endswith(\".\") else text\n",
     "        return text\n",
     "reads with one decimal"),
    ("an apply that rescores nothing",
     "ui_qt.scoring_tab:ScoringTab._apply",
     "            window.rescore()\n",
     "            pass\n",
     "nothing rescored"),
    ("an apply that tells no tab",
     "ui_qt.scoring_tab:ScoringTab._apply",
     "            window.weights_applied.emit()\n",
     "            pass\n",
     "did not emit weights_applied"),
    ("a save that tells no list",
     "ui_qt.scoring_tab:ScoringTab._presets_changed",
     "            window.presets_changed.emit()\n",
     "            pass\n",
     "not listed in the Combatants"),
    ("a double-click that applies nothing",
     "ui_qt.scoring_tab:ScoringTab._double_clicked",
     "        self.apply_preset(self.presets.keys[index.row()])\n",
     "        pass\n",
     "double-click"),
    ("the Potential lines on the roll table's stop",
     "ui_qt.scoring_tab:explanation_text",
     "            own = potential if stripped.startswith(\n",
     "            own = rolls if stripped.startswith(\n",
     "potential block's values"),
]
