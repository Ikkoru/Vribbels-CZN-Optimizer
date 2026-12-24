"""The main window: the tab bar, each tab built when first needed, the
capture bridge, and what a launch says once the window is up.

**Tabs are built lazily.** Each is a slot holding an empty page until
it is first shown, or until the window is idle after startup and a
timer builds the next one unseen (`IDLE_BUILD_MS`). A build runs inside
the tab switch's slot, before control returns to the event loop, so
nothing paints a half-built page: the first paint of a page is of the
whole of it. `check_qt_shell` holds that by watching paint events.

**What a launch says, it says after the first paint** (`after_show`):
a modal dialog raised during construction would have no window to sit
over. In order: settings files repaired, defaults that would not
install, the game data's problems, then once the client read settles,
what the startup sync changed and (from source) where the client and
the tables part; the update check whenever GitHub answers.

`PLACEHOLDERS` builds each tab: a ported tab's own page, or a page
saying it is not ported yet. A tab that shows loaded data connects to
`data_loaded`, emitted after every snapshot load.

**Tabs reach each other only through the window**: its signals
(`weights_applied`, `presets_changed`, `log_settings_changed`) say
what changed, and what a tab built later needs is held here rather
than in the tab that made it: the applied weights, and the Capture
Log's lines said before that tab existed (`take_backlog`). A failure
raised where the user is not looking marks its tab (`mark_tab`).
"""

import sys
import threading

from PySide6.QtCore import QObject, QSize, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QLabel, QMainWindow, QMessageBox, QTabBar,
                               QTabWidget, QWidget)

import defaults_sync
import error_log
import launch
import perf_log
import release_check
from views import shell
from views.palette import COLORS

from . import notices, spacing, theme

# How long the window waits between building one unbuilt tab and the
# next, once it is idle after startup.
IDLE_BUILD_MS = 50
# How often a launch looks for the client read's answer, and how many
# times before it gives up and the shipped names stand.
CLIENT_POLL_MS = 100
CLIENT_POLLS = 600
# How fast a marked tab's bar blinks.
ALERT_BLINK_MS = 700


class GroupTabBar(QTabBar):
    """The tab strip, each tab carrying a bar of its group's colour
    along its top edge (`views.shell.TAB_GROUPS`). The style sheet's
    tab padding leaves the room above the title; the bar stops short of
    the tab's left edge, so neighbours of one group read as two tabs.

    **A tab can be marked** (`mark`): its bar blinks red, every
    `ALERT_BLINK_MS`, until the tab is shown. For a failure the user
    must act on, raised where they are not looking."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.marked = set()
        self.lit = False
        self._blink = QTimer(self)
        self._blink.setInterval(ALERT_BLINK_MS)
        self._blink.timeout.connect(self._step)
        self.currentChanged.connect(self._shown)

    def mark(self, index):
        """Mark tab `index`, unless it is the one showing. Whether it
        was marked."""
        if index == self.currentIndex():
            return False
        self.marked.add(index)
        self.lit = True
        self._blink.start()
        self.update()
        return True

    def _step(self):
        self.lit = not self.lit
        self.update()

    def _shown(self, index):
        if index in self.marked:
            self.marked.discard(index)
            if not self.marked:
                self._blink.stop()
            self.update()

    def bar_colour(self, index):
        """The colour of tab `index`'s bar, or None for no bar."""
        if index in self.marked and self.lit:
            return COLORS["red"]
        title = self.tabText(index).replace("&&", "&")
        group = shell.TAB_GROUPS.get(title)
        return COLORS[shell.GROUP_COLOURS[group]] if group else None

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        for index in range(self.count()):
            colour = self.bar_colour(index)
            if colour is None:
                continue
            rect = self.tabRect(index)
            painter.fillRect(rect.left() + theme.TAB_BAR_LEFT_PX, rect.top(),
                             rect.width() - theme.TAB_BAR_LEFT_PX,
                             theme.TAB_BAR_PX, QColor(colour))
        painter.end()


class Placeholder(QWidget):
    """A tab not ported yet: its title and nothing else."""

    def __init__(self, key, parent=None):
        super().__init__(parent)
        self.setObjectName(f"placeholder_{key}")
        layout = spacing.vbox(self, spacing.ROWS, spacing.EDGE)
        heading = QLabel(shell.TITLES[key], self)
        heading.setFont(theme.font("heading"))
        note = QLabel("Not ported to Qt yet.", self)
        # Disabled for its colour: the palette's dim foreground.
        note.setEnabled(False)
        layout.addWidget(heading)
        layout.addWidget(note)
        layout.addStretch(1)


