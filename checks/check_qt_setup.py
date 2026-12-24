"""The Qt Setup & Settings tab, built in a window over a copy of the
settings at the default size, offscreen, at every UI scale. The window
is quiet: no probe starts on its own, no dialog opens, and every
question answers what the check queued.

**The Tk tab's assertions, by name** (`check_tabs_build`): each function
below carries one over and says what it holds in Qt.

- `_setup_columns_hold_their_shape` read Tk's pinned widths and the
  linked bottom heights; here the rendered columns;
- `_certificate_note_crosses_the_divide` held the note centred on the
  button row; in Qt the note ends the right column's first cell and
  the buttons the left's, so it is held to the row's FOOT;
- `_restore_dialog_frames_follow_the_rules` read a LabelFrame's
  padding; here that each half's All/None row and its checkboxes start
  at one x, and the dialog's apply and rename are driven through.

Also what the Tk check left to a live window: the probe painting Setup
Status, the certificate's removal and the update check off the
window's thread, and a folder that holds no client refused.
"""

import tempfile
from pathlib import Path
from types import SimpleNamespace

from ._harness import add_source_to_path, note
from ._qt_harness import in_qt, pump, rect, require_qt, scratch_data, wait_until

NAME = "the Qt Setup & Settings tab"

SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)

_SAID = []


def _build(work):
    from app_core import AppCore
    from ui_qt.main_window import MainWindow
    from views import shell

    data, defaults = scratch_data(work)
    core = AppCore(data, defaults)
    window = MainWindow(core, quiet=True)
    window.show()
    window.resize(shell.WINDOW_W, shell.WINDOW_H)
    window.tabs.setCurrentWidget(window.slots["setup"].holder)
    pump()
    pump(20)
    return window, window.tab("setup")


def _panel(tab, name):
    from ui_qt.widgets import Panel
    return tab.findChild(Panel, name)


def _right(r):
    return r[0] + r[2]


def _bottom(r):
    return r[1] + r[3]


def _tone_of(widget):
    from PySide6.QtGui import QPalette
    return widget.palette().color(QPalette.WindowText).name().lower()


def _tone(name):
    from ui_qt.widgets import colour
    return colour(name).name().lower()


# ------------------------------------------------------------ the checks

def _follow_switch_sits_at_the_foot(window, tab):
    """The defaults switch sits at the foot of the Restore Defaults
    panel: its bottom no higher than the restore buttons' column's."""
    feet = [_bottom(rect(b)) for b in tab.restore_buttons.values()]
    bottom = _bottom(rect(tab.follow))
    if bottom < max(feet):
        return [f"the defaults switch ends {max(feet) - bottom}px above the "
                f"Restore Defaults panel's foot, where its first column "
                f"ends: it has floated up from the foot."]
    return []


def _setup_columns_hold_their_shape(window, tab):
    """The left column is as wide as the instructions read unwrapped,
    and Setup Status, Setup Instructions and Links all take it; the
    right column's panels share one x and one right edge; Links and
    Application Information share a height; the instructions end where
    their text does."""
    out = []
    left = {n: rect(_panel(tab, n)) for n in
            ("setup_status", "setup_instructions", "links")}
    right = {n: rect(_panel(tab, n)) for n in
             ("restore_defaults", "settings", "app_info")}
    if len({(r[0], r[2]) for r in left.values()}) != 1:
        out.append(f"Setup Status, Setup Instructions and Links stand at "
                   f"{left}: they share the left column's x and width.")
    text = tab.instructions
    document = text.document()
    room = text.viewport().width()
    if document.idealWidth() > room + 1:
        out.append(f"the instructions need {document.idealWidth():.0f}px "
                   f"unwrapped and have {room}: they are cut off.")
    column = left["setup_instructions"][2]
    if column > text.width() + 2 * _panel(tab, "setup_instructions").frame \
            .layout().contentsMargins().left() + 40:
        out.append(f"the left column is {column}px for instructions "
                   f"{text.width()}px wide: something else widened it.")
    if document.size().height() > text.viewport().height() + 1:
        out.append(f"the instructions are {document.size().height():.0f}px "
                   f"tall in a {text.viewport().height()}px box: a line is "
                   f"hidden.")
    share = rect(_panel(tab, "share_game_data"))
    if len({r[0] for r in right.values()}) != 1 or len(
            {_right(r) for r in right.values()} | {_right(share)}) != 1:
        out.append(f"the right column's panels stand at {right}, Share Game "
                   f"Data at {share}: they share one x and one right edge.")
    links, info = left["links"], right["app_info"]
    if links[3] != info[3] or links[1] != info[1]:
        out.append(f"Links {links} and Application Information {info} do "
                   f"not share a row's top and height: the bottom edge is "
                   f"ragged.")
    if left["setup_status"][0] >= right["restore_defaults"][0]:
        out.append("the right column does not stand right of the left.")
    return out


