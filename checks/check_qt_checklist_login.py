"""The Qt Checklist through a replayed login: updated in place, never
rebuilt.

Under Tk this was the tab that redrew and resettled during a capture
login: a login saves a dozen times in a few seconds, each save holding
more of the account, and every column was rebuilt whenever its rows
changed. In Qt each column is a model (`ui_qt/checklist_models.py`)
that a refresh brings to the new rows in place. What can go wrong
without a word:

- **A model reset**, which empties and refills a view: every row is
  dropped and drawn again, the flash this port exists to remove, and
  anything holding a row (a hover, a persistent index) loses it.
- **A row removed and inserted again where it should have moved**, or
  moved where it stood still: the view relays out rows that did not
  change, and an index held on one points at nothing.
- **Rows moved that need not be**: the rows already in order among
  themselves stay, and each other row moves once.
- **A `dataChanged` for a row that did not change**, which repaints it
  for nothing; or none for one that did, which leaves it stale.
- **The rows the tab ends on differ from a tab built afresh** on the
  same snapshot: the in-place path drifted from the whole one.

The smallest debug capture in `Vribbels/snapshots/` is replayed through
the real addon (`docs/replay_log.py`) and driven twice through a window
over a copy of the settings, offscreen, with the Checklist the tab
shown:

1. **Through the capture bridge**, its lines fed to the real reader on a
   thread, the login hold deciding on the log's own clock; a reload
   loads the snapshot that was newest at that line.
2. **Every save loaded in turn**, as a reload with no hold would: the
   worst case, the tab stepping through each half-arrived account.

Each reload's model signals are counted and every invariant above held.
"""

import sys
import tempfile

from ._harness import REPO_ROOT, Skip, note
from ._qt_harness import in_qt, pump, require_qt, scratch_data

NAME = "the Qt Checklist through a replayed login: updated in place"


def _smallest_capture():
    sys.path.insert(0, str(REPO_ROOT / "docs"))
    import replay_log
    loose = sorted(replay_log.SNAPSHOTS.glob("websocket_debug_*.jsonl.gz"),
                   key=lambda p: p.stat().st_size)
    return loose[0].name if loose else None


class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class _Watch:
    """Every model signal of the Checklist's models, counted between
    `start` and `stop`, with what each model held before."""

    KINDS = ("reset", "layout", "moved", "inserted", "removed", "changed",
             "blink")

    def __init__(self, tab):
        from ui_qt.checklist_models import BLINK_ROLE
        self.tab = tab
        self.counts = dict.fromkeys(self.KINDS, 0)
        self.changed_rows = {}
        for model in tab.models():
            model.modelReset.connect(lambda: self._add("reset"))
            model.layoutChanged.connect(lambda *_a: self._add("layout"))
            model.rowsMoved.connect(lambda *_a: self._add("moved"))
            model.rowsInserted.connect(
                lambda _p, first, last: self._add("inserted",
                                                  last - first + 1))
            model.rowsRemoved.connect(
                lambda _p, first, last: self._add("removed",
                                                  last - first + 1))

            def changed(top, bottom, roles, model=model):
                if list(roles) == [BLINK_ROLE]:
                    self._add("blink")
                    return
                self._add("changed", bottom.row() - top.row() + 1)
                for row in range(top.row(), bottom.row() + 1):
                    self.changed_rows.setdefault(id(model), []).append(
                        model.keys[row])
            model.dataChanged.connect(changed)

    def _add(self, kind, count=1):
        self.counts[kind] += count

    def start(self):
        from PySide6.QtCore import QPersistentModelIndex
        self.counts = dict.fromkeys(self.KINDS, 0)
        self.changed_rows = {}
        self.before = {}
        for model in self.tab.models():
            self.before[id(model)] = (
                list(model.keys), list(model.forms),
                [(key, QPersistentModelIndex(model.index(row)))
                 for row, key in enumerate(model.keys)])

    def findings(self, step):
        """What this reload did wrong, as complaints naming `step`."""
        from ui_qt.checklist_models import KEY_ROLE, steady
        out = []
        if self.counts["reset"] or self.counts["layout"]:
            out.append(
                f"{step}: {self.counts['reset']} model reset(s) and "
                f"{self.counts['layout']} layout change(s). A reset "
                f"empties the column and draws it again: the flash the "
                f"models exist to remove.")
        moved_needed = 0
        for model in self.tab.models():
            keys, forms, held = self.before[id(model)]
            now = list(model.keys)
            survivors = [key for key in now if key in set(keys)]
            place = {key: at for at, key in enumerate(keys)}
            moved_needed += len(survivors) - len(steady(
                [place[key] for key in survivors]))
            for key, index in held:
                if key not in now:
                    continue
                if not index.isValid():
                    out.append(
                        f"{step}: the row {key!r} stayed but an index held "
                        f"on it went invalid: it was removed and inserted "
                        f"again, not moved, and the view laid it out anew.")
                    break
                if index.data(KEY_ROLE) != key:
                    out.append(
                        f"{step}: an index held on {key!r} now points at "
                        f"{index.data(KEY_ROLE)!r}.")
                    break
            was = dict(zip(keys, forms, strict=True))
            want = sorted(key for row, key in enumerate(now)
                          if key in was and model.forms[row] != was[key])
            got = sorted(key for key in self.changed_rows.get(id(model), ())
                         if key in was)
            if got != want:
                extra = sorted(set(got) - set(want))
                missing = sorted(set(want) - set(got))
                out.append(
                    f"{step}: dataChanged for {len(got)} surviving row(s) "
                    f"where {len(want)} changed (for nothing: {extra[:3]}; "
                    f"missed: {missing[:3]}). A row is repainted for its "
                    f"own change and only for it.")
        if self.counts["moved"] != moved_needed:
            out.append(
                f"{step}: {self.counts['moved']} row move(s) where "
                f"{moved_needed} were needed: the rows in order among "
                f"themselves stay, each other row moves once.")
        return out


