"""The capture addon, `capture/addon.py`, as mitmdump will run it.

`CaptureManager._generate_addon_script` writes the file's text, with a
block of constants appended, to the snapshots folder, and mitmdump runs
that script in ITS OWN Python. So:

- the addon may import the standard library and `zstandard`, and nothing
  else: an import of the program's own modules, or of a package only the
  program's Python has, fails the moment a capture starts;
- the generated script must compile, constants and all;
- the frozen build must carry the file where it looks for it.

It writes the snapshot ATOMICALLY. A capture rewrites one path for the
whole session while the app reads that same path, so a write in place
hands a reader a truncated file -- reported as a JSON error at some line
number, which reads as corrupt data rather than as a race.

And its markers are copies: the addon cannot import the reader's.
"""

import ast
import shutil
import sys
import tempfile
from pathlib import Path

from ._harness import add_source_to_path

NAME = "capture addon: imports, generated script, saves, markers"

# Beyond the standard library: what mitmdump's own Python carries.
ALLOWED_IMPORTS = {"zstandard"}


def _save_marker_matches(source, failures):
    """The reader's copy of the save marker must equal the addon's.

    Drift is silent and expensive: the reader stops recognising a save,
    the app stops reloading, and the tabs sit on whatever the first save
    of the session held -- which during a login burst is an inventory and
    nothing else.
    """
    from capture.manager import SAVE_MARKER
    if SAVE_MARKER not in source:
        failures.append(
            f"the reader watches for {SAVE_MARKER!r} and the addon "
            f"never prints it. Nothing would reload during a capture, and "
            f"no error would say so.")
    if 'self.log_callback(SAVE_MARKER)' not in source:
        failures.append(
            "the addon no longer prints its save marker on every save. "
            "The reload would fall back to the human-readable `Saved:` "
            "line, which is suppressed when it repeats -- and it repeats "
            "for exactly the login-burst saves that carry the shops.")


def _event_marker_matches(source, failures):
    """The reader's copy of the Event marker must equal the addon's, for
    the save marker's reason: drift is silent, and the Galactic Disaster
    rows then never light."""
    from capture.manager import EVENT_MARKER
    if f'EVENT_MARKER = "{EVENT_MARKER}"' not in source:
        failures.append(
            f"the reader watches for {EVENT_MARKER!r} and the addon "
            f"prints something else. No Galactic Disaster row would light "
            f"on its Event, and no error would say so.")


def _readjust_marker_matches(source, failures):
    """The reader's copy of the readjustment marker must equal the
    addon's: drift is silent, and a deal would never reach the Substat
    Readjustment tab's Before and After."""
    from capture.manager import READJUST_MARKER
    if f'READJUST_MARKER = "{READJUST_MARKER}"' not in source:
        failures.append(
            f"the reader watches for {READJUST_MARKER!r} and the addon "
            f"prints something else. No readjustment's Before and After "
            f"would reach the tab, and no error would say so.")


def _foreign_imports(tree):
    """[(line, module)] for every import outside the allowed set,
    anywhere in the file: a method's own import fails as surely, only
    later."""
    allowed = set(sys.stdlib_module_names) | ALLOWED_IMPORTS
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = ["." * node.level + (node.module or "")]
        else:
            continue
        found.extend((node.lineno, name) for name in names
                     if name.startswith(".")
                     or name.split(".")[0] not in allowed)
    return found


def _generated_compiles(failures):
    from capture.manager import CaptureManager
    folder = Path(tempfile.mkdtemp(prefix="addon_compile_"))
    try:
        script = CaptureManager(folder, log_callback=lambda *a, **k: None) \
            ._generate_addon_script(debug_mode=False)
        text = script.read_text(encoding="utf-8")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    try:
        compile(text, "_capture_addon.py", "exec")
    except SyntaxError as e:
        failures.append(
            f"the generated addon script does not compile: line "
            f"{e.lineno}: {e.msg}. A capture would fail the moment it "
            f"starts.")


def _bundled_where_read(failures):
    """The build ships the addon as data (`exe_contents.DATAS`) to the
    folder a frozen build reads it from. Nothing imports it, so
    PyInstaller carries it only by that entry: without it, or with
    another destination, the exe builds and every capture fails as it
    starts."""
    from build_tools import exe_contents
    from capture import manager
    pairs = [(source, dest) for source, dest in exe_contents.DATAS
             if source.endswith("addon.py")]
    bundle = Path(tempfile.gettempdir()) / "bundle"
    sys._MEIPASS = str(bundle)
    try:
        frozen = manager._addon_path()
    finally:
        del sys._MEIPASS
    want = ("capture/addon.py",
            frozen.parent.relative_to(bundle).as_posix())
    if pairs != [want]:
        failures.append(
            f"build_tools/exe_contents.py bundles the capture addon as "
            f"{pairs}, not "
            f"once as {want}, where a frozen build reads it. The exe "
            f"would build, and every capture would fail as it starts.")


