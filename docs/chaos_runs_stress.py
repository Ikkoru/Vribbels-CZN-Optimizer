"""Give the Chaos runs filed before the capture kept their members'
stress what the debug captures say of it.

    python docs/chaos_runs_stress.py [--write] [--snapshots DIR]

A run filed by a capture that keeps it carries `stress`, {res_id:
[stress taken over the run, in-run Breakdowns, Link Crashes]}
(`Addon._note_chaos`, `_run_stress`): what the Epione tab's runs to a
breakdown average over. A run filed earlier lacks it, and its close is
in a debug capture, loose in the snapshots folder or in its archive,
whenever one was running. This finds each such close by the second the
run cleared (the run's `closed`, the close's `service_server_time`) and
reads its `stage_chars` the way the capture does.

Without `--write` it only says what it would add. With it, the runs'
file is written the way the capture writes it
(`Addon._write_chaos_store`): a copy, read back and held to the runs
before it, each unchanged but for the `stress` added; then the file
becomes `runs.json.gz.bak` and the copy takes its place.

**Run it with no capture running.** A capture holds the runs in memory
and writes them whole at the next close, which would drop what this
added. `--snapshots` points it at another folder, a copy to try it on.
"""

import argparse
import gzip
import io
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "Vribbels"
sys.path.insert(0, str(SOURCE))

import chaos_store  # noqa: E402
from capture import archive  # noqa: E402
from capture.addon import CHAOS_CLOSES, RUN_STRESS, _run_stress  # noqa: E402

SNAPSHOTS = SOURCE / "snapshots"
CAPTURE_PREFIX = "websocket_debug_"


def captures(snapshots):
    """(name, bytes) for every debug capture, the archive's first."""
    seen = set()
    for name, handle in archive.stream_members(snapshots, CAPTURE_PREFIX):
        stem = Path(name).name.split(".")[0]
        if stem not in seen:
            seen.add(stem)
            yield stem, handle.read()
    for path in sorted(Path(snapshots).glob(CAPTURE_PREFIX + "*")):
        stem = path.name.split(".")[0]
        if stem not in seen:
            seen.add(stem)
            yield stem, path.read_bytes()


def closes(raw):
    """{service_server_time: what `_run_stress` makes of the close} for
    every reply to a `stage/clear_stage` naming members' stress."""
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    asked, out = {}, {}
    for line in io.StringIO(raw.decode("utf-8", "replace")):
        try:
            frame = json.loads(line)
        except ValueError:
            continue
        data = frame.get("data")
        if frame.get("direction") == "client_to_server":
            for message in data if isinstance(data, list) else [data]:
                if isinstance(message, dict):
                    params = message.get("params")
                    sub = params.get("cmd") if isinstance(params, dict) \
                        else None
                    asked[message.get("qid")] = "%s/%s" % (
                        message.get("cmd"), sub)
            continue
        if not isinstance(data, dict) or \
                asked.get(data.get("qid")) != CHAOS_CLOSES:
            continue
        stress = _run_stress(data.get("stage_chars"))
        if stress and data.get("service_server_time") is not None:
            out[data["service_server_time"]] = stress
    return out


def added(runs, found):
    """The runs with `RUN_STRESS` given where it was missing and a close
    holds it; and how many were given it."""
    out, count = [], 0
    for run in runs:
        if RUN_STRESS not in run and run.get("closed") in found:
            run = dict(run, **{RUN_STRESS: found[run["closed"]]})
            count += 1
        out.append(run)
    return out, count


def write(snapshots, runs, before):
    """The runs' file written as the capture writes it. Returns a
    problem, or None."""
    path = chaos_store.path_in(snapshots)
    tmp = path.with_name(path.name + ".tmp")
    bak = path.with_name(path.name + chaos_store.BACKUP)
    store = {"kind": chaos_store.KIND, "version": 1, "runs": runs}
    with open(tmp, "wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb") as packed:
            packed.write(json.dumps(store, separators=(",", ":")).encode(
                "utf-8"))
        raw.flush()
        os.fsync(raw.fileno())
    with gzip.open(tmp, "rt", encoding="utf-8") as f:
        back = json.load(f)
    problems = [] if back == store else ["it does not read back as written"]
    kept = {run.get("closed"): run for run in back.get("runs") or ()}
    changed = [run for run in before
               if {k: v for k, v in (kept.get(run.get("closed")) or {}).items()
                   if k != RUN_STRESS or RUN_STRESS in run} != run]
    if changed:
        problems.append("%d runs went missing or changed beyond their stress"
                        % len(changed))
    if problems:
        tmp.unlink()
        return "; ".join(problems)
    if path.exists():
        os.replace(path, bak)
    os.replace(tmp, path)
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--snapshots", default=str(SNAPSHOTS))
    args = parser.parse_args(argv)
    snapshots = Path(args.snapshots)
    runs, note = chaos_store.read(snapshots)
    if note:
        print(note)
    if not runs:
        print("No Chaos runs filed under", snapshots)
        return 1
    missing = sum(RUN_STRESS not in run for run in runs)
    found = {}
    for _name, raw in captures(snapshots):
        found.update(closes(raw))
    new, count = added(runs, found)
    print("%d runs filed, %d without their members' stress; the captures "
          "hold %d of those." % (len(runs), missing, count))
    if not args.write or not count:
        if count:
            print("Nothing written: --write writes it.")
        return 0
    problem = write(snapshots, new, runs)
    if problem:
        print("Not written (%s); the runs' file is unchanged." % problem)
        return 1
    print("Written; the file before is %s%s." % (
        chaos_store.FILE, chaos_store.BACKUP))
    return 0


if __name__ == "__main__":
    sys.exit(main())
