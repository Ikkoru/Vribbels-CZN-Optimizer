"""Ship what the maintainer changed: copy each default they changed in
`settings/` into `default_settings/`, one entry at a time.

    python default_settings/normalize/ship_defaults.py
    python default_settings/normalize/ship_defaults.py --mine NAME

`zCreate exe.bat` runs it first. An entry is a Gear Score preset, a
combatant's preset assignment, or ONE FIELD of a combatant's Optimizer
settings. Nothing is ever copied wholesale: a default added in the repo
since the program last ran is not in `settings/`, and a whole-file copy
would take it out of the release.

**Which side changed is read off `agreed_defaults.json`**, beside this
script: each entry's value when `settings/` and `default_settings/` last
held the same. Against it:

- only the maintainer's moved: theirs is copied, and said;
- only the shipped one moved: left alone, for the program's startup sync
  to bring to `settings/`;
- both moved, or the maintainer deleted a preset that ships: nothing is
  done, and a `!` line asks. `--mine NAME` settles it for theirs, a
  deletion included; Restore Defaults in the program settles it for the
  shipped one. Until then it asks at every build.

The record moves only where the two sides match. The startup sync's
sidecar cannot stand in for it: a launch rewrites that with whatever
ships, and an entry both sides changed then reads as the maintainer's
alone. It stands in only for an entry the record has never held.

**Not the maintainer's to ship**, so never copied: a combatant's
`name_hint` and level (`normalize_defaults` ships every one on Auto), a
preset the program re-worked for the client's own max rolls
(`defaults_sync.presets_follow`), and an entry the program made itself
for a combatant nobody has set up. The rest of `optimizer_settings.json`
is per-user state.

A copied preset is written into `docs/preset_weights.tsv` too. Commit
the record with the defaults. Exits 1 only where a shipped file is
missing or unreadable, which stops the build.
"""

import argparse
import copy
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1]                                   # Vribbels/
sys.path.insert(0, str(SOURCE))

from defaults_sync import (HISTORY_FILE, _as_made,         # noqa: E402
                           _same)
from preset_manager import weights_equal                   # noqa: E402

AGREED = HERE / "agreed_defaults.json"
SIDECAR = ".defaults_sync.json"
DOCS = SOURCE.parent / "docs"

# (file, the section entries sit in, the sidecar's record of them), by
# kind.
KINDS = {
    "presets": ("presets.json", "presets", "preset_values"),
    "assignments": ("character_preset.json", "assignments",
                    "assignment_values"),
    "optimizer": ("optimizer_settings.json", "characters",
                  "optimizer_values"),
}
# Optimizer fields that are the program's or the maintainer's own.
NOT_SHIPPED = {"name_hint", "optimize_for_level"}

MISSING = object()


def _equal(kind, a, b):
    if a is MISSING or b is MISSING:
        return a is b
    return weights_equal(a, b) if kind == "presets" else _same(a, b)


def _read(path):
    """The JSON object in `path`; None where it is missing or does not
    read as one."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write(path, data):
    """`data` over `path` by way of a copy, in the shipped files' form:
    a line feed on every platform, as git holds them."""
    tmp = Path(path).with_name(Path(path).name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, indent=2, ensure_ascii=False))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def entries(kind, section):
    """{entry key: value} of one file's section: an Optimizer entry
    split into its fields, `<res_id>/<field>`."""
    section = section if isinstance(section, dict) else {}
    if kind != "optimizer":
        return dict(section)
    return {f"{rid}/{field}": value for rid, entry in section.items()
            if isinstance(entry, dict) for field, value in entry.items()
            if field not in NOT_SHIPPED}


def decide(kind, mine, shipped, agreed, synced):
    """What to do about one entry: `same`, `theirs` (leave the shipped
    one), `copy` the maintainer's, or `ask`. Each value is `MISSING`
    where that side lacks the entry; `synced` is the shipped value at
    the program's last launch, read only where `agreed` is `MISSING`."""
    if _equal(kind, mine, shipped):
        return "same"
    if mine is MISSING and kind != "presets":
        # Only a preset can be deleted; anything else is not there yet.
        return "theirs"
    if agreed is MISSING:
        if synced is MISSING:
            if mine is MISSING:
                return "theirs"
            return "copy" if shipped is MISSING else "ask"
        agreed = synced
    if _equal(kind, mine, agreed):
        return "theirs"
    if mine is not MISSING and _equal(kind, shipped, agreed):
        return "copy"
    return "ask"