def _share_panel_lines_up(window, tab):
    """Update Status, Client Status and Share Game Data share one row
    and one height, and each keeps its width whatever it shows."""
    import release_check
    from ui_qt.setup_tab import SHARE_PANEL_WIDTH
    out = []
    names = ("update_status", "client_status", "share_game_data")
    share = _panel(tab, "share_game_data")
    if share.width() != SHARE_PANEL_WIDTH:
        out.append(f"Share Game Data is {share.width()}px wide, not "
                   f"`SHARE_PANEL_WIDTH`'s {SHARE_PANEL_WIDTH}px.")
    heights = {n: rect(_panel(tab, n))[3] for n in names}
    tops = {n: rect(_panel(tab, n))[1] for n in names}
    if len(set(heights.values())) != 1 or len(set(tops.values())) != 1:
        out.append(f"the row's panels stand at tops {tops} and heights "
                   f"{heights}: they share one row and its height.")
    update = tab.update_panel
    width = update.width()
    client = _panel(tab, "client_status")
    client_width = client.width()
    readings = ([(release_check.version_name(update.current) + " (up to "
                  "date)", "Never", "")]
                + [("", text, "") for text in
                   release_check.RESERVED_READINGS]
                + [("", "Never", "Check failed: Network: [WinError 10060] "
                    "A connection attempt failed because the connected "
                    "party did not properly respond after a period of "
                    "time")])
    held = (update.latest.text(), update.checked.text(),
            update.verdict.text())
    try:
        for latest, checked, verdict in readings:
            update.latest.setText(latest)
            update.checked.setText(checked)
            update.verdict.setText(verdict)
            pump()
            if update.width() != width:
                out.append(f"Update Status is {update.width()}px showing "
                           f"{(latest or checked or verdict)[:40]!r}, not "
                           f"the {width}px it is reserved.")
    finally:
        update.latest.setText(held[0])
        update.checked.setText(held[1])
        update.verdict.setText(held[2])
        pump(20)
    tallest = max(tab.update_panel.sizeHint().height(),
                  client.sizeHint().height(),
                  share.heightForWidth(share.width()))
    if heights["share_game_data"] != tallest:
        out.append(f"the row is {heights['share_game_data']}px tall where "
                   f"its tallest panel asks {tallest}px.")
    browse = tab.findChild(type(update.button), "browse_client")
    if _bottom(rect(update.button)) != _bottom(rect(browse)):
        out.append(f"Check Now ends at y={_bottom(rect(update.button))} and "
                   f"Browse beside it at y={_bottom(rect(browse))}: both sit "
                   f"at their panels' foot.")
    path = tab.client_path.path
    row_height = heights["share_game_data"]
    tab.client_path.show_path("C:/Program Files (x86)/A Long Library "
                              "Folder/Smilegate/Games/ChaosZeroNightmare")
    pump()
    if client.width() != client_width:
        out.append(f"a long client path widens Client Status from "
                   f"{client_width}px to {client.width()}px: "
                   f"`views.setup.wrap_path` breaks it after each `/`.")
    if client.height() != row_height or "\n" not in tab.client_path.text():
        out.append(f"a long client path leaves Client Status "
                   f"{client.height()}px tall against the row's "
                   f"{row_height}, its path reading "
                   f"{tab.client_path.text()!r}.")
    tab.client_path.show_path(path)
    pump()
    over = _right(rect(share)) - window.centralWidget().width()
    if over > 0:
        out.append(f"Share Game Data runs {over}px past the right edge of a "
                   f"default-sized window.")
    return out


