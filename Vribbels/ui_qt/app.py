"""The QApplication: the UI scale, the theme, the error log's hooks.

**The UI scale is `QT_SCALE_FACTOR`**, which Qt reads once, when the
application is made: `use_scale` must run before `make_application`.
It multiplies what the system's own display scaling already gives, per
monitor, so a window dragged to a screen of another DPI re-lays itself
out at once. Everything this program lays out is in logical pixels and
never knows the factor.
"""

import os
import sys

from PySide6.QtCore import QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

import error_log
import scale_choices

from . import spacing, theme

APP_NAME = "Vribbels CZN Optimizer (Ikkoru)"
SCALE_ENV = "QT_SCALE_FACTOR"


def use_scale(word):
    """Ask Qt for the UI scale `word` ("125%"); before the application
    exists, or it is not read. Returns the factor."""
    factor = scale_choices.parse(word)
    os.environ[SCALE_ENV] = str(factor)
    return factor


OFFSCREEN_SCREEN = (1920, 1080)


def use_offscreen(size=OFFSCREEN_SCREEN):
    """Render without a screen (`QT_QPA_PLATFORM=offscreen`), for a
    check or a `--shot`; before the application exists.

    The offscreen platform has a fixed 800x800 screen and finds no
    fonts of its own, so this gives it a screen of `size` -- the
    window is sized against it -- and the system's font folder.
    The screen goes in a JSON file whose path Qt reads from the
    platform's options, which it splits on ":": a drive letter's colon
    breaks the path (Qt aborts), so it is given relative to the working
    folder. On another drive than the working folder there is no such
    path, and the platform keeps its own screen.
    """
    import json
    import tempfile
    width, height = size
    folder = os.path.join(tempfile.gettempdir(), "vribbels_qt_offscreen")
    os.makedirs(folder, exist_ok=True)
    config = os.path.join(folder, "screens.json")
    with open(config, "w", encoding="utf-8") as handle:
        json.dump({"screens": [{"name": "offscreen", "x": 0, "y": 0,
                                "width": width, "height": height,
                                "logicalDpi": 96, "logicalBaseDpi": 96,
                                "dpr": 1}]}, handle)
    platform = "offscreen"
    try:
        relative = os.path.relpath(config).replace("\\", "/")
    except ValueError:
        relative = None
    if relative is not None and ":" not in relative:
        platform += f":configfile={relative}"
    os.environ["QT_QPA_PLATFORM"] = platform
    fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    if os.path.isdir(fonts):
        os.environ.setdefault("QT_QPA_FONTDIR", fonts)
    return platform


def _on_qt_message(kind, context, message):
    """Qt's own warnings and errors: a critical or fatal one into the
    error log, the rest to stderr as Qt would print them. Qt reports a
    broken signal connection or a painter misuse here and carries on,
    which in a windowed build nobody sees."""
    if kind in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
        error_log.note(f"Qt: {message}")
    try:
        if sys.stderr is not None:
            print(message, file=sys.stderr)
    except Exception:                                    # noqa: BLE001
        pass


def install_error_hooks(data_dir):
    """Every uncaught exception -- the main thread's, any other
    thread's, and one raised in a slot, which PySide6 hands to
    `sys.excepthook` -- and Qt's critical messages, into
    `settings/error_log.txt`. Before any window is built: the build is
    windowed, so an error with no hook goes to a stderr that does not
    exist."""
    error_log.configure(data_dir)
    error_log.install_hooks(None)
    qInstallMessageHandler(_on_qt_message)


def make_application(argv=None):
    """The application, themed. `use_scale` first."""
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        _passthrough())
    app = QApplication.instance() or QApplication(
        list(argv) if argv is not None else sys.argv[:1])
    app.setApplicationName(APP_NAME)
    theme.apply(app)
    spacing.override_from_env()
    return app


def _passthrough():
    from PySide6.QtCore import Qt
    # Fractional factors as they are: 125% draws at 1.25, not rounded
    # to 1. Qt 6's default, stated so it cannot change under us.
    return Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
