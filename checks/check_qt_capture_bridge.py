"""A debug capture, replayed through the Qt shell's capture bridge.

The capture's reader runs on a thread of its own and must never wait
for the window (`ui_qt/capture_bridge.py`). The bridge turns its
callbacks into queued signals; what can go wrong without a word:

- **A reload off the window's thread**, which Qt does not forbid and
  which corrupts a widget now and then, never twice the same way.
- **A reload per save of a login**: a login saves a dozen times in a few
  seconds, and a window reloading on each shows its tabs going back and
  forth. One reload, once the saves stop or the login has run
  `LOGIN_MAX_S`.
- **Lines out of order, or lost**, between the thread and the window.
- **An `Upgraded` line shown raw**, with its `[pid=]` marker and without
  the potentials it is held back to be completed with.

The smallest debug capture in `Vribbels/snapshots/` is replayed through
the real addon (`docs/replay_log.py`) into a scratch folder; its lines
then go through the real reader, on a thread, line by line, into a
window over a copy of the settings, offscreen. The bridge's clock is
the log's own, so the login hold decides as it did at the time; the
hold's timer is fired when that clock passes the moment it was set for.
"""

import sys

from ._harness import REPO_ROOT, Skip, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "the Qt capture bridge, on a replayed capture"

# How far past the moment a held reload is due it may run: the step
# between one line's time and the next.
SLACK_S = 0.01


def _smallest_capture():
    """The loose debug capture with the least in it: every save of a
    long one is a reload, and this needs a login's worth, not hours."""
    sys.path.insert(0, str(REPO_ROOT / "docs"))
    import replay_log
    loose = sorted(replay_log.SNAPSHOTS.glob("websocket_debug_*.jsonl.gz"),
                   key=lambda p: p.stat().st_size)
    return loose[0].name if loose else None


def _with_upgrade(timed, folder):
    """`timed` with an `Upgraded` line for a fragment the capture saved,
    just ahead of the last save, as the addon prints one: the captures
    on hand may hold no upgrade. None where the capture saved nothing."""
    from capture.manager import SAVE_MARKER
    from optimizer import GearOptimizer
    saved = sorted(folder.glob("memory_fragments_*.json"))
    last = max((i for i, (_at, text) in enumerate(timed)
                if SAVE_MARKER in text), default=None)
    if not saved or last is None:
        return None
    held = GearOptimizer()
    held.load_data(str(saved[-1]))
    if not held.fragments:
        return None
    pid = held.fragments[0].id
    line = f"[LIVE] Upgraded a fragment +3 [pid={pid}]"
    return timed[:last] + [(timed[last][0], line)] + timed[last:]


class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def _reference(manager_class, folder, texts):
    """What the reader shows and holds back for these lines, read with
    no window at all: [line], [held Upgraded line]."""
    from types import SimpleNamespace
    shown = []
    manager = manager_class(output_folder=str(folder),
                            log_callback=lambda line, *_a, **_k:
                            shown.append(line))
    manager.proxy_process = SimpleNamespace(
        stdout=iter(t + "\n" for t in texts), poll=lambda: 0)
    manager._read_proxy_output()
    held = []
    while not manager.pending_upgrade_lines.empty():
        held.append(manager.pending_upgrade_lines.get_nowait()[0])
    return shown, held