def _made_by_program(kind, key, mine, sections, generic):
    """Whether the maintainer's value is one the program filled in for a
    combatant they never set up."""
    if kind == "assignments":
        return mine is None
    if kind == "optimizer":
        entry = sections[kind].get(key.partition("/")[0])
        return isinstance(entry, dict) and _as_made(entry, generic)
    return False


def _name(kind, key, hints):
    """The entry's combatant or preset, as `--mine` takes it."""
    rid = key.partition("/")[0]
    return key if kind == "presets" else str(hints.get(rid) or rid)


def _label(kind, key, name):
    if kind == "presets":
        return f"preset {name}"
    if kind == "assignments":
        return f"{name}'s preset"
    return f"{name}'s {key.partition('/')[2]}"


def _shown(kind, value, other):
    """A value in words: of a preset, only the weights that differ."""
    if value is MISSING:
        return "none"
    if kind != "presets":
        return json.dumps(value, ensure_ascii=False)
    # A weight a preset lacks reads 1, as `weights_equal` has it.
    stats = value if not isinstance(other, dict) else dict.fromkeys(
        [*value, *other])
    return ", ".join(
        f"{stat} {value.get(stat, 1.0)}" for stat in stats
        if not isinstance(other, dict)
        or value.get(stat, 1.0) != other.get(stat, 1.0))


def _put(kind, section, key, value, name):
    """Set or remove one entry in a shipped file's section."""
    if kind == "optimizer":
        rid, _, field = key.partition("/")
        section = section.setdefault(
            rid, {"name_hint": name, "optimize_for_level": None})
        key = field
    if value is MISSING:
        section.pop(key, None)
    else:
        section[key] = copy.deepcopy(value)


def _loaded(settings_dir, defaults_dir):
    """({file: the maintainer's}, {file: the shipped}, [what will not
    read]). A file the maintainer lacks is an empty one."""
    from character_preset_manager import normalize_to_v2
    mine, shipped, broken = {}, {}, []
    for name, section, _values in KINDS.values():
        shipped[name] = _read(defaults_dir / name)
        if shipped[name] is None or not isinstance(
                shipped[name].get(section), dict):
            broken.append(f"default_settings/{name}")
        path = settings_dir / name
        mine[name] = _read(path) if path.exists() else {}
        if mine[name] is None:
            broken.append(f"settings/{name}")
        elif name == "character_preset.json" and mine[name]:
            mine[name] = normalize_to_v2(mine[name])
    return mine, shipped, broken


