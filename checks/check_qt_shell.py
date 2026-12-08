"""The Qt shell's window: its size, its lazy tabs, what a launch says.

What fails quietly here:

- **A half-built page on screen.** A tab is built when first shown; a
  build that ran after the switch returned to the event loop would
  paint the empty holder first, and the page would pop in a frame
  later. Watched with paint events: the first paint of every tab's
  holder must come after its page is in it.
- **A window larger than the screen.** The default size and the
  minimum are logical pixels; at a UI scale or on a small screen they
  can be larger than the working area, and a window past the screen's
  edge hides its own status line.
- **A notice nobody sees.** Settings repaired, defaults not installed,
  an update out: each is said once, after the first paint, or never.
- **An error nobody records.** The build is windowed: an exception in a
  slot, or a critical message from Qt, must reach the error log.

The window runs offscreen over a copy of the settings
(`_qt_harness.scratch_data`), with the newest snapshot loaded.
"""

import tempfile

from ._harness import newest_snapshot, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data, wait_until

NAME = "the Qt shell: window, lazy tabs, notices"

SCALES = (1.0, 1.5)
IDLE_BUILD_WAIT_MS = 10000
# How long each tab switch is given to paint: long enough for a build
# deferred past the switch to land, and be seen to have been late.
SWITCH_WAIT_MS = 60


