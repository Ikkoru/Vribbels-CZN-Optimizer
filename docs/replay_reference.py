"""Pin what the capture addon makes of every debug capture, and say
which captures a change to the addon moved.

    python docs/replay_reference.py [log ...] [--jobs N]            take it
    python docs/replay_reference.py [log ...] --compare [--jobs N]  compare
    python docs/replay_reference.py --reference PATH ...            elsewhere

A `log` is as `docs/replay_log.py` takes one; with none named, every
debug capture, loose in `Vribbels/snapshots/` and in their archive. Each
replays on its own, seeded (`replay_log.py --seed`), into a scratch
folder, and gives one line of the reference: SHA-256 of the last
snapshot saved without its `capture_time`, and of each of its top-level
fields; of the Capture Log, the replay's own errors included; and of the
Gacha, Chaos and base-stat stores as written, a `.gz` store hashed
uncompressed (gzip stamps the time of writing).

The reference is derived from the maintainer's captures, so it lives in
the ignored `_tmp/` (`_tmp/replay_reference.jsonl`). `--compare` replays
the captures the reference holds (or those named) and lists every one
whose line moved: the first snapshot field that differs, or which store
or the Capture Log. Exit 1 when anything moved.

A seed is the newest loose snapshot older than the capture, so a
compaction that archives snapshots can move a line with no change to
the addon: take the reference again after one.

Each replay runs in a process of its own, with string hashing fixed
(`PYTHONHASHSEED=0`), so a set the addon writes out in iteration order
reads the same in every run. Minutes over the whole archive: a tool run
by hand at each step of a change to the addon, not a member of
`checks/run_all.py`.
"""

import argparse
import concurrent.futures
import gzip
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent / "_tmp" / "replay_reference.jsonl"
sys.path.insert(0, str(HERE))

import replay_log  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

# The stores a replay writes beside its snapshots, by `_store_paths`.
STORES = ("gacha", "chaos", "chaos_open", "base")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False).encode()


def _store_paths():
    """Each store's folder and file, as the modules that own them name
    them, so a rename there cannot leave this hashing a file nobody
    writes."""
    sys.path.insert(0, str(replay_log.SOURCE))
    import base_stats_store
    import chaos_store
    import gacha_history
    return {"gacha": (gacha_history.FOLDER, gacha_history.CAPTURED),
            "chaos": (chaos_store.FOLDER, chaos_store.FILE),
            "chaos_open": (chaos_store.FOLDER, chaos_store.OPEN_FILE),
            "base": (base_stats_store.FOLDER, base_stats_store.FILE)}


def line_for(name, path):
    """The reference line for the capture `name`, read from `path`."""
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    out = {"capture": name}
    with replay_log.replay(found=[(name, lines)], seed=True) as run:
        out["frames"] = run.frames
        out["seeded"] = run.seeded
        log = [line for _when, line in run.lines]
        log += [f"! {error}" for _when, error in run.errors]
        out["log_lines"] = len(log)
        out["log"] = _sha("\n".join(log).encode("utf-8"))
        snapshot = run.snapshot()
        if snapshot is None:
            out["snapshot"] = None
            out["fields"] = {}
        else:
            snapshot.pop("capture_time", None)
            out["snapshot"] = _sha(_canonical(snapshot))
            out["fields"] = {key: _sha(_canonical(value))
                             for key, value in snapshot.items()}
        for key, (folder, file) in _store_paths().items():
            store = run.folder / folder / file
            if not store.exists():
                out[key] = None
                continue
            data = store.read_bytes()
            if store.suffix == ".gz":
                data = gzip.decompress(data)
            out[key] = _sha(data)
    return out


def _one(name, path):
    """`line_for` in a child process with string hashing fixed."""
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONIOENCODING="utf-8")
    done = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--one", name,
         str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, check=False)
    for line in reversed(done.stdout.splitlines()):
        if line.startswith("{"):
            return json.loads(line)
    tail = (done.stderr or done.stdout).strip().splitlines()[-3:]
    return {"capture": name, "failed": " / ".join(tail)
            or f"exit {done.returncode}"}


