"""The Qt shell's checks: their Qt work in a process of its own.

    result = in_qt("checks.check_x:_measure", scale=1.25, args=(...))

runs `_measure(*args)` in a new Python process that has an offscreen
`QApplication` (`ui_qt.app.use_offscreen`: a 1920x1080 screen, the
system's fonts) at the UI scale `scale`, and hands back what it
returned, which must be JSON. Why a process per call:

- **Qt reads the scale once**, when the application is made, so one
  process is one scale.
- **The run's other checks build Tk windows.** Tk and Qt in one
  process share nothing and fight over the thread's message queue;
  `run_all` itself never imports PySide6.

**A fault reaches the child.** `faults.py` breaks code by rebinding it
in its own process, which a child would not see: it names the fault in
`FAULT_ENV`, and the child applies the same fault before it runs
(`faults.apply`), so a check whose work is all in the child is proven
like any other.

`require_qt()` first: where PySide6 is not installed, a Qt check skips
with a note rather than failing a checkout that only runs the Tk
program.
"""

import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

# Run as a script, the child: `checks` is importable from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from checks._harness import SOURCE_ROOT, Skip, add_source_to_path

# "<check module> <fault index>", set by `faults.py` around a faulted run.
FAULT_ENV = "VRIBBELS_QT_FAULT"
# Set by `qt_shot.py --real`: the child renders on the real platform,
# its windows hidden. Never by a check, whose readings are offscreen's.
REAL_ENV = "VRIBBELS_QT_REAL"
RESULT = "@@qt-result "
TIMEOUT_S = 300


class QtChildError(Exception):
    """The child process raised, or died: the message holds its
    traceback, or the tail of what it printed."""


def qt_available():
    return importlib.util.find_spec("PySide6") is not None


def require_qt():
    """Skip the calling check where PySide6 is not installed."""
    if not qt_available():
        raise Skip("PySide6 is not installed, so the Qt shell cannot be "
                   "built here (pip install PySide6)")


def in_qt(target, *, scale=1.0, args=(), timeout=TIMEOUT_S):
    """`target` ("module:function") run in an offscreen Qt process at
    `scale`, with `args`; its JSON result. Raises `QtChildError` where
    the child raised or died."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8",
               QT_SCALE_FACTOR=str(scale))
    env.pop("QT_QPA_PLATFORM", None)
    try:
        done = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), target,
             json.dumps(list(args))],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", env=env, cwd=str(SOURCE_ROOT),
            timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise QtChildError(f"{target} at {scale}x did not finish in "
                           f"{timeout}s") from exc
    for line in reversed(done.stdout.splitlines()):
        if line.startswith(RESULT):
            answer = json.loads(line[len(RESULT):])
            if "error" in answer:
                raise QtChildError(f"{target} at {scale}x raised:\n"
                                   f"{answer['error']}")
            return answer["value"]
    tail = (done.stderr or done.stdout).strip().splitlines()[-6:]
    raise QtChildError(f"{target} at {scale}x died (exit "
                       f"{done.returncode}): " + " / ".join(tail))


def scratch_data(work):
    """A data folder in `work` for a window: a copy of the live
    `settings/` and of `default_settings/`, so nothing the window's
    startup writes (a repair, a sync, a first launch) reaches either.
    Returns (data_dir, defaults_dir)."""
    work = Path(work)
    live = SOURCE_ROOT / "settings"
    if live.exists():
        shutil.copytree(live, work / "settings",
                        ignore=shutil.ignore_patterns("backups"))
    else:
        (work / "settings").mkdir(parents=True)
    defaults = work / "default_settings"
    shutil.copytree(SOURCE_ROOT / "default_settings", defaults)
    return work, defaults


def pump(ms=0):
    """Run the event loop for `ms` milliseconds, or until it is idle."""
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
    if ms <= 0:
        QCoreApplication.processEvents(QEventLoop.AllEvents)
        return
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_until(predicate, ms=5000, step=10):
    """Pump events until `predicate()` holds or `ms` pass; whether it
    held."""
    import time
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        if predicate():
            return True
        pump(step)
    return bool(predicate())


def rect(widget, root=None):
    """`widget`'s geometry as [x, y, width, height], relative to `root`
    (its window by default)."""
    root = root or widget.window()
    top_left = widget.mapTo(root, widget.rect().topLeft())
    return [top_left.x(), top_left.y(), widget.width(), widget.height()]


def model_rows(model, columns=None):
    """A Qt item model's display text, row by row."""
    from PySide6.QtCore import Qt
    columns = range(model.columnCount()) if columns is None else columns
    return [[model.data(model.index(row, col), Qt.DisplayRole)
             for col in columns] for row in range(model.rowCount())]


# -------------------- the child --------------------

def _apply_fault():
    named = os.environ.get(FAULT_ENV)
    if not named:
        return
    check, index = named.split()
    from checks import faults
    module = importlib.import_module(f"checks.{check}")
    faults.apply(module.FAULTS[int(index)], module)


def _child(target, args):
    add_source_to_path()
    from ui_qt import app as qt_app
    # `qt_shot.py --real` alone renders on the real platform, which
    # has the fonts the offscreen one cannot load (a variable face).
    if not os.environ.get(REAL_ENV):
        qt_app.use_offscreen()
    _apply_fault()
    # After the fault, so a fault in the application's own making is
    # in force when it is made.
    application = qt_app.make_application()
    module_name, _, name = target.partition(":")
    try:
        value = getattr(importlib.import_module(module_name), name)(*args)
    finally:
        # Load-bearing: the child leaves by `os._exit`, which skips the
        # optimizer's atexit shutdown of its worker pool, and the
        # workers inherit this process's stdout. Left running they hold
        # the pipe open, and `in_qt` waits on it past its timeout.
        parallel = sys.modules.get("optimizer.parallel")
        if parallel is not None:
            parallel._shutdown_pool()
    for widget in application.topLevelWidgets():
        widget.close()
    return value


if __name__ == "__main__":
    try:
        result = {"value": _child(sys.argv[1], json.loads(sys.argv[2]))}
    except Exception:                                   # noqa: BLE001
        result = {"error": traceback.format_exc()}
    print(RESULT + json.dumps(result), flush=True)
    # Past Qt's teardown, which can crash on a window a check left half
    # made: the verdict is already out.
    os._exit(0)