def _placeholder(key):
    return lambda window: Placeholder(key)


def _optimizer(window):
    # Imported when first built: a launch on another tab need not wait.
    from .optimizer_tab import OptimizerTab
    return OptimizerTab(window.core, window)


def _checklist(window):
    from .checklist_tab import ChecklistTab
    if window is None:
        from .mockups import canned_core
        return ChecklistTab(canned_core())
    return ChecklistTab(window.core, window)


# Each tab's class, its module imported when the tab is first built.
#
# **Written as plain imports, never `importlib` over a name**:
# PyInstaller finds the exe's modules by reading the source's import
# statements. A tab loaded by name runs from source and is missing from
# the exe, which then dies at launch or at the tab's first showing with
# `No module named 'ui_qt.<tab>'` (`check_exe_contents`).

def _scoring_tab():
    from .scoring_tab import ScoringTab
    return ScoringTab


def _heroes_tab():
    from .heroes_tab import HeroesTab
    return HeroesTab


def _inventory_tab():
    from .inventory_tab import InventoryTab
    return InventoryTab


def _capture_tab():
    from .capture_tab import CaptureTab
    return CaptureTab


def _setup_tab():
    from .setup_tab import SetupTab
    return SetupTab


def _materials_tab():
    from .materials_tab import MaterialsTab
    return MaterialsTab


def _readjust_tab():
    from .readjust_tab import ReadjustTab
    return ReadjustTab


def _disaster_tab():
    from .disaster_tab import DisasterTab
    return DisasterTab


def _gacha_tab():
    from .gacha_tab import GachaTab
    return GachaTab


def _epione_tab():
    from .epione_tab import EpioneTab
    return EpioneTab


def _ported(load):
    """A tab's factory: the tab class `load` returns, over the window's
    core, or alone over the mockups' canned one."""
    def make(window):
        cls = load()
        if window is None:
            from .mockups import canned_core
            return cls(canned_core())
        return cls(window.core, window)
    return make


# key -> a function of the window making that tab's page.
PLACEHOLDERS = {key: _placeholder(key) for key, _title in shell.TABS}
PLACEHOLDERS["optimizer"] = _optimizer
PLACEHOLDERS["checklist"] = _checklist
PLACEHOLDERS["scoring"] = _ported(_scoring_tab)
PLACEHOLDERS["heroes"] = _ported(_heroes_tab)
PLACEHOLDERS["inventory"] = _ported(_inventory_tab)
PLACEHOLDERS["capture"] = _ported(_capture_tab)
PLACEHOLDERS["setup"] = _ported(_setup_tab)
PLACEHOLDERS["materials"] = _ported(_materials_tab)
PLACEHOLDERS["readjust"] = _ported(_readjust_tab)
PLACEHOLDERS["disaster"] = _ported(_disaster_tab)
PLACEHOLDERS["gacha"] = _ported(_gacha_tab)
PLACEHOLDERS["epione"] = _ported(_epione_tab)


class TabSlot:
    """One tab: an empty holder page in the tab bar until the tab is
    built into it."""

    def __init__(self, key, factory):
        self.key = key
        self.factory = factory
        self.holder = QWidget()
        self.holder.setObjectName(f"slot_{key}")
        self.layout = spacing.vbox(self.holder, spacing.NONE, spacing.NONE)
        self.tab = None

    def build(self, window):
        """The tab, built into its holder if it is not yet. Painting is
        held off around the build only where the holder is on screen:
        Qt paints nothing until the slot returns, and this makes that
        hold for a build that pumps events itself."""
        if self.tab is not None:
            return self.tab
        showing = self.holder.isVisible()
        if showing:
            self.holder.setUpdatesEnabled(False)
        try:
            self.tab = self.factory(window)
            self.layout.addWidget(self.tab)
        finally:
            if showing:
                self.holder.setUpdatesEnabled(True)
        window.tab_built.emit(self.key)
        return self.tab


class _Answer(QObject):
    """A worker's answer, delivered on the window's thread."""

    arrived = Signal(object)


