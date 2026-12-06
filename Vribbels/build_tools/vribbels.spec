# -*- mode: python ; coding: utf-8 -*-
# The exe's build. What goes in is `exe_contents.py`, which the checks
# also read; this file only hands it to PyInstaller. Run by
# `build_exe.py` (`zCreate exe.bat`): `pyinstaller vribbels.spec`
# takes no other build options from the command line, so this file and
# `exe_contents.py` are the whole definition. Which exe, the Tk
# program's or the Qt shell's, is `exe_contents.VARIANT_ENV`
# (`build_exe.py --qt` sets it).
import os
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent  # noqa: F821 (PyInstaller's name)
sys.path.insert(0, SPECPATH)  # noqa: F821
import exe_contents  # noqa: E402

contents = exe_contents.variant(os.environ.get(exe_contents.VARIANT_ENV))

a = Analysis(  # noqa: F821
    [str(ROOT / contents.ENTRY)],
    pathex=[],
    binaries=[],
    datas=contents.datas(ROOT),
    hiddenimports=list(contents.HIDDEN_IMPORTS),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=list(contents.EXCLUDES),
    noarchive=False,
    optimize=0,
)

a.binaries, a.datas, _dropped, _unmatched = exe_contents.drop(
    a.binaries, a.datas, contents.DROP)
for _name in _dropped:
    print(f"DROPPED {_name}")
if _unmatched:
    raise SystemExit(
        f"FAILED: exe_contents' DROP names what the analysis did not "
        f"collect: {_unmatched}. A file renamed by an upgrade would come "
        f"back into the exe; fix the entry.")

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=contents.NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
