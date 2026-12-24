"""Fold what a built exe captured into the repo's own capture stores.

The exe keeps its data beside itself, so a session tested in
`Vribbels/dist/` files its Chaos runs, base stat readings and Gacha
History in `Vribbels/dist/snapshots/`, where the program run from source
and the scripts in `docs/` never look. The dated files there (snapshots,
debug logs) are moved by hand; these stores cannot be, since each side
holds rows the other lacks.

    python docs/adopt_exe_data.py             # say what it would add
    python docs/adopt_exe_data.py --write     # add it
    python docs/adopt_exe_data.py --from DIR  # another snapshots folder

**Close the program first**, source and exe both: the capture holds the
Chaos runs and the readings in memory and writes them whole, so a
capture running through this writes its own older copy back.

- **Chaos runs**: every run the repo lacks, by the second it cleared
  (`chaos_store.merged`).
- **Base stat readings**: by content, as a capture files a sighting
  (`Addon._file_sighting`).
- **Gacha History**: records by `id`; pulls kept off their replies that
  no record lists; each rate, read time and pity record, the newer of
  the two sides'.

The addon's own readers and writers do the reading and writing, so each
store is written through a checked copy and the file it replaces stays
beside it as `<name>.bak`. The exe's folder is only read. Running it
twice adds nothing twice, and a store with nothing to add is not
written. A line opening with `!` needs something done by hand.
"""

import argparse
import copy
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "Vribbels"
SNAPSHOTS = SOURCE / "snapshots"
EXE_SNAPSHOTS = SOURCE / "dist" / "snapshots"
sys.path.insert(0, str(SOURCE))


def _addon(folder):
    """The capture addon on `folder`, with its real writers."""
    import gacha_history
    spec = importlib.util.spec_from_file_location(
        "base_stats_backfill", HERE / "base_stats_backfill.py")
    backfill = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(backfill)
    addon, real_write = backfill._addon(folder)
    addon._write_base_store = real_write
    type(addon)._read_gacha_store.__globals__.update(
        GACHA_FOLDER=gacha_history.FOLDER, GACHA_FILE=gacha_history.CAPTURED,
        GACHA_KIND=gacha_history.STORE_KIND,
        GACHA_REACH_KEEP=gacha_history.REACH_KEEP)
    return addon


def chaos(ours, theirs, write):
    """Lines saying what was added to the Chaos runs."""
    import chaos_store
    before, new = ours._read_chaos_store(), theirs._read_chaos_store()
    if before is None or new is None:
        return ["! Chaos runs: a store could not be read; nothing added"]
    runs = chaos_store.merged(before, new)
    added = len(runs) - len(before)
    out = [f"Chaos runs: +{added}, {len(runs)} in all"]
    if (theirs._chaos_path().parent / chaos_store.OPEN_FILE).exists():
        out.append("! Chaos runs: the exe holds a run still in progress; "
                   "finish it on the exe, then run this again")
    if added and write and not ours._write_chaos_store(runs, before):
        out.append("! Chaos runs: not written")
    return out


def _sightings(addon, held, new, keep):
    """File each of `new` in `held`; how many are new entries."""
    added = 0
    for row in sorted(new, key=lambda r: r.get("last") or 0):
        entry = {k: v for k, v in row.items()
                 if k not in ("first", "last", "asked", "content")}
        extra = {k: row[k] for k in ("asked", "content") if k in row}
        added += not any(all(h.get(k) == v for k, v in entry.items())
                         for h in held)
        for when in (row.get("first"), row.get("last")):
            if when is not None:
                addon._file_sighting(held, dict(entry), when, keep, **extra)
    return added


def readings(ours, theirs, write):
    """Lines saying what was added to the base stat readings."""
    held, new = ours._read_base_store(), theirs._read_base_store()
    if held is None or new is None:
        return ["! Base stat readings: a store could not be read; "
                "nothing added"]
    before = copy.deepcopy(held)
    limits = type(ours)._note_base_stats.__globals__
    battles = _sightings(ours, held[0], new[0], limits["BASE_KEEP"])
    builds = _sightings(ours, held[1], new[1], limits["BUILD_KEEP"])
    out = [f"Base stat readings: +{battles} battles, +{builds} builds"]
    if held != before and write:
        ours.base_battles, ours.base_builds = held
        if not ours._write_base_store():
            out.append("! Base stat readings: not written")
    return out


def _records(addon, held, new):
    """(rows of both by `id`, newest first; how many `new` added)."""
    by_id = {str(row["id"]): row for row in held if row.get("id")}
    count = len(by_id)
    for row in new:
        if row.get("id"):
            by_id.setdefault(str(row["id"]), row)
    return sorted(by_id.values(), reverse=True, key=lambda r: (
        addon._gacha_int(r.get("createAt")), addon._gacha_int(r.get("id"))
    )), len(by_id) - count


