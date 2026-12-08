"""The Qt Capture tab, built in a window over a copy of the settings
with a capture manager on a scratch folder, at the default size,
offscreen. No capture starts and no probe runs: the window is quiet.

**The Tk tab's assertions, by name** (`check_tabs_build`): each function
below carries one over and says what it holds in Qt.

- `_log_preset_columns_leave_the_gap` solved Tk's column count; here
  `PresetFlow.columns_for`, against the same lists and widths;
- `_log_presets_keep_through_a_new_width` guarded a rebuild a Tk width
  change caused; the Qt flow moves its boxes on a reflow, and the
  assertion holds that a new width keeps every box;
- `_capture_log_colours_its_values` read Tk's tag order; here each
  part's colour, read off the character formats;
- `_capture_hand_offs_never_wait` and `_a_thread_marks_through_the_
  inbox` drained Tk's inbox by hand; here the bridge's signals, queued
  from a thread while the window's thread is held;
- `_the_failure_mark_lights_and_clears` read Tk's bar off the notebook;
  here `GroupTabBar`'s mark, and the log's title blink.

`_log_filter_answers_are_per_slot` is the Memory Fragments tab's, and is
carried over in `check_qt_fragments`.
"""

import tempfile
from types import SimpleNamespace

from ._harness import add_source_to_path, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "the Qt Capture tab"

_SAID = []


def _say(text):
    _SAID.append(text)


def _build(work):
    from pathlib import Path

    from app_core import AppCore
    from capture import CaptureManager
    from ui_qt.main_window import MainWindow
    from views import shell

    data, defaults = scratch_data(work)
    core = AppCore(data, defaults)
    folder = Path(work) / "snapshots"
    folder.mkdir(exist_ok=True)
    manager = CaptureManager(output_folder=str(folder),
                             log_callback=lambda *a, **k: None)
    window = MainWindow(core, capture_manager=manager, quiet=True)
    window.show()
    window.resize(shell.WINDOW_W, shell.WINDOW_H)
    _show(window, "capture")
    return window, window.tab("capture")


def _show(window, key):
    window.tabs.setCurrentWidget(window.slots[key].holder)
    pump()
    pump(20)


def _clear(tab):
    tab.log.clear()
    tab.upgrade_serial = 0


def _lines(tab):
    return tab.log.toPlainText().split("\n")


def _colour_at(tab, row, col):
    """The colour of the character at (`row`, `col`) of the log."""
    from PySide6.QtGui import QTextCursor
    block = tab.log.document().findBlockByNumber(row)
    cursor = QTextCursor(block)
    cursor.setPosition(block.position() + col + 1)
    return cursor.charFormat().foreground().color().name().lower()


def _tone(tone):
    from views.palette import COLORS
    return COLORS.get(tone, tone).lower()


# ------------------------------------------------------------ the checks

def _start_capture_waits_for_the_probe(window, tab):
    """Start Capture is locked until the probe says a capture can
    start, and the probe's lookup retries until the servers answer."""
    from ui_qt import capture_tab as ct
    out = []
    if tab.start.isEnabled():
        out.append("Start Capture is enabled before the prerequisite probe "
                   "has run: a capture started then has its hosts redirect "
                   "removed by the probe.")
    tab._probed(False)
    if tab.start.isEnabled():
        out.append("Start Capture unlocks after a probe that found the "
                   "capture cannot start.")
    tab._probed(True)
    if not tab.start.isEnabled():
        out.append("Start Capture stays locked after a probe that found "
                   "everything in place.")
    tab.start.setEnabled(False)

    class _Manager:
        def __init__(self, fail):
            self.left = fail
            self.game_server_ips = {}

        def resolve_game_server(self):
            if self.left:
                self.left -= 1
                self.game_server_ips = {}
            else:
                self.game_server_ips = {"game.example": "203.0.113.1"}

    lines, waits = [], []
    fail = len(ct.RESOLVE_RETRY_DELAYS) + 3
    real_sleep, real_manager = ct.time.sleep, tab.manager
    try:
        tab.manager = _Manager(fail)
        ct.time.sleep = waits.append
        ips = tab._resolve(lambda msg, tag=None: lines.append(msg))
    finally:
        ct.time.sleep, tab.manager = real_sleep, real_manager
    expected = list(ct.RESOLVE_RETRY_DELAYS) + [ct.RESOLVE_RETRY_EVERY] * (
        fail - len(ct.RESOLVE_RETRY_DELAYS))
    if waits != expected:
        out.append(f"after {fail} failed lookups the probe waited {waits}, "
                   f"not {expected}.")
    if ips != {"game.example": "203.0.113.1"}:
        out.append(f"the retried lookup returned {ips}, not the address the "
                   f"servers gave once they answered.")
    retries = [m for m in lines if m.startswith("[!] Could not resolve")]
    gave_up = [m for m in lines if m == "[X] Could not resolve game servers"]
    if len(retries) != len(ct.RESOLVE_RETRY_DELAYS) or len(gave_up) != 1:
        out.append(f"the retries said {len(retries)} warnings and "
                   f"{len(gave_up)} give-ups, not "
                   f"{len(ct.RESOLVE_RETRY_DELAYS)} and 1.")
    return out


