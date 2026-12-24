"""What the build writes into the season estimate's own tables.

`zCreate exe.bat` runs `docs/chaos_runs.py --ship`, which writes the
live season's measured Chaos figures into `chaos_estimate.SHIPPED`, and
`docs/client_tables.py --ship`, which writes each marked season's
client-read payouts into `views.checklist.SEASON_ESTIMATE`. A wrong write
reads as a plausible estimate on the seasonal shop's tip, and lands in
a build unreviewed:

1. **A marked block is replaced, and nothing outside it**: the lines
   around it, another season's entry, a hand comment. A start without
   its end refuses rather than guessing.
2. **The Chaos entry written says what the runs measured**: read back
   as Python, it is the figures it was written from.
3. **The maintainer's entry is never overwritten**: a season in
   `SHIPPED` without markers is left alone; a season `SHIPPED` lacks
   gets its entry, with markers, inside the table.
   A season with few runs of its own has its mark rates made up with the
   season before's: two runs that met three marks each are not a rate.
4. **The season's terms are the client's**, the story scaled from the
   parts whose reward ladder the client holds to the parts its chapters
   name, and a term only some seasons have written for those alone.
5. **Each writer points at the file that holds its table**: the real
   file each `--ship` opens defines the table it writes, and holds its
   markers. Parts 1 to 4 run on a sample, so a table moved to another
   module leaves the writer appending to a file nothing reads, or
   saying every season wants a hand entry, with every part passing.
"""

import ast
import sys

from ._harness import add_source_to_path

NAME = "the build's writes into the season estimate"

SAMPLE = '''"""A module around a table."""
SHIPPED = {
    # The maintainer's note.
    "disaster_s04": {
        "bosses": {2: {1: 144}},
        "flat": (3,),
        "nodes": (13,),
        "marks": {"k5": (48, 1.0)},
    },
    # chaos-runs block start disaster_s05
    "disaster_s05": {"old": True},
    # chaos-runs block end disaster_s05
}

AFTER = 1
'''

FIGURES = {"bosses": {1: {1: 144, 2: 144, 3: 60}, 2: {1: 150, 2: 144}},
           "flat": (3,), "nodes": (13, 19, 25),
           "marks": {"k5": (48, 1.34), "e": (72, 0.1)},
           "whole": 29, "most": {}}


def _table(text):
    """`SHIPPED` as `text` defines it."""
    held = {}
    exec(compile(text, "<sample>", "exec"), held)
    return held["SHIPPED"]


def _row(season, marks):
    """One whole run's row, as `chaos_runs.tsv` holds it, that met
    `marks` Rare Species."""
    return {"season": season, "part": "part 1", "difficulty": "8",
            "floors": "0-34", "amplified": "0", "mode": "delegated",
            "payouts": "17:boss:144 34:boss:144 " + " ".join(
                f"{floor}:elite:48+k5" for floor in range(20, 20 + marks)),
            "marked": f"k5:{marks}" if marks else "", "lost": "",
            "gaps": "", "invasion": ""}


def _few_runs_borrow(chaos_runs):
    """A new season's mark rates are over `UNSHIPPED_RATE_RUNS` whole
    runs, the season before's newest making up what it lacks, and its
    own alone once it has that many. Returns complaints."""
    from chaos_estimate import UNSHIPPED_RATE_RUNS as enough
    out = []
    # The older runs of season 4 met none, its newest `enough` one each:
    # what is borrowed is the newest.
    rows = {f"2026-09-{day:02d} {hour:02d}:00":
            _row("s04", 1 if day >= 3 else 0)
            for day in range(1, 13) for hour in range(5)}
    for own in (2, enough):
        fresh = {f"2026-10-{1 + n // 20:02d} {n % 20:02d}:00":
                 _row("s05", 3) for n in range(own)}
        got = chaos_runs.measured_figures({**rows, **fresh})["disaster_s05"]
        want = round((3 * own + enough - own) / enough, 2)
        rate = (got["marks"].get("k5") or (0, 0))[1]
        if got["whole"] != own or rate != want:
            out.append(f"a season of {own} whole run(s) that met 3 marks "
                       f"each, after one meeting 1 a run, ships {rate} a "
                       f"run over {got['whole']}, not {want}: a few runs' "
                       f"luck ships as the season's rate.")
    return out


