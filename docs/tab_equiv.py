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

The window is never shown: it is mapped at alpha 0 (`.claude/rules/
ui.md`, *Measuring the UI without a window*).
"""

import argparse
import importlib.util
import itertools
import shutil
import subprocess
import sys
import tempfile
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
    folder = Path(tempfile.mkdtemp())
    path = folder / f"_old_{module}.py"
    path.write_text(text, encoding="utf-8")
    name = f"ui.tabs._old_{module}"
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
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


DRIVERS = {"epione_tab": ("EpioneTab", "epione", drive_epione),
           "disaster_tab": ("DisasterTab", "disaster", drive_disaster),
           "scoring_tab": ("ScoringTab", "scoring", drive_scoring)}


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
