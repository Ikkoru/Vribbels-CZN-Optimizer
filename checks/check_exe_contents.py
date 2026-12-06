"""The exe's build carries what `build_tools/exe_contents.py` says.

`zCreate exe.bat` runs `build_tools/build_exe.py`, which runs PyInstaller
on `build_tools/vribbels.spec`, which reads `exe_contents`. Each link
fails late: a spec that hard-codes a list of its own builds an exe the
checks reading `exe_contents` no longer describe; a `DROP` entry that
matches nothing lets a renamed file back into the exe unnoticed; a spec
that git ignores leaves a fresh clone with nothing to build.

Held by executing the spec with stand-ins for PyInstaller's
`Analysis`, `PYZ` and `EXE`, which record what they are given, so no
build runs.
"""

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


def _run_spec(binaries=(), datas=()):
    """The spec run under the stand-ins: (recorder, SystemExit or None),
    with what it printed swallowed."""
    import contextlib
    import io
    recorder = _Recorder(binaries, datas)
    code = compile(SPEC.read_text(encoding="utf-8"), str(SPEC), "exec")
    stopped = None
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            exec(code, recorder.names())
        except SystemExit as e:
            stopped = e
    return recorder, stopped


def _spec_uses_contents(exe_contents):
    out = []
    recorder, stopped = _run_spec()
    if stopped is not None:
        return [f"vribbels.spec stopped with nothing to drop: {stopped}"]
    scripts, kwargs = recorder.calls["Analysis"]
    want = {
        "datas": exe_contents.datas(SOURCE_ROOT),
        "excludes": list(exe_contents.EXCLUDES),
        "hiddenimports": list(exe_contents.HIDDEN_IMPORTS),
    }
    for key, value in want.items():
        if kwargs.get(key) != value:
            out.append(
                f"vribbels.spec gives PyInstaller {key}={kwargs.get(key)}, "
                f"not exe_contents' {value}. The checks that read "
                f"exe_contents would describe an exe the build does not "
                f"make.")
    if scripts != [str(SOURCE_ROOT / exe_contents.ENTRY)]:
        out.append(f"vribbels.spec builds {scripts}, not "
                   f"exe_contents.ENTRY ({exe_contents.ENTRY}).")
    exe = recorder.calls.get("EXE", ((), {}))[1]
    if exe.get("name") != exe_contents.NAME:
        out.append(f"vribbels.spec names the exe {exe.get('name')}, not "
                   f"exe_contents.NAME ({exe_contents.NAME}).")
    if exe.get("console") is not False:
        out.append("vribbels.spec builds a console exe: every launch "
                   "would open a console window beside the program.")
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
    return (_spec_uses_contents(exe_contents) + _drops(exe_contents)
            + _sources_exist(exe_contents) + _launcher())


FAULTS = [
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
    ("a data file shipped that is not there",
     "build_tools.exe_contents:DATAS",
     '("zstd_dictionary.bin", "."),', '("zstd_dict.bin", "."),',
     "which is not in Vribbels/"),
]
