"""Whether a tab draws the same before and after a change that should
change nothing it shows, such as moving its display logic to `views/`.

    python docs/tab_equiv.py <tab module> [--ref REV]
                             [--break NAME | --skip NAME]

`<tab module>` is a module of `Vribbels/ui/tabs/`, `epione_tab`. Builds
the tab's class twice in one hidden window, as `check_tabs_build` builds
the tabs (the app's styles, the newest snapshot), each with a context of
its own (its own copy of the settings, its own fragments): once from the
working tree, once from the file as it stands at REV (default HEAD),
loaded beside its siblings so its relative imports resolve. Then drives
both the same way, step by step, with the driver `DRIVERS` names for the
module, and after each step compares a dump of every widget under each
tab: its class and place in the tree, its text, colours and font, an
entry's contents, its geometry manager and options, a grid's column and
row settings, a Treeview's columns, rows, tags and selection, a Text's
words and every tag's ranges; and the words the tab keeps for its
tooltips, and whatever the driver left in the tab's `_probe`. Prints the
first differences, and the count of steps compared; exit 1 when any
differ.

`--break NAME` replaces `views.<view>.NAME`, a function, with one whose
result is altered, and `--skip NAME` with one that does nothing (for a
function that changes what it is given), to show the probe reports a
difference: run one per function moved.

**Only the tab module comes from REV.** What it imports, its `views/`
module included, is the working tree's, so a change made only under
`views/` shows no difference here: compare the function itself against
REV's instead.

The window is never shown: it is mapped at alpha 0 (`.claude/rules/
ui.md`, *Measuring the UI without a window*).
"""

import argparse
import hashlib
import itertools
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parent.parent
SOURCE = REPO / "Vribbels"
sys.path.insert(0, str(SOURCE))
sys.path.insert(0, str(REPO))

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

# A widget option read into the dump where the widget has it.
OPTIONS = ("text", "foreground", "background", "bg", "fg", "font",
           "anchor", "justify", "state", "image", "style", "wraplength",
           "width", "height", "cursor", "relief", "padding")
# A Text tag's options read into the dump.
TAG_OPTIONS = ("foreground", "background", "font", "spacing1",
               "spacing3", "lmargin1", "lmargin2", "justify", "underline")


def _old_class(module, cls_name, ref):
    """The tab class as `module` defines it at `ref`."""
    text = subprocess.run(
        ["git", "-C", str(REPO), "show",
         f"{ref}:Vribbels/ui/tabs/{module}.py"],
        capture_output=True, check=True).stdout.decode("utf-8")
    # Under the working tree's path, so what it finds beside itself
    # (art, data) is what the new one finds.
    name = f"ui.tabs._old_{module}"
    mod = types.ModuleType(name)
    mod.__file__ = str(SOURCE / "ui" / "tabs" / f"{module}.py")
    mod.__package__ = "ui.tabs"
    sys.modules[name] = mod
    exec(compile(text, mod.__file__, "exec"), mod.__dict__)
    return getattr(mod, cls_name), mod


def _option(widget, name):
    try:
        return _face(widget, name, str(widget.cget(name)))
    except Exception:                                  # noqa: BLE001
        return None


def _face(widget, name, value):
    """A font option as the face it names: a named font Tk numbers
    itself (`font12`) is numbered by when it was made, which differs
    between the two tabs for the same face."""
    if value.startswith("PY_VAR") and value[6:].isdigit():
        # A Tk variable, numbered as it was made: its value instead.
        try:
            return "var=" + str(widget.getvar(value))
        except Exception:                              # noqa: BLE001
            return "var"
    if name == "image" and value:
        # An image, numbered as it was made: its size and pixels.
        try:
            call = widget.tk.call
            pixels = str(call(value, "data"))
            return "image %sx%s %s" % (
                call("image", "width", value),
                call("image", "height", value),
                hashlib.sha1(pixels.encode()).hexdigest()[:12])
        except Exception:                              # noqa: BLE001
            return "image"
    if name != "font" or not value.startswith("font") \
            or not value[4:].isdigit():
        return value
    try:
        return str(widget.tk.call("font", "actual", value))
    except Exception:                                  # noqa: BLE001
        return value