def _log_preset_columns_leave_the_gap(window, tab):
    """The preset flow packs as many columns as fit, a GROUP apart, and
    no more; each column priced at its own widest name."""
    from PySide6.QtCore import QSize

    from ui_qt import spacing
    gap = spacing.GROUP.px

    def need(widths, columns):
        per = [max(widths[c::columns]) for c in range(columns)
               if widths[c::columns]]
        return sum(per) + max(0, len(per) - 1) * gap

    lists = {"uniform": [120] * 12,
             "spread": [40, 189, 55, 136, 72, 173, 51, 149, 64, 176, 43, 157],
             "one long": [50] * 11 + [300]}
    flow = tab.flow
    held = flow.boxes
    out = []
    try:
        for name, widths in lists.items():
            flow.boxes = [SimpleNamespace(sizeHint=lambda w=w: QSize(w, 10))
                          for w in widths]
            for width in (150, 320, 640, 1028, 1600):
                n = flow.columns_for(width)
                if n < 1 or n > len(widths):
                    out.append(f"the flow asked for {n} columns of {name} "
                               f"names at {width}px.")
                    continue
                if n > 1 and need(widths, n) > width:
                    out.append(f"{n} columns of {name} names need "
                               f"{need(widths, n)}px at {width}px: the last "
                               f"column clips.")
                wider = [m for m in range(n + 1, len(widths) + 1)
                         if need(widths, m) <= width]
                if wider:
                    out.append(f"{n} columns of {name} names at {width}px "
                               f"waste the panel: {max(wider)} fit.")
    finally:
        flow.boxes = held
    return out


def _log_presets_redraw_replaces_nothing(window, tab):
    """A Log Presets refresh with unchanged assignments replaces no box:
    every capture save refreshes it."""
    before = [id(b) for b in tab.flow.boxes]
    tab.refresh_log_presets()
    after = [id(b) for b in tab.flow.boxes]
    if not before:
        _say("no preset assigned, so the Log Presets boxes were not read")
        return []
    if before != after:
        return ["refreshing Log Presets with unchanged assignments replaced "
                "its boxes: the checklist blinks on every capture save."]
    return []


