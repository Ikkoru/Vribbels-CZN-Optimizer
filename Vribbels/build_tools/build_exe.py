"""Build the exe: the steps that bring the shipped files level, then
PyInstaller on `vribbels.spec`. What `zCreate exe.bat` runs.

    python build_tools/build_exe.py [--bundle-only] [--dist DIR] [--work DIR]
                                    [--qt]

`--qt` builds the Qt shell's exe (`exe_contents.QT_*`) in place of the
Tk program's, and skips the Tcl step, which only the Tk exe needs.

`--bundle-only` skips the steps that rewrite tracked files (the
defaults, the shared facts, the client's facts, the season estimate)
and builds what the tree already holds: for a build from a `git
archive` of a commit, so the exe ships exactly that commit. The Tcl
step still runs, as the bundle needs it. `--dist` and `--work` say
where the exe and PyInstaller's working files go: by default
`Vribbels/dist` and `Vribbels/build`.

A step that fails stops the build, except the two that only bring
figures level with this machine's client and captures: those leave the
last copy shipped, which is said, and the build goes on.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                      # Vribbels/
sys.path.insert(0, str(HERE))
import colour_output  # noqa: E402

RED = "\x1b[91m"
RESET = "\x1b[0m"

# (what it runs, from Vribbels/; what it says when it fails; whether a
# failure stops the build; whether `--bundle-only` runs it). In order:
# each reads what the one before wrote.
STEPS = (
    # Strips the per-user state a copy from settings/ brings.
    (["default_settings/normalize/normalize_defaults.py"],
     "NORMALIZE FAILED", True, False),
    # The game facts every copy reads beside its own captures: yours
    # are folded into the shipped file. Review its diff before
    # committing.
    (["default_settings/normalize/fold_shared_facts.py"],
     "SHARED FACTS FOLD FAILED", True, False),
    # Every value each default has held, from git: what tells a
    # player's unchanged settings from changed ones where no sync
    # recorded them. Commit the file it writes with the release.
    (["default_settings/normalize/defaults_history.py"],
     "DEFAULTS HISTORY FAILED", True, False),
    # The game client's facts the build ships, brought level with this
    # machine's client: game_data/from_client.py, and the units a patch
    # added written into game_data's own tables. Review its diff before
    # committing.
    (["../docs/client_tables.py", "--ship"],
     "THE CLIENT'S FACTS WERE NOT SHIPPED: the build carries the last copy",
     False, False),
    # The live season's Chaos figures, off your captured runs, written
    # into chaos_estimate.SHIPPED between its markers, with
    # docs/chaos_runs.tsv; after the step above, which ships the node
    # tree. Review both diffs before committing. A new season's flat
    # bosses, the rate events and new currency ids stay yours: the
    # report says so.
    (["../docs/chaos_runs.py", "--ship"],
     "THE CHAOS FIGURES WERE NOT SHIPPED: the build carries the last copy",
     False, False),
    # Tcl/Tk 9 keeps its library inside the DLL, where PyInstaller
    # cannot find it, and its runtime hook then raises on the exe's
    # first line. This unpacks the library only when PyInstaller needs
    # the help; `exe_contents.datas` adds what it leaves.
    (["build_tcl/prepare_tcl_data.py"], "TCL DATA PREP FAILED", True, True),
)
# The steps only the Tk exe needs.
TK_ONLY = {"build_tcl/prepare_tcl_data.py"}


def _red(text):
    return RED + text + RESET if colour_output._ask_for_colour() else text


def _reminder():
    """What the maintainer is told before the build: where the preset
    table and the shipped presets disagree, and which default files a
    copy from settings/ would change. Reminders: the build goes on."""
    subprocess.run([sys.executable, "../docs/preset_weights_table.py"],
                   cwd=ROOT, check=False)
    print()
    print("Don't forget to:")
    # Flushed: the script below writes to the same console, and output
    # sent to a file would otherwise put its lines first.
    print("0. Ensure the default settings are correct", flush=True)
    subprocess.run([sys.executable,
                    "./default_settings/normalize/compare_defaults.py"],
                   cwd=ROOT, check=False)
    print("3. Be happy")
    print(flush=True)


def _run(argv):
    """`argv` through `colour_output`, from Vribbels/: its exit code."""
    return colour_output.main(argv)


def main(args=None):
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0])
    parser.add_argument("--bundle-only", action="store_true")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--work", type=Path, default=ROOT / "build")
    parser.add_argument("--qt", action="store_true")
    opts = parser.parse_args(args)
    import exe_contents
    # Read by the spec, in the PyInstaller process this starts.
    os.environ[exe_contents.VARIANT_ENV] = "qt" if opts.qt else "tk"

    os.chdir(ROOT)
    if not opts.bundle_only:
        _reminder()
    for argv, failed, stops, bundle in STEPS:
        if opts.bundle_only and not bundle:
            continue
        if opts.qt and argv[0] in TK_ONLY:
            continue
        if _run([sys.executable, *argv]) != 0:
            print(_red(failed), flush=True)
            if stops:
                return 1

    command = [sys.executable, "-m", "PyInstaller", "--noconfirm",
               "--distpath", str(opts.dist.resolve()),
               "--workpath", str(opts.work.resolve()),
               str(HERE / "vribbels.spec")]
    print()
    print(" ".join(f'"{c}"' if " " in c else c for c in command),
          flush=True)
    if _run(command) != 0:
        print(_red("THE BUILD FAILED"), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
