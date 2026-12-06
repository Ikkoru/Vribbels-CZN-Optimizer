"""The capture's threads, turned into signals on the window's thread.

The capture manager calls back from the thread reading the proxy's
output (`CaptureManager._read_proxy_output`), and from the startup
jobs' threads. **That thread must never wait on the window**: while it
waits it stops reading the proxy's pipe, the pipe fills, and the proxy
stalls the game's traffic. A Qt signal emitted from another thread to
an object living on the window's thread is QUEUED -- the emitter goes
on at once -- which is the property the Tk shell's inbox and 40 ms
poll were built to get, and the order the signals were emitted in is
the order they are delivered in.

Each callback only emits. The window's thread then:

- shows the line (`line`), the status (`status`), the region (`region`);
- **reloads on a save**, coalesced: however many saves are queued while
  a reload runs, one more reload follows, reading the newest file;
- **holds the reload through a login** (`login_hold.decide`): a login
  saves a dozen times in a few seconds, each save holding more of the
  account, so the reload waits until the saves stop or the login has
  run `LOGIN_MAX_S`. A timer wakes it at the moment the answer can
  change, not on a poll;
- after the reload, takes the held `Upgraded` lines off the manager's
  queue and completes each (`upgraded_line.augment`): the fragment is
  in the reloaded snapshot by then, at its new level;
- passes on the Gacha History write, an Event moved, a Substat
  Readjustment dealt and the old captures read for stats, each a
  signal of its own for the tab that shows it.
"""

import queue
import time

from PySide6.QtCore import QObject, QTimer, Signal, Slot

import error_log
import login_hold
import upgraded_line


class CaptureBridge(QObject):
    """Owns no thread; wires a `CaptureManager`'s callbacks to signals.

    `reload()` is the window's reload: it reads the newest snapshot and
    refreshes what is built. `host` is what `upgraded_line` reads the
    managers and the optimizer from. `clock` is `time.monotonic`, or a
    check's.
    """

    # To the window and the tabs.
    line = Signal(str, object, object)          # text, tag, stamp
    upgraded = Signal(str, object, object, object)  # text, tag, stamp, beats
    status = Signal(str)
    region = Signal(object)
    reloaded = Signal()
    gacha_written = Signal()
    event_moved = Signal()
    readjust_dealt = Signal()
    stats_written = Signal()
    flag = Signal()                             # a startup job aborted

    # From the capture's threads to this object's thread.
    _saved = Signal()
    _logged_in = Signal()

    def __init__(self, manager, reload, host, parent=None,
                 clock=time.monotonic):
        super().__init__(parent)
        self.manager = manager
        self._reload = reload
        self.host = host
        self.clock = clock
        self.wanted = False
        self.login_began = None
        self.last_save_at = None
        self.reloads = 0
        self.reloading = False
        # The last Upgraded line's fragment and base text, for a Log
        # Presets toggle to re-render it (`recompute_last_upgrade`).
        self.last_upgrade = None
        self._hold = QTimer(self)
        self._hold.setSingleShot(True)
        self._hold.timeout.connect(self._consider)
        self.hold_until = None
        self._pending = False
        self._saved.connect(self._on_saved)
        self._logged_in.connect(self._on_login)
        manager.log_callback = self._log
        manager.status_callback = self.status.emit
        manager.live_update_callback = self._saved.emit
        manager.login_callback = self._logged_in.emit
        manager.gacha_update_callback = self.gacha_written.emit
        manager.event_update_callback = self.event_moved.emit
        manager.readjust_callback = self.readjust_dealt.emit
        manager.region_callback = self.region.emit

    # ------------------------------------------------------------ any thread

    def _log(self, msg, tag=None, stamp=None):
        """The manager's log callback, on whatever thread it is called."""
        self.line.emit(str(msg), tag, stamp)

    def background_say(self, msg):
        """A line from a startup job's thread (the archiver, the stats
        reading). Tagged by its prefix, and an abort raises the flag."""
        tag = {"[OK]": "success", "[!]": "warning",
               "[X]": "error"}.get(str(msg).split(" ", 1)[0])
        self.line.emit(str(msg), tag, None)
        if tag == "error":
            self.flag.emit()

    # ------------------------------------------------------------ this thread

    @Slot()
    def _on_saved(self):
        self.last_save_at = self.clock()
        self.wanted = True
        self._soon()

    @Slot()
    def _on_login(self):
        self.login_began = self.clock()
        self._soon()

    def _soon(self):
        """`_consider` once the signals queued now have all landed, so
        a burst of saves is one decision."""
        if not self._pending:
            self._pending = True
            QTimer.singleShot(0, self._consider)

    @Slot()
    def _consider(self):
        self._pending = False
        if not self.wanted or self.reloading:
            return
        now = self.clock()
        if login_hold.decide(now, self.login_began,
                             self.last_save_at) == login_hold.RELOAD:
            self._hold.stop()
            self.wanted = False
            self.login_began = None
            self.reload_now()
            return
        # Held: wake when the saves could have gone quiet, or at the cap.
        due = [self.login_began + login_hold.LOGIN_MAX_S]
        if self.last_save_at is not None:
            due.append(self.last_save_at + login_hold.LOGIN_QUIET_S)
        wait = max(0.0, min(due) - now)
        # On `clock`'s scale: a check running a scripted clock fires the
        # hold when its clock passes this, as the timer would.
        self.hold_until = now + wait
        self._hold.start(int(wait * 1000) + 1)

    def reload_now(self):
        """The reload, then the Upgraded lines held for it. Saves that
        arrive while it runs queue up behind it and want one more."""
        self.reloading = True
        try:
            try:
                self._reload()
            except Exception:                            # noqa: BLE001
                # Kept quiet on screen: a capture saves after every
                # action. The tabs after the one that raised are stale
                # until the next save, so it is recorded.
                error_log.note("reloading a capture's save")
            self.reloads += 1
            self.reloaded.emit()
            self._drain_upgraded()
        finally:
            self.reloading = False
        if self.wanted:
            self._soon()

    def _drain_upgraded(self):
        held = getattr(self.manager, "pending_upgrade_lines", None)
        if held is None:
            return
        while True:
            try:
                line, stamp = held.get_nowait()
            except queue.Empty:
                break
            text, beats, kept = upgraded_line.augment(self.host, line)
            if kept is not None:
                self.last_upgrade = kept
            self.upgraded.emit(text, "info", stamp, beats)

    def recompute_last_upgrade(self):
        """The last Upgraded line again, under the current Upgrade Log
        settings, from the fragment as it was at that upgrade: (text,
        beats), or None before the first upgrade of the session."""
        if self.last_upgrade is None:
            return None
        fragment, base = self.last_upgrade
        suffix, beats = upgraded_line.potentials_suffix(self.host, fragment)
        return f"{base}{suffix}", beats