def _certificate_note_crosses_the_divide(window, tab):
    """Delete Certificate ends the button row on Setup Status' right
    edge; its note starts across the divide, at the head of the right
    column, its foot on the row's; `DANGER:`'s tip says what the danger
    needs."""
    from views.setup import CERT_DANGER_TIP
    out = []
    delete = rect(tab.delete_cert_button)
    status = rect(_panel(tab, "setup_status"))
    note_at = rect(tab.cert_note)
    restore = rect(_panel(tab, "restore_defaults"))
    if _right(delete) != _right(status):
        out.append(f"Delete Certificate ends at x={_right(delete)}, not on "
                   f"Setup Status' right edge at x={_right(status)}.")
    if note_at[0] != restore[0]:
        out.append(f"the certificate note starts at x={note_at[0]}, not at "
                   f"the right column's head, x={restore[0]}.")
    if abs(_bottom(note_at) - _bottom(delete)) > 1:
        out.append(f"the certificate note's foot is at y="
                   f"{_bottom(note_at)} and the button row's at y="
                   f"{_bottom(delete)}: the note ends the row.")
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QFontMetrics
    # The font's measure, not `heightForWidth`, which a fixed height
    # answers in place of the text.
    note = tab.cert_note
    lines = QFontMetrics(note.font()).boundingRect(
        QRect(0, 0, note.width(), 1 << 20), Qt.TextWordWrap,
        note.text()).height()
    if note_at[3] > lines + 1:
        out.append(f"the certificate note is {note_at[3]}px tall for "
                   f"{lines}px of lines: stretched, it pushes Setup "
                   f"Instructions down.")
    if "between you and the internet" not in CERT_DANGER_TIP:
        out.append("DANGER:'s tip no longer says the key is only a danger "
                   "to someone who can also get between the user and the "
                   "internet.")
    return out


def _share_status_colours(window, tab):
    """Share Game Data's line is yellow while the account holds facts
    the program does not ship, and green once it holds none; in either
    colour, the panel is no taller than Update Status asks."""
    import json
    import shutil

    import shared_facts as sf
    core = tab.core
    optimizer = core.optimizer
    saved = (core.data_dir, core.shared_facts,
             getattr(optimizer, "raw_data", None))
    work = Path(tempfile.mkdtemp(prefix="qt_share_"))
    row = _panel(tab, "share_game_data").height()
    out = []
    try:
        (work / "settings").mkdir()
        (work / "snapshots").mkdir()
        field = {"players": 19552, "top_score": 65084, "read_at": 1790262663}
        (work / "snapshots" / "memory_fragments_20260101_000000.json"
         ).write_text(json.dumps({
             "detected_region": "global", "chaos_assault_rankings": {
                 "assault_1_s7": {"readings": [dict(
                     field, total_count=field["players"], rank=739,
                     score=45512, region="global")]}}}), encoding="utf-8")
        core.data_dir = work
        optimizer.raw_data = None
        held = sf.clean({sf.SORTIE: {"global": {"assault_1_s7": field}}})
        for shipped, tone, words in ((sf.empty(), "yellow", "1 fact"),
                                     (held, "green", "")):
            core.shared_facts = shipped
            tab.check_share()
            pump()
            text = tab.share_status.text()
            got = _tone_of(tab.share_status)
            if got != _tone(tone) or words not in text:
                out.append(f"with {'nothing' if tone == 'yellow' else 'it'} "
                           f"shipped, an account holding one Sortie season "
                           f"reads {text!r} in {got}, not {tone}"
                           f"{' naming ' + repr(words) if words else ''}.")
            pump(20)
            if _panel(tab, "share_game_data").height() != row:
                out.append(f"Share Game Data's {tone} line made the row "
                           f"{_panel(tab, 'share_game_data').height()}px "
                           f"tall, not the {row}px it was.")
    finally:
        core.data_dir, core.shared_facts, optimizer.raw_data = saved
        shutil.rmtree(work, ignore_errors=True)
        tab.check_share()
    return out


