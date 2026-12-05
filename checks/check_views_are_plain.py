"""`Vribbels/views/` imports no toolkit and no UI.

The views layer is what a tab SHOWS, as plain data: rows, cells,
colours by name, tooltips, the text of every computed label. Both the Tk
tabs and the Qt ones read it (`plan_qt_port.md`, section 4), which works
only while it imports neither toolkit and nothing from `ui/`: one import
of `tkinter` here and the Qt program loads Tk, one of `ui` and it drags
in the whole Tk interface.

Two halves:

1. every import statement in the package, read from the source, so a
   complaint names the line;
2. every module imported in a fresh process, and what that loaded: an
   import of a core module that itself reaches a toolkit passes the
   first half and fails here.
"""

import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from ._harness import SOURCE_ROOT

NAME = "the views layer imports no toolkit and no UI"

VIEWS = SOURCE_ROOT / "views"
FORBIDDEN = ("tkinter", "_tkinter", "PySide6", "shiboken6", "PyQt5",
             "PyQt6", "ui")

# More files to read as views, and a folder to import beside them, for
# this check's own faults.
EXTRA_FILES = []
EXTRA_PATH = []

# Run in a fresh process: imports each module (a views module by name,
# an extra file by path) and prints, as JSON, what of the forbidden set
# each import loaded.
_PROBE = """
import importlib, importlib.util, json, sys
names, paths, forbidden = (json.loads(a) for a in sys.argv[1:4])
out = {}
def loaded(before):
    return sorted(m for m in set(sys.modules) - before
                  if m.split(".")[0] in forbidden)
for name in names:
    before = set(sys.modules)
    try:
        importlib.import_module(name)
        out[name] = loaded(before)
    except Exception as e:
        out[name] = ["(import failed: %s: %s)" % (type(e).__name__, e)]
for i, path in enumerate(paths):
    spec = importlib.util.spec_from_file_location("extra_%d" % i, path)
    before = set(sys.modules)
    try:
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
        out[path] = loaded(before)
    except Exception as e:
        out[path] = ["(import failed: %s: %s)" % (type(e).__name__, e)]
print(json.dumps(out))
"""


def _forbidden(name):
    return name.split(".")[0] in FORBIDDEN


def _static(path):
    """[(line, module)] of the forbidden imports in `path`."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [(node.lineno, a.name) for a in node.names
                      if _forbidden(a.name)]
        elif isinstance(node, ast.ImportFrom):
            if node.level > 1:
                found.append((node.lineno,
                              "." * node.level + (node.module or "")))
            elif node.level == 0 and _forbidden(node.module or ""):
                found.append((node.lineno, node.module))
    return found


def _loaded(names, paths):
    """({module or file: [forbidden modules its import loaded]}, None),
    or (None, why the probe did not run). One process for all, so a
    module reaching what an earlier one already loaded goes unnamed
    until the earlier one is fixed."""
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [str(SOURCE_ROOT), *map(str, EXTRA_PATH)]))
    run = subprocess.run(
        [sys.executable, "-c", _PROBE, json.dumps(names),
         json.dumps([str(p) for p in paths]), json.dumps(FORBIDDEN)],
        cwd=SOURCE_ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="replace", stdin=subprocess.DEVNULL, timeout=120, env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False)
    for line in reversed(run.stdout.splitlines()):
        if line.startswith("{"):
            return json.loads(line), None
    tail = (run.stderr or run.stdout).strip().splitlines()[-3:]
    return None, " / ".join(tail) or f"exit {run.returncode}"


def run():
    own = sorted(VIEWS.glob("*.py"))
    failures = []
    for path in [*own, *EXTRA_FILES]:
        for lineno, module in _static(path):
            failures.append(
                f"{path.name} line {lineno} imports {module!r}. The views "
                f"layer is read by both the Tk and the Qt tabs, so it may "
                f"import neither toolkit nor `ui/`: move what needs one "
                f"into the tab, or pass it in (a `measure` callable for a "
                f"text width).")
    names = [f"views.{p.stem}" for p in own if p.stem != "__init__"]
    loaded, why = _loaded(names, EXTRA_FILES)
    if loaded is None:
        return [*failures, f"the views could not be imported: {why}"]
    for module, held in loaded.items():
        if held and held[0].startswith("(import failed"):
            failures.append(f"{Path(module).name} cannot be imported on "
                            f"its own: {held[0][1:-1]}")
        elif held:
            failures.append(
                f"importing {Path(module).name} loads {', '.join(held)}: "
                f"something it imports reaches a toolkit or `ui/`, and "
                f"every program reading the views would load it too.")
    return failures


def _view_file(name, text, beside=None):
    folder = Path(tempfile.mkdtemp(prefix="views_fault_"))
    path = folder / name
    path.write_text(text, encoding="utf-8")
    EXTRA_FILES.append(path)
    if beside:
        (folder / beside[0]).write_text(beside[1], encoding="utf-8")
        EXTRA_PATH.append(folder)


def _a_view_importing_tk():
    _view_file("tk_view.py", "import tkinter\n")


def _a_view_importing_ui():
    _view_file("ui_view.py", "from ui.scaling import px\n")


def _a_view_reaching_tk_through_core():
    _view_file("indirect_view.py", "import fault_core\n",
               beside=("fault_core.py", "import tkinter\n"))


FAULTS = [
    ("a view importing tkinter", _a_view_importing_tk, None, None,
     "imports 'tkinter'"),
    ("a view importing ui", _a_view_importing_ui, None, None,
     "imports 'ui.scaling'"),
    ("a view reaching tkinter through a core module",
     _a_view_reaching_tk_through_core, None, None,
     "indirect_view.py loads"),
]