def run():
    failures = []
    add_source_to_path()
    _bundled_where_read(failures)
    from capture.manager import ADDON_PATH, addon_source
    source = addon_source()

    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return [f"{ADDON_PATH.name} does not parse: line {e.lineno}: "
                f"{e.msg}. A capture would fail the moment it starts."]

    for lineno, name in _foreign_imports(tree):
        failures.append(
            f"{ADDON_PATH.name} line {lineno} imports {name!r}, which is "
            f"neither the standard library nor zstandard. mitmdump runs "
            f"the addon in its own Python: a capture would fail as it "
            f"starts.")

    _generated_compiles(failures)

    for lineno in _unencoded_text_opens(tree):
        failures.append(
            f"{ADDON_PATH.name} line {lineno}: open() in text mode with no "
            f"encoding=. The snapshot would be written in whatever the "
            f"locale happens to be and read back as something else."
        )

    if not _save_writes_atomically(tree):
        failures.append(
            "_save_data writes the snapshot in place. It has to go to a "
            "temp file and be replaced in: a capture rewrites one path "
            "all session, and a read landing mid-write gets a truncated "
            "file rather than an error saying what happened."
        )
    _save_marker_matches(source, failures)
    _event_marker_matches(source, failures)
    _readjust_marker_matches(source, failures)
    return failures


def _broken_constants():
    """Generation appending a line that does not compile. Broken from
    here: the method's f-string sits at column 0, which the faults
    runner's re-indented copy of a method cannot hold."""
    from capture import manager
    real = manager.CaptureManager._generate_addon_script

    def broken(self, debug_mode=False):
        path = real(self, debug_mode)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("addons =[,\n")
        return path

    manager.CaptureManager._generate_addon_script = broken


FAULTS = [
    ("the addon's Event marker apart from the reader's",
     "capture.addon:EVENT_MARKER",
     'EVENT_MARKER = "[SYNC] event"', 'EVENT_MARKER = "[SYNC] spot"',
     "the reader watches for"),
    ("the addon's readjustment marker apart from the reader's",
     "capture.addon:READJUST_MARKER",
     'READJUST_MARKER = "[SYNC] readjust"',
     'READJUST_MARKER = "[SYNC] reroll"',
     "No readjustment's Before"),
    ("an import of the program's own", "capture.addon:Addon",
     '        """Cleanup on shutdown."""\n',
     '        """Cleanup on shutdown."""\n        import game_data\n',
     "imports 'game_data'"),
    ("a relative import", "capture.addon:Addon",
     '        """Cleanup on shutdown."""\n',
     '        """Cleanup on shutdown."""\n        from . import hosts\n',
     "imports '.'"),
    ("a script that does not compile", "capture.addon:Addon",
     "    def done(self):\n", "    def done(self)\n",
     "does not parse"),
    ("the addon read from elsewhere when frozen", "capture.manager:_addon_path",
     'Path(bundle) / "capture"', 'Path(bundle) / "addon"',
     "where a frozen build reads it"),
    ("the addon bundled to another folder",
     "build_tools.exe_contents:DATAS",
     '("capture/addon.py", "capture"),', '("capture/addon.py", "."),',
     "where a frozen build reads it"),
    ("appended constants that do not compile", _broken_constants,
     None, None, "the generated addon script does not compile"),
    ("the snapshot written in place", "capture.addon:Addon._save_data",
     '            with open(tmp, "w", encoding="utf-8") as f:\n',
     '            with open(self.saved_path, "w", encoding="utf-8") as f:\n',
     "writes the snapshot in place"),
]


def _save_writes_atomically(tree):
    """True when `_save_data` opens a temp path and replaces into the
    snapshot, rather than opening the snapshot itself."""

    def names(node, attr):
        return (isinstance(node, ast.Attribute) and node.attr == attr)

    for node in ast.walk(tree):
        if not (isinstance(node, ast.FunctionDef)
                and node.name == "_save_data"):
            continue
        calls = [c for c in ast.walk(node) if isinstance(c, ast.Call)]
        opens_it = any(
            isinstance(c.func, ast.Name) and c.func.id == "open"
            and c.args and names(c.args[0], "saved_path") for c in calls)
        replaces_it = any(
            names(c.func, "replace") and c.args
            and names(c.args[0], "saved_path") for c in calls)
        return replaces_it and not opens_it
    return False


def _unencoded_text_opens(tree):
    """Line numbers of text-mode open() calls with no explicit encoding."""
    bad = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "open"):
            continue
        if any(kw.arg == "encoding" for kw in node.keywords):
            continue
        mode = "r"
        if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
            mode = str(node.args[1].value)
        if "b" in mode:
            continue
        bad.append(node.lineno)
    return bad