def run():
    add_source_to_path()
    from pathlib import Path
    docs = str(Path(__file__).resolve().parent.parent / "docs")
    if docs not in sys.path:
        sys.path.insert(0, docs)
    import chaos_runs
    import client_tables
    import marked_block

    out = []
    want = {k: FIGURES[k] for k in ("bosses", "flat", "nodes", "marks")}

    out.extend(_few_runs_borrow(chaos_runs))

    # 1 and 2
    written, said = chaos_runs.ship_figures({"disaster_s05": FIGURES},
                                            SAMPLE)
    table = _table(written)
    outside = [line for line in SAMPLE.split("\n")
               if "disaster_s05" not in line and '"old"' not in line]
    if any(line not in written.split("\n") for line in outside):
        out.append("writing season 5's Chaos figures changed lines outside "
                   "its markers: a build would rewrite the maintainer's "
                   "own entries and comments.")
    if table.get("disaster_s05") != want:
        out.append(f"the Chaos entry written reads back as "
                   f"{table.get('disaster_s05')}, not the figures {want} "
                   f"({said}): the estimate would ship numbers no run "
                   f"measured.")
    try:
        marked_block.replace("# t block start k\nx\n", "t", "k", ["y"])
        refused = False
    except ValueError:
        refused = True
    except Exception:                                  # noqa: BLE001
        refused = False
    if not refused:
        out.append("a start marker without its end is not refused: the "
                   "block's end is guessed, and what follows it lost.")

    # 3
    kept, said = chaos_runs.ship_figures({"disaster_s04": FIGURES}, SAMPLE)
    if kept != SAMPLE:
        out.append(f"season 4's hand entry, without markers, was written "
                   f"over ({said}): the maintainer's figures are theirs.")
    grown, said = chaos_runs.ship_figures({"disaster_s99": FIGURES}, SAMPLE)
    if _table(grown).get("disaster_s99") != want \
            or _table(grown).get("disaster_s04") != _table(SAMPLE)[
                "disaster_s04"]:
        out.append(f"a season SHIPPED lacks is not added to the table as "
                   f"measured ({said}).")

    # 4
    terms = [("Mission Records (disaster_collection)", 10200, ""),
             ("Story nodes", 6000, ""), ("Story star tiers", 3600, ""),
             ("Great Rift records", 9400, "")]
    for held, parts, story in ((2, 3, 14400), (3, 3, 9600), (1, 4, 38400)):
        lines = client_tables.season_lines(terms, held, 166, parts)
        values = eval("(" + "\n".join(lines) + "\n)")
        if 10200 not in values or 9400 not in values or values[-1] != story:
            out.append(f"with {held} of {parts} parts "
                       f"on the client the season's terms read {values}, "
                       f"not the client's with the story at {story}: the "
                       f"story is scaled from the parts it holds.")
        if any("Workshop" in line for line in lines):
            out.append(f"a season with no Workshop is written a term for "
                       f"it: {lines}.")
    lines = client_tables.season_lines(terms + [("Workshop", 8000, "")],
                                       1, 229, 4)
    if 8000 not in eval("(" + "\n".join(lines) + "\n)"):
        out.append(f"the Workshop's 8,000 is not among the season's terms "
                   f"written: {lines}.")

    def chapter(owner, total, group="DISASTER_SEASON"):
        return {"owner": owner, "group": group, "total": total}

    parts = client_tables.story_parts(
        {"a": chapter("disaster_s05", None), "b": chapter("disaster_s06", 30),
         "c": chapter("disaster_s06", None), "d": chapter("disaster_s06", None),
         "e": chapter("disaster_s06", None),
         "f": chapter("event_x", 9, "EVENT_NODELIST_PAGE")})
    if parts != {"disaster_s06": (4, 1)}:
        out.append(f"a season naming four chapters, one with its reward "
                   f"ladder, counts its parts as {parts}, not 4 with 1 held: "
                   f"its story would be scaled by the wrong parts.")

    # 5
    for writer, path, table, tag in (
            ("chaos_runs", chaos_runs.ESTIMATE, "SHIPPED",
             chaos_runs.SHIP_TAG),
            ("client_tables", client_tables.CHECKLIST, "SEASON_ESTIMATE",
             client_tables.SEASON_TAG)):
        try:
            text = Path(path).read_text(encoding="utf-8")
        except OSError as exc:
            out.append(f"{writer} --ship writes {table} into {path}, which "
                       f"cannot be read ({exc}).")
            continue
        defined = any(isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == table for t in node.targets)
            for node in ast.parse(text).body)
        if not defined or f"# {tag} block start" not in text:
            out.append(f"{writer} --ship writes {table} into {path}, which "
                       f"does not define it with its `{tag}` markers: the "
                       f"build writes into a file the estimate never "
                       f"reads.")
    return out


FAULTS = [
    ("a block replaced by what it held", "marked_block:replace",
     "lines[:found[0] + 1] + list(body) + lines[ended[0]:]",
     "lines[:found[0] + 1] + lines[found[0] + 1:ended[0]] + lines[ended[0]:]",
     "numbers no run measured"),
    ("the mark rates written as 0", "chaos_runs:shipped_entry",
     "% (mark, amount, rate)", "% (mark, amount, 0)",
     "numbers no run measured"),
    ("a new season's rates over its own few runs",
     "chaos_runs:measured_figures",
     "        borrowed = earlier[-short:] if short > 0 else []\n",
     "        borrowed = []\n", "a few runs' luck"),
    ("the oldest runs borrowed", "chaos_runs:measured_figures",
     "earlier[-short:]", "earlier[:short]", "a few runs' luck"),
    ("a hand entry written over", "chaos_runs:ship_figures",
     "        if season in chaos_estimate.SHIPPED:",
     "        if False:",
     "the maintainer's figures are theirs"),
    ("the story never scaled", "client_tables:season_lines",
     "    whole = round(story * parts / held)",
     "    whole = story",
     "the story is scaled"),
    ("a chapter with no ladder counted as held", "client_tables:story_parts",
     "held + (chapter[\"total\"] is not None))", "held + 1)",
     "scaled by the wrong parts"),
    ("a term of some seasons written for every one",
     "client_tables:season_lines",
     "        if key in SEASON_SOMETIMES and key not in paid:",
     "        if False:", "written a term for it"),
    ("an unpaired marker written through", "marked_block:replace",
     "    if len(found) != 1 or len(ended) != 1 or ended[0] < found[0]:",
     "    if len(found) > 1:",
     "the block's end is guessed"),
    ("the season table's writer left on the tab", "client_tables:CHECKLIST",
     '"views" / "checklist.py"', '"ui" / "tabs" / "checklist_tab.py"',
     "the estimate never reads"),
    ("the Chaos table's writer on another module", "chaos_runs:ESTIMATE",
     '"chaos_estimate.py"', '"excursions.py"',
     "the estimate never reads"),
]