def _the_probe_paints_setup_status(window, tab):
    """What the probe found reaches Setup Status, each line in its
    colour, a key it did not answer `UNKNOWN`; the client's folder
    reaches Client Status; and the probe runs off the window's thread."""
    import threading

    from views import setup as view
    found = {"python": ("[OK] Python 3.99", "green"),
             "mitmproxy": ("[X] mitmproxy not found", "red"),
             "client_path": "C:/Games/ChaosZeroNightmare"}
    threads = []
    real = view.prerequisites

    def probe(_sm):
        threads.append(threading.get_ident())
        return found

    view.prerequisites = probe
    out = []
    try:
        tab.check_status()
        if not wait_until(lambda: not tab.checking, 5000):
            return ["the probe never answered."]
        pump()
    finally:
        view.prerequisites = real
    if threads and threads[0] == threading.get_ident():
        out.append("the probe ran on the window's thread: it shells out "
                   "and can block for seconds.")
    for key, _checking in view.CHECKING:
        text, tone = found.get(key, view.UNKNOWN)
        made = tab.status_labels[key]
        if made.text() != text or _tone_of(made) != _tone(tone):
            out.append(f"Setup Status' {key} line reads {made.text()!r} in "
                       f"{_tone_of(made)}, not {text!r} in {tone}.")
    if tab.client_path.path != found["client_path"]:
        out.append(f"Client Status shows {tab.client_path.path!r}, not the "
                   f"folder the probe found.")
    return out


def _certificate_removal_waits_on_no_one(window, tab):
    """Delete Certificate asks first, removes on a worker, and says
    what it did; refused while a capture runs."""
    import threading

    from capture.setup import CertificateRemoval
    out = []
    threads = []

    def remove():
        threads.append(threading.get_ident())
        return CertificateRemoval(["Current User"], ["mitmproxy-ca.pem"], [])

    tab.answers.clear()
    tab.delete_cert(remove)
    if threads or tab.removing:
        out.append("the certificate was removed without the user's yes.")
    real = view_check = None
    tab.answers.append(True)
    real = tab.check_status
    tab.check_status = lambda: None
    try:
        tab.delete_cert(remove)
        view_check = wait_until(lambda: not tab.removing, 5000)
    finally:
        tab.check_status = real
    if not view_check or not threads:
        return out + ["the certificate's removal never finished."]
    if threads[0] == threading.get_ident():
        out.append("the certificate was removed on the window's thread: "
                   "Windows' own prompt would freeze it.")
    if "Current User" not in tab.told[-1][1]:
        out.append(f"the removal said {tab.told[-1][1]!r}, not the store it "
                   f"was taken out of.")
    held = window.capture_manager
    window.capture_manager = SimpleNamespace(is_capturing=lambda: True)
    try:
        threads.clear()
        tab.answers.append(True)
        tab.delete_cert(remove)
        pump()
        if threads:
            out.append("the certificate was removed while a capture runs "
                       "through it.")
        tab.answers.clear()
    finally:
        window.capture_manager = held
    return out


def _a_folder_without_the_client_is_refused(window, tab):
    """Browse picks only a folder that holds the game; another is
    refused and keeps nothing."""
    out = []
    folder = tempfile.mkdtemp(prefix="qt_no_client_")
    sm = tab.settings_manager
    before = sm.get("game_client_dir")
    told = len(tab.told)
    tab.browse_client(folder)
    if sm.get("game_client_dir") != before:
        out.append(f"a folder with no client in it was kept as the "
                   f"client's: {sm.get('game_client_dir')!r}.")
    if len(tab.told) == told or "not found" not in tab.told[-1][0]:
        out.append("a folder with no client in it was taken without a "
                   "word.")
    return out


