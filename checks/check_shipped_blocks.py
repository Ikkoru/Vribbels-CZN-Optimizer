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
4. **The season's terms are the client's**, the story scaled from the
   parts the client holds to `SEASON_PARTS`, counted off the kept
   `SEASON_NODES` grown by the client's read, as at the first `--ship`
   after a patch opens a part.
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
    for held, story in ((2, 14400), (3, 9600)):
        lines = client_tables.season_lines(terms, held, 166)
        values = eval("(" + "\n".join(lines) + "\n)")
        if 10200 not in values or 9400 not in values or values[-1] != story:
            out.append(f"with {held} of {client_tables.SEASON_PARTS} parts "
                       f"on the client the season's terms read {values}, "
                       f"not the client's with the story at {story}: the "
                       f"story is scaled from the parts it holds.")
    # The patch opening season 5's third part: two parts kept, and the
    # client's single layout holding the whole season's 25 nodes.
    parts = client_tables.season_parts({"disaster_s05": [25]},
                                       {"disaster_s05": (13, 19)})
    if len(parts.get("disaster_s05") or ()) != 3:
        out.append(f"the first --ship after a patch opens season 5's third "
                   f"part counts its parts as {parts}: the kept table is "
                   f"not grown by the client's read, and the story is "
                   f"scaled by a part too few (21,600 for 14,400 on build "
                   f"196).")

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
    ("a hand entry written over", "chaos_runs:ship_figures",
     "        if season in chaos_estimate.SHIPPED:",
     "        if False:",
     "the maintainer's figures are theirs"),
    ("the story never scaled", "client_tables:season_lines",
     "    whole = round(story * SEASON_PARTS / held)",
     "    whole = story",
     "the story is scaled"),
    ("the kept parts not grown", "client_tables:season_parts",
     "    return {s: game_client.grown_season_nodes(known.get(s), read.get(s))",
     "    return {s: max(read.get(s) or (), known.get(s) or (), key=len)",
     "scaled by a part too few"),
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