def _a_product_to_sink(tab):
    """A ticked shop product with at least two ticked ones after it in
    its shop, or None: untracking it moves it past them."""
    from views import checklist as view
    for column in tab.columns:
        model = column.model
        run = []
        for row, key in enumerate(model.keys):
            if key.startswith(view.SHOP_HEAD_PREFIX):
                run = []
            elif view._is_shop(key) and model.drawn(row)[0][2]:
                run.append(key)
                if len(run) == 3:
                    return run[0]
    return None


def _rows_of(tab):
    return [[(key, model.form(row)) for row, key in enumerate(model.keys)]
            for model in tab.models()]


def _matches_fresh(tab, core, step):
    """A tab built afresh on the same snapshot, at the same width, holds
    the same rows in the same order with the same forms."""
    from ui_qt.checklist_tab import ChecklistTab
    fresh = ChecklistTab(core)
    fresh.resize(tab.size())
    fresh.show()
    pump()
    # The same readings, clock and remembered shop definitions: what is
    # compared is the in-place path against the whole one, not two
    # reads a second apart.
    for name in ("raw", "readings", "finishable", "shop_tips", "taken_at",
                 "definitions"):
        setattr(fresh, name, getattr(tab, name))
    fresh.draw()
    mine, theirs = _rows_of(tab), _rows_of(fresh)
    fresh.close()
    fresh.deleteLater()
    if mine == theirs:
        return []
    for at, (a, b) in enumerate(zip(mine, theirs, strict=True)):
        if a != b:
            keys_a, keys_b = [k for k, _f in a], [k for k, _f in b]
            what = ("rows" if keys_a != keys_b else "forms")
            return [f"{step}: model {at} holds other {what} than a tab "
                    f"built afresh on the same snapshot ({len(keys_a)} rows "
                    f"against {len(keys_b)}): the in-place path drifted "
                    f"from the whole one."]
    return []


class _KeepSaves(list):
    """The replay's Capture Log, copying the snapshot aside each time a
    line says it was saved: a session writes one file over and over, so
    each save is only on disk until the next."""

    def __init__(self, lines, folder, into):
        super().__init__()
        self.lines, self.folder, self.into = lines, folder, into
        self.copies = []

    def append(self, item):
        import shutil
        from capture.manager import SAVE_MARKER
        self.lines.append(item)
        if SAVE_MARKER not in str(item[1]):
            return
        newest = max(self.folder.glob("memory_fragments_*.json"),
                     key=lambda p: p.stat().st_mtime, default=None)
        if newest is None:
            return
        held = self.into / f"{len(self.copies):04d}"
        held.mkdir(parents=True)
        self.copies.append(shutil.copy2(newest, held / newest.name))


