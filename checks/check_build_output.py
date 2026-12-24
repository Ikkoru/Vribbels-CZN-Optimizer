"""A line of the build's output is red exactly when it needs something.

`zCreate exe.bat` prints hundreds of lines, and the maintainer reads the
red ones, which the build repeats at its end. Both ways of being wrong
are silent: a problem printed plain is never read, and a routine line
printed red teaches the reader to skip red.

1. **`colour_output` colours the kinds of line it says it does**, and
   keeps the red ones, a failed step's last line among them.
2. **The build's last lines repeat what is red**, or say nothing is.
3. **The scripts open a line with `!` where something is asked, and not
   otherwise**: a hand-kept weekly term the client pays otherwise, a
   combatant added with no preset, a stat reading replaced, and a mark's
   rate shifted inside the live season -- not in a past one, whose
   figures ship no more.
"""

import contextlib
import io
import sys

from ._harness import REPO_ROOT, SOURCE_ROOT, add_source_to_path

NAME = "the build's red lines are those that need something"

RED = ("   ! 2026-12-01 18:26: `missed` says 5; the loss comes to 48",
       "  ? global Sortie season of assault_1_s11: players 9 -> 5",
       "! disaster_s07: no SEASON_ESTIMATE entry -- add one by hand",
       "FAILED: no tcl90.dll in C:/x", "Traceback (most recent call last):",
       "1234 ERROR: Hidden import 'x' not found")
PLAIN = ("  + global Sortie season of assault_1_s12, new",
         "already level with build 229",
         "your captures: 20 added, 0 refused, 0 went down",
         "   part  s05 part 2  s05 part 3  same  Aether Eater  0/90 -> 4/84 "
         "MOVED", "1234 INFO: Building EXE from EXE-00.toc completed.")

TABLE = '''OTHER = {"disaster_s05": {"days": 1}}
SEASON_ESTIMATE = {
    "disaster_s05": {"days": 63, "fixed": (10 * 5 * 1000, (4 + 4) * 4000)},
}
LATER = {"disaster_s05": {"days": 1}}
'''


def _colours(colour_output):
    out = []
    for lines, want in ((RED, colour_output.ERROR), (PLAIN, None)):
        for line in lines:
            got = colour_output.colour_of(line)
            if got != want:
                out.append(f"the build colours {line!r} {got!r}, not "
                           f"{want!r}: red is for a line that needs "
                           f"something done, and only that.")
    held = list(colour_output.needs_you)
    colour_output.needs_you.clear()
    child = ("print('all well'); print('! add it by hand'); "
             "raise SystemExit('it will not read')")
    try:
        class _Out(io.TextIOWrapper):
            def isatty(self):
                return False
        with contextlib.redirect_stdout(_Out(io.BytesIO(),
                                             encoding="utf-8")):
            code = colour_output.main([sys.executable, "-c", child])
        kept = list(colour_output.needs_you)
    finally:
        colour_output.needs_you[:] = held
    if code != 1 or kept != ["! add it by hand", "it will not read"]:
        out.append(f"a step that asked for one thing and failed (exit code "
                   f"{code}) leaves {kept} to repeat at the build's end, "
                   f"not its `!` line and its last line.")
    return out


def _last_lines(build_exe):
    out = []
    lines = build_exe.summary(["! add it by hand"], "x.exe")
    if ("  ! add it by hand", build_exe.RED) not in lines:
        out.append(f"the build ends on {lines}, without the line that "
                   f"needs the maintainer.")
    if any(colour == build_exe.RED
           for _line, colour in build_exe.summary([], "x.exe")):
        out.append("a build with nothing to do ends on a red line.")
    if build_exe.summary(["x"], None)[0][1] != build_exe.RED:
        out.append("a build that made no exe does not end on red.")
    return out


