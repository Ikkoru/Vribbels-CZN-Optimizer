"""A Qt tab rendered without reaching the screen and saved as a PNG;
the live settings are never touched.

    python checks/qt_shot.py TAB OUT.png [--scale 1.5] [--select NAME]
                                         [--look NAME|KEY=VALUE ...]
                                         [--level NAME=PX ...] [--real]
    python checks/qt_shot.py all OUT_FOLDER [same options]
    python checks/qt_shot.py --list

The window is built as the checks build it (`_qt_harness.in_qt`): a
quiet `MainWindow` over a scratch copy of `settings/` and the newest
snapshot, at the design size (`views.shell.WINDOW_W` x `WINDOW_H`), at
the UI scale given (1 by default). `TAB` is a tab's key, as `--list`
prints them; `all` writes every tab as `<key>.png` into a folder.
`--select NAME` picks a row in the tab's list first, by its first
cell's words: a combatant's name on Combatants and Epione. `--look`
paints it in another look (`ui_qt/theme.py`,
`LOOKS`). The image is the whole window, at the scale's pixels.

Offscreen by default. **`--real` renders on the Windows platform**, the
window hidden (`WA_DontShowOnScreen`) and placed on a 100% monitor:
the offscreen platform loads no variable font, so only `--real` draws
Segoe UI Variable, the program's face, rather than its fallback. On a
desktop with no 100% monitor the image comes at the primary monitor's
scale.

For looking at a tab, a mockup's successor or a style change without
opening the program; a measurement belongs in a check instead.
`checks/qt_shot_diff.py` says where two `all` folders differ: a style
change's proof that it moved nothing it was not meant to.
"""

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

# Run as a script: `checks` is importable from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from checks._harness import add_source_to_path, newest_snapshot
from checks._qt_harness import (REAL_ENV, in_qt, pump, require_qt,
                                scratch_data)


SETTLE_MS = 1500


def _window(work):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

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
    # The snapshot was loaded past the window, so it scores the
    # fragments as its own loads do; unscored, every GS reads 0.
    window.rescore()
    if os.environ.get(REAL_ENV):
        window.setAttribute(Qt.WA_DontShowOnScreen, True)
        for screen in QApplication.screens():
            if screen.devicePixelRatio() == 1.0:
                window.setScreen(screen)
                window.move(screen.geometry().topLeft())
                break
    window.show()
    window.resize(shell.WINDOW_W, shell.WINDOW_H)
    return window


def _keys(work):
    """The tab keys, in the window's order."""
    return list(_window(work).slots)


def _grab(window, key, out, select):
    window.tabs.setCurrentWidget(window.slots[key].holder)
    pump()
    tab = window.build_tab(key)
    # A tab finishes its first fill over several event-loop turns (the
    # Memory Fragments' bands in slices, their labels laid out after):
    # at 100 ms its Units labels still showed one character each.
    pump(SETTLE_MS)
    if select:
        chooser = getattr(getattr(tab, "list", None), "select_key", None)
        if chooser is None:
            return {"error": f"the {key} tab has no list to select in"}
        model = tab.list.model()
        key = next((key for key, cells in zip(
            model.keys, model.cells, strict=True) if cells[0][0] == select),
            None)
        if key is None or not chooser(key):
            return {"error": f"no row of the {key} tab's list reads "
                             f"{select}"}
        pump(100)
    image = window.grab()
    if not image.save(out):
        return {"error": f"could not write {out}"}
    return {"saved": out, "size": [image.width(), image.height()]}


def _shoot(work, key, out, select):
    """Render tab `key` to `out` (every tab into the folder `out` for
    `all`); what was written, or why not."""
    window = _window(work)
    if key == "all":
        Path(out).mkdir(parents=True, exist_ok=True)
        saved = [_grab(window, each, str(Path(out) / f"{each}.png"), None)
                 for each in window.slots]
        bad = [s["error"] for s in saved if "error" in s]
        if bad:
            return {"error": "; ".join(bad)}
        return {"saved": out, "size": saved[0]["size"]}
    if key not in window.slots:
        return {"error": f"no tab {key!r}; tabs: {', '.join(window.slots)}"}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    return _grab(window, key, out, select)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="qt_shot.py")
    parser.add_argument("tab", nargs="?")
    parser.add_argument("out", nargs="?")
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--select")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--look", action="append", default=[])
    parser.add_argument("--level", action="append", default=[])
    parser.add_argument("--real", action="store_true")
    opts = parser.parse_args(argv)
    require_qt()
    add_source_to_path()
    # The child process reads them in `app.make_application` and
    # `_qt_harness._child`.
    if opts.look:
        os.environ["VRIBBELS_QT_LOOK"] = ",".join(opts.look)
    if opts.level:
        os.environ["VRIBBELS_QT_LEVELS"] = ",".join(opts.level)
    if opts.real:
        os.environ[REAL_ENV] = "1"
    work = tempfile.mkdtemp(prefix="qt_shot_")
    try:
        if opts.list:
            print("\n".join(in_qt("checks.qt_shot:_keys", args=(work,))))
            return 0
        if not (opts.tab and opts.out):
            parser.error("TAB and OUT are needed (or --list)")
        out = str(Path(opts.out).resolve())
        got = in_qt("checks.qt_shot:_shoot", scale=opts.scale,
                    args=(work, opts.tab, out, opts.select))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if "error" in got:
        print(got["error"], file=sys.stderr)
        return 1
    print(f"{got['saved']} ({got['size'][0]}x{got['size'][1]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