def _drive(work, name):
    import queue
    import threading
    from types import SimpleNamespace

    sys.path.insert(0, str(REPO_ROOT / "docs"))
    import login_hold
    import replay_log
    from app_core import AppCore
    from capture import CaptureManager
    from ui_qt.main_window import MainWindow

    found = replay_log.find_logs([name])
    with replay_log.replay(found=found) as run:
        timed = _with_upgrade(list(run.lines), run.folder) or list(run.lines)
        texts = [text for _at, text in timed]
        want_shown, want_held = _reference(CaptureManager, run.folder,
                                           texts)

        data, defaults = scratch_data(work)
        core = AppCore(data, defaults)
        manager = CaptureManager(output_folder=str(run.folder),
                                 log_callback=lambda *a, **k: None)
        window = MainWindow(core, capture_manager=manager, quiet=True)
        bridge = window.bridge
        clock = _Clock()
        bridge.clock = clock

        main = threading.get_ident()
        shown, upgraded, reloads, off_thread = [], [], [], []
        bridge.line.connect(lambda text, *_r: shown.append(text))
        bridge.upgraded.connect(
            lambda text, _tag, _stamp, _beats:
            upgraded.append((text, bridge.reloads)))
        reload = bridge._reload
        during = []

        def watched():
            if threading.get_ident() != main:
                off_thread.append(clock.now)
            reloads.append(clock.now)
            reload()
            # Only on the window's thread: on the reader's, feeding the
            # pipe would wait on the thread that reads it.
            if during and threading.get_ident() == main:
                # A save that lands while the reload runs, delivered by a
                # reload that pumps events (a tab redrawing): the bridge
                # owes one more reload for it.
                pipe.put(during.pop() + "\n")
                pipe.join()
                settle()

        bridge._reload = watched

        # The reader's pipe: one line at a time, and `join` returns once
        # the reader has handled the line and asked for the next.
        pipe = queue.Queue()

        def stdout():
            while True:
                item = pipe.get()
                if item is None:
                    pipe.task_done()
                    return
                yield item
                pipe.task_done()

        manager.proxy_process = SimpleNamespace(stdout=stdout(),
                                                poll=lambda: 0)
        reader = threading.Thread(target=manager._read_proxy_output,
                                  daemon=True, name="proxy reader")
        reader.start()

        def settle():
            for _ in range(3):
                pump()

        def fire_holds(until):
            while (bridge._hold.isActive() and bridge.hold_until is not None
                   and bridge.hold_until <= until):
                clock.now = bridge.hold_until
                bridge._hold.stop()
                bridge._consider()
                settle()

        for at, text in timed:
            fire_holds(at)
            clock.now = at
            pipe.put(text + "\n")
            pipe.join()
            settle()
        fire_holds(clock.now + login_hold.LOGIN_MAX_S + 1)
        # One save more, and another while its reload runs.
        from capture.manager import SAVE_MARKER
        clock.now += login_hold.LOGIN_MAX_S + 5
        before = len(reloads)
        during.append(SAVE_MARKER)
        pipe.put(SAVE_MARKER + "\n")
        pipe.join()
        settle()
        settle()
        late_reloads = len(reloads) - before
        pipe.put(None)
        pipe.join()
        reader.join(10)
        settle()
        fire_holds(clock.now + login_hold.LOGIN_MAX_S + 1)
        owed = bridge.wanted or bridge._hold.isActive()
        kept = bridge.last_upgrade is not None
        window.close()

    return {
        "kept": kept, "late_reloads": late_reloads,
        "timed": timed, "shown": shown, "want_shown": want_shown,
        "want_held": want_held, "upgraded": upgraded, "reloads": reloads,
        "off_thread": off_thread, "owed": owed,
        "quiet": login_hold.LOGIN_QUIET_S, "max": login_hold.LOGIN_MAX_S,
    }


def _bursts(timed, quiet, cap):
    """Each login's moment and the moment its hold should release: once
    its saves go quiet, or at the cap. [(login, release, saved)]."""
    from capture.manager import LOGIN_MARKER, SAVE_MARKER
    out = []
    logins = [at for at, text in timed if LOGIN_MARKER in text]
    saves = [at for at, text in timed if SAVE_MARKER in text]
    for login in logins:
        mine = [s for s in saves if s >= login]
        last = None
        for s in mine:
            if s > login + cap:
                break
            if last is not None and s - last >= quiet:
                break
            last = s
        if last is None:
            out.append((login, None, False))
            continue
        out.append((login, min(last + quiet, login + cap), True))
    return out