def _size():
    """The window's size and minimum against the screen's working area,
    at this process's scale."""
    from ui_qt import mockups
    from ui_qt.main_window import MainWindow
    from views import shell
    window = MainWindow(mockups.canned_core(), quiet=True)
    window.show()
    pump()
    room = window.screen().availableGeometry()
    frame = window.frameGeometry()
    # The offscreen platform gives a window a thin frame, as Windows
    # gives it a title bar; the client area is what is left of the area.
    extra = frame.height() - window.height()
    want = (min(shell.WINDOW_W, room.width()),
            min(shell.WINDOW_H, room.height() - extra))
    want_min = (min(shell.WINDOW_MIN_W, room.width()),
                min(shell.WINDOW_MIN_H, room.height(), window.height()))
    out = []
    got = (window.width(), window.height())
    # A pixel short is the rounding of a frame of fractional logical
    # height, which `_fit_frame` takes off the client.
    if got[0] != want[0] or not want[1] - 1 <= got[1] <= want[1]:
        out.append(f"the window opens at {got[0]}x{got[1]}, not "
                   f"{want[0]}x{want[1]} (the default size held to a "
                   f"{room.width()}x{room.height()} working area): "
                   f"see MainWindow._size_to_screen")
    if frame.bottom() > room.bottom():
        out.append(f"the window's frame ends at {frame.bottom()}, past "
                   f"the working area's {room.bottom()}: the title bar "
                   f"of a window held to the area runs it over the "
                   f"taskbar (MainWindow._fit_frame)")
    place = (room.x() + (room.width() - want[0]) // 2, room.y())
    if (window.x(), window.y()) != place:
        out.append(f"the window opens at {window.x()},{window.y()}, not "
                   f"centred across its screen's working area with its "
                   f"top on the area's, at {place}: with its position "
                   f"left to Windows, a desktop whose monitors differ in "
                   f"scale opens it that monitor's scale times too large "
                   f"(MainWindow._size_to_screen)")
    # The offscreen platform draws no title bar, so the fit is driven
    # here by a window made taller than the area, which is what a title
    # bar does to a clamped one on the real platform.
    window.resize(window.width(), room.height() + 40)
    window._fit_frame()
    if window.frameGeometry().bottom() > room.bottom():
        out.append(f"a window {room.height() + 40} high is left with its "
                   f"frame's bottom at {window.frameGeometry().bottom()}, "
                   f"past the working area's {room.bottom()}: the title "
                   f"bar of a window held to the area runs over the "
                   f"taskbar (MainWindow._fit_frame)")
    got = (window.minimumWidth(), window.minimumHeight())
    if got != want_min:
        out.append(f"the window's minimum is {got[0]}x{got[1]}, not "
                   f"{want_min[0]}x{want_min[1]}: a minimum larger than "
                   f"the screen puts the window's edge past it")
    return out


class _PaintWatch:
    """For each tab, whether its page was in its holder at the holder's
    first paint."""

    def __init__(self, window):
        from PySide6.QtCore import QEvent, QObject

        watch = self

        class Filter(QObject):
            def eventFilter(self, obj, event):
                if event.type() == QEvent.Paint:
                    key = watch.holders.get(id(obj))
                    if key is not None and key not in watch.first:
                        slot = window.slots[key]
                        watch.first[key] = slot.tab is not None
                return False

        self.first = {}
        self.holders = {id(slot.holder): key
                        for key, slot in window.slots.items()}
        self.filter = Filter(window)
        for slot in window.slots.values():
            slot.holder.installEventFilter(self.filter)


def _strip_is_plain(window):
    """The tab strip past the last tab, as drawn: one colour, the
    strip's own. Fusion draws a tab bar's base there, a dark line over
    a light one, which the Tk strip never had."""
    from views.palette import COLORS
    bar = window.tabs.tabBar()
    left = bar.mapTo(window, bar.tabRect(bar.count() - 1).topRight()).x() + 4
    top = bar.mapTo(window, bar.rect().topLeft()).y()
    shot = window.grab().toImage()
    seen = {shot.pixelColor(x, y).name()
            for x in range(left, window.width(), 7)
            for y in range(top, top + bar.height())}
    if seen != {COLORS["bg_strip"]}:
        return [f"the tab strip past the last tab is drawn in "
                f"{sorted(seen)}, not only the strip's "
                f"{COLORS['bg_strip']}: a line runs along it"]
    return []


def _group_bars(window):
    """Each tab, as drawn, carries its group's bar along its top edge:
    the group's colour across the tab, not in its first column (which
    parts it from the tab before), and not below the bar's height,
    where the title's room begins."""
    from ui_qt import theme
    from views import shell
    from views.palette import COLORS
    out = []
    bar = window.tabs.tabBar()
    shot = bar.grab().toImage()
    for index in range(bar.count()):
        title = bar.tabText(index).replace("&&", "&")
        group = shell.TAB_GROUPS.get(title)
        if group is None:
            out.append(f"the {title!r} tab has no group in "
                       f"views.shell.TAB_GROUPS, so it carries no bar "
                       f"among tabs that all do")
            continue
        want = COLORS[shell.GROUP_COLOURS[group]]
        rect = bar.tabRect(index)
        middle, top = rect.center().x(), rect.top()

        def at(x, y):
            return shot.pixelColor(x, y).name()
        across = {at(x, top + theme.TAB_BAR_PX - 1)
                  for x in range(rect.left() + theme.TAB_BAR_LEFT_PX,
                                 rect.right() + 1)}
        if across != {want} or at(middle, top) != want:
            out.append(f"the {title!r} tab's bar reads {sorted(across)}, "
                       f"not its group's {want} across the tab")
        if at(rect.left(), top) == want:
            out.append(f"the {title!r} tab's bar runs into its left edge, "
                       f"so it meets the bar of the tab before")
        if at(middle, top + theme.TAB_BAR_PX) == want:
            out.append(f"the {title!r} tab's bar is taller than "
                       f"theme.TAB_BAR_PX")
    return out


def _tabs(work):
    """Lazy building and whole first paints, over real data."""
    from app_core import AppCore
    from capture import CaptureManager
    from ui_qt.main_window import MainWindow
    from views import shell

    out = []
    data, defaults = scratch_data(work)
    core = AppCore(data, defaults)
    core.settings_manager.set("first_launch_done", False)
    manager = CaptureManager(output_folder=str(_snapshots()),
                             log_callback=lambda *a, **k: None)
    window = MainWindow(core, capture_manager=manager, quiet=True)
    loaded = window.load_latest()
    watch = _PaintWatch(window)

    titles = [window.tabs.tabText(i).replace("&&", "&")
              for i in range(window.tabs.count())]
    if titles != [title for _key, title in shell.TABS]:
        out.append(f"the tab bar reads {titles}, not views.shell.TABS")
    current = window.tabs.currentWidget()
    if current is not window.slots[shell.FIRST_LAUNCH_TAB].holder:
        out.append(f"a first launch opens on another tab than "
                   f"{shell.FIRST_LAUNCH_TAB!r}: the newcomer's setup "
                   f"steps are not what they see")
    built = [key for key, slot in window.slots.items() if slot.tab]
    if built != [shell.FIRST_LAUNCH_TAB]:
        out.append(f"before the window is shown, the built tabs are "
                   f"{built}: every tab but the one on screen waits "
                   f"until it is shown or the window is idle")

    window.show()
    pump()
    out.extend(_strip_is_plain(window))
    out.extend(_group_bars(window))
    for key, _title in shell.TABS:
        window.tabs.setCurrentWidget(window.slots[key].holder)
        pump(SWITCH_WAIT_MS)
    late = [key for key, whole in watch.first.items() if not whole]
    unseen = [key for key, _t in shell.TABS if key not in watch.first]
    if late:
        out.append(f"tabs {late} painted their empty holder before "
                   f"their page was built: the page pops in a frame "
                   f"after the switch (TabSlot.build must run inside "
                   f"the switch, before the event loop paints)")
    if unseen:
        out.append(f"tabs {unseen} were shown and never painted, so "
                   f"whether they paint whole went unread")
    window.close()
    import sys
    if "tkinter" in sys.modules:
        out.append("building the Qt shell imported tkinter, which the Qt "
                   "exe leaves out (exe_contents.QT_EXCLUDES): the built "
                   "exe would stop at that import. `python -X importtime` "
                   "names the importer.")

    # The next launch: the usual first tab.
    again = MainWindow(core, quiet=True)
    if again.tabs.currentWidget() is not again.slots[shell.FIRST_TAB].holder:
        out.append(f"a launch after the first opens on another tab than "
                   f"{shell.FIRST_TAB!r}: first_launch_done was not kept")
    again.close()
    return {"complaints": out, "loaded": loaded}


def _idle_and_notices(work):
    """The idle builder, and a launch's notices, over real data with a
    settings file that will not read."""
    from app_core import AppCore
    from ui_qt.main_window import MainWindow
    from views import shell

    out = []
    data, defaults = scratch_data(work)
    (data / "settings" / "checklist.json").write_text(
        "{ this is not JSON", encoding="utf-8")
    core = AppCore(data, defaults)
    window = MainWindow(core, quiet=True)
    window.show()
    pump()
    window.after_show()
    every = wait_until(lambda: all(slot.tab for slot in
                                   window.slots.values()),
                       IDLE_BUILD_WAIT_MS)
    if not every:
        missing = [k for k, s in window.slots.items() if s.tab is None]
        out.append(f"{IDLE_BUILD_WAIT_MS / 1000:.0f}s after the window "
                   f"went idle, tabs {missing} are still unbuilt: the "
                   f"idle builder stopped, and each waits for its first "
                   f"switch")
    titles = [title for title, _text in window.notices]
    repairs = core.repairs_notice()
    if repairs is None:
        out.append("an unreadable checklist.json was not reported as "
                   "repaired, so the notice could not be read")
    elif repairs[0] not in titles:
        out.append(f"the settings-repair notice ({repairs[0]!r}) was not "
                   f"said after the window was shown; it said {titles}")
    if window.tabs.currentWidget() is not window.slots[
            shell.FIRST_TAB].holder:
        out.append("the idle builder moved the window off the tab on "
                   "screen")
    window.close()
    return out


def _update_notice(work):
    """A newer release, announced; Ignore Until Updated, kept."""
    import release_check
    from app_core import AppCore
    from ui_qt.main_window import MainWindow

    out = []
    data, defaults = scratch_data(work)
    core = AppCore(data, defaults)
    sm = core.settings_manager
    sm.set(release_check.IGNORE_KEY, "")
    window = MainWindow(core, quiet=True)
    window.show()
    pump()
    window._start_update_check(
        fetch=lambda: {"ok": True, "latest": "v999.0.0"})
    if not wait_until(lambda: getattr(window, "update_dialog", None), 5000):
        out.append("a newer release (999.0.0) was found and no update "
                   "notice opened")
        return out
    box = window.update_dialog
    if "999.0.0" not in box.text():
        out.append(f"the update notice does not name the release: "
                   f"{box.text()!r}")
    ignore = next((b for b in box.buttons()
                   if b.text() == release_check.IGNORE_TEXT), None)
    if ignore is None:
        out.append(f"the update notice has no "
                   f"{release_check.IGNORE_TEXT!r} button")
    else:
        ignore.click()
        pump()
        current = release_check.current_version()
        if sm.get(release_check.IGNORE_KEY) != current:
            out.append(f"{release_check.IGNORE_TEXT} did not record this "
                       f"version ({current}) as ignored: the notice "
                       f"comes back next launch")
    window.close()
    return out


def _error_hooks(work):
    """An exception in a slot and a critical Qt message, in the log."""
    import error_log
    from PySide6.QtCore import QTimer, qCritical
    from ui_qt import app as qt_app

    out = []
    data, _defaults = scratch_data(work)
    qt_app.install_error_hooks(data)

    def raising():
        raise RuntimeError("slot-marker-7341")

    QTimer.singleShot(0, raising)
    pump(50)
    qCritical("critical-marker-7341")
    log = error_log.path()
    text = log.read_text(encoding="utf-8") if log and log.exists() else ""
    if "slot-marker-7341" not in text:
        out.append("an exception raised in a slot did not reach "
                   "settings/error_log.txt: a windowed build loses it")
    if "critical-marker-7341" not in text:
        out.append("a critical message from Qt did not reach "
                   "settings/error_log.txt (ui_qt.app._on_qt_message)")
    return out


def _snapshots():
    from capture import OUTPUT_DIR
    return OUTPUT_DIR


def run():
    require_qt()
    failures = []
    for scale in SCALES:
        failures.extend(f"at {scale:g}x: {c}"
                        for c in in_qt("checks.check_qt_shell:_size",
                                       scale=scale))
    tabs = in_qt("checks.check_qt_shell:_tabs",
                 args=(tempfile.mkdtemp(),))
    failures.extend(tabs["complaints"])
    if not tabs["loaded"] and newest_snapshot() is None:
        note("no snapshot in Vribbels/snapshots/: the window was built "
             "with nothing loaded")
    failures.extend(in_qt("checks.check_qt_shell:_idle_and_notices",
                          args=(tempfile.mkdtemp(),)))
    failures.extend(in_qt("checks.check_qt_shell:_update_notice",
                          args=(tempfile.mkdtemp(),)))
    failures.extend(in_qt("checks.check_qt_shell:_error_hooks",
                          args=(tempfile.mkdtemp(),)))
    return failures


def _base_drawn():
    from ui_qt import main_window
    made = main_window.MainWindow.__init__

    def init(self, *args, **kwargs):
        made(self, *args, **kwargs)
        self.tabs.tabBar().setDrawBase(True)

    main_window.MainWindow.__init__ = init


def _plain_tab_bar():
    from PySide6.QtWidgets import QTabBar

    from ui_qt import main_window
    main_window.GroupTabBar.paintEvent = QTabBar.paintEvent


def _deep_bar():
    from ui_qt import main_window, theme
    painted = main_window.GroupTabBar.paintEvent

    def paint(self, event):
        theme.TAB_BAR_PX += 2
        try:
            painted(self, event)
        finally:
            theme.TAB_BAR_PX -= 2

    main_window.GroupTabBar.paintEvent = paint


FAULTS = [
    ("a tab built after its switch paints",
     "ui_qt.main_window:MainWindow._on_tab_changed",
     "                slot.build(self)\n",
     "                QTimer.singleShot(20, lambda: slot.build(self))\n",
     "painted their empty holder"),
    ("every tab built at once",
     "ui_qt.main_window:MainWindow._open_first_tab",
     "        self.slots[first].build(self)\n",
     "        for slot in self.slots.values():\n"
     "            slot.build(self)\n",
     "the built tabs are"),
    ("the shell importing tkinter",
     "ui_qt.main_window:MainWindow.load_latest",
     "        if self.capture_manager is None:\n",
     "        import tkinter  # noqa: F401\n"
     "        if self.capture_manager is None:\n",
     "imported tkinter"),
    ("the idle builder stops after one",
     "ui_qt.main_window:MainWindow._build_next_unbuilt",
     "                self._idle.start(IDLE_BUILD_MS)\n",
     "",
     "still unbuilt"),
    ("the window not held to the screen",
     "ui_qt.main_window:MainWindow._fit",
     "        return QSize(min(width, room.width()), min(height, "
     "room.height()))",
     "        return QSize(width, height)",
     "the window opens at"),
    ("the window's position left to Windows",
     "ui_qt.main_window:MainWindow._size_to_screen",
     "            self.move(room.x() + (room.width() - size.width()) // 2,\n"
     "                      room.y())\n",
     "            pass\n",
     "not centred across its screen"),
    ("the window centred down its screen",
     "ui_qt.main_window:MainWindow._size_to_screen",
     "                      room.y())\n",
     "                      room.y() + (room.height() - size.height())"
     " // 2)\n",
     "not centred across its screen"),
    ("the frame not held to the screen",
     "ui_qt.main_window:MainWindow._fit_frame",
     "            if over <= 0:\n",
     "            if True:\n",
     "past the working area"),
    ("first launch not marked done",
     "ui_qt.main_window:MainWindow._open_first_tab",
     "            settings.set(\"first_launch_done\", True)\n",
     "",
     "first_launch_done was not kept"),
    ("the repairs notice dropped",
     "ui_qt.main_window:MainWindow.after_show",
     "(self.core.repairs_notice(), self.core.sync_notice())",
     "(self.core.sync_notice(),)",
     "settings-repair notice"),
    ("Ignore Until Updated records nothing",
     "ui_qt.main_window:MainWindow._start_update_check",
     "on_ignore=lambda: sm.set(release_check.IGNORE_KEY, current))",
     "on_ignore=lambda: None)",
     "did not record this version"),
    ("Qt's critical messages not logged",
     "ui_qt.app:_on_qt_message",
     "        error_log.note(f\"Qt: {message}\")\n",
     "        pass\n",
     "critical message from Qt"),
    ("the error log's hooks not installed",
     "ui_qt.app:install_error_hooks",
     "    error_log.install_hooks(None)\n",
     "",
     "raised in a slot"),
    ("the tab bar's base drawn", _base_drawn, None, None,
     "a line runs along it"),
    ("the plain tab bar kept", _plain_tab_bar, None, None,
     "not its group's"),
    ("a tab without a group", "views.shell:TAB_GROUPS",
     '    "Capture": "app",\n', "", "has no group"),
    ("the bar from the very left", "ui_qt.theme:TAB_BAR_LEFT_PX",
     "TAB_BAR_LEFT_PX = 1", "TAB_BAR_LEFT_PX = 0", "runs into its left"),
    ("the bar drawn deeper than its height", _deep_bar, None, None,
     "taller than"),
]