def dump(widget, path="0"):
    """[(path, what)] for `widget` and everything under it."""
    out = []
    kind = widget.winfo_class()
    opts = {name: _option(widget, name) for name in OPTIONS}
    opts = {k: v for k, v in opts.items() if v is not None}
    manager = widget.winfo_manager()
    try:
        placed = (dict(widget.pack_info()) if manager == "pack"
                  else dict(widget.grid_info()) if manager == "grid"
                  else {})
    except Exception:                                  # noqa: BLE001
        placed = {}
    placed.pop("in", None)
    placed = {k: str(v) for k, v in placed.items()}
    out.append((path, ("widget", kind, sorted(opts.items()), manager,
                       sorted(placed.items()))))
    try:
        columns, rows = widget.grid_size()
    except Exception:                                  # noqa: BLE001
        columns = rows = 0
    for axis, count, read in (("column", columns, widget.grid_columnconfigure),
                              ("row", rows, widget.grid_rowconfigure)):
        for index in range(count):
            config = read(index)
            out.append((path, ("grid " + axis, index, sorted(
                (k, str(v)) for k, v in config.items()))))
    if kind == "Treeview":
        columns = widget.cget("columns")
        out.append((path, ("columns", str(columns), [
            str(widget.heading(c, "text")) for c in widget["columns"]])))

        def rows(parent, depth):
            for iid in widget.get_children(parent):
                item = widget.item(iid)
                out.append((path, ("row", depth, iid, str(item["text"]),
                                   [str(v) for v in item["values"]],
                                   [str(t) for t in item["tags"]])))
                rows(iid, depth + 1)

        rows("", 0)
        out.append((path, ("selection", list(widget.selection()))))
    elif kind == "Text":
        out.append((path, ("words", widget.get("1.0", "end-1c"))))
        for tag in widget.tag_names():
            ranges = [str(i) for i in widget.tag_ranges(tag)]
            config = {o: _face(widget, o, str(widget.tag_cget(tag, o)))
                      for o in TAG_OPTIONS}
            out.append((path, ("tag", str(tag), ranges,
                               sorted(config.items()))))
    elif kind in ("Entry", "TEntry", "Spinbox", "TSpinbox", "TCombobox"):
        out.append((path, ("value", str(widget.get()))))
    elif kind == "Canvas":
        for item in widget.find_all():
            out.append((path, ("item", widget.type(item),
                               [round(c) for c in widget.coords(item)],
                               _canvas_text(widget, item))))
    for index, child in enumerate(widget.winfo_children()):
        out.extend(dump(child, f"{path}.{index}"))
    return out


def _canvas_text(canvas, item):
    try:
        return str(canvas.itemcget(item, "text"))
    except Exception:                                  # noqa: BLE001
        return None


def _context(root, work):
    """An `AppContext` as `check_tabs_build` builds one."""
    from tkinter import ttk
    import czn_optimizer_gui as gui
    from ui.context import AppContext
    from optimizer.optimizer import GearOptimizer
    import preset_manager
    import character_preset_manager
    import optimizer_settings_manager
    import settings_manager
    import log_presets_manager
    import checklist_manager
    from config import AppConfig
    from checks._harness import newest_snapshot

    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:                                  # noqa: BLE001
        pass
    gui.OptimizerGUI.configure_styles(SimpleNamespace(
        style=style, colors=dict(gui.COLORS)))
    optimizer = GearOptimizer()
    snap = newest_snapshot()
    if snap:
        optimizer.load_data(snap)

    def _load(cls):
        m = cls(work)
        m.load()
        return m

    sm = _load(settings_manager.SettingsManager)
    ctx = AppContext(
        root=root, notebook=None, optimizer=optimizer,
        capture_manager=None, config=AppConfig(sm),
        colors=dict(gui.COLORS), style=style,
        load_data_callback=None, refresh_callback=None,
        inventory_tab=None, heroes_tab=None, scoring_tab=None,
        optimizer_tab=None,
        preset_manager=_load(preset_manager.PresetManager),
        character_preset_manager=_load(
            character_preset_manager.CharacterPresetManager),
        settings_manager=sm,
        optimizer_settings_manager=_load(
            optimizer_settings_manager.OptimizerSettingsManager),
        log_presets_manager=_load(log_presets_manager.LogPresetsManager),
        checklist_manager=_load(checklist_manager.ChecklistManager),
        recompute_upgrade_line_callback=None)
    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True)
    ctx.notebook = notebook
    return ctx, snap


# ---------------------------------------------------------------- drivers
#
# A driver takes a built tab and yields a label after each step; the
# two tabs are stepped in lockstep and dumped at each yield.

def drive_epione(tab):
    import epione
    tab.is_hidden = lambda: False
    tab.refresh_epione()
    yield "refreshed"
    for key in ("done", "done", "name", "name"):
        tab._sort_by(key)
        yield f"sorted by {key}"
    pairing = epione.PAIRING
    try:
        for mode in (epione.ONE_PER_SIDE, epione.ANY_TWO):
            epione.PAIRING = mode
            for res_id in list(tab._order):
                tab._select(res_id)
                yield f"{mode} shows {res_id}"
                person = tab._people.get(res_id)
                if person is None:
                    continue
                for s, scenario in enumerate(person.scenarios):
                    slots = range(len(scenario.openers))
                    for a, b in itertools.combinations(slots, 2):
                        tab._on_card(s, a)
                        yield f"{mode} {res_id} s{s} marks {a}"
                        tab._on_card(s, b)
                        yield f"{mode} {res_id} s{s} marks {a},{b}"
                        tab._on_card(s, b)
                        tab._on_card(s, a)
                        yield f"{mode} {res_id} s{s} unmarks"
    finally:
        epione.PAIRING = pairing


