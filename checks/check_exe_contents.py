"""The exe's build carries what `build_tools/exe_contents.py` says.

`zCreate exe.bat` runs `build_tools/build_exe.py`, which runs PyInstaller
on `build_tools/vribbels.spec`, which reads `exe_contents`. Each link
fails late: a spec that hard-codes a list of its own builds an exe the
checks reading `exe_contents` no longer describe; a `DROP` entry that
matches nothing lets a renamed file back into the exe unnoticed; a spec
that git ignores leaves a fresh clone with nothing to build; a module
imported by a name worked out at run time is one PyInstaller cannot see,
so the program runs from source and its exe dies on the import.

Held by executing the spec with stand-ins for PyInstaller's
`Analysis`, `PYZ` and `EXE`, which record what they are given, so no
build runs.
"""

import ast
import subprocess
import sys

from ._harness import REPO_ROOT, SOURCE_ROOT, add_source_to_path

NAME = "the exe's build carries exe_contents"

SPEC = SOURCE_ROOT / "build_tools" / "vribbels.spec"
BAT = REPO_ROOT / "zCreate exe.bat"


class _Recorder:
    """What the spec handed PyInstaller: the stand-ins' arguments."""

    def __init__(self, binaries, datas):
        self.calls = {}
        self.binaries, self.datas = binaries, datas

    def names(self):
        recorder = self

        class Analysis:
            def __init__(self, scripts, **kwargs):
                recorder.calls["Analysis"] = (scripts, kwargs)
                self.binaries = list(recorder.binaries)
                self.datas = list(recorder.datas)
                self.pure, self.scripts = [], []

        def PYZ(*args, **kwargs):
            recorder.calls["PYZ"] = (args, kwargs)
            return "pyz"

        def EXE(*args, **kwargs):
            recorder.calls["EXE"] = (args, kwargs)
            return "exe"

        return {"Analysis": Analysis, "PYZ": PYZ, "EXE": EXE,
                "SPECPATH": str(SPEC.parent), "__name__": "__main__"}


def _run_spec(binaries=(), datas=(), word="tk"):
    """The spec run under the stand-ins for the exe `word` names:
    (recorder, SystemExit or None), with what it printed swallowed."""
    import contextlib
    import io
    import os
    recorder = _Recorder(binaries, datas)
    code = compile(SPEC.read_text(encoding="utf-8"), str(SPEC), "exec")
    stopped = None
    sys.path.insert(0, str(SPEC.parent))
    import exe_contents
    held = os.environ.get(exe_contents.VARIANT_ENV)
    os.environ[exe_contents.VARIANT_ENV] = word
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            exec(code, recorder.names())
        except SystemExit as e:
            stopped = e
        finally:
            if held is None:
                os.environ.pop(exe_contents.VARIANT_ENV, None)
            else:
                os.environ[exe_contents.VARIANT_ENV] = held
    return recorder, stopped


def _spec_uses_contents(exe_contents, word):
    out = []
    contents = exe_contents.variant(word)
    # The Qt exe's DROP names files only a PySide6 analysis collects:
    # run with none collected, the spec would stop on every entry.
    held = exe_contents.QT_DROP
    exe_contents.QT_DROP = ()
    try:
        recorder, stopped = _run_spec(word=word)
    finally:
        exe_contents.QT_DROP = held
    if stopped is not None:
        return [f"vribbels.spec ({word}) stopped with nothing to drop: "
                f"{stopped}"]
    scripts, kwargs = recorder.calls["Analysis"]
    want = {
        "datas": contents.datas(SOURCE_ROOT),
        "excludes": list(contents.EXCLUDES),
        "hiddenimports": list(contents.HIDDEN_IMPORTS),
    }
    for key, value in want.items():
        if kwargs.get(key) != value:
            out.append(
                f"vribbels.spec ({word}) gives PyInstaller "
                f"{key}={kwargs.get(key)}, not exe_contents' {value}. The "
                f"checks that read exe_contents would describe an exe the "
                f"build does not make.")
    if scripts != [str(SOURCE_ROOT / contents.ENTRY)]:
        out.append(f"vribbels.spec ({word}) builds {scripts}, not "
                   f"{contents.ENTRY}.")
    exe = recorder.calls.get("EXE", ((), {}))[1]
    if exe.get("name") != contents.NAME:
        out.append(f"vribbels.spec ({word}) names the exe "
                   f"{exe.get('name')}, not {contents.NAME}.")
    if exe.get("console") is not False:
        out.append(f"vribbels.spec ({word}) builds a console exe: every "
                   f"launch would open a console window beside the "
                   f"program.")
    return out


