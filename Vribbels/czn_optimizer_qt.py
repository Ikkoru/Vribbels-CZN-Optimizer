#!/usr/bin/env python3
"""Vribbels -- CZN Memory Fragment optimizer, the Qt (PySide6) shell.

    python czn_optimizer_qt.py                 the program
    python czn_optimizer_qt.py --mockup NAME   a mockup (`ui_qt/mockups.py`)
        [--shot FILE]                          ... rendered offscreen to a PNG
        [--level NAME=PX ...]                  ... with a spacing level tried
    python czn_optimizer_qt.py --scale 150%    this run at a UI scale, the
                                               saved setting untouched
    python czn_optimizer_qt.py --look NAME     this run in another look
        [--look KEY=VALUE ...]                 (`ui_qt/theme.py`, LOOKS),
                                               program or mockup alike;
                                               --level works in both too

The port of `czn_optimizer_gui.py` (`plan_qt_port.md`). The two are two
programs over the same `settings/` and `snapshots/`, kept apart by the
same single-instance lock; they never run in one process.

**Nothing at module level but imports that do nothing.** A frozen
build's optimizer workers are this executable started again by
`multiprocessing`, and `freeze_support()`, the first statement under
`__main__`, turns those launches into workers before `main()` runs.
Every side effect -- the data check, the lock, the Administrator
prompt, Qt itself -- is inside `main()`, so a worker never takes the
lock or opens a window. Import order inside `main()` matters too: the
game data's text check comes before anything imports `game_data`, as a
syntax error there is raised during that import.
"""

import argparse
import sys
import time


def _arguments(argv):
    parser = argparse.ArgumentParser(prog="czn_optimizer_qt.py")
    parser.add_argument("--mockup", metavar="NAME")
    parser.add_argument("--shot", metavar="FILE")
    parser.add_argument("--level", action="append", default=[],
                        metavar="NAME=PX")
    parser.add_argument("--look", action="append", default=[],
                        metavar="NAME|KEY=VALUE")
    # Choices, not any word: `scale_choices.parse` reads an unknown one
    # as 100% without a word.
    from scale_choices import SCALE_CHOICES
    parser.add_argument("--scale", choices=SCALE_CHOICES)
    # Relayed across a UAC relaunch (`launch.DEV_FLAG`).
    parser.add_argument("--dev", action="store_true")
    return parser.parse_args(argv)


def _trials(opts):
    """`--look` and `--level`, for this run only; before the
    application is made, which reads both from the environment
    (`theme.LOOK_ENV`, `spacing.LEVELS_ENV`)."""
    import os

    from ui_qt import spacing, theme
    if opts.look:
        os.environ[theme.LOOK_ENV] = ",".join(opts.look)
    if opts.level:
        os.environ[spacing.LEVELS_ENV] = ",".join(opts.level)


def _mockup(opts):
    """`--mockup`: no data, no lock, no prompt."""
    from ui_qt import app as qt_app
    if opts.shot:
        qt_app.use_offscreen()
    if opts.scale:
        qt_app.use_scale(opts.scale)
    _trials(opts)
    application = qt_app.make_application()
    from ui_qt import mockups
    if opts.mockup not in mockups.MOCKUPS:
        print(f"no mockup {opts.mockup!r}; there are: "
              f"{', '.join(mockups.MOCKUPS)}", file=sys.stderr)
        return 2
    widget = mockups.build(opts.mockup)
    if opts.shot:
        written = mockups.shoot(widget, opts.shot)
        print(opts.shot if written else f"could not write {opts.shot}")
        return 0 if written else 1
    widget.show()
    return application.exec()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts = _arguments(argv)
    if opts.mockup:
        return _mockup(opts)

    import launch
    # The elevated copy is the one that captures, and it does not
    # inherit the launcher's environment.
    launch.adopt_dev_flag(sys.argv)

    from game_data_validator import check_data_files
    if not check_data_files():
        return 1

    from ui_qt import app as qt_app
    # Before the application exists: Qt reads the scale once.
    qt_app.use_scale(opts.scale or launch.saved_ui_scale())

    # Held in a global: the lock is the socket, and collecting it frees
    # the port.
    global _instance_lock
    _instance_lock = launch.acquire_single_instance_lock()
    if _instance_lock is None:
        launch.win_message(launch.ALREADY_RUNNING_TITLE,
                           launch.ALREADY_RUNNING_TEXT,
                           launch.MB_OK | launch.MB_ICONWARNING)
        return 0
    if sys.platform == "win32" and not launch.is_admin():
        if launch.ask_to_elevate():
            return 0
    if sys.platform == "win32":
        launch.offer_hosts_restore(launch.win_message, launch.is_admin)

    data_dir = launch.user_data_dir()
    qt_app.install_error_hooks(data_dir)
    _trials(opts)
    application = qt_app.make_application()

    import perf_log
    from app_core import AppCore
    from capture import OUTPUT_DIR, CaptureManager
    from ui_qt.main_window import MainWindow
    core = AppCore(data_dir, launch.defaults_dir())
    manager = CaptureManager(output_folder=OUTPUT_DIR,
                             log_callback=lambda *a, **k: None)
    window = MainWindow(core, capture_manager=manager)
    application.commitDataRequest.connect(window.session_ending)
    window.load_latest()
    window.show()
    perf_log.log("startup:TOTAL",
                 secs=time.perf_counter() - core.started_at)
    window.after_show()
    return application.exec()


_instance_lock = None


if __name__ == "__main__":
    # First: in a frozen build, an optimizer worker is this executable
    # started again, and this turns that launch into the worker.
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
