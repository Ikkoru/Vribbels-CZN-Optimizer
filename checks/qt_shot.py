"""A Qt tab rendered offscreen and saved as a PNG: nothing reaches the
screen, and the live settings are never touched.

    python checks/qt_shot.py TAB OUT.png [--scale 1.5] [--select NAME]
                                         [--look NAME|KEY=VALUE ...]
                                         [--level NAME=PX ...]
    python checks/qt_shot.py --list

The window is built as the checks build it (`_qt_harness.in_qt`): a
quiet `MainWindow` over a scratch copy of `settings/` and the newest
snapshot, at the design size (`views.shell.WINDOW_W` x `WINDOW_H`), at
the UI scale given (1 by default). `TAB` is a tab's key, as `--list`
prints them. `--select NAME` picks a row in the tab's list first (a
combatant's name on Combatants). `--look` paints it in another look
(`ui_qt/theme.py`, `LOOKS`). The image is the whole window, at the
scale's pixels.

For looking at a tab, a mockup's successor or a style change without
opening the program; a measurement belongs in a check instead.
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
from checks._qt_harness import in_qt, pump, require_qt, scratch_data


def _window(work):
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
    window.show()
    window.resize(shell.WINDOW_W, shell.WINDOW_H)
    return window


def _keys(work):
    """The tab keys, in the window's order."""
    return list(_window(work).slots)


def _shoot(work, key, out, select):
    """Render tab `key` to `out`; what was shown, or why not."""
    window = _window(work)
    if key not in window.slots:
        return {"error": f"no tab {key!r}; tabs: {', '.join(window.slots)}"}
    window.tabs.setCurrentWidget(window.slots[key].holder)
    pump()
    tab = window.build_tab(key)
    pump(100)
    if select:
        chooser = getattr(getattr(tab, "list", None), "select_key", None)
        if chooser is None:
            return {"error": f"the {key} tab has no list to select in"}
        chooser(select)
        pump(100)
    image = window.grab()
    if not image.save(out):
        return {"error": f"could not write {out}"}
    return {"saved": out, "size": [image.width(), image.height()]}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="qt_shot.py")
    parser.add_argument("tab", nargs="?")
    parser.add_argument("out", nargs="?")
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--select")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--look", action="append", default=[])
    parser.add_argument("--level", action="append", default=[])
    opts = parser.parse_args(argv)
    require_qt()
    add_source_to_path()
    # The child process reads them in `app.make_application`.
    if opts.look:
        os.environ["VRIBBELS_QT_LOOK"] = ",".join(opts.look)
    if opts.level:
        os.environ["VRIBBELS_QT_LEVELS"] = ",".join(opts.level)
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