class MainWindow(QMainWindow):
    """The window over one `AppCore`."""

    tab_built = Signal(str)
    # A snapshot loaded into the optimizer, its fragments scored with
    # the applied weights: at startup or a capture's.
    data_loaded = Signal()
    # The Gear Score tab applied other weights, and rescored.
    weights_applied = Signal()
    # A preset saved, deleted or restored, or one assigned to a
    # combatant: what lists presets or scores by them redraws.
    presets_changed = Signal()
    # An Upgrade Log setting changed (the Capture tab's): what follows
    # them redraws.
    log_settings_changed = Signal()
    # The launch's game client read laid over the shipped facts: what
    # shows the client's own words draws again.
    client_applied = Signal()

    def __init__(self, core, capture_manager=None, factories=None,
                 quiet=False):
        super().__init__()
        self.core = core
        # The weights every fragment is scored with: the Gear Score
        # tab's to change, held here so a load before that tab is built
        # is scored too.
        from views.scoring import AppliedWeights
        self.scoring = AppliedWeights(getattr(core, "preset_manager", None))
        # A check's window: nothing raised, nothing asked of GitHub.
        self.quiet = quiet
        self.readjust_work = self._make_readjust_work()
        self.notices = []
        self.setWindowTitle(shell.WINDOW_TITLE)
        self._fitted = False
        self._size_to_screen()
        self.tabs = QTabWidget(self)
        self.tabs.setObjectName("tabs")
        # Before any tab is added: setTabBar takes the tabs' place.
        self.tabs.setTabBar(GroupTabBar(self.tabs))
        self.tabs.setDocumentMode(True)
        # No base: Fusion draws one along the strip past the last tab,
        # a dark line over a light one.
        self.tabs.tabBar().setDrawBase(False)
        self.setCentralWidget(self.tabs)
        factories = dict(PLACEHOLDERS, **(factories or {}))
        self.slots = {}
        for key, title in shell.TABS:
            slot = TabSlot(key, factories[key])
            self.slots[key] = slot
            # "&" marks a keyboard mnemonic in a tab's text; "&&" is
            # the character ("Setup & Settings").
            self.tabs.addTab(slot.holder, title.replace("&", "&&"))
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._idle = QTimer(self)
        self._idle.setSingleShot(True)
        self._idle.timeout.connect(self._build_next_unbuilt)

        self.capture_manager = capture_manager
        self.bridge = None
        self.backlog = None
        if capture_manager is not None:
            from .capture_bridge import CaptureBridge
            self.bridge = CaptureBridge(capture_manager, self.reload_latest,
                                        core, parent=self)
            # Lines said before the Capture tab is built, for it to
            # take when it is (`take_backlog`).
            self.backlog = []
            self.bridge.line.connect(self._hold_line)
            self.bridge.readjust_dealt.connect(self._readjust_dealt)
            # The first error of a session: where the log is, once.
            error_log.first_write_callback = lambda path: \
                self.bridge.line.emit(
                    f"[!] An error was recorded in {path}. Attach that "
                    f"file to a bug report.", "warning", None)

        self._open_first_tab()

    def _make_readjust_work(self):
        """The Substat Readjustment tab's work, the app's rather than
        the tab's, so it runs before the tab is first opened
        (`readjust_work`). A check's window starts no worker and saves
        nothing."""
        from pathlib import Path

        from readjust_work import ReadjustWork
        cache = None if self.quiet else \
            Path(getattr(self.core, "data_dir", ".")) / "cache"
        work = ReadjustWork(
            self.core, lambda ms, fn: QTimer.singleShot(ms, fn),
            cache_dir=cache)
        work.enabled = not self.quiet
        self.data_loaded.connect(work.refresh)
        return work

    def _readjust_dealt(self):
        self.readjust_work.set_deal(self.capture_manager.readjust_deal)

    def _open_first_tab(self):
        """The tab a launch opens on, built now; the rest wait. A first
        launch opens on the setup steps."""
        settings = self.core.settings_manager
        first = shell.FIRST_TAB
        if not settings.get("first_launch_done"):
            first = shell.FIRST_LAUNCH_TAB
            settings.set("first_launch_done", True)
        self.tabs.setCurrentWidget(self.slots[first].holder)
        self.slots[first].build(self)

    # ------------------------------------------------------------ size

    def _size_to_screen(self):
        """The default size and the minimum, each no larger than the
        screen's working area, and the window centred across it with
        its title bar at the area's top.

        The sizes are logical pixels, which a scaled display or a UI
        scale make larger on the glass than a smaller screen can hold.
        The position is not left to Windows: on a desktop whose monitors
        differ in scale, the default position can be read against
        another monitor's, and Qt then opens the window that monitor's
        scale times too large, mostly off every screen."""
        room = self._room()
        self.setMinimumSize(self._fit(shell.WINDOW_MIN_W, shell.WINDOW_MIN_H))
        size = self.default_size()
        self.resize(size)
        if room is not None:
            # A top-level widget's `move` places its frame, title bar
            # included, so this puts the title bar's top row on the
            # area's first.
            self.move(room.x() + (room.width() - size.width()) // 2,
                      room.y())

    def _room(self):
        screen = self.screen()
        return screen.availableGeometry() if screen is not None else None

    def _fit(self, width, height):
        """(width, height) held to the screen's working area."""
        room = self._room()
        if room is None:
            return QSize(width, height)
        return QSize(min(width, room.width()), min(height, room.height()))

    def default_size(self):
        """A fresh launch's size, held to the screen's working area:
        what Setup & Settings' Window Size puts back."""
        return self._fit(shell.WINDOW_W, shell.WINDOW_H)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._fitted:
            self._fitted = True
            self._fit_frame()

    def _fit_frame(self):
        """The height held so the frame, title bar included, ends inside
        the working area. `_size_to_screen` can only hold the client
        area to it: the title bar's height is known once the window
        exists. Without this, a window whose height was clamped runs
        its title bar's height past the area's bottom, over the
        taskbar."""
        screen = self.screen()
        if screen is None:
            return
        room = screen.availableGeometry()
        # More than once: at a fractional scale the frame's logical
        # height is rounded apart from the client's, and one pass can
        # leave it a pixel over.
        for _attempt in range(3):
            over = self.frameGeometry().bottom() - room.bottom()
            if over <= 0:
                return
            height = self.height() - over
            if self.minimumHeight() > height:
                self.setMinimumHeight(height)
            self.resize(self.width(), height)

    # ------------------------------------------------------------ tabs

    def tab(self, key):
        """A tab's page, or None where it is not built yet."""
        return self.slots[key].tab

    def build_tab(self, key):
        return self.slots[key].build(self)

    def _on_tab_changed(self, index):
        holder = self.tabs.widget(index)
        for slot in self.slots.values():
            if slot.holder is holder:
                slot.build(self)
                return

    def mark_tab(self, key):
        """Blink tab `key`'s bar until it is shown; not where it is the
        one showing. Whether it was marked."""
        index = self.tabs.indexOf(self.slots[key].holder)
        return self.tabs.tabBar().mark(index)

    def build_unbuilt_when_idle(self):
        """Every tab not built yet, one per idle moment, unseen."""
        self._idle.start(IDLE_BUILD_MS)

    def _build_next_unbuilt(self):
        for slot in self.slots.values():
            if slot.tab is None:
                slot.build(self)
                self._idle.start(IDLE_BUILD_MS)
                return

    # ------------------------------------------------------------ capture

    def _hold_line(self, text, tag, stamp):
        if self.backlog is not None:
            self.backlog.append((text, tag, stamp))

    def take_backlog(self):
        """The lines said before the Capture tab was built, once; after
        this the tab shows every line itself."""
        held, self.backlog = self.backlog or [], None
        return held

    def _start_capture_jobs(self):
        """The launch's two jobs over the captures folder, beside the
        UI: superseded captures folded into the archive (not where the
        archive setting is Off: no thread starts at all), then the old
        debug captures read for stats, if they want reading. **The
        reading waits for the archiver**, which rewrites the archive it
        reads. Each says what it did in the Capture Log."""
        import stats_history
        from capture import archive
        config = getattr(self.core, "config", None)
        chosen = getattr(config, "capture_archive", None)
        folder = self.capture_manager.output_folder
        say = self.bridge.background_say
        archiver = None
        if chosen in archive.PRESETS:
            archiver = archive.compact_in_background(folder, preset=chosen,
                                                     say=say)
        stats_history.read_in_background(
            folder, self.core.settings_dir, say,
            self.bridge.stats_written.emit, wait_for=archiver)

    # ------------------------------------------------------------ data

    def load_latest(self):
        """The newest snapshot, into the optimizer, at startup. Says so
        where it will not load."""
        if self.capture_manager is None:
            return False
        latest = self.capture_manager.get_latest_capture()
        if not latest:
            return False
        try:
            self.core.load(latest)
        except Exception as exc:                         # noqa: BLE001
            error_log.note(f"loading {latest}", exc)
            self.warn("Error", f"Failed to load: {exc}")
            return False
        self.rescore()
        self.data_loaded.emit()
        return True

    def reload_latest(self):
        """A capture's save: the newest snapshot again. The bridge runs
        this on the window's thread and records what it raises."""
        latest = self.capture_manager.get_latest_capture()
        if latest:
            self._let_the_checklist_record()
            self.core.load(latest)
            self.rescore()
            self.data_loaded.emit()

    def rescore(self):
        """Every loaded fragment's Gear Score and Potential, worked out
        with the applied weights. **Before `data_loaded`**: a load makes
        new fragment objects, which carry no score until this runs, and
        the Memory Fragments list reads theirs."""
        self.scoring.score(getattr(self.core.optimizer, "fragments", None)
                           or [])

    def _let_the_checklist_record(self):
        """Build the Checklist before a reload replaces the snapshot, if
        it has not read that snapshot yet. **Its refresh records as it
        reads** -- the floor clock, the currency ledger, finished
        streaks -- from what the game later purges, so every snapshot
        has to pass through it; building it reads the one loaded now. A
        session's first load has no snapshot before it."""
        if getattr(self.core.optimizer, "raw_data", None) \
                and self.slots["checklist"].tab is None:
            self.build_tab("checklist")

    # ------------------------------------------------------------ notices

    def warn(self, title, text):
        """A warning over the window; under a check, only kept."""
        self.notices.append((title, text))
        if self.quiet:
            return None
        return notices.message(self, title, text)

    def after_show(self):
        """What a launch says once the window is painted, and the work
        that waits for that. Call once, after `show`."""
        for notice in (self.core.repairs_notice(), self.core.sync_notice()):
            if notice:
                self.warn(*notice)
        self._start_data_check()
        self.core.client_read()
        self._client_polls = 0
        self._client_timer = QTimer(self)
        self._client_timer.timeout.connect(self._poll_client)
        self._client_timer.start(CLIENT_POLL_MS)
        if not self.quiet:
            self._start_update_check()
        if self.bridge is not None:
            # Before the jobs that write to its log, and before the
            # idle builder: its probe starts when it is built.
            self.build_tab("capture")
            if not self.quiet:
                self._start_capture_jobs()
        self.build_unbuilt_when_idle()

    def _start_data_check(self):
        """The game data's value checks, on a worker; a warning with
        what they found, where they found anything."""
        answer = _Answer(self)
        answer.arrived.connect(self._data_checked)
        self._data_answer = answer

        def work():
            try:
                from game_data_validator import find_data_problems
                problems = find_data_problems()
            except Exception as exc:                     # noqa: BLE001
                problems = [f"the data check itself failed: "
                            f"{type(exc).__name__}: {exc}"]
            answer.arrived.emit(problems)

        threading.Thread(target=work, daemon=True, name="data check").start()

    def _data_checked(self, problems):
        if problems:
            from game_data_validator import format_problem_report
            self.warn("Game data problems", format_problem_report(problems))

    def _poll_client(self):
        """The client read's answer, once the worker has one: laid over
        the shipped facts, then the presets follow the client's rolls,
        then the settings notice. Gives up after a minute."""
        self._client_polls += 1
        if self.core.client_reading and self._client_polls < CLIENT_POLLS:
            return
        self._client_timer.stop()
        self.core.apply_client_facts()
        self.client_applied.emit()
        _changed, moved = self.core.presets_follow_client()
        if moved and not getattr(sys, "frozen", False):
            self.warn("Substat rolls moved", launch.ROLLS_MOVED)
        self._report_defaults_updates()
        self._report_client_parts()

    def reread_client(self):
        """Find and read the game client again, after its folder was set
        (`game_client_dir`): from the cache at once where it holds that
        install's build, else on a worker, polled as at launch. Then
        what shows the client's names is drawn again. The presets'
        following and the launch's notices are the launch's alone."""
        self.core.client_read()
        self._reread_polls = 0
        timer = getattr(self, "_reread_timer", None)
        if timer is None:
            timer = self._reread_timer = QTimer(self)
            timer.timeout.connect(self._poll_reread)
        timer.start(CLIENT_POLL_MS)

    def _poll_reread(self):
        self._reread_polls += 1
        if self.core.client_reading and self._reread_polls < CLIENT_POLLS:
            return
        self._reread_timer.stop()
        self.core.apply_client_facts()
        self.rescore()
        self.data_loaded.emit()

    def _report_defaults_updates(self):
        report = defaults_sync.report
        if not report:
            return
        self.notices.append((notices.defaults_notice.TITLE,
                             notices.defaults_notice.notice_text(report)))
        if self.quiet:
            return
        self.defaults_dialog = notices.defaults_notice_dialog(
            self, report, on_undo=self._undo_defaults_update,
            on_open=self.core.open_settings_backup)

    def _undo_defaults_update(self):
        restored = self.core.undo_defaults_update()
        if not restored:
            return
        text = ("Your settings are as they were before this launch, and "
                "those changes will not be made again.")
        if "settings.json" in restored:
            text += ("\n\nRestart the program for every restored setting "
                     "to show.")
        self.notices.append(("Settings put back", text))
        if not self.quiet:
            notices.message(self, "Settings put back", text,
                            QMessageBox.Information)

    def _report_client_parts(self):
        """From source only: where the game client and the program's
        tables part, worked out on a worker (`launch.client_parts_text`),
        then said."""
        if getattr(sys, "frozen", False) or self.quiet:
            return
        import game_client
        try:
            from views import checklist
            raw = getattr(self.core.optimizer, "raw_data", None)
            limits = checklist.limit_mismatches(raw or None)
        except Exception as exc:                         # noqa: BLE001
            perf_log.log("limit_mismatches:FAILED", error=repr(exc))
            limits = []
        try:
            install = game_client.find_install(
                self.core.settings_manager.get("game_client_dir", "")
                or None)
        except Exception as exc:                         # noqa: BLE001
            perf_log.log("game_client:FAILED", error=repr(exc))
            install = None
        answer = _Answer(self)
        self._parts_answer = answer

        def say(parts):
            text = launch.client_parts_text(
                *parts, limits,
                launch.unpreset_combatants(self.core.defaults_dir))
            if text:
                self.warn(launch.CLIENT_PARTS_TITLE, text)

        answer.arrived.connect(say)
        if not launch.CLIENT_TOOL.exists() or install is None:
            say((None, [], []))
            return

        def work():
            from game_data import from_client
            build = game_client.build_of(install)
            ship = launch.ship_wanted(build, game_client.facts_build(),
                                      getattr(from_client, "BUILD", 0))
            shipped = launch.run_client_tool(install, "--ship") \
                if ship else []
            answer.arrived.emit(
                (build, shipped, launch.run_client_tool(install, "--audit")))

        threading.Thread(target=work, daemon=True, name="client parts").start()

    def _start_update_check(self, fetch=release_check.fetch_latest):
        """Ask GitHub for the latest release once, and announce a newer
        one (`release_check`). Not where this version's updates were
        ignored."""
        sm = self.core.settings_manager
        current = release_check.current_version()
        if not current or not release_check.startup_check_due(sm, current):
            return
        answer = _Answer(self)
        self._update_answer = answer

        def arrived(result):
            latest, _when, error = release_check.record_result(sm, result)
            if error or not latest or not release_check.is_newer(
                    latest, current):
                return
            import webbrowser
            self.update_dialog = notices.update_notice(
                self, latest, current,
                on_open=lambda: webbrowser.open(
                    release_check.RELEASES_HTML_URL),
                on_ignore=lambda: sm.set(release_check.IGNORE_KEY, current))

        answer.arrived.connect(arrived)
        threading.Thread(target=lambda: answer.arrived.emit(fetch()),
                         daemon=True, name="update check").start()

    # ------------------------------------------------------------ closing

    def session_ending(self, *_args):
        """Windows is ending the session: take a capture down with no
        dialog, since nobody is there to answer one. A shutdown never
        passes through `closeEvent`, and a capture left running keeps
        the hosts redirect until the next elevated launch."""
        manager = self.capture_manager
        if manager is not None and manager.is_capturing():
            manager.stop_capture()

    def closeEvent(self, event):
        manager = self.capture_manager
        if manager is not None and manager.is_capturing():
            answer = QMessageBox.question(
                self, "Confirm Exit",
                "Capture is still running. Stop and exit?")
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            manager.stop_capture()
        try:
            self.readjust_work.save()
        except OSError:
            pass                # a cache: worked out again next time
        event.accept()

