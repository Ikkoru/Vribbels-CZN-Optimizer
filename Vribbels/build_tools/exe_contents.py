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
            "xmlrpc", "_pyrepl")

HIDDEN_IMPORTS = ("PIL._tkinter_finder",)

# Files PyInstaller's hooks collect that the program never uses, taken
# out of the bundle after the analysis: what `EXCLUDES` cannot reach,
# since a hook adds them as files, not as modules. Paths as the bundle
# holds them, forward slashes. A name drops that file; a name ending in
# "/" drops the folder's contents. Every entry must match something, or
# the build stops (`drop`): a renamed file would otherwise come back
# into the exe without a word.
DROP = ()


def datas(root):
    """`DATAS`, and `TCL_DATAS` where present, as the spec's absolute
    (source, destination) pairs under `root`."""
    root = Path(root)
    pairs = list(DATAS) + [(src, dest) for src, dest in TCL_DATAS
                           if (root / src).is_dir()]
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