def _drive(work, name):
    import queue
    import threading
    from pathlib import Path
    from types import SimpleNamespace

    sys.path.insert(0, str(REPO_ROOT / "docs"))
    import login_hold
    import replay_log
    from app_core import AppCore
    from capture import CaptureManager
    from capture.manager import SAVE_MARKER
    from ui_qt.main_window import MainWindow
    from views import shell

    found = replay_log.find_logs([name])
    out, steps = [], {"bridge": 0, "every save": 0}
    totals = dict.fromkeys(_Watch.KINDS, 0)
    kept = []
    made = replay_log._addon

    def keeping(folder, clock, lines, save):
        keep = _KeepSaves(lines, folder, Path(work) / "saves")
        kept.append(keep)
        return made(folder, clock, keep, save)

    replay_log._addon = keeping
    with replay_log.replay(found=found) as run:
        timed = list(run.lines)
        saved = [Path(p) for keep in kept for p in keep.copies]
        if not saved:
            return {"failures": [], "notes": [
                f"the replay of {name} saved nothing, so no reload was "
                f"driven"], "steps": steps, "totals": totals}

        data, defaults = scratch_data(work)
        core = AppCore(data, defaults)
        manager = CaptureManager(output_folder=str(run.folder),
                                 log_callback=lambda *a, **k: None)
        window = MainWindow(core, capture_manager=manager, quiet=True)
        window.resize(shell.WINDOW_W, shell.WINDOW_H)
        window.show()
        window.tabs.setCurrentWidget(window.slots["checklist"].holder)
        pump()
        tab = window.tab("checklist")
        watch = _Watch(tab)

        # Each reload loads the snapshot newest at that point of the log.
        seen = {"saves": 0}
        manager.get_latest_capture = lambda: (
            saved[min(seen["saves"], len(saved)) - 1]
            if seen["saves"] else None)

        def check(step):
            out.extend(watch.findings(step))
            out.extend(_matches_fresh(tab, core, step))
            for kind, count in watch.counts.items():
                totals[kind] += count

        # 1. Through the bridge, on the log's clock.
        bridge = window.bridge
        clock = _Clock()
        bridge.clock = clock
        reload = bridge._reload

        def watched():
            steps["bridge"] += 1
            watch.start()
            reload()
            pump()
            check(f"bridge reload {steps['bridge']}")

        bridge._reload = watched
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
            if SAVE_MARKER in text:
                seen["saves"] += 1
            pipe.put(text + "\n")
            pipe.join()
            settle()
        fire_holds(clock.now + login_hold.LOGIN_MAX_S + 1)
        pipe.put(None)
        pipe.join()
        reader.join(10)
        settle()

        # 2. Every save in turn, as an unheld reload would load them; and
        # halfway, a product ticked off, as a user might mid-login: it
        # sinks to the foot of its shop, the one row that has to move.
        for index, path in enumerate(saved, 1):
            steps["every save"] += 1
            watch.start()
            core.load(path)
            window.data_loaded.emit()
            pump()
            check(f"save {index} of {len(saved)}")
            if index == (len(saved) + 1) // 2:
                key = _a_product_to_sink(tab)
                if key is not None:
                    steps["ticked"] = key
                    watch.start()
                    tab.tick(key)
                    pump()
                    pump()
                    check(f"{key} ticked off after save {index}")

        # And a refresh with nothing new changes nothing at all.
        watch.start()
        tab.refresh()
        pump()
        quiet = {kind: count for kind, count in watch.counts.items()
                 if count and kind != "blink"}
        if quiet:
            out.append(f"a refresh with nothing new emitted {quiet}: every "
                       f"capture save that changes nothing on the tab "
                       f"would repaint it.")
        window.close()
    return {"failures": out, "notes": [], "steps": steps, "totals": totals}


def run():
    require_qt()
    name = _smallest_capture()
    if name is None:
        raise Skip("no debug capture in Vribbels/snapshots/ to replay")
    got = in_qt("checks.check_qt_checklist_login:_drive",
                args=(tempfile.mkdtemp(prefix="qt_checklist_login_"), name))
    for said in got["notes"]:
        note(said)
    failures = list(got["failures"])
    if not got["steps"]["bridge"] and not got["notes"]:
        failures.append("the bridge reloaded nothing during the replayed "
                        "login, so the tab's reload path went unread")
    if got["totals"]["inserted"] == 0 and not got["notes"]:
        note("the replayed login inserted no row into the Checklist, so "
             "rows arriving mid-login went unexercised")
    if got["totals"]["moved"] == 0:
        if "ticked" in got["steps"]:
            failures.append(
                f"ticking off {got['steps']['ticked']!r} moved no row: an "
                f"untracked product sinks to the foot of its shop")
        else:
            note("no shop held three ticked products to sink one past, "
                 "so in-place moves went unexercised")
    return failures


FAULTS = [
    ("a refresh resets the models",
     "ui_qt.checklist_models:KeyedRows.sync",
     "        removed = moved = inserted = changed = 0\n",
     "        removed = moved = inserted = changed = 0\n"
     "        self.beginResetModel()\n"
     "        self.keys = list(new_keys)\n"
     "        self.forms = [forms[key] for key in new_keys]\n"
     "        self.endResetModel()\n"
     "        return 0, 0, 0, 0\n",
     "model reset"),
    ("rows that move are removed and inserted again",
     "ui_qt.checklist_models:KeyedRows.sync",
     "        wanted = set(new_keys)\n",
     "        wanted = set(new_keys)\n"
     "        survivors = [key for key in self.keys if key in wanted]\n"
     "        if survivors != [key for key in new_keys if key in "
     "set(survivors)]:\n"
     "            wanted = set()\n",
     "removed and inserted"),
    ("every out-of-place row moved, the steady ones too",
     "ui_qt.checklist_models:KeyedRows.sync",
     "        keep = {survivors[at] for at in steady([old_place[key]\n"
     "                                                for key in survivors])}\n",
     "        keep = set(survivors[:1])\n",
     "move(s) where"),
    ("a dataChanged for every row",
     "ui_qt.checklist_models:KeyedRows.sync",
     "            if self.forms[row] != forms[key]:\n",
     "            if True:\n",
     "dataChanged for"),
    ("a changed row not reported",
     "ui_qt.checklist_models:KeyedRows.sync",
     "                self.dataChanged.emit(index, index)\n",
     "",
     "dataChanged for"),
    ("inserted rows land in the wrong place",
     "ui_qt.checklist_models:KeyedRows.sync",
     "            where = 0 if at == 0 else self.keys.index(new_keys[at - 1]) + 1\n",
     "            where = len(self.keys)\n",
     "other rows"),
]