def _log_presets_keep_through_a_new_width(window, tab):
    """A new width keeps every box, moved where the count changes."""
    flow = tab.flow
    before = [id(b) for b in flow.boxes]
    if not before:
        return []
    width = flow.width()
    flow.resize(max(1, width // 2), flow.height())
    pump()
    flow.resize(width, flow.height())
    pump()
    if [id(b) for b in flow.boxes] != before:
        return ["Log Presets remade its boxes for a new width."]
    return []


def _capture_log_find_marks_all(window, tab):
    """The find box marks every place its text appears, whatever the
    case, a line written while it is open as well; sits over the log's
    text and not its scrollbar; and closing it clears every mark."""
    out = []
    _clear(tab)
    for line in ("Got 3 Orbs", "orb spent", "nothing here",
                 "two ORBs and an orb"):
        tab.log_line(line)
    # Enough lines to show the scrollbar the box must stay off.
    for n in range(200):
        tab.log_line("filler %d" % n)
    pump()
    if not tab.log.verticalScrollBar().isVisible():
        out.append("200 lines left the log without its scrollbar: where the "
                   "find box sits was not tested.")
    tab.open_find()
    tab.find_entry.setText("orb")
    got = [s.cursor.selectedText() for s in tab.log.extraSelections()]
    if len(got) != 4 or {m.lower() for m in got} != {"orb"}:
        out.append(f"searching 'orb' marks {got}, not the four orbs in any "
                   f"case.")
    tab.log_line("an orb arrives")
    if len(tab.log.extraSelections()) != 5:
        out.append(f"a line written while the box is open leaves "
                   f"{len(tab.log.extraSelections())} marks, not 5.")
    bar = tab.find_bar.geometry()
    room = tab.log.viewport().geometry()
    if bar.right() > room.right() or bar.top() < room.top():
        out.append(f"the find box at {bar.getRect()} reaches past the log's "
                   f"text at {room.getRect()}: it covers the scrollbar.")
    tab.close_find()
    if tab.log.extraSelections() or tab.find_bar.isVisible():
        out.append("closing the find box leaves it shown or the marks "
                   "standing.")
    tab.find_entry.clear()
    _clear(tab)
    return out


def _capture_log_is_capped(window, tab):
    """The log keeps its cap of lines, the oldest going; a trimmed
    Upgraded line is not rewritten."""
    from ui_qt import capture_tab as ct
    out = []
    _clear(tab)
    tab.log.setMaximumBlockCount(40)
    try:
        tab.log_upgrade("[LIVE] Upgraded Set Slot IV +3. "
                        "Highest Potential: 21-80 Fast")
        for n in range(60):
            tab.log_line("line %d" % n)
        count = tab.log.document().blockCount()
        first = _lines(tab)[0]
        if count > 40 or first.startswith("[LIVE]"):
            out.append(f"with the cap at 40 lines and 61 written, the log "
                       f"holds {count}, the first reading {first!r}.")
        tab.rewrite_last_upgrade("rewritten")
        if "rewritten" in tab.log.toPlainText():
            out.append("an Upgraded line trimmed off the log was still "
                       "rewritten, over another line.")
    finally:
        tab.log.setMaximumBlockCount(ct.LOG_MAX_LINES)
        _clear(tab)
    return out


def _a_rewrite_keeps_its_timing(window, tab):
    """A rewritten Upgraded line keeps its Debug WS timing, in its
    colour."""
    import time

    from ui_qt.capture_tab import TAG_TONES
    from views import capture as cv
    now = time.time()
    stamp = {"sent": now - 0.3, "got": now - 0.15, "said": now - 0.149,
             "read": now - 0.148}
    out = []
    _clear(tab)
    tab.log_upgrade("[LIVE] Upgraded Set Slot IV +1. "
                    "Highest Potential: 21-80 Fast", "info", stamp)
    before = _lines(tab)[0]
    tab.rewrite_last_upgrade("[LIVE] Upgraded Set Slot IV +1. "
                             "Highest Potential: 29-54 Fast", "info")
    after = _lines(tab)[0]
    lag = before[before.index("  ("):] if "  (" in before else None
    if lag is None or not after.endswith(lag) or "29-54" not in after:
        out.append(f"a rewritten Upgraded line reads {after!r}, where it "
                   f"read {before!r}: the rewrite must keep the timing.")
    elif _colour_at(tab, 0, len(after) - 2) != _tone(TAG_TONES[cv.LAG_TAG]):
        out.append("a rewritten Upgraded line's timing lost its colour.")
    _clear(tab)
    return out


def _capture_log_colours_its_values(window, tab):
    """Each part of an Upgraded line keeps its own colour: a range's
    floor dim, its ceiling judged good or poor, a lone number a ceiling;
    an unnamed item dim yellow, a name that may not stay red."""
    from game_data.constants import PROVISIONAL_NAMES, item_names
    from ui_qt.capture_tab import TAG_TONES

    line = ("[LIVE] Upgraded Set Slot IV +3. "
            "Highest Potential: 21-80 Fast, 15-38 Bulk")
    single = "[LIVE] Upgraded Set Slot I +5. Highest GS: 82 Fast, 31 Bulk"
    deleted = "[LIVE] Deleted Set Slot VI +0"
    created = "[LIVE] Created Set Slot III +0"
    named = item_names()
    watched = sorted(n for n in (named.get(r) for r in PROVISIONAL_NAMES)
                     if n)
    received = "[LIVE] Received %s +16, 9999999 +1" % (
        watched[0] if watched else "Premium Battle Memory")
    _clear(tab)
    for msg in (line, single, deleted, created, received):
        tab.log_line(msg, "info")
    out = []
    for row, text, wanted in (
            (0, line, {"Upgraded": "event_good", "21": "value_floor",
                       "80": "value_good", "38": "value_poor",
                       "Fast": "preset_name"}),
            (1, single, {"Upgraded": "event_good", "82": "value_good",
                         "31": "value_poor", "Bulk": "preset_name"}),
            (2, deleted, {"Deleted": "event_bad"}),
            (3, created, {"Created": "event_new"}),
            (4, received, ({watched[0]: "item_provisional",
                            "9999999": "item_unknown"} if watched
                           else {"9999999": "item_unknown"}))):
        for needle, tag in wanted.items():
            got = _colour_at(tab, row, text.index(needle))
            if got != _tone(TAG_TONES[tag]):
                out.append(f"in {text!r}, {needle!r} is drawn in {got}, not "
                           f"{tag}'s {_tone(TAG_TONES[tag])}.")
    _clear(tab)
    return out


def _upgraded_line_marks_what_beats(window, tab):
    """Only the ceiling of the preset named, where its name ends the
    entry, is drawn in the Mythic colour."""
    from ui_qt.capture_tab import TAG_TONES
    from views.capture import MYTHIC_TAG
    line = ("[LIVE] Upgraded Set Slot IV +3. Highest Potential: "
            "10-89 Nine (Line of Justice), 9-87 Nine, 12-84 Amir")
    _clear(tab)
    tab.log_upgrade(line, "info", None, {"Nine"})
    mythic = _tone(TAG_TONES[MYTHIC_TAG])
    out = []
    if _colour_at(tab, 0, line.index("87 Nine")) != mythic:
        out.append(f"the ceiling of `Nine` in {line!r} is not in the Mythic "
                   f"colour.")
    for needle in ("89 Nine", "84 Amir", "10-"):
        if _colour_at(tab, 0, line.index(needle)) == mythic:
            out.append(f"{needle.split()[0]!r} in {line!r} is marked "
                       f"Mythic; only the ceiling of `Nine` is.")
    _clear(tab)
    return out


def _slot6_atk_filter_is_wired(window, tab):
    """The Slot VI ATK% filter: its words on the second row toggle it,
    the threshold after them on that row holds a typed value inside
    0-100, and every value reaches the settings."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from upgrade_log_filters import (SLOT6_ATK_HEAL_ABOVE_KEY,
                                     SLOT6_ATK_HEAL_FILTER)
    from views.capture import SLOT6_ATK_LABEL_2
    out = []
    spin = tab.slot6_spin
    box = tab.options[SLOT6_ATK_HEAL_FILTER]
    sm = tab.settings_manager
    if (spin.minimum(), spin.maximum()) != (0, 100):
        out.append(f"the Slot VI ATK% threshold runs {spin.minimum()}-"
                   f"{spin.maximum()}, not 0-100.")
    words = [w for w in spin.parent().findChildren(type(tab.status))
             if w.text() == SLOT6_ATK_LABEL_2]
    if not words:
        return out + [f"no {SLOT6_ATK_LABEL_2!r} beside the threshold."]
    word = words[0]
    was = box.isChecked()
    word.clicked.emit()
    if box.isChecked() == was:
        out.append("a click on the Slot VI ATK% filter's second line does "
                   "nothing; one on its first toggles it.")
    box.setChecked(was)
    w_rect, s_rect = word.geometry(), spin.geometry()
    if w_rect.right() > s_rect.left() or abs(
            w_rect.center().y() - s_rect.center().y()) > 2:
        out.append("the threshold is not after the second line's words, on "
                   "their row.")
    if s_rect.bottom() <= box.geometry().bottom():
        out.append("the threshold's row is not under the checkbox.")
    held = spin.value()
    try:
        spin.setValue(70)
        if sm.get(SLOT6_ATK_HEAL_ABOVE_KEY) != 70:
            out.append(f"the threshold at 70 saved "
                       f"{sm.get(SLOT6_ATK_HEAL_ABOVE_KEY)!r}.")
        spin.setFocus()
        spin.lineEdit().selectAll()
        QTest.keyClicks(spin, "500")
        QTest.keyClick(spin, Qt.Key_Return)
        if spin.value() > 100 or sm.get(SLOT6_ATK_HEAL_ABOVE_KEY) > 100:
            out.append(f"500 typed into the threshold commits as "
                       f"{spin.value()} and saves "
                       f"{sm.get(SLOT6_ATK_HEAL_ABOVE_KEY)!r}.")
    finally:
        spin.setValue(held)
    return out


def _capture_hand_offs_never_wait(window, tab):
    """A line and a status handed over from another thread return at
    once while the window's thread is held, and land once it runs."""
    import threading
    import time

    bridge = window.bridge
    took = {}
    held = 0.5
    text = "[LIVE] handed over from another thread"

    def worker():
        start = time.perf_counter()
        bridge.line.emit(text, "info", None)
        bridge.status.emit("handed over from another thread")
        took["secs"] = time.perf_counter() - start

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    time.sleep(held)
    thread.join(timeout=3)
    out = []
    secs = took.get("secs")
    if secs is None or secs > held / 2:
        out.append(f"handing a line over from another thread took "
                   f"{secs if secs is None else round(secs, 2)}s while the "
                   f"window's thread was held for {held}s.")
    pump()
    if _lines(tab)[-1] != text:
        out.append(f"the log's last line reads {_lines(tab)[-1]!r}, not the "
                   f"line handed over.")
    if tab.status.text() != "handed over from another thread":
        out.append("the status handed over was not shown.")
    return out


def _a_thread_marks_through_the_inbox(window, tab):
    """A startup job's `[X]` line, said on its own thread, marks the
    Capture tab once the window's thread runs."""
    import threading
    _show(window, "setup")
    index = window.tabs.indexOf(window.slots["capture"].holder)
    bar = window.tabs.tabBar()
    bar.marked.discard(index)
    tab.title_pending = False
    raised = []

    def job():
        try:
            window.bridge.background_say("[X] boom")
        except Exception as exc:                         # noqa: BLE001
            raised.append(exc)

    worker = threading.Thread(target=job)
    worker.start()
    worker.join(10)
    pump()
    out = []
    if raised:
        out.append(f"`background_say` raised {type(raised[0]).__name__} on a "
                   f"worker thread: {raised[0]}.")
    if index not in bar.marked and not tab.title_pending:
        out.append("an `[X]` line from a worker thread did not mark the "
                   "Capture tab: a startup job's abort reaches only a user "
                   "who happens to read the log.")
    _show(window, "capture")
    tab._stop_blink()
    return out


def _the_failure_mark_lights_and_clears(window, tab):
    """A failure on the tab blinks its log's title and marks nothing; on
    another tab it marks the tab and holds the blink for the user's
    arrival, which clears the mark; leaving stops the blink."""
    from PySide6.QtGui import QPalette

    from views.palette import COLORS
    out = []
    bar = window.tabs.tabBar()
    index = window.tabs.indexOf(window.slots["capture"].holder)
    _show(window, "capture")
    tab.title_pending = False
    tab.flag_failure()
    if index in bar.marked:
        out.append("a failure marked the tab the user is already reading.")
    if not tab.blinking():
        out.append("on the tab already, the log's title did not blink: "
                   "nothing says which panel spoke.")
    tab._stop_blink()

    _show(window, "setup")
    tab.flag_failure()
    if index not in bar.marked:
        out.append("`flag_failure` did not raise the mark on another tab.")
    if tab.blinking():
        out.append("the title's blink started while the user was on another "
                   "tab: it is spent before the mark brings anyone over.")
    if not tab.title_pending:
        out.append("nothing held the title's blink for the user's arrival.")
    bar.lit = True
    if bar.bar_colour(index) != COLORS["red"]:
        out.append(f"a marked tab's bar reads {bar.bar_colour(index)}, not "
                   f"the alert red.")
    bar._step()
    if bar.bar_colour(index) == COLORS["red"]:
        out.append("the blink's dark half left the bar red: the mark does "
                   "not blink.")
    _show(window, "capture")
    if index in bar.marked:
        out.append("opening the tab left its mark up.")
    if not tab.blinking():
        out.append("opening the marked tab did not blink the log's title.")
    _show(window, "setup")
    if tab.blinking():
        out.append("leaving the tab left the log's title blinking.")
    title = tab.log_panel.title
    if title.palette().color(QPalette.WindowText).name().lower() != \
            COLORS["accent"].lower():
        out.append("the log's title kept the alert colour after its blink "
                   "stopped.")
    _show(window, "capture")
    return out


STEPS = (_start_capture_waits_for_the_probe,
         _log_preset_columns_leave_the_gap,
         _log_presets_redraw_replaces_nothing,
         _log_presets_keep_through_a_new_width, _capture_log_find_marks_all,
         _capture_log_is_capped, _a_rewrite_keeps_its_timing,
         _capture_log_colours_its_values, _upgraded_line_marks_what_beats,
         _slot6_atk_filter_is_wired, _capture_hand_offs_never_wait,
         _a_thread_marks_through_the_inbox,
         _the_failure_mark_lights_and_clears)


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
    got = in_qt("checks.check_qt_capture:_check",
                args=(tempfile.mkdtemp(prefix="qt_capture_"),))
    for text in got["notes"]:
        note(text)
    return got["failures"]


FAULTS = [
    ("Start Capture unlocked by a failed probe",
     "ui_qt.capture_tab:CaptureTab._probed",
     "        if ready and not (",
     "        if not (",
     "cannot start"),
    ("the lookup gives up",
     "ui_qt.capture_tab:CaptureTab._resolve",
     "                wait = RESOLVE_RETRY_EVERY\n",
     "                return ips\n",
     "returned"),
    ("preset columns priced without their gaps",
     "ui_qt.capture_tab:PresetFlow.columns_for",
     "            if sum(per) + gap * (len(per) - 1) <= width:\n",
     "            if sum(per) <= width:\n",
     "clips"),
    ("Log Presets remade on every refresh",
     "ui_qt.capture_tab:CaptureTab.refresh_log_presets",
     "        if signature == self.preset_signature:\n            return\n",
     "",
     "replaced its boxes"),
    ("find marks only the first",
     "ui_qt.capture_tab:CaptureTab.mark_found",
     "            self.found.append(self._match(QTextCursor(at)))\n",
     "            self.found.append(self._match(QTextCursor(at)))\n"
     "            break\n",
     "not the four orbs"),
    ("a line written while the box is open is not searched",
     "ui_qt.capture_tab:CaptureTab.log_line",
     "        if self.find_open():\n            self.mark_found(block)\n",
     "",
     "written while the box is open"),
    ("the find box over the scrollbar",
     "ui_qt.capture_tab:CaptureTab._place_find",
     "        bar.move(viewport.right() - bar.width() - FIND_INSET + 1,\n",
     "        bar.move(self.log.width() - bar.width(),\n",
     "covers the scrollbar"),
    ("closing the find box leaves the marks",
     "ui_qt.capture_tab:CaptureTab.close_find",
     "        self.log.setExtraSelections([])\n",
     "",
     "marks standing"),
    ("a trimmed Upgraded line is rewritten",
     "ui_qt.capture_tab:CaptureTab.last_upgrade_block",
     "            if block.userState() == self.upgrade_serial:\n",
     "            if True:\n",
     "trimmed off"),
    ("a rewrite drops the timing",
     "ui_qt.capture_tab:CaptureTab.rewrite_last_upgrade",
     "        if self.upgrade_lag:\n",
     "        if False:\n",
     "keep the timing"),
    ("a line's values in its own colour",
     "ui_qt.capture_tab:CaptureTab._write",
     "        for first, last, span_tag in view.line_spans(msg):\n"
     "            self._colour(start + first, start + last, span_tag)\n",
     "",
     "is drawn in"),
    ("a beaten ceiling not marked",
     "ui_qt.capture_tab:CaptureTab._mark_beaten",
     "            self._colour(start + first, start + last, view.MYTHIC_TAG)\n",
     "            pass\n",
     "Mythic colour"),
    ("the threshold past 100",
     "ui_qt.capture_tab:CaptureTab._slot6",
     "        self.slot6_spin = spin(0, 100, frame,\n",
     "        self.slot6_spin = spin(0, 1000, frame,\n",
     "not 0-100"),
    ("a failure elsewhere marks nothing",
     "ui_qt.capture_tab:CaptureTab.flag_failure",
     "                and window.mark_tab(\"capture\"):\n",
     "                and False:\n",
     "did not raise the mark"),
    ("the blink not held for the user's arrival",
     "ui_qt.capture_tab:CaptureTab.flag_failure",
     "            self.title_pending = True\n",
     "            pass\n",
     "held the title's blink"),
]