def _events(node):
    """Every Event named under an `events` key anywhere in `node`."""
    found = set()
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "events" and isinstance(value, (list, tuple)):
                found |= {str(e) for e in value}
            else:
                found |= _events(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            found |= _events(value)
    return found


def drive_disaster(tab):
    import game_client
    tab.is_hidden = lambda: False
    kept = tab.context.capture_manager
    try:
        for event in [None] + sorted(
                _events(game_client.known_disaster_challenges())):
            for step in (event, event and event + "-2"):
                tab.context.capture_manager = SimpleNamespace(
                    chaos_event=step)
                tab.refresh_disaster()
                yield f"standing on {step}"
    finally:
        tab.context.capture_manager = kept
    # Hand-made boards for what a live season may not hold: buttons to
    # pick, here, away and on no variant; locked batches, after rows and
    # alone; tips; Equipment and combatant names; rows lit and not; a
    # reward waiting on an open page and on a finished one.
    import disaster_challenges as dc
    option = dc.Option
    rows = (
        dc.Row("r1", "Clear with Nine and the Sword", ("a", "b"),
               (option("Fight", "Rift (East)", True),
                option("Flee", "", False), option("Wait", "", None)),
               ("Sword",), True, ("Nine",)),
        dc.Row("r2", "Collect the lot", None, (), (), False, ()),
        dc.Row("r3", "Ninety clears", ("c",), (option("Go", "", None),),
               (), True, ("Nine",)))
    pages = dc.PAGES
    for shape in range(4):
        built = []
        for at, page in enumerate(pages):
            done = at + shape
            total = 6 if (at + shape) % 3 else done
            built.append(dc.Page(
                page, f"Page {at}", done, total, bool((at + shape) % 2),
                rows[:(at + shape) % 4] if total != done else (),
                ("Unlocks in 2d", "Unlocks in 9d")[:(at + shape) % 3]))
        tab._draw(dc.Board("disaster_s99", tuple(built), None))
        yield f"hand-made board {shape}"
    tab._draw(dc.Board(None, (), dc.NO_SEASON))
    yield "no season"


def _scores(tab):
    """What the fragments' scores read now, and the weights' name."""
    return (tab.active_weights_name(), [
        sorted((k, repr(v)) for k, v in vars(f).items()
               if "score" in k or "potential" in k)
        for f in tab.optimizer.fragments])


def drive_scoring(tab):
    tab._probe = _scores(tab)
    yield "built"
    tab.apply_active_weights(refresh_heroes=False)
    tab._probe = _scores(tab)
    yield "applied the spinboxes"
    for name in list(tab.preset_manager.get_preset_names()):
        tab.preset_tree.selection_set(name)
        tab.on_apply_selected_preset()
        tab._probe = _scores(tab)
        yield f"applied {name}"
    for stat, var in list(tab.stat_weight_vars.items())[:3]:
        var.set(2.5)
        tab.on_apply_current_weights()
        tab._probe = _scores(tab)
        yield f"{stat} at 2.5, applied"
    tab.on_reset_current_weights()
    tab._probe = _scores(tab)
    yield "reset"
    tab.refresh_preset_list()
    yield "list redrawn"


def _answer_at_once():
    """`readjust.submit` run in this process, its Future already done:
    the work a tab asks for is in by the next `_pump`."""
    import readjust as rj
    if getattr(rj.submit, "at_once", False):
        return
    from concurrent.futures import Future

    def submit(job, speed=rj.FULL):
        future = Future()
        try:
            future.set_result(rj.work(job))
        except Exception as exc:                       # noqa: BLE001
            future.set_exception(exc)
        return future

    submit.at_once = True
    rj.submit = submit


def _pump(work):
    """Take in every answer, and the ones they lead to."""
    while work._futures:
        work._tick()


def drive_readjust(tab):
    import readjust as rj
    from readjust_work import WEIGHTS_KEY
    from views.readjust import MEASURES, MODES, OWNERS
    _answer_at_once()
    # Drawn only while it shows; neither tab is ever shown.
    tab.frame.winfo_ismapped = lambda: True
    yield "built"
    tab.work.enabled = True
    tab.background_var.set(False)
    tab._on_background()

    def show(measure=None, mode=None, owner=None, name=None):
        for var, pairs, value in ((tab.measure_var, MEASURES, measure),
                                  (tab.mode_var, MODES, mode),
                                  (tab.owner_var, OWNERS, owner)):
            if value is not None:
                var.set(next(w for w, v in pairs if v == value))
        if name is not None:
            tab.combatant_var.set(name)
        tab._changed()
        _pump(tab.work)

    def pick(rows):
        for iid in tab.tree.get_children()[:rows]:
            tab.tree.selection_set(iid)
            tab._show_details()
            yield f"picked {iid}"

    names = tab.work.names()
    show(measure=rj.GEAR, mode="one")
    yield f"read for {tab.combatant_var.get()}"
    for column in tab.tree["columns"]:
        for _ in range(2):
            tab._sort_by(column)
            yield f"sorted by {column}"
    yield from pick(2)
    for slot, var in tab.slot_vars.items():
        var.set(False)
        tab._filtered()
        yield f"slot {slot} off"
        var.set(True)
    tab._all(tab.set_vars, False)
    yield "every set off"
    tab._all(tab.set_vars, True)
    for owner in [v for _w, v in OWNERS]:
        show(owner=owner)
        yield f"owner {owner}"
    for name in names[1:3]:
        show(name=name)
        yield f"read for {name}"
        yield from pick(1)
    tab._save(WEIGHTS_KEY, dict(zip(names[:3], (3, 1, 2), strict=False)))
    show(mode="weighted")
    yield "weighted"
    yield from pick(2)
    # A deal by hand: reading one runs the Optimizer for everyone.
    work = tab.work
    fragment = tab._by_iid[tab.tree.get_children()[0]].fragment \
        if tab.tree.get_children() else None
    if fragment is not None:
        work.deal = {"info": {}, "before": fragment, "after": fragment,
                     "token": "by hand"}
        values = ((0.4, -1.0, 0.4, True), (-0.3, 0.3, -0.5, False),
                  (0.0, None, -1.0, False), (1.2, 2.0, None, True))
        work.deal_rows = {n: dict(zip(("change", "before", "after",
                                       "in_top"), v, strict=True))
                          for n, v in zip(names, values, strict=False)}
        if len(names) > len(values):
            work.deal_rows[names[len(values)]] = None
        tab._show_deal()
        yield "a deal"
        work.deal, work.deal_rows = None, {}
        tab._show_deal()
        yield "no deal"


def drive_materials(tab):
    import time
    import weekly_reset
    tab.is_hidden = lambda: False
    tab.refresh_materials()
    yield "refreshed"
    for index, var in tab.include_generic_vars.items():
        var.set(True)
        tab._on_include_generic_toggle(index)
        yield f"generic {index} on"
    # Every icon at a few amounts, round the targets and off them;
    # module copies in every window, far from the windows' edges so
    # the two tabs' clocks read the same.
    ids = sorted(tab.material_icons) + sorted(
        g for g in tab._column_generics.values() if g is not None)
    hours = weekly_reset.hours_left
    try:
        for n, scale in enumerate((0, 1, 7, 160, 99999)):
            tab._module_expiries = [time.time() + 3600 * h
                                    for h in (10, 30, 30, 60, 100)[:n]]
            weekly_reset.hours_left = lambda _now, h=(10, 30, 60, 100,
                                                     10)[n]: h
            tab._render_icons({r: scale * (i % 5 + 1)
                               for i, r in enumerate(ids)})
            yield f"amounts x{scale}"
    finally:
        weekly_reset.hours_left = hours
    for index, var in tab.include_generic_vars.items():
        var.set(False)
        tab._on_include_generic_toggle(index)
        yield f"generic {index} off"


def drive_gacha_history(tab):
    import gacha_history as gh
    import shared_facts
    from tkinter import filedialog, messagebox
    from views.gacha_history import FILTERS
    # The live history and readings, read and never written: an import
    # merges into a copy of the history, under the folder's own name,
    # which is part of what `gh.load` reads by.
    tab.context.stats_dir = SOURCE / "settings"
    tab.context.shared_facts = shared_facts.load(
        shared_facts.shipped_path(SOURCE / "default_settings"))
    live = tab._folder()
    work = Path(tempfile.mkdtemp())
    if live.exists():
        shutil.copytree(live, gh.folder_in(work))
    tab._folder = lambda: gh.folder_in(work)

    def said_by(call, picked=None):
        """What `call` told the user, its dialogs answered `picked`;
        patched for the call alone, as the other tab patches its own."""
        said = []
        kept = (messagebox.showinfo, messagebox.showerror,
                filedialog.askopenfilename, filedialog.asksaveasfilename)
        messagebox.showinfo = lambda *a, **k: said.append(("info",) + a)
        messagebox.showerror = lambda *a, **k: said.append(("error",) + a)
        filedialog.askopenfilename = lambda **k: str(picked)
        filedialog.asksaveasfilename = lambda **k: str(picked)
        try:
            call()
        finally:
            (messagebox.showinfo, messagebox.showerror,
             filedialog.askopenfilename,
             filedialog.asksaveasfilename) = kept
        return [tuple(str(x).replace(str(work), "<work>") for x in s)
                for s in said]

    try:
        tab.refresh()
        tab.refresh_standings()
        yield "read"
        for iid in tab.summary_tree.get_children():
            tab.summary_tree.selection_set(iid)
            tab._on_pick(None)
            yield f"picked {iid}"
            for words, _wanted in FILTERS:
                tab.filter_var.set(words)
                tab._fill_pulls()
                yield f"{iid} by {words}"
        # Banners behind, missing pulls and urgent, which a live
        # history may not hold.
        for at, mark in enumerate(("urgent", "behind", "gap")):
            pools = tab._shown_pools()
            if at < len(pools):
                setattr(pools[at].stats, mark,
                        (2000, 5000) if mark == "gap" else True)
            tab._fill_summary()
            tab._show_status("", "fg_dim")
            yield f"a banner {mark}"
        exported = work / "exported.json"
        tab._probe = said_by(tab._export, exported)
        yield "exported"
        tab._probe = said_by(tab._import, exported)
        yield "imported its own export"
        (work / "bad.json").write_text("{", encoding="utf-8")
        tab._probe = said_by(tab._import, work / "bad.json")
        yield "imported a bad file"
        tab._folder = lambda: work / "empty"
        tab.refresh()
        tab._probe = said_by(tab._export, exported)
        yield "no history"
        load = gh.load

        def unreadable(_folder):
            raise OSError("unreadable")

        gh.load = unreadable
        try:
            tab.refresh()
        finally:
            gh.load = load
        yield "unreadable"
    finally:
        shutil.rmtree(work, ignore_errors=True)


def drive_capture(tab):
    import time
    from capture.constants import SERVERS
    from game_data.constants import PROVISIONAL_NAMES, item_names
    clock = time.time
    names = [item_names().get(r) for r in PROVISIONAL_NAMES]
    odd = next((n for n in names if n), "Nothing")
    stamp = {"sent": 99.0, "got": 99.5, "said": 99.6, "read": 99.65}
    lines = (
        ("Upgraded Set Slot IV +3. Highest Potential: 21-80 Fast, "
         "35 Slow, Brave, 12-40 Nine, 5 Nine (Line of Justice)", ()),
        ("Deleted a fragment", ()), ("Created a fragment", ()),
        ("Received 3999999 +5, %s +2, Spent 1234 -1" % odd, ()),
        ("Highest Gear Score: 41-41 A, 40 B, 3-x C", ()),
        ("[LIVE] Upgraded Set Slot II +6. Highest Potential: 50-90 Nine, "
         "70 Fast", ("Nine", "Fast")),
        ("nothing to colour", ()))
    # The timing's last moment is the clock's, so both tabs read one.
    time.time = lambda: 100.0
    try:
        for n, (line, beats) in enumerate(lines):
            if beats:
                tab.log_upgrade_msg(line, "info", stamp, beats)
            else:
                tab.capture_log_msg(line, "info", stamp if n % 2 else None)
            yield f"logged {line[:20]}"
        tab.rewrite_last_upgrade_line(
            "[LIVE] Upgraded Set Slot II +6. Highest Potential: 30-95 Fast",
            "info", ("Fast",))
        yield "rewrote the Upgraded line"
    finally:
        time.time = clock
    tab._open_find()
    for term in ("high", "nine", "zz", ""):
        tab._find_var.set(term)
        yield f"found {term!r}"
    tab._close_find()
    for region in [None, "", "conflict", "nowhere"] + list(SERVERS):
        tab.set_detected_region(region)
        yield f"region {region}"
    tab.refresh_log_presets()
    yield "log presets"
    for name, var in list(tab._log_preset_vars.items())[:3]:
        var.set(not var.get())
        tab._on_log_preset_toggle(name, var)
        tab._log_preset_signature = None
        tab.refresh_log_presets()
        yield f"toggled {name}"


def drive_inventory(tab):
    import fragment_costs as fc
    from views.inventory import LEVEL_CHOICES
    tab.is_hidden = lambda: False
    # Every band worked out at once: under the budget, how many a
    # refresh leaves pending is the clock's, and the second tab finds
    # the first's in the cache.
    sys.modules[type(tab).__module__].BAND_BUDGET_S = 1e9
    tab.refresh_inventory()
    yield "refreshed"
    for column in tab.inv_tree["columns"]:
        for _ in range(2):
            tab.sort_inventory(column)
            yield f"sorted by {column}"
    for slot, var in tab.inv_slot_vars.items():
        var.set(False)
        tab.refresh_inventory()
        yield f"slot {slot} off"
    for var in tab.inv_slot_vars.values():
        var.set(True)
    for var in list(tab.inv_set_vars.values())[::3]:
        var.set(False)
    tab.refresh_inventory()
    yield "some sets off"
    for var in tab.inv_set_vars.values():
        var.set(True)
    for var in list(tab.inv_main_stat_vars.values())[::2]:
        var.set(False)
    tab.refresh_inventory()
    yield "some main stats off"
    for var in tab.inv_main_stat_vars.values():
        var.set(True)
    for var in (tab.inv_unequipped_var, tab.inv_include_uncommon_var,
                tab.inv_only_assigned_presets_var):
        var.set(True)
        tab.refresh_inventory()
        yield f"{var} on"
        var.set(False)
    for level in LEVEL_CHOICES:
        tab.inv_level_var.set(level)
        tab.refresh_inventory()
        yield f"level {level}"
    tab.inv_level_var.set(LEVEL_CHOICES[0])
    # The Units rows over held amounts the snapshot may not have.
    real = tab.context.optimizer
    try:
        for units in (0, 10, 10 ** 7):
            tab.context.optimizer = SimpleNamespace(
                fragments=[SimpleNamespace(rarity_num=4, level=0)],
                raw_data={"characters": {"currencies": {
                    str(fc.UNITS): {"amount": units}}}})
            tab._refresh_units()
            yield f"{units} units"
        tab.context.optimizer = SimpleNamespace(fragments=[], raw_data={})
        tab._refresh_units()
        yield "no fragments"
    finally:
        tab.context.optimizer = real


def drive_heroes(tab):
    def probe():
        # What decides a live rebuild, beside what the widgets show.
        tab._probe = repr(tab.display_signature())

    tab.refresh_heroes()
    probe()
    yield "refreshed"
    for column in tab.hero_tree["columns"]:
        for _ in range(2):
            tab.sort_heroes(column)
            yield f"sorted by {column}"
    tab.sort_heroes("name")
    tab.show_missing_var.set(True)
    tab._on_show_missing_toggle()
    yield "missing shown"
    for index in range(len(tab.hero_data_list)):
        tab.select_hero_row(index)
        yield f"row {index}"
    tab.show_missing_var.set(False)
    tab._on_show_missing_toggle()
    yield "missing hidden"
    # A preset assigned and taken back, sorted by a column the
    # assignment moves and by one it does not.
    names = list(tab.preset_assign_combo["values"])[:4]
    for column in ("name", "gs"):
        tab.sort_heroes(column)
        for index in (0, len(tab.hero_data_list) // 2):
            tab.select_hero_row(index)
            for name in names[1:] + names[:1]:
                tab.preset_assign_combo.set(name)
                tab._on_preset_combo_change(None)
                yield f"by {column}, row {index}: {name}"


def _descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from _descendants(child)


def drive_setup(tab):
    import tkinter
    import shared_facts
    from capture import archive
    said = []
    module = type(tab).__init__.__globals__

    def record(kind, answer=None):
        def call(*args, **kwargs):
            said.append((kind, [str(a) for a in args]))
            return answer
        return call

    # The originals, kept where the other tab's driver finds them: the
    # two drivers run interleaved, and each patches the same modules.
    real_box = module["messagebox"]
    real_top = tkinter.__dict__.setdefault("_real_Toplevel",
                                           tkinter.Toplevel)
    real_tally = shared_facts.__dict__.setdefault("_real_tally",
                                                  shared_facts.tally)

    class Hidden(real_top):
        """A dialog that is built and mapped but never seen."""
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.attributes("-alpha", 0.0)

    module["messagebox"] = SimpleNamespace(
        showinfo=record("info"), showwarning=record("warning"),
        showerror=record("error"), askyesno=record("ask", False),
        NO=real_box.NO)
    tkinter.Toplevel = Hidden

    def step():
        tab._probe = list(said)
        said.clear()

    try:
        yield "built"
        tab._probe_prerequisites()
        tab._client_path_room = 120
        tab._apply_status(tab._probe_result)
        yield "probed"
        long_path = ("C:/Program Files (x86)/Some Launcher/games/"
                     "ChaosZeroNightmare_with_a_very_long_folder_name/bin")
        for room in (60, 120, 400):
            tab._client_path_room = room
            tab._apply_status({"python": ("[OK] Python 3", "green"),
                               "admin": ("[!] no", "yellow"),
                               "client_path": long_path})
            yield f"status at {room}px"
        tab._apply_status({})
        yield "status unknown"
        tab.check_status()
        yield "checking"
        tab._checking = False
        for count in (0, 1, 5):
            shared_facts.tally = lambda facts, n=count: {"x": n}
            tab._check_share()
            yield f"{count} facts to share"
        shared_facts.tally = real_tally

        def unreadable():
            raise OSError("broken")
        tab._facts_to_share = unreadable
        tab._check_share()
        yield "captures unreadable"
        sm = tab.context.settings_manager
        box = next(w for w in _descendants(tab.frame)
                   if w.winfo_class() == "TCombobox"
                   and str(w.cget("textvariable")) == str(tab.workers_var))
        for word in box["values"]:
            tab.workers_var.set(word)
            tab._probe = sm.get("optimizer_workers")
            yield f"workers {word}"
        for word in ("Off", "Strongest", "Balanced"):
            tab.archive_var.set(word)
            tab._save_archive()
            tab._probe = tab.context.config.capture_archive
            yield f"archive {word}"
        for state in ((None, None, None, (0, 0)), ("k", None, None, (0, 0)),
                      ("k", "k", OSError("bad"), (0, 0)),
                      ("k", "k", None, (0, 0)), ("k", "k", None, (1, 900)),
                      ("k", "k", None, (7, 3_200_000))):
            (tab._archive_current, tab._archive_counted, tab._archive_error,
             tab._archive_held) = state
            tab._probe = tab._archive_tip_text()
            yield f"archive tip {state}"
        folder = Path(tempfile.mkdtemp())
        try:
            (folder / archive.ARCHIVE_NAME).write_bytes(b"x" * 2_500_000)
            (folder / "loose.json").write_bytes(b"y" * 1500)
            tab._archive_folder = lambda: folder
            tab._count_archive = lambda *_args: None
            tab._refresh_archive_sizes()
            yield "archive sizes"
            for held in ((1, 2000), (12, 4_000_000_000)):
                tab._archive_counted = tab._archive_key(
                    folder / archive.ARCHIVE_NAME)
                tab._archive_held = held
                tab._delete_archive()
                step()
                yield f"delete archive asked, {held}"
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        tab.check_status = lambda: None
        for done in (SimpleNamespace(stores=["Current User"],
                                     files=["a.pem", "b.p12"], failures=[]),
                     SimpleNamespace(stores=[], files=["a.pem"],
                                     failures=[("Local Machine", "denied")]),
                     SimpleNamespace(stores=[], files=[], failures=[])):
            tab._removing, tab._removal = True, done
            tab._poll_removal()
            step()
            yield f"removal {done}"
        # Something for each dialog to offer, in this tab's own copy of
        # the settings: a default preset gone and another reweighted, an
        # assignment taken back and another moved, a combatant's
        # settings gone and another's changed.
        import json
        from character_preset_manager import normalize_to_v2
        ctx = tab.context
        pm, cpm = ctx.preset_manager, ctx.character_preset_manager
        osm = ctx.optimizer_settings_manager

        def shipped(name):
            return json.loads(tab._defaults_file_path(name).read_text(
                encoding="utf-8"))

        names = sorted(n for n in shipped("presets.json")["presets"]
                       if n in pm.presets)
        pm.delete_presets(names[:1])
        pm.save_preset(names[1], {k: v + 1 for k, v
                                  in pm.presets[names[1]].items()},
                       set_selected=False)
        assigned = sorted(rid for rid, p in normalize_to_v2(shipped(
            "character_preset.json"))["assignments"].items() if p)
        cpm.set_preset_by_id(assigned[0], None)
        cpm.set_preset_by_id(assigned[1], names[1] + " (moved)")
        chars = osm.data.setdefault("characters", {})
        rids = sorted(rid for rid in shipped("optimizer_settings.json")[
            "characters"] if rid in chars)
        chars.pop(rids[0])
        chars[rids[1]] = dict(chars[rids[1]], probe_changed=True)
        osm._write()
        for kind in ("presets", "character_preset", "optimizer_settings"):
            tab._open_restore_dialog(kind)
            step()
            yield f"{kind} opened"
            dialogs = [w for w in tab.frame.winfo_children()
                       if w.winfo_class() == "Toplevel"]
            for dlg in dialogs:
                for w in _descendants(dlg):
                    # Ticked, not toggled: a row's box can tick others.
                    if (w.winfo_class() in ("Checkbutton", "TCheckbutton")
                            and str(w.getvar(str(w.cget("variable"))))
                            != str(w.cget("onvalue"))):
                        w.invoke()
            step()
            yield f"{kind} all ticked"
            for attempt in range(2):
                for dlg in [w for w in tab.frame.winfo_children()
                            if w.winfo_class() == "Toplevel"]:
                    for w in _descendants(dlg):
                        if (w.winfo_class() == "TButton"
                                and w.cget("text") == "Restore"):
                            w.invoke()
                            break
                step()
                yield f"{kind} restore pressed {attempt}"
                for n, dlg in enumerate(
                        w for w in tab.frame.winfo_children()
                        if w.winfo_class() == "Toplevel"):
                    for m, w in enumerate(_descendants(dlg)):
                        if w.winfo_class() in ("Entry", "TEntry"):
                            w.delete(0, "end")
                            w.insert(0, f"Kept {n}.{m}")
            for dlg in [w for w in tab.frame.winfo_children()
                        if w.winfo_class() == "Toplevel"]:
                dlg.destroy()
    finally:
        module["messagebox"] = real_box
        tkinter.Toplevel = real_top
        shared_facts.tally = real_tally


DRIVERS = {"epione_tab": ("EpioneTab", "epione", drive_epione),
           "disaster_tab": ("DisasterTab", "disaster", drive_disaster),
           "scoring_tab": ("ScoringTab", "scoring", drive_scoring),
           "readjust_tab": ("ReadjustTab", "readjust", drive_readjust),
           "materials_tab": ("MaterialsTab", "materials", drive_materials),
           "gacha_history_tab": ("GachaHistoryTab", "gacha_history",
                                 drive_gacha_history),
           "capture_tab": ("CaptureTab", "capture", drive_capture),
           "inventory_tab": ("InventoryTab", "inventory", drive_inventory),
           "heroes_tab": ("HeroesTab", "heroes", drive_heroes),
           "setup_tab": ("SetupTab", "setup", drive_setup)}


def _break(view_name, name, skip=False):
    import importlib
    view = importlib.import_module(f"views.{view_name}")
    real = getattr(view, name)

    def broken(*args, **kwargs):
        if skip:
            return None
        result = real(*args, **kwargs)
        if isinstance(result, str):
            return result + "!"
        if isinstance(result, tuple) and result and isinstance(
                result[0], str):
            return (result[0] + "!",) + result[1:]
        if isinstance(result, tuple) and len(result) == 2 and isinstance(
                result[0], (list, tuple)) and isinstance(result[1], bool):
            return (list(result[0])[:-1], result[1])
        if isinstance(result, (list, tuple)):
            return type(result)(list(result)[:-1])
        return None

    setattr(view, name, broken)
    # The tab's own `from views.<view> import NAME` binding too.
    for mod in list(sys.modules.values()):
        if getattr(mod, name, None) is real and mod is not view:
            setattr(mod, name, broken)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("module")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--break", dest="broken")
    ap.add_argument("--skip", help="a view function to make do nothing")
    args = ap.parse_args(argv)
    cls_name, view_name, driver = DRIVERS[args.module]

    import os
    os.chdir(SOURCE)
    import tkinter as tk
    root = tk.Tk()
    root.attributes("-alpha", 0.0)
    work = Path(tempfile.mkdtemp())
    try:
        # A context each, its own settings copy and its own fragments: a
        # step one tab takes must not be what the other tab reads.
        contexts = []
        for side in ("old", "new"):
            live = SOURCE / "settings"
            if live.exists():
                shutil.copytree(live, work / side / "settings")
            contexts.append(_context(root, work / side))
        (old_ctx, snap), (new_ctx, _snap) = contexts
        print(f"snapshot: {Path(snap).name if snap else None}")
        old_cls, _old = _old_class(args.module, cls_name, args.ref)
        import importlib
        new_cls = getattr(importlib.import_module(
            f"ui.tabs.{args.module}"), cls_name)
        if args.broken:
            _break(view_name, args.broken)
        if args.skip:
            _break(view_name, args.skip, skip=True)
        old_tab = old_cls(old_ctx.notebook, old_ctx)
        new_tab = new_cls(new_ctx.notebook, new_ctx)
        root.update_idletasks()
        steps = differing = 0
        old_steps, new_steps = driver(old_tab), driver(new_tab)
        for label in old_steps:
            try:
                next(new_steps)
            except StopIteration:
                print(f"after {steps} step(s) the new tab had no more: "
                      f"the driver walked a different tab")
                differing += 1
                break
            except Exception as exc:                   # noqa: BLE001
                print(f"step {steps + 1} ({label}): the new tab raised "
                      f"{type(exc).__name__}: {exc}")
                differing += 1
                break
            root.update_idletasks()
            steps += 1
            a, b = dump(old_tab.frame), dump(new_tab.frame)
            # What a tooltip will say lives in the tab, not a widget; and
            # a driver may leave what a step computed in `_probe`.
            for tab, out in ((old_tab, a), (new_tab, b)):
                out.append(("tips", getattr(tab, "_tip_words", None)))
                out.append(("probe", getattr(tab, "_probe", None)))
            if a != b:
                differing += 1
                if differing <= 5:
                    print(f"step {steps} ({label}): differs")
                    shown = 0
                    for x, y in itertools.zip_longest(a, b):
                        if x != y:
                            print(f"    before {x}\n    after  {y}")
                            shown += 1
                            if shown >= 3:
                                break
        else:
            if next(new_steps, None) is not None:
                print(f"after {steps} step(s) the old tab had no more: "
                      f"the driver walked a different tab")
                differing += 1
        print(f"{steps} step(s) compared, {differing} differ")
        return 1 if differing else 0
    finally:
        root.destroy()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