def _toolkits_apart(exe_contents):
    """Each exe leaves the other's toolkit out: a onefile exe unpacks
    all it holds at every launch, and either toolkit is tens of MB."""
    out = []
    tk, qt = exe_contents.variant("tk"), exe_contents.variant("qt")
    for name in ("PySide6", "shiboken6"):
        if name not in tk.EXCLUDES:
            out.append(f"the Tk exe does not exclude {name}: where it is "
                       f"installed, every launch unpacks Qt for nothing.")
    for name in ("tkinter", "_tkinter"):
        if name not in qt.EXCLUDES:
            out.append(f"the Qt exe does not exclude {name}.")
    tcl = {str(SOURCE_ROOT / src) for src, _dest in exe_contents.TCL_DATAS}
    if any(src in tcl for src, _dest in qt.datas(SOURCE_ROOT)):
        out.append("the Qt exe ships the Tcl/Tk library.")
    if qt.ENTRY == tk.ENTRY or qt.NAME == tk.NAME:
        out.append("the Qt exe has the Tk exe's entry point or name: one "
                   "build overwrites the other.")
    return out


def _drops(exe_contents):
    """`drop` takes out what DROP names, and the spec stops on an entry
    that matched nothing."""
    out = []
    binaries = [("PySide6\\opengl32sw.dll", "x", "BINARY"),
                ("python314.dll", "x", "BINARY")]
    datas = [("PySide6\\translations\\qt_de.qm", "x", "DATA"),
             ("PySide6\\translationsX.txt", "x", "DATA"),
             ("images\\a.png", "x", "DATA")]
    patterns = ("PySide6/opengl32sw.dll", "PySide6/translations/",
                "PySide6/Qt6Gone.dll")
    kept_b, kept_d, dropped, unmatched = exe_contents.drop(
        binaries, datas, patterns)
    if [e[0] for e in kept_b] != ["python314.dll"] or \
            [e[0] for e in kept_d] != ["PySide6\\translationsX.txt",
                                       "images\\a.png"]:
        out.append(f"exe_contents.drop keeps {kept_b + kept_d}: a name "
                   f"drops only that file, a name ending in / only that "
                   f"folder's contents.")
    if unmatched != ["PySide6/Qt6Gone.dll"]:
        out.append(f"exe_contents.drop says {unmatched} matched nothing, "
                   f"not ['PySide6/Qt6Gone.dll']. A file renamed by an "
                   f"upgrade would come back into the exe unnoticed.")
    if dropped != ["PySide6/opengl32sw.dll",
                   "PySide6/translations/qt_de.qm"]:
        out.append(f"exe_contents.drop reports {dropped} as dropped.")

    held = exe_contents.DROP
    exe_contents.DROP = ("PySide6/Qt6Gone.dll",)
    try:
        _recorder, stopped = _run_spec(binaries, datas)
    finally:
        exe_contents.DROP = held
    if stopped is None:
        out.append("vribbels.spec builds on when exe_contents.DROP names "
                   "a file the analysis did not collect: a renamed file "
                   "would come back into the exe without a word.")
    return out


def _sources_exist(exe_contents):
    return [f"exe_contents.DATAS ships {src}, which is not in Vribbels/: "
            f"the build stops on it."
            for src, _dest in exe_contents.DATAS
            if not (SOURCE_ROOT / src).exists()]


# Where the exe's own modules live: everything under Vribbels/ but the
# folders of scripts, data and the user's files.
NOT_SHIPPED = ("build_tools", "build_tcl", "default_settings", "settings",
               "snapshots", "client_archive", "cache", "dist", "build")


def _shipped_sources():
    for path in sorted(SOURCE_ROOT.rglob("*.py")):
        if path.relative_to(SOURCE_ROOT).parts[0] not in NOT_SHIPPED:
            yield (path.relative_to(SOURCE_ROOT).as_posix(),
                   path.read_text(encoding="utf-8"))