def _restore_dialog_frames_follow_the_rules(window, tab):
    """The Restore Defaults dialog: each half one All/None row, starting
    at its checkboxes' x; a rename with no name refused, the dialog kept
    open; a restore that writes the missing preset back, replaces the
    changed one, and keeps the user's under its new name."""
    import json

    from preset_manager import weights_equal
    from views import setup as view
    out = []
    mgr = tab.core.preset_manager
    shipped = json.loads((Path(tab.core.defaults_dir) / "presets.json")
                         .read_text(encoding="utf-8"))["presets"]
    shipped = view.effective_presets(shipped)
    names = sorted(n for n in shipped if n in mgr.presets)
    if len(names) < 2:
        _SAID.append("fewer than two shipped presets in the settings, so "
                     "the restore dialog was not driven")
        return []
    gone, changed = names[0], names[1]
    mine = dict(mgr.get_preset(changed))
    first = min(mine)
    mine[first] = float(mine[first]) + 0.5
    mgr.delete_presets([gone])
    mgr.save_preset(changed, mine, set_selected=False)
    dialog = tab.open_restore("presets")
    if dialog is None:
        return [f"with {gone!r} deleted and {changed!r} changed, Restore "
                f"Defaults opened nothing: {tab.told[-1:]!r}."]
    dialog.show()
    pump()
    try:
        if gone not in dialog.missing or changed not in dialog.changed:
            return [f"the dialog lists {sorted(dialog.missing)} missing and "
                    f"{sorted(dialog.changed)} changed, not {gone!r} and "
                    f"{changed!r}."]
        from PySide6.QtWidgets import QPushButton

        from ui_qt.widgets import Panel
        for panel in dialog.findChildren(Panel):
            buttons = sorted(b.text() for b in panel.findChildren(QPushButton))
            if buttons != ["All", "None"]:
                out.append(f"the dialog's {panel.title.text()!r} half holds "
                           f"buttons {buttons}, not one All/None row.")
                continue
            every = panel.findChild(QPushButton, "all")
            entries = (dialog.missing if "Missing" in panel.title.text()
                       else dialog.changed)
            first_box = next(iter(entries.values()))["box"]
            if rect(every, dialog)[0] != rect(first_box, dialog)[0]:
                out.append(f"in the {panel.title.text()!r} half, All starts "
                           f"at x={rect(every, dialog)[0]} and the first "
                           f"checkbox at x={rect(first_box, dialog)[0]}: one "
                           f"inset sets both.")
        for key, entry in dialog.changed.items():
            entry["box"].setChecked(key == changed)
        for key, entry in dialog.missing.items():
            entry["box"].setChecked(key == gone)
        entry = dialog.changed[changed]
        entry["box"].setChecked(False)
        entry["rename"].setChecked(True)
        if not entry["box"].isChecked() or not entry["field"].isVisible():
            out.append("ticking Rename neither ticked Replace nor showed "
                       "the name's field.")
        told = len(tab.told)
        if dialog.apply() or len(tab.told) == told:
            out.append("a rename with no name went through, or was refused "
                       "without a word.")
        if not dialog.isVisible():
            out.append("a refused restore closed the dialog.")
        entry["field"].setText("Probe Kept")
        if not dialog.apply():
            return out + [f"the restore failed: {tab.told[-1]!r}."]
        if gone not in mgr.presets:
            out.append(f"the missing {gone!r} was not restored.")
        if not weights_equal(mgr.presets.get(changed, {}), shipped[changed]):
            out.append(f"the changed {changed!r} was not replaced by the "
                       f"shipped one.")
        if not weights_equal(mgr.presets.get("Probe Kept", {}), mine):
            out.append("the user's preset was not kept under its new name.")
        if dialog.isVisible():
            out.append("a finished restore left the dialog open.")
    finally:
        dialog.close()
        if "Probe Kept" in mgr.presets:
            mgr.delete_presets(["Probe Kept"])
    return out


def _archive_size_carries_its_tooltip(window, tab):
    """The archive reading says on hover what the figure does not."""
    out = []
    if not tab.archive_size.toolTip():
        out.append("the archive size reading carries no tooltip: the "
                   "figure on its own does not say how much history the "
                   "archive holds.")
    held = tab.archive_held
    if not isinstance(held, tuple) or len(held) != 2:
        out.append(f"`archive_held` is {held!r}, not the (count, bytes) pair "
                   f"the tooltip and the delete confirmation both read.")
    return out