def _client(client_tables):
    out = []
    for chaos, rift, want in ((5000, 4000, 0), (5500, 4000, 1),
                              (5000, 3000, 1)):
        got = client_tables.weekly_problems(TABLE, "disaster_s05", chaos,
                                            rift)
        if len(got) != want or any(not s.startswith("! ") for s in got):
            out.append(f"with the client paying {chaos} a Chaos week and "
                       f"{rift} a Great Rift week the hand-kept terms, at "
                       f"5,000 and 4,000, give {got}, not {want} line(s) "
                       f"opening with `!`.")
    name = "characters.py"
    for line, want in (
            (f"{name}: CHARACTERS[1] X added from the client", True),
            (f"{name}: CHARACTERS[1] X rewritten from the client", False),
            ("partners.py: PARTNERS[2] Y added from the client", False),
            ("partners.py: PARTNERS[2] shares its line or runs past it, so "
             "it was not touched", True)):
        if client_tables._marked(line).startswith("! ") != want:
            out.append(f"{line!r} is {'not ' if want else ''}marked as "
                       f"needing something.")
    return out


def _facts(fold):
    added = ["combatant base stat reading 5 at level 61: [1, 2, 3] -> "
             "[1, 2, 4]", "combatant base stat reading 6 at level 61: "
             "[1, 2, 3], new", "global Sortie season of a_s1: players 5 -> 9"]
    got = fold.replaced(added)
    return [] if got == added[:1] else [
        f"the fold asks about {got}, not the one replaced stat reading "
        f"{added[:1]}."]


def _shifts(chaos_runs):
    """Twenty runs with no Rare Species, then twenty with four each."""
    chaos = next(name for name, season in chaos_runs.CHAOS_SEASONS.items()
                 if season == "disaster_s05")
    rows = {}
    for n in range(40):
        date = "2026-%02d-%02d 12:00" % (11 + n // 25, n % 25 + 1)
        rows[date] = {"date": date, "season": "s05", "part": "part 1",
                      "chaos": chaos, "marked": "k5:4" if n >= 20 else "",
                      "fought": "battle:5 elite:5", "lost": "",
                      "payouts": "", "partners": "", "client": ""}
    held = chaos_runs._whole_runs
    chaos_runs._whole_runs = lambda rows: list(rows.values())
    try:
        live = chaos_runs.live_shifts(rows, "disaster_s05")
        past = chaos_runs.live_shifts(rows, "disaster_s06")
    finally:
        chaos_runs._whole_runs = held
    out = []
    if len(live) != 1:
        out.append(f"a mark's rate going from 0 to 4 a run inside the live "
                   f"season gives {live}, not one line asking after an "
                   f"event.")
    if past:
        out.append(f"a past season's shift asks for something: {past}.")
    parts = {"disaster_s05": [10, 20], "disaster_s06": [30, 40],
             "disaster_s07": [90]}
    if chaos_runs.live_season(parts, 35) != "disaster_s06":
        out.append(f"the live season reads "
                   f"{chaos_runs.live_season(parts, 35)}, not the last "
                   f"opened.")
    return out


def run():
    add_source_to_path()
    for folder in (REPO_ROOT / "docs", SOURCE_ROOT / "build_tools"):
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
    import chaos_runs
    import client_tables
    from build_tools import build_exe, colour_output
    from default_settings.normalize import fold_shared_facts
    return (_colours(colour_output) + _last_lines(build_exe)
            + _client(client_tables) + _facts(fold_shared_facts)
            + _shifts(chaos_runs))


FAULTS = [
    ("a line opened with ! printed plain", "build_tools.colour_output:RULES",
     'r"|^\\s*[!?] "', 'r"|^\\s*[?] "', "red is for a line"),
    ("a failed step's reason not kept", "build_tools.colour_output:main",
     "    if code and last and last not in needs_you:", "    if False:",
     "and its last line"),
    ("the red lines not repeated", "build_tools.build_exe:summary",
     '[("  " + line, RED) for line in needs]', "[]",
     "without the line that needs"),
    ("a weekly term never held to the client",
     "client_tables:weekly_problems",
     "        if week and held % week:", "        if False:",
     "the hand-kept terms"),
    ("a combatant added without a word", "client_tables:_marked",
     "    if line.startswith(client_sync.COMBATANTS[0])", "    if (False)",
     "marked as needing something"),
    ("a replaced stat reading folded unasked",
     "default_settings.normalize.fold_shared_facts:replaced",
     '" -> " in line', '" => " in line', "replaced stat reading"),
    ("a past season's shift asked about", "chaos_runs:live_shifts",
     'and "disaster_" + row["season"] == season', "and True",
     "a past season's shift"),
]
