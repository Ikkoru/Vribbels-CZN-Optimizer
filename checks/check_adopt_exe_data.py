"""What a built exe captured, folded into the repo's stores.

`docs/adopt_exe_data.py` writes into the maintainer's Chaos runs, base
stat readings and Gacha History, none of which git holds, so a fold that
loses a row loses it for good, and one that keeps the older of two rows
reads as an answer:

1. **Every row of both sides is there after, once**: runs, battles,
   builds, records, pulls. A pull kept off its reply goes where the
   other side holds the game's own record of it.
2. **The newer of two copies stands**, whichever side holds it: a pity
   record by its `version`, the pack count by when it was read, a rate
   by when it was seen.
3. **Nothing is written without `--write`**, the exe's folder is never
   written, and a second fold changes nothing.
4. A read of the records that reached the repo's own is `bridged`, or
   the Gacha tab warns of a gap that is not there.
5. **A run in progress on the exe is said**, not dropped in silence.

Driven through `adopt` on two folders made here; no snapshot is read.
"""

import gzip
import json
import sys
import tempfile
from pathlib import Path

from ._harness import REPO_ROOT, add_source_to_path

NAME = "the exe's captured data folded into the repo's"


def _tool():
    docs = str(REPO_ROOT / "docs")
    if docs not in sys.path:
        sys.path.insert(0, docs)
    import adopt_exe_data
    return adopt_exe_data


def _record(number, at, unit):
    return {"id": number, "gacha_id": "banner", "createAt": str(at),
            "reward": f"[{unit}]"}


def _pull(at, unit):
    return {"gacha_id": "banner", "createAt": str(at),
            "reward": f"[{unit}]", "from": "pull"}


def _battle(stage, first, last):
    return {"stage": stage, "zero_system": False, "effects": [],
            "chars": [{"res_id": 1, "level": 60}], "first": first,
            "last": last, "asked": "x", "content": stage}


# (the repo's, the exe's) of each store.
RUNS = ([{"closed": 10, "paid": []}, {"closed": 20, "paid": []}],
        [{"closed": 20, "paid": []}, {"closed": 30, "paid": []}])
BATTLES = ([_battle("a", 1, 5), _battle("b", 2, 6)],
           [_battle("b", 7, 9), _battle("c", 8, 8)])
GACHA = (
    {"records": [_record(2, 200, 7), _record(1, 100, 5)],
     "pulls": [_pull(300, 8)],
     "pity": {"p": {"res_id": "p", "version": 5, "count": 50},
              "q": {"res_id": "q", "version": 1, "count": 1}},
     "rates": {"banner": {"r": 1, "seen": "2026-01-01"}},
     "read": {"banner": "2026-01-01"},
     "skin_pity": {"count": 9, "at": 50}, "reach": []},
    {"records": [_record(3, 300, 8), _record(2, 200, 7)],
     "pulls": [_pull(400, 9)],
     "pity": {"p": {"res_id": "p", "version": 4, "count": 40},
              "q": {"res_id": "q", "version": 2, "count": 2}},
     "rates": {"banner": {"r": 2, "seen": "2026-02-01"}},
     "read": {"banner": "2026-02-01"},
     "skin_pity": {"count": 3, "at": 60},
     "reach": [{"banner": "banner", "read": "2026-02-01/1", "oldest": 200,
                "newest": 300, "bridged": False, "end": False}]})


def _paths(folder):
    import base_stats_store
    import chaos_store
    import gacha_history
    return (chaos_store.path_in(folder), base_stats_store.path_in(folder),
            Path(folder) / gacha_history.FOLDER / gacha_history.CAPTURED)


def _fill(folder, side):
    runs, bases, gacha = _paths(folder)
    for path in (runs, bases, gacha):
        path.parent.mkdir(parents=True)
    with gzip.open(runs, "wt", encoding="utf-8") as f:
        json.dump({"runs": RUNS[side]}, f)
    bases.write_text(json.dumps(
        {"battles": BATTLES[side], "builds": []}), encoding="utf-8")
    gacha.write_text(json.dumps(GACHA[side]), encoding="utf-8")


def _bytes(folder):
    return {str(p.relative_to(folder)): p.read_bytes()
            for p in sorted(Path(folder).rglob("*")) if p.is_file()}


