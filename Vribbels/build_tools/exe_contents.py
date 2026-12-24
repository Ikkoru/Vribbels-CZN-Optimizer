"""What the exe holds: the one place the build's contents are written.

`vribbels.spec` reads this to build; the checks read it to hold what
the frozen program needs (`check_addon_template`, `check_shared_facts`,
`check_exe_contents`). It imports nothing from PyInstaller, so a check
can read it without one installed.

Paths are relative to `Vribbels/`, with forward slashes; `datas` makes
them absolute for the spec.
"""

from pathlib import Path

NAME = "Vribbels_CZN_Optimizer_Ikkoru"
ENTRY = "czn_optimizer_gui.py"

# (source, folder in the bundle). Data, not modules: what the program
# READS at run time from beside itself, and nothing imports.
# capture/addon.py is here because nothing imports it either: the
# capture writes it out for mitmdump. game_data is not: its modules are
# in the bundle, and nothing reads its files in a frozen build (the
# validator and the client sync run from source).
DATAS = (
    ("images", "images"),
    ("zstd_dictionary.bin", "."),
    ("capture/addon.py", "capture"),
    ("default_settings/presets.json", "default_settings"),
    ("default_settings/defaults_history.json", "default_settings"),
    ("default_settings/preset_archetypes.json", "default_settings"),
    ("default_settings/character_preset.json", "default_settings"),
    ("default_settings/optimizer_settings.json", "default_settings"),
    ("default_settings/shared_facts/shared_facts.json",
     "default_settings/shared_facts"),
)

# Tcl/Tk's library, which `build_tcl/prepare_tcl_data.py` unpacks only
# when PyInstaller cannot find it itself; a folder it removed is left
# out, since PyInstaller then collects its own copy.
TCL_DATAS = (
    ("build_tcl/_tcl_data", "_tcl_data"),
    ("build_tcl/_tk_data", "_tk_data"),
)

# Left out: what the program never imports, which a onefile exe would
# otherwise unpack at every launch. NumPy and Pillow's AVIF and WebP
# codecs come in only because Pillow imports them where they are
# installed (every image shipped is a PNG); the rest is the standard
# library's test, help and REPL machinery.
EXCLUDES = ("numpy", "PIL._avif", "PIL._webp", "unittest", "pydoc_data",
            "xmlrpc", "_pyrepl", "PySide6", "shiboken6")

HIDDEN_IMPORTS = ("PIL._tkinter_finder",)

# Files PyInstaller's hooks collect that the program never uses, taken
# out of the bundle after the analysis: what `EXCLUDES` cannot reach,
# since a hook adds them as files, not as modules. Paths as the bundle
# holds them, forward slashes. A name drops that file; a name ending in
# "/" drops the folder's contents. Every entry must match something, or
# the build stops (`drop`): a renamed file would otherwise come back
# into the exe without a word.
DROP = ()

# ------------------------------------------------------------ the Qt shell
#
# What `build_exe.py` builds unless given `--tk`; it sets `VARIANT_ENV`
# for the spec. Named apart from the Tk exe, which can sit in the same
# folder over the same settings. The same data; no Tcl/Tk, and of Qt only what a Widgets program
# drawing with Fusion uses.
VARIANT_ENV = "VRIBBELS_EXE_VARIANT"

QT_NAME = "Vribbels_CZN_Optimizer_Ikkoru_Qt"
QT_ENTRY = "czn_optimizer_qt.py"
# Tk and Pillow's bridge to it are the other program's; QtNetwork is
# nothing's (the update check is urllib's, over Python's own ssl).
QT_EXCLUDES = tuple(e for e in EXCLUDES if e not in ("PySide6", "shiboken6")
                    ) + ("tkinter", "_tkinter", "PIL._tkinter_finder",
                         "PySide6.QtNetwork")
QT_HIDDEN_IMPORTS = ()
# What PySide6's hook collects and the shell never loads:
#   translations/        Qt's own strings in other languages
#   opengl32sw.dll       software OpenGL; Widgets paint with raster
#   Qt6Network.dll       Qt's networking, collected as a DLL some other
#                        Qt module links; with QtNetwork excluded, the
#                        hook brings none of its TLS and network-
#                        information plugins or Qt's OpenSSL copies
#                        (Python's own libssl-3.dll stays, for urllib)
#   Qt6Svg.dll, iconengines/, imageformats but qico
#                        every image shipped is a PNG, built into QtGui
#   platforms but qwindows  so `--shot` (offscreen) runs from source only
#   generic/             touch-screen input
#   styles/              the Windows 11 style; the shell draws with Fusion
_IMAGEFORMATS = ("qgif", "qicns", "qjpeg", "qsvg", "qtga", "qtiff",
                 "qwbmp", "qwebp")
_PLATFORMS = ("qdirect2d", "qminimal", "qoffscreen")
QT_DROP = (
    "PySide6/translations/", "PySide6/opengl32sw.dll",
    "PySide6/plugins/generic/", "PySide6/plugins/styles/",
    "PySide6/plugins/iconengines/", "PySide6/Qt6Network.dll",
    "PySide6/Qt6Svg.dll",
) + tuple(f"PySide6/plugins/imageformats/{n}.dll" for n in _IMAGEFORMATS
          ) + tuple(f"PySide6/plugins/platforms/{n}.dll" for n in _PLATFORMS)


class Variant:
    """One exe's build: what the spec hands PyInstaller."""

    def __init__(self, name, entry, excludes, hidden_imports, drop_,
                 tcl):
        self.NAME, self.ENTRY = name, entry
        self.EXCLUDES, self.HIDDEN_IMPORTS = excludes, hidden_imports
        self.DROP, self.tcl = drop_, tcl

    def datas(self, root):
        return datas(root, tcl=self.tcl)


def variant(word=None):
    """The build `word` names ("qt", the default, or "tk"). Read when
    called, so a check that patches a list here sees it in the spec."""
    word = word or "qt"
    if word not in ("tk", "qt"):
        raise ValueError(f"no exe variant {word!r}: tk or qt")
    if word == "qt":
        return Variant(QT_NAME, QT_ENTRY, QT_EXCLUDES, QT_HIDDEN_IMPORTS,
                       QT_DROP, tcl=False)
    return Variant(NAME, ENTRY, EXCLUDES, HIDDEN_IMPORTS, DROP, tcl=True)


def datas(root, tcl=True):
    """`DATAS`, and `TCL_DATAS` where present (and `tcl`), as the
    spec's absolute (source, destination) pairs under `root`."""
    root = Path(root)
    pairs = list(DATAS) + [(src, dest) for src, dest in TCL_DATAS
                           if tcl and (root / src).is_dir()]
    return [(str(root / src), dest) for src, dest in pairs]


def _bundle_name(entry):
    return entry[0].replace("\\", "/")


def _matches(name, pattern):
    if pattern.endswith("/"):
        return name.startswith(pattern)
    return name == pattern


def drop(binaries, datas, patterns=None):
    """`binaries` and `datas` (PyInstaller's TOC lists of (name, path,
    typecode)) without what `patterns` (default `DROP`) names, the
    names dropped, and the patterns that matched nothing."""
    patterns = DROP if patterns is None else tuple(patterns)
    used, dropped = set(), []

    def keep(entry):
        name = _bundle_name(entry)
        hits = [p for p in patterns if _matches(name, p)]
        used.update(hits)
        if hits:
            dropped.append(name)
        return not hits

    kept_binaries = [e for e in binaries if keep(e)]
    kept_datas = [e for e in datas if keep(e)]
    unmatched = [p for p in patterns if p not in used]
    return kept_binaries, kept_datas, dropped, unmatched