def _archive_count_stays_off_the_ui_thread(window, tab):
    """The archive's contents are counted on a worker, once per file;
    the tooltip then says what it holds."""
    import shutil
    import threading

    from capture import archive
    out = []
    folder = Path(tempfile.mkdtemp(prefix="qt_archive_"))
    (folder / archive.ARCHIVE_NAME).write_bytes(b"never read")
    calls = []
    real = archive.contents

    def counted(_where):
        calls.append(threading.get_ident())
        return [("memory_fragments_1.json", 10),
                ("websocket_debug_1.jsonl", 20)]

    held = window.capture_manager
    window.capture_manager = SimpleNamespace(output_folder=folder)
    archive.contents = counted
    try:
        tab.refresh_archive_sizes()
        tab.refresh_archive_sizes()
        wait_until(lambda: tab.archive_counted == tab.archive_current, 5000)
        pump()
        if threading.get_ident() in calls:
            out.append("the Setup tab counted the capture archive on the UI "
                       "thread: listing a .tar.xz decompresses all of it.")
        if len(calls) != 1:
            out.append(f"the archive was counted {len(calls)} times for two "
                       f"visits to one unchanged file, not once.")
        tip = tab.archive_size.toolTip()
        if "2 archived captures" not in tip:
            out.append(f"once the count is in, the archive's tip reads "
                       f"{tip!r} rather than the two captures it holds.")
        if not tab.delete_archive_button.isEnabled():
            out.append("Delete Archive is disabled with an archive on disk.")
    finally:
        archive.contents = real
        window.capture_manager = held
        tab.refresh_archive_sizes()
        shutil.rmtree(folder, ignore_errors=True)
    return out


def _the_update_check_answers_off_the_window_thread(window, tab):
    """Check Now asks on a worker and says what came back: a newer
    release as an update, a failure in red with the last version found
    kept; the button usable again either way."""
    import threading
    update = tab.update_panel
    if not update.current:
        _SAID.append("no version string, so the update verdicts were not "
                     "read")
        return []
    out = []
    threads = []

    def answer(result):
        def fetch():
            threads.append(threading.get_ident())
            return result
        return fetch

    for result, verdict, tone in (
            ({"ok": True, "latest": "v99.0.0"}, "Update available", "accent"),
            ({"ok": False, "error": "offline"}, "Check failed: offline",
             "red")):
        update.check_now(answer(result))
        if not wait_until(lambda: not update.checking, 5000):
            return out + [f"the update check answering {result} never "
                          f"finished."]
        pump()
        if update.verdict.text() != verdict or \
                _tone_of(update.verdict) != _tone(tone):
            out.append(f"GitHub answering {result} reads "
                       f"{update.verdict.text()!r} in "
                       f"{_tone_of(update.verdict)}, not {verdict!r} in "
                       f"{tone}.")
        if not update.button.isEnabled() or update.button.text() != \
                "Check Now":
            out.append(f"after GitHub answered {result}, the button reads "
                       f"{update.button.text()!r}, enabled "
                       f"{update.button.isEnabled()}.")
    if threading.get_ident() in threads:
        out.append("the update check asked GitHub on the window's thread: "
                   "the request blocks for up to its timeout.")
    if update.latest.text() != "99.0.0":
        out.append(f"a failed check left the latest version reading "
                   f"{update.latest.text()!r}: what the last check found is "
                   f"kept.")
    return out