def ship(settings_dir, defaults_dir, record=AGREED, take=(), table=None):
    """(lines said, whether the build may go on). Writes the shipped
    files an entry was copied into, and the record; `take` the names
    `--mine` settles; `table(presets)` is told the presets copied."""
    settings_dir, defaults_dir = Path(settings_dir), Path(defaults_dir)
    if not settings_dir.is_dir():
        return ["No settings folder: the shipped defaults stay as they "
                "are."], True
    mine, shipped, broken = _loaded(settings_dir, defaults_dir)
    if broken:
        return [f"! {name} is missing or will not read: no default was "
                f"copied. A shipped one comes back from git."
                for name in broken], False

    agreed = _read(record) or {}
    sidecar = _read(settings_dir / SIDECAR) or {}
    generic = [g for g in (_read(defaults_dir / HISTORY_FILE) or {}).get(
        "optimizer_generic", ()) if isinstance(g, dict)]
    hints = {rid: entry["name_hint"] for source in (shipped, mine)
             for rid, entry in (source["optimizer_settings.json"].get(
                 "characters") or {}).items()
             if isinstance(entry, dict) and entry.get("name_hint")}
    reworked = sidecar.get("preset_reworked")
    reworked = reworked if isinstance(reworked, dict) else {}
    sections = {kind: mine[name].get(section) or {}
                for kind, (name, section, _v) in KINDS.items()}

    lines, written, moved = [], set(), {}
    new_agreed, settled = {}, set()
    for kind, (name, section, values) in KINDS.items():
        target = shipped[name][section]
        ours = entries(kind, sections[kind])
        theirs = entries(kind, target)
        last = dict(agreed.get(kind) or {})
        synced = entries(kind, sidecar.get(values))
        for key in [*theirs, *(k for k in ours if k not in theirs)]:
            a, b = ours.get(key, MISSING), theirs.get(key, MISSING)
            c = last.get(key, MISSING)
            if kind == "presets" and key in reworked \
                    and _equal(kind, a, reworked[key]):
                continue
            if c is MISSING and _made_by_program(kind, key, a, sections,
                                                 generic):
                continue
            verdict = decide(kind, a, b, c, synced.get(key, MISSING))
            who = _name(kind, key, hints)
            label = _label(kind, key, who)
            if verdict == "ask" and who in take:
                verdict = "copy"
                settled.add(who)
            if verdict == "ask":
                lines.append(_question(kind, label, who, a, b))
            elif verdict == "copy":
                _put(kind, target, key, a, who)
                written.add(name)
                if kind == "presets" and a is not MISSING:
                    moved[key] = a
                if kind == "assignments":
                    shipped[name].setdefault("name_hints", {})[key] = who
                lines.append(f"  {label}: {_shown(kind, b, a)} -> "
                             f"{_shown(kind, a, b)}")
            if verdict in ("same", "copy"):
                last[key] = a
                if a is MISSING:
                    del last[key]
        new_agreed[kind] = {
            key: value for key, value in last.items()
            if key in ours or key in entries(kind, target)}

    for name in sorted(written):
        _write(defaults_dir / name, shipped[name])
    if new_agreed != agreed:
        _write(record, new_agreed)
    if moved and table is not None:
        table(moved)
    if written:
        lines.insert(0, "Default settings: your changes, copied into the "
                        "release:")
    for name in take:
        if name not in settled:
            lines.append(f"! --mine {name}: nothing was being asked about "
                         f"it. Names are spelled as the question has them")
    if not lines:
        lines = ["Default settings: nothing of yours to copy. Take a deep "
                 "breath, and be happy."]
    return lines, True


def _question(kind, label, who, mine, shipped):
    if mine is MISSING:
        said = f"! {label}: you deleted it, and it still ships"
    elif shipped is MISSING:
        said = (f"! {label}: you changed it, and the repo no longer ships "
                f"it")
    else:
        said = (f"! {label}: changed by you and in the repo: yours "
                f"{_shown(kind, mine, shipped)}; shipped "
                f"{_shown(kind, shipped, mine)}")
    return (f'{said}. Left as it ships; for yours, run `python '
            f'default_settings/normalize/ship_defaults.py --mine "{who}"` '
            f'in Vribbels, for the shipped one use Restore Defaults')


def _into_table(presets):
    sys.path.insert(0, str(DOCS))
    import preset_weights_table
    preset_weights_table.update(presets)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mine", action="append", default=[],
                        metavar="NAME", help="ship the maintainer's side "
                        "of what is asked about this preset or combatant")
    args = parser.parse_args(argv)
    lines, fine = ship(SOURCE / "settings", HERE.parent, take=args.mine,
                       table=_into_table)
    print("\n".join(lines))
    return 0 if fine else 1


if __name__ == "__main__":
    sys.exit(main())