def run():
    add_source_to_path()
    import chaos_store
    tool = _tool()
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        repo, exe = Path(tmp) / "repo", Path(tmp) / "exe"
        _fill(repo, 0)
        _fill(exe, 1)
        (exe / chaos_store.FOLDER / chaos_store.OPEN_FILE).write_text(
            "{}", encoding="utf-8")
        before, theirs = _bytes(repo), _bytes(exe)
        tool.adopt(exe, repo, False)
        if _bytes(repo) != before:
            out.append("a fold not asked to write wrote.")
        said = tool.adopt(exe, repo, True)
        if not any(line.startswith("!") and "in progress" in line
                   for line in said):
            out.append(f"the exe's run in progress is not said: {said}")
        out.extend(_held(repo))
        after = _bytes(repo)
        tool.adopt(exe, repo, True)
        if _bytes(repo) != after:
            out.append("folding the same exe twice changed the stores "
                       "again.")
        if _bytes(exe) != theirs:
            out.append("the exe's own folder was written to.")
    return out


def _held(repo):
    """What the fold left in the repo's stores. Returns complaints."""
    import chaos_store
    out = []
    _runs, bases, gacha = _paths(repo)
    runs = [r["closed"] for r in chaos_store.read(repo)[0]]
    if runs != [10, 20, 30]:
        out.append(f"the Chaos runs held after are {runs}, not both "
                   f"sides' 10, 20 and 30 once each.")
    battles = {b["stage"]: (b["first"], b["last"]) for b in json.loads(
        bases.read_text(encoding="utf-8"))["battles"]}
    want = {"a": (1, 5), "b": (2, 9), "c": (8, 8)}
    if battles != want:
        out.append(f"the battles held after are {battles}, not {want}: "
                   f"a reading was lost, or its dates.")
    held = json.loads(gacha.read_text(encoding="utf-8"))
    ids = [r["id"] for r in held["records"]]
    if ids != [3, 2, 1]:
        out.append(f"the Rescue records held after are {ids}, not both "
                   f"sides' 3, 2 and 1, newest first.")
    pulls = [p["createAt"] for p in held["pulls"]]
    if pulls != ["400"]:
        out.append(f"the pulls held after are of {pulls}, not 400 alone: "
                   f"300 has its record, and counts twice beside it.")
    newer = {"p": held["pity"]["p"]["count"], "q": held["pity"]["q"]["count"],
             "pack": held["skin_pity"]["count"],
             "rate": held["rates"]["banner"]["r"],
             "read": held["read"]["banner"]}
    want = {"p": 50, "q": 2, "pack": 3, "rate": 2, "read": "2026-02-01"}
    if newer != want:
        out.append(f"of two copies the fold kept {newer}, not the newer "
                   f"{want}.")
    if [r.get("bridged") for r in held["reach"]] != [True]:
        out.append(f"the exe's read that reached the repo's records is "
                   f"kept as {held['reach']}: the Gacha tab warns of a "
                   f"gap that is not there.")
    return out


FAULTS = [
    ("runs replaced rather than merged", "adopt_exe_data:chaos",
     "chaos_store.merged(before, new)", "chaos_store.merged(new)",
     "both sides' 10, 20 and 30"),
    ("the last sighting not moved", "adopt_exe_data:_sightings",
     "for when in (row.get(\"first\"), row.get(\"last\")):",
     "for when in (row.get(\"first\"),):", "a reading was lost"),
    ("a pull kept beside its record", "adopt_exe_data:_pulls",
     "    listed = {key(row) for row in records}\n",
     "    listed = set()\n", "counts twice"),
    ("the exe's pity always taken", "adopt_exe_data:gacha",
     "row.get(\"version\")) > ours", "row.get(\"version\")) != ours",
     "not the newer"),
    ("a read left unbridged", "adopt_exe_data:_reads",
     "            row[\"bridged\"] = True\n", "            pass\n",
     "a gap that is not there"),
    ("a report that writes", "adopt_exe_data:chaos",
     "if added and write and not", "if added and not", "wrote"),
    ("a run in progress not said", "adopt_exe_data:chaos",
     "/ chaos_store.OPEN_FILE).exists()", "/ \"none\").exists()",
     "in progress is not said"),
]