def run():
    require_qt()
    import tempfile
    name = _smallest_capture()
    if name is None:
        raise Skip("no debug capture in Vribbels/snapshots/ to replay")
    got = in_qt("checks.check_qt_capture_bridge:_drive",
                args=(tempfile.mkdtemp(), name))
    failures = []
    if got["off_thread"]:
        failures.append(
            f"{len(got['off_thread'])} reload(s) ran off the window's "
            f"thread: the bridge called the window from the reader's "
            f"thread instead of queueing a signal")
    if got["shown"] != got["want_shown"]:
        first = next((i for i, (a, b) in enumerate(
            zip(got["shown"], got["want_shown"], strict=False)) if a != b),
            min(len(got["shown"]), len(got["want_shown"])))
        failures.append(
            f"the window was shown {len(got['shown'])} lines where the "
            f"reader gives {len(got['want_shown'])}; first difference at "
            f"line {first}: lines lost or reordered between the reader's "
            f"thread and the window")
    marked = [t for t in got["shown"] if "[SYNC]" in t]
    if marked:
        failures.append(f"a marker reached the Capture Log: {marked[0]!r}")
    raw = [t for t, _n in got["upgraded"] if "[pid=" in t]
    if raw:
        failures.append(f"an Upgraded line was shown with its [pid=] "
                        f"marker, not completed: {raw[0]!r}")
    if len(got["upgraded"]) != len(got["want_held"]):
        failures.append(
            f"{len(got['want_held'])} Upgraded line(s) were held for a "
            f"reload and {len(got['upgraded'])} reached the window")
    if not got["want_held"]:
        note("the replay held no Upgraded line, so their completion "
             "went unread")
    elif got["upgraded"] and not got["kept"]:
        failures.append("the Upgraded line's fragment was not found in "
                        "the reloaded snapshot: its potentials could "
                        "not be added")
    early = [t for t, n in got["upgraded"] if n == 0]
    if early:
        failures.append(f"an Upgraded line was completed before any "
                        f"reload, from the snapshot before its upgrade: "
                        f"{early[0]!r}")
    reloads = got["reloads"]
    for login, release, saved in _bursts(got["timed"], got["quiet"],
                                         got["max"]):
        if release is None:
            continue
        inside = [r for r in reloads if login < r < release - 1e-9]
        if inside:
            failures.append(
                f"a login at {login:.2f} reloaded at {inside[0]:.2f}, "
                f"before its saves went quiet (due {release:.2f}): the "
                f"tabs reload once per save of a login")
        if saved and not any(release - 1e-9 <= r <= release + SLACK_S
                             for r in reloads):
            failures.append(
                f"a login at {login:.2f} whose saves went quiet at "
                f"{release:.2f} was not reloaded then (reloads near it: "
                f"{[round(r, 2) for r in reloads if abs(r - release) < 15]})")
    if got["late_reloads"] != 2:
        failures.append(
            f"a save that landed while a reload ran was followed by "
            f"{got['late_reloads'] - 1} more reload(s), not one: the "
            f"tabs keep the file as it was before that save")
    if got["owed"]:
        failures.append("the replay ended with a reload still owed: the "
                        "last saves never reached the tabs")
    if not reloads:
        failures.append("the replay saved and nothing was reloaded")
    return failures


def _reload_on_reader():
    """The save callback calling the reload straight from the reader's
    thread. A function, not a text fault: `CaptureBridge.__init__`
    calls `super()`, which a definition compiled outside its class
    cannot."""
    from ui_qt import capture_bridge

    class Direct(capture_bridge.CaptureBridge):
        def __init__(self, manager, *args, **kwargs):
            super().__init__(manager, *args, **kwargs)
            manager.live_update_callback = self.reload_now

    capture_bridge.CaptureBridge = Direct


FAULTS = [
    ("the hold ignored",
     "ui_qt.capture_bridge:CaptureBridge._consider",
     "        if login_hold.decide(now, self.login_began,\n"
     "                             self.last_save_at) == login_hold.RELOAD:",
     "        if True:",
     "before its saves went quiet"),
    ("a reload on the reader's thread", _reload_on_reader, None, None,
     "off the window's thread"),
    ("Upgraded lines not completed",
     "ui_qt.capture_bridge:CaptureBridge._drain_upgraded",
     "            text, beats, kept = upgraded_line.augment(self.host, line)\n",
     "            text, beats, kept = line, False, None\n",
     "with its [pid=] marker"),
    ("held Upgraded lines never drained",
     "ui_qt.capture_bridge:CaptureBridge.reload_now",
     "            self._drain_upgraded()\n",
     "",
     "reached the window"),
    ("saves during a reload dropped",
     "ui_qt.capture_bridge:CaptureBridge.reload_now",
     "        if self.wanted:\n            self._soon()\n",
     "",
     "landed while a reload ran"),
    ("a log line dropped",
     "ui_qt.capture_bridge:CaptureBridge._log",
     "        self.line.emit(str(msg), tag, stamp)\n",
     "        if tag != \"info\":\n"
     "            self.line.emit(str(msg), tag, stamp)\n",
     "lost or reordered"),
]