def _imports_are_seen(exe_contents):
    """No module is imported by a computed name, or by a literal one
    neither exe's hidden imports hold."""
    out = []
    hidden = set(exe_contents.HIDDEN_IMPORTS) | set(
        exe_contents.QT_HIDDEN_IMPORTS)
    for name, text in _shipped_sources():
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node, ast.Call):
                continue
            called = getattr(node.func, "attr",
                             getattr(node.func, "id", None))
            if called not in ("import_module", "__import__"):
                continue
            first = node.args[0] if node.args else None
            if isinstance(first, ast.Constant) and first.value in hidden:
                continue
            out.append(f"{name}:{node.lineno} imports a module through "
                       f"{called}, which PyInstaller does not see: the exe "
                       f"lacks the module and dies on the import. Write a "
                       f"plain import, inside the function if it should "
                       f"wait.")
    return out


def _launcher():
    out = []
    text = BAT.read_text(encoding="ascii", errors="replace")
    if "build_tools\\build_exe.py" not in text:
        out.append("zCreate exe.bat does not run build_tools\\build_exe.py: "
                   "a build from it skips the steps or the spec.")
    from build_tools import build_exe
    if not (build_exe.HERE / "vribbels.spec").is_file():
        out.append("build_exe.py runs a vribbels.spec that is not there.")
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", str(SPEC.relative_to(REPO_ROOT))],
        cwd=REPO_ROOT, check=False).returncode == 0
    if ignored:
        out.append("git ignores build_tools/vribbels.spec: a fresh clone "
                   "has no spec to build from (.gitignore's *.spec needs "
                   "its exception).")
    return out


def run():
    add_source_to_path()
    if str(SOURCE_ROOT / "build_tools") not in sys.path:
        sys.path.insert(0, str(SOURCE_ROOT / "build_tools"))
    from build_tools import exe_contents
    # The spec imports it by its plain name: the same module object, so
    # a fault patched into one is seen through the other.
    sys.modules["exe_contents"] = exe_contents
    return (_spec_uses_contents(exe_contents, "tk")
            + _spec_uses_contents(exe_contents, "qt")
            + _toolkits_apart(exe_contents) + _drops(exe_contents)
            + _sources_exist(exe_contents) + _imports_are_seen(exe_contents)
            + _launcher())


def _a_tab_by_name():
    """Fault: a source file that loads a tab through `importlib`."""
    global _shipped_sources
    real = _shipped_sources

    def sources():
        yield from real()
        yield ("ui_qt/by_name.py",
               "import importlib\n"
               "def make(tab):\n"
               "    return importlib.import_module(f'.{tab}', 'ui_qt')\n")
    _shipped_sources = sources


FAULTS = [
    ("a tab loaded by its name", _a_tab_by_name, None, None,
     "which PyInstaller does not see"),
    ("a pattern that matched nothing not reported",
     "build_tools.exe_contents:drop",
     "unmatched = [p for p in patterns if p not in used]",
     "unmatched = []", "matched nothing"),
    ("a folder pattern dropping a same-prefix file",
     "build_tools.exe_contents:_matches",
     "return name.startswith(pattern)",
     'return name.startswith(pattern.rstrip("/"))',
     "only that folder's contents"),
    ("the spec building on past an unmatched entry",
     "build_tools.exe_contents:drop",
     "    return kept_binaries, kept_datas, dropped, unmatched",
     "    return kept_binaries, kept_datas, dropped, []",
     "builds on when"),
    ("the spec ignoring the variant",
     "build_tools.exe_contents:variant",
     '    if word == "qt":',
     '    if word == "QT":',
     "one build overwrites the other"),
    ("the Qt exe bundling Tk",
     "build_tools.exe_contents:QT_EXCLUDES",
     '("tkinter", "_tkinter", ', '(',
     "does not exclude tkinter"),
    ("a data file shipped that is not there",
     "build_tools.exe_contents:DATAS",
     '("zstd_dictionary.bin", "."),', '("zstd_dict.bin", "."),',
     "which is not in Vribbels/"),
]