def _pulls(key, held, new, records):
    """Both sides' pulls less those a record lists, and how many of
    them only `new` held."""
    listed = {key(row) for row in records}
    out, seen, added = [], set(), 0
    for rows, theirs in ((held, False), (new, True)):
        for row in rows:
            this = key(row)
            if this not in listed and this not in seen:
                seen.add(this)
                out.append(row)
                added += theirs
    return out, added


def _reads(addon, held, new, kept):
    """Both sides' reads of the records, oldest first. A read of the
    exe's that met nothing the EXE had kept is `bridged` where it
    reached a record the repo keeps."""
    out = {row.get("read"): row for row in held if isinstance(row, dict)}
    times = {}
    for row in kept:
        times.setdefault(row.get("gacha_id"), []).append(
            addon._gacha_int(row.get("createAt")))
    for row in new:
        if not isinstance(row, dict) or row.get("read") in out:
            continue
        row = dict(row)
        oldest, newest = row.get("oldest"), row.get("newest")
        if oldest and newest and any(oldest <= at <= newest for at in
                                     times.get(row.get("banner"), ())):
            row["bridged"] = True
        out[row.get("read")] = row
    keep = type(addon)._note_reach.__globals__["GACHA_REACH_KEEP"]
    return sorted(out.values(), key=lambda r: str(r.get("read")))[-keep:]


def gacha(ours, theirs, write):
    """Lines saying what was added to the Gacha History."""
    store, new = ours._read_gacha_store(), theirs._read_gacha_store()
    if store is None or new is None:
        return ["! Gacha History: a store could not be read; nothing added"]
    was = copy.deepcopy(store)
    if new["reach"]:
        store["reach"] = _reads(ours, store["reach"], new["reach"],
                                store["records"] + store["pulls"])
    store["records"], records = _records(ours, store["records"],
                                         new["records"])
    store["skin_records"], skins = _records(ours, store["skin_records"],
                                            new["skin_records"])
    store["pulls"], pulls = _pulls(ours._gacha_key, store["pulls"],
                                   new["pulls"], store["records"])
    store["skin_pulls"], skin_pulls = _pulls(
        ours._gacha_key, store["skin_pulls"], new["skin_pulls"],
        store["skin_records"])
    for name, row in new["pity"].items():
        # `version` is the record's write counter.
        kept = store["pity"].get(name)
        if not isinstance(kept, dict) or ours._gacha_int(
                row.get("version")) > ours._gacha_int(kept.get("version")):
            store["pity"][name] = row
    for name, row in new["rates"].items():
        kept = store["rates"].get(name)
        if not isinstance(kept, dict) or str(row.get("seen")) \
                > str(kept.get("seen")):
            store["rates"][name] = row
    for name, when in new["read"].items():
        store["read"][name] = max(str(store["read"].get(name) or ""),
                                  str(when))
    if str(new.get("skin_read") or "") > str(store.get("skin_read") or ""):
        store["skin_read"] = new["skin_read"]
    if (new["skin_pity"].get("at") or 0) > (store["skin_pity"].get("at")
                                            or 0):
        store["skin_pity"] = new["skin_pity"]
    for field in ("skin_names", "skin_pack_names"):
        store[field] = {**new[field], **store[field]}
    moved = [key for key in store if store[key] != was.get(key)]
    out = [f"Gacha History: +{records} records, +{pulls} pulls, "
           f"+{skins} pack records, +{skin_pulls} pack pulls; "
           f"changed: {', '.join(moved) or 'nothing'}"]
    if moved and write and not ours._write_gacha_store(
            store, was["records"], was["skin_records"]):
        out.append("! Gacha History: not written")
    return out


def adopt(source, target, write):
    """Fold the stores under `source` into those under `target`; the
    lines that say what was added."""
    ours, theirs = _addon(target), _addon(source)
    return [*chaos(ours, theirs, write), *readings(ours, theirs, write),
            *gacha(ours, theirs, write)]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true",
                        help="add it, rather than say what would be")
    parser.add_argument("--from", dest="source", type=Path,
                        default=EXE_SNAPSHOTS,
                        help="the snapshots folder to read")
    args = parser.parse_args(argv)
    if not args.source.is_dir():
        print(f"! no snapshots folder at {args.source}")
        return 1
    lines = adopt(args.source, SNAPSHOTS, args.write)
    print("\n".join(lines))
    if not args.write:
        print("Nothing was written: --write adds it.")
    return int(any(line.startswith("!") for line in lines))


if __name__ == "__main__":
    sys.exit(main())
