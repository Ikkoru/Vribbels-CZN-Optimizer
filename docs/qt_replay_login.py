"""Watch a debug capture's login reach the Qt window, on screen, ten
times as fast as it was captured.

    python docs/qt_replay_login.py [log] [--speed N] [--no-seed]

The capture is replayed through the real addon (`replay_log.py`); its
Capture Log lines are then fed to the real reader and capture bridge on
the capture's own timing, quickened, and each reload the bridge decides on loads
the snapshot that had been saved by that line. `log` is as `replay_log`
takes it, the newest loose debug capture by default. The window starts
from the snapshot the program held when the log began (`--no-seed`:
from nothing, as a first capture does) and opens on the Checklist.

It runs over a scratch copy of `settings/`, removed on close: a tick or
a `Finished?` answer given while watching changes nothing of the
program's own. It takes no single-instance lock, so it runs beside the
program. It plays ten times as fast as captured (`SPEED`); `--speed 1`
plays at the captured pace. The login hold reads the same quickened
clock, so the reloads come where they would.

This is how a login is watched in the Qt build until it can start a
capture itself, which waits for its Capture tab.
"""

import argparse
import queue
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

DOCS = Path(__file__).resolve().parent
REPO = DOCS.parent
for path in (REPO, REPO / "Vribbels", DOCS):
    sys.path.insert(0, str(path))

import replay_log  # noqa: E402

# How many times faster than captured the login plays by default: a
# real login's pauses (loading screens, menus) are mostly waiting.
SPEED = 10.0


def _arguments(argv):
    parser = argparse.ArgumentParser(prog="qt_replay_login.py")
    parser.add_argument("log", nargs="?")
    parser.add_argument("--speed", type=float, default=SPEED)
    parser.add_argument("--no-seed", action="store_true")
    return parser.parse_args(argv)


def main(argv=None):
    opts = _arguments(sys.argv[1:] if argv is None else argv)
    if opts.speed <= 0:
        raise SystemExit("--speed must be above 0")
    from checks.check_qt_checklist_login import _KeepSaves

    found = replay_log.find_logs([opts.log] if opts.log else [])
    work = Path(tempfile.mkdtemp(prefix="qt_replay_login_"))
    kept = []
    made = replay_log._addon

    def keeping(folder, clock, lines, save):
        keep = _KeepSaves(lines, folder, work / "saves")
        kept.append(keep)
        return made(folder, clock, keep, save)

    print(f"replaying {', '.join(name for name, _l in found)} ...",
          flush=True)
    replay_log._addon = keeping
    try:
        with replay_log.replay(found=found, seed=not opts.no_seed) as run:
            seeded = run.folder / run.seeded if run.seeded else None
            saved = [Path(p) for keep in kept for p in keep.copies]
            return _watch(work, list(run.lines), saved, seeded, opts.speed)
    finally:
        replay_log._addon = made
        shutil.rmtree(work, ignore_errors=True)


def _watch(work, timed, saved, seeded, speed):
    """The window, on screen, fed `timed` [(when, Capture Log line)] at
    its own pace; `saved` the snapshots in the order the lines saved
    them, `seeded` the one held before the first."""
    from ui_qt import app as qt_app
    application = qt_app.make_application()

    from app_core import AppCore
    from capture import CaptureManager
    from capture.manager import SAVE_MARKER
    from checks._qt_harness import scratch_data
    from ui_qt.main_window import MainWindow

    data, defaults = scratch_data(work)
    core = AppCore(data, defaults)
    manager = CaptureManager(output_folder=str(work / "capture"),
                             log_callback=lambda *a, **k: None)
    seen = {"saves": 0}
    # A reload reads the snapshot saved by the line the feed has reached:
    # the replay has already written every one.
    manager.get_latest_capture = lambda: (
        saved[min(seen["saves"], len(saved)) - 1] if seen["saves"] and saved
        else seeded)
    window = MainWindow(core, capture_manager=manager, quiet=True)
    window.load_latest()
    window.show()
    window.tabs.setCurrentWidget(window.slots["checklist"].holder)

    # A line written before the addon's clock started has no time: it
    # goes out with the line before it, or the first timed one.
    first = next((at for at, _t in timed if at is not None), 0.0)
    held = first
    for index, (at, text) in enumerate(timed):
        held = held if at is None else at
        timed[index] = (held, text)
    start = time.monotonic()
    bridge = window.bridge
    bridge.clock = lambda: first + (time.monotonic() - start) * speed
    # The hold's timer waits the clock's seconds; at a speed, fewer.
    wait = bridge._hold.start
    bridge._hold.start = lambda ms: wait(max(1, int(ms / speed)))
    bridge.reloaded.connect(lambda: print(
        f"  reload {bridge.reloads}, after save {seen['saves']} of "
        f"{len(saved)}", flush=True))

    pipe = queue.Queue()

    def stdout():
        while True:
            item = pipe.get()
            if item is None:
                return
            yield item

    manager.proxy_process = SimpleNamespace(stdout=stdout(), poll=lambda: 0)

    def feed():
        for at, text in timed:
            delay = (at - first) / speed - (time.monotonic() - start)
            if delay > 0:
                time.sleep(delay)
            if SAVE_MARKER in text:
                seen["saves"] += 1
            pipe.put(text + "\n")
        pipe.put(None)
        print("the login has played to its end; close the window when "
              "done", flush=True)

    threading.Thread(target=manager._read_proxy_output, daemon=True,
                     name="proxy reader").start()
    threading.Thread(target=feed, daemon=True, name="replay feed").start()
    span = (timed[-1][0] - first) / speed if timed else 0
    print(f"{len(timed)} lines and {len(saved)} saves over {span:.0f} s",
          flush=True)
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