def _extract(wanted, folder):
    """[(name, path)] of each capture `wanted` names, oldest first, each
    written to `folder` gzipped: the archive is read once, here, rather
    than once per process."""
    found = replay_log.find_logs(wanted) if wanted is not None else \
        replay_log.find_logs(_every_capture())
    out = []
    for name, lines in found:
        path = Path(folder) / name
        if not path.name.endswith(".gz"):
            path = path.with_name(path.name + ".gz")
        with gzip.open(path, "wt", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        out.append((name, path))
    return out


def _every_capture():
    """Every debug capture's stamp, loose and archived."""
    stamps = {replay_log.stamp(p.name) for p in
              replay_log.SNAPSHOTS.glob("websocket_debug_*.jsonl.gz")}
    from capture import archive
    for name, _handle in archive.stream_members(replay_log.SNAPSHOTS,
                                                "websocket_debug_"):
        stamps.add(replay_log.stamp(Path(name).name))
    return sorted(s for s in stamps if s)


def _run_all(captures, jobs):
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {pool.submit(_one, name, path): name
                   for name, path in captures}
        for future in concurrent.futures.as_completed(futures):
            line = future.result()
            results[line["capture"]] = line
            state = "FAILED" if "failed" in line else \
                f"{line['frames']} frames"
            print(f"  {line['capture']}: {state}", file=sys.stderr)
    return [results[name] for name, _path in captures]


def _moved(old, new):
    """What differs between two lines of one capture, or None."""
    if "failed" in new:
        return f"the replay failed: {new['failed']}"
    if old.get("snapshot") != new.get("snapshot"):
        keys = list(old.get("fields", {})) + [
            k for k in new.get("fields", {}) if k not in old.get("fields", {})]
        for key in keys:
            if old["fields"].get(key) != new["fields"].get(key):
                was = "absent" if key not in old["fields"] else "differs"
                now = "gone" if key not in new["fields"] else ""
                return f"snapshot field {key!r} {now or was}"
        return "the snapshot (no field named: one was saved, one not)"
    for key in ("log", *STORES, "frames", "seeded"):
        if old.get(key) != new.get(key):
            if key == "log":
                return (f"the Capture Log ({old.get('log_lines')} lines, "
                        f"now {new.get('log_lines')})")
            return f"{key}: {old.get(key)!r} -> {new.get(key)!r}"
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("logs", nargs="*")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--reference", type=Path, default=REFERENCE)
    ap.add_argument("--jobs", type=int,
                    default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--one", nargs=2, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.one:
        print(json.dumps(line_for(args.one[0], Path(args.one[1]))))
        return 0

    held = {}
    if args.compare:
        if not args.reference.exists():
            print(f"no reference at {args.reference}: take one first")
            return 2
        for text in args.reference.read_text(encoding="utf-8").splitlines():
            if text.strip():
                line = json.loads(text)
                held[line["capture"]] = line
    wanted = args.logs or (sorted(replay_log.stamp(n) for n in held)
                           if args.compare else None)
    with tempfile.TemporaryDirectory(prefix="replay_ref_") as folder:
        try:
            captures = _extract(wanted, folder)
        except LookupError as exc:
            print(exc)
            return 2
        print(f"replaying {len(captures)} capture(s), {args.jobs} at a time",
              file=sys.stderr)
        lines = _run_all(captures, args.jobs)

    if not args.compare:
        args.reference.parent.mkdir(parents=True, exist_ok=True)
        args.reference.write_text(
            "".join(json.dumps(line) + "\n" for line in lines),
            encoding="utf-8")
        failed = [line["capture"] for line in lines if "failed" in line]
        print(f"reference of {len(lines)} capture(s) written to "
              f"{args.reference}"
              + (f"; {len(failed)} FAILED: {', '.join(failed)}"
                 if failed else ""))
        return 1 if failed else 0

    moved = 0
    for line in lines:
        old = held.get(line["capture"])
        if old is None:
            print(f"{line['capture']}: not in the reference")
            moved += 1
            continue
        what = _moved(old, line)
        if what:
            print(f"{line['capture']}: MOVED -- {what}")
            moved += 1
    print(f"{len(lines) - moved} of {len(lines)} capture(s) as the "
          f"reference holds them" + (f"; {moved} moved" if moved else ""))
    return 1 if moved else 0


if __name__ == "__main__":
    sys.exit(main())