def _window_size_restores_the_launch_size(window, tab):
    """Window Size puts the window back to a fresh launch's size."""
    want = window.default_size()
    window.resize(want.width() // 2, want.height() // 2)
    pump()
    tab.restore_window_size()
    pump()
    if window.size() != want:
        return [f"Window Size left the window at {window.size().width()}x"
                f"{window.size().height()}, not {want.width()}x"
                f"{want.height()}."]
    return []


def _links_read_as_links(window, tab):
    """Each link button as the Tk tab's: the hand over it, no tip (a tip
    would underline it and put the tip's pointer in the hand's place),
    and its words from the left, not centred."""
    from PySide6.QtCore import Qt
    out = []
    for button in tab.link_buttons:
        name = button.text()
        if button.toolTip() or button.font().underline():
            out.append(f"{name!r} carries a tip, underlined, where a link "
                       f"carries none")
        if button.cursor().shape() != Qt.PointingHandCursor:
            out.append(f"{name!r} shows pointer {button.cursor().shape()}, "
                       f"not the hand")
        image = button.grab().toImage()
        w, h = image.width(), image.height()
        fill = image.pixelColor(w - 6, h // 2)
        ink = [x for x in range(3, w - 3)
               if any(sum(abs(a - b) for a, b in zip(
                   image.pixelColor(x, y).getRgb()[:3], fill.getRgb()[:3],
                   strict=True)) > 90 for y in range(h // 4, 3 * h // 4))]
        if not ink:
            out.append(f"{name!r} shows no words")
        elif ink[0] >= w - ink[-1]:
            out.append(f"{name!r}'s words start {ink[0]}px in and end "
                       f"{w - ink[-1]}px from the right: centred, where "
                       f"a link's words start from the left")
    return out


STEPS = (_follow_switch_sits_at_the_foot, _setup_columns_hold_their_shape,
         _share_panel_lines_up, _certificate_note_crosses_the_divide,
         _share_status_colours, _the_probe_paints_setup_status,
         _certificate_removal_waits_on_no_one,
         _a_folder_without_the_client_is_refused,
         _restore_dialog_frames_follow_the_rules,
         _archive_size_carries_its_tooltip,
         _archive_count_stays_off_the_ui_thread,
         _the_update_check_answers_off_the_window_thread,
         _window_size_restores_the_launch_size,
         _links_read_as_links)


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
        got = in_qt("checks.check_qt_setup:_check", scale=scale,
                    args=(tempfile.mkdtemp(prefix="qt_setup_"),))
        out.extend(f"at {scale:g}x: {c}" for c in got["failures"])
        said.extend(n for n in got["notes"] if n not in said)
    for text in said:
        note(text)
    return out


# A fault in an `__init__` that calls zero-argument `super()`, which a
# text fault cannot recompile: it wraps the method instead.

def _check_now_afloat():
    from ui_qt import setup_tab
    made = setup_tab.UpdatePanel.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.body.addStretch(1)

    setup_tab.UpdatePanel.__init__ = init


def _readings_unreserved():
    from ui_qt import setup_tab
    made = setup_tab.UpdatePanel.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.checked.setMinimumWidth(0)

    setup_tab.UpdatePanel.__init__ = init


FAULTS = [
    ("a link carrying a tip",
     "ui_qt.setup_tab:SetupTab._link_button",
     "        button.setCursor(Qt.PointingHandCursor)\n",
     "        set_tip(button, url)\n",
     "carries a tip"),
    ("a link's words centred",
     "ui_qt.theme:style_sheet",
     "QPushButton#link {{ text-align: left; padding: 0 10px; }}\n", "",
     "centred"),
    ("the defaults switch floats up",
     "ui_qt.setup_tab:SetupTab._restore_panel",
     "        second.addStretch(1)\n", "",
     "floated up"),
    ("the instructions squeezed",
     "ui_qt.setup_tab:SetupTab._instructions_panel",
     "        text.setFixedWidth(width + 2 * text.frameWidth())\n",
     "        text.setFixedWidth(width // 2)\n",
     "cut off"),
    ("Application Information held to its own height",
     "ui_qt.setup_tab:SetupTab._build",
     "        grid.addWidget(self._app_info_panel(), 2, 1)\n",
     "        grid.addWidget(self._app_info_panel(), 2, 1, Qt.AlignTop)\n",
     "ragged"),
    ("Share Game Data off its width",
     "ui_qt.setup_tab:SetupTab._share_panel",
     "        panel.setFixedWidth(SHARE_PANEL_WIDTH)\n",
     "        panel.setFixedWidth(SHARE_PANEL_WIDTH - 40)\n",
     "SHARE_PANEL_WIDTH"),
    ("the readings' width not reserved", _readings_unreserved, None, None,
     "it is reserved"),
    ("Check Now off the foot", _check_now_afloat, None, None,
     "their panels' foot"),
    ("a client path left unwrapped",
     "ui_qt.setup_tab:PathLabel._wrap",
     "        self.setText(view.wrap_path(\n"
     "            self.path, QFontMetrics(self.font()).horizontalAdvance, "
     "width))\n",
     "        self.setText(self.path)\n",
     "path reading"),
    ("the certificate note off the column's head",
     "ui_qt.setup_tab:SetupTab._build",
     "        right.addWidget(self.cert_note)\n",
     "        right.addWidget(self.cert_note, 0, Qt.AlignHCenter)\n",
     "right column's head"),
    ("the certificate note pinned under Restore Defaults",
     "ui_qt.setup_tab:SetupTab._build",
     "        right.addStretch(1)\n"
     "        self.cert_note = label(CERT_NOTE, self, tone=\"fg_dim\", "
     "wrap=True)\n",
     "        self.cert_note = label(CERT_NOTE, self, tone=\"fg_dim\", "
     "wrap=True)\n"
     "        self.cert_note.setFixedHeight(80)\n",
     "pushes Setup"),
    ("Delete Certificate first in the row",
     "ui_qt.setup_tab:SetupTab._setup_buttons",
     "        row.addLayout(danger)\n",
     "        row.insertLayout(0, danger)\n",
     "Setup Status' right edge"),
    ("the share line in no colour",
     "ui_qt.setup_tab:SetupTab.check_share",
     "        paint_text(self.share_status, tone)\n", "",
     "reads"),
    ("the probe on the window's thread",
     "ui_qt.setup_tab:SetupTab.check_status",
     "        threading.Thread(target=work, daemon=True,\n"
     "                         name=\"setup probe\").start()\n",
     "        work()\n",
     "window's thread"),
    ("an unanswered key left blank",
     "ui_qt.setup_tab:SetupTab._apply_status",
     "            text, tone = status.get(key, view.UNKNOWN)\n",
     "            text, tone = status.get(key, (\"\", \"fg_dim\"))\n",
     "Setup Status'"),
    ("the certificate removed unasked",
     "ui_qt.setup_tab:SetupTab.delete_cert",
     "        if not self.ask(CERT_DELETE, CERT_QUESTION):\n"
     "            return\n",
     "        self.ask(CERT_DELETE, CERT_QUESTION)\n",
     "without the user's yes"),
    ("the certificate removed mid-capture",
     "ui_qt.setup_tab:SetupTab.delete_cert",
     "        if manager is not None and manager.is_capturing():\n",
     "        if False:\n",
     "while a capture runs"),
    ("a folder without the client kept",
     "ui_qt.setup_tab:SetupTab.browse_client",
     "        if install is None:\n",
     "        if False:\n",
     "was kept as the client's"),
    ("the All/None row out of its half",
     "ui_qt.setup_tab:RestoreDialog._half",
     "        panel.body.addLayout(row)\n", "",
     "one inset sets both"),
    ("Rename leaves Replace unticked",
     "ui_qt.setup_tab:RestoreDialog._rename_cells",
     "            if on:\n                box.setChecked(True)\n", "",
     "ticked Replace"),
    ("a rename with no name let through",
     "ui_qt.setup_tab:RestoreDialog.apply",
     "            if error:\n", "            if False:\n",
     "with no name"),
    ("a finished restore left open",
     "ui_qt.setup_tab:RestoreDialog.apply",
     "        self.accept()\n", "",
     "left the dialog open"),
    ("the archive reading without its tip",
     "ui_qt.setup_tab:SetupTab.refresh_archive_sizes",
     "        self._archive_tip()\n", "",
     "no tooltip"),
    ("the archive counted on the window's thread",
     "ui_qt.setup_tab:SetupTab._count_archive",
     "        threading.Thread(target=work, daemon=True,\n"
     "                         name=\"archive count\").start()\n",
     "        work()\n",
     "on the UI thread"),
    ("the archive counted on every visit",
     "ui_qt.setup_tab:SetupTab._count_archive",
     "        if key in (self.archive_counted, self.archive_counting):\n"
     "            return\n", "",
     "not once"),
    ("GitHub asked on the window's thread",
     "ui_qt.setup_tab:UpdatePanel.check_now",
     "        threading.Thread(target=lambda: self.arrived.emit(fetch()),\n"
     "                         daemon=True, name=\"update check\").start()\n",
     "        self.arrived.emit(fetch())\n",
     "on the window's thread: the request"),
    ("the button left disabled after a check",
     "ui_qt.setup_tab:UpdatePanel._apply",
     "        self.button.setEnabled(True)\n", "",
     "enabled False"),
    ("Window Size does nothing",
     "ui_qt.setup_tab:SetupTab.restore_window_size",
     "            self.window.resize(self.window.default_size())\n",
     "            pass\n",
     "Window Size left"),
]
