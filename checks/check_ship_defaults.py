"""The build ships the maintainer's own changes to the defaults, and never
takes out a default that is not theirs.

`default_settings/normalize/ship_defaults.py` copies `settings/` into
`default_settings/` one entry at a time. Every way it goes wrong is
quiet: a changed default that never ships, one the repo added that goes
out of the release, the maintainer's experiment shipped over a default
the repo corrected, or their exclude lists in a new player's first run.

Held on scratch copies of the shipped files, each side changed one way
at a time, with the startup sync run between where a launch would be.
"""

import json
import shutil
import tempfile
from pathlib import Path

from ._harness import SOURCE_ROOT, add_source_to_path

NAME = "the build ships the maintainer's own default changes"

DEFAULTS = SOURCE_ROOT / "default_settings"
FILES = ("presets.json", "character_preset.json", "optimizer_settings.json",
         "defaults_history.json")
PRESETS, ASSIGNED, OPTIMIZER = FILES[:3]


class _Repo:
    """A maintainer's `settings/`, the shipped files and the record of
    what both agreed on, level with each other."""

    def __init__(self, module, sync):
        self.root = Path(tempfile.mkdtemp(prefix="ship_defaults_"))
        self.mine = self.root / "settings"
        self.shipped = self.root / "defaults"
        self.record = self.root / "agreed.json"
        self.module, self.sync = module, sync
        self.table = {}
        for folder in (self.mine, self.shipped):
            folder.mkdir()
            for name in FILES:
                shutil.copy(DEFAULTS / name, folder / name)
        (self.mine / FILES[3]).unlink()
        self.launch()
        self.build()

    def launch(self):
        self.sync(self.mine, self.shipped)

    def build(self, take=()):
        """The questions asked, once the step has run."""
        self.lines, self.fine = self.module.ship(
            self.mine, self.shipped, self.record, take, self.table.update)
        return [line for line in self.lines if line.startswith("! ")]

    def edit(self, side, name, change):
        path = getattr(self, side) / name
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    def ships(self, name):
        return json.loads((self.shipped / name).read_text(encoding="utf-8"))

    def text(self):
        return {p.name: p.read_bytes() for p in self.shipped.iterdir()}


def _weights(preset, value):
    def change(data):
        data["presets"][preset] = {"ATK%": value}
    return change


def _drop(section, key):
    return lambda data: data[section].pop(key)


def _field(rid, field, value):
    def change(data):
        data["characters"][rid][field] = value
    return change


def _cases(repo, preset, rid):
    """[complaint]. `repo()` is a fresh `_Repo`."""
    out = []

    def expect(what, held):
        if not held:
            out.append(f"{what}. See `ship_defaults.ship`.")

    r = repo()
    before = r.text()
    asked = r.build()
    expect("with the two sides level, a build asks or rewrites a shipped "
           "file", not asked and r.text() == before)

    r = repo()
    r.edit("mine", PRESETS, _weights(preset, 0.5))
    asked = r.build()
    expect("a weight only the maintainer changed does not ship",
           not asked and r.ships(PRESETS)["presets"][preset]
           == {"ATK%": 0.5})
    expect("a shipped preset is not handed to the preset table",
           r.table == {preset: {"ATK%": 0.5}})
    expect("what was copied is not said",
           any(preset in line and "0.5" in line for line in r.lines))

    r = repo()
    r.edit("mine", OPTIMIZER, _field(rid, "extra_pct", 37))
    r.edit("shipped", OPTIMIZER, _field(rid, "dot_pct", 41))
    asked = r.build()
    entry = r.ships(OPTIMIZER)["characters"][rid]
    expect("an Optimizer field the maintainer changed does not ship, or "
           "takes the repo's change to another field with it",
           not asked and (entry["extra_pct"], entry["dot_pct"])
           == (37, 41))

    r = repo()
    r.edit("mine", ASSIGNED, lambda d: d["assignments"].update({rid: None}))
    r.build()
    expect("a combatant the maintainer put back on Default Preset keeps "
           "the shipped one",
           r.ships(ASSIGNED)["assignments"][rid] is None)

    # The repo's side: before the launch that brings it, and after.
    r = repo()
    r.edit("shipped", PRESETS, _weights("New One", 0.7))
    r.edit("shipped", PRESETS, _weights(preset, 0.6))
    r.edit("mine", OPTIMIZER, _field(rid, "extra_pct", 37))
    asked = r.build()
    held = r.ships(PRESETS)["presets"]
    expect("a default the maintainer's settings have not taken in yet is "
           "asked about or goes out of the release",
           not asked and held.get("New One") == {"ATK%": 0.7}
           and held[preset] == {"ATK%": 0.6})
    r.launch()
    expect("a default the launch brought is asked about", not r.build())

    r = repo()
    r.edit("shipped", PRESETS, _weights(preset, 0.6))
    r.edit("mine", PRESETS, _weights(preset, 0.5))
    first = r.build()
    r.launch()
    second = r.build()
    expect("an entry both sides changed is not asked about at every build, "
           "a launch between included",
           len(first) == len(second) == 1 and preset in first[0]
           and r.ships(PRESETS)["presets"][preset] == {"ATK%": 0.6})
    left = r.build(take=[preset])
    expect("--mine does not ship the maintainer's side for good",
           not left and not r.build()
           and r.ships(PRESETS)["presets"][preset] == {"ATK%": 0.5})
    expect("--mine with a name nothing asks about says nothing",
           len(r.build(take=["Nobody"])) == 1)

    r = repo()
    r.edit("mine", PRESETS, _drop("presets", preset))
    asked = r.build()
    expect("a preset the maintainer deleted leaves the release unasked",
           len(asked) == 1 and preset in r.ships(PRESETS)["presets"])
    r.build(take=[preset])
    expect("--mine does not take a deleted preset out of the release",
           preset not in r.ships(PRESETS)["presets"] and not r.build())

    # The maintainer's own state, and the program's.
    r = repo()
    before = r.text()

    def state(data):
        data["excluded_gear_chars"] = [rid]
        data["exclude_order"] = [rid]
        data["optimize_level_seen"] = {rid: 60}
        data["characters"][rid]["optimize_for_level"] = 60
        data["characters"][rid]["name_hint"] = "Someone"
        data["characters"]["99999"] = dict(
            r.module._read(DEFAULTS / FILES[3])["optimizer_generic"][0],
            name_hint="Unmet")
    r.edit("mine", OPTIMIZER, state)
    r.edit("mine", ASSIGNED,
           lambda d: d["assignments"].update({"99999": None}))
    sidecar = r.mine / r.module.SIDECAR
    data = json.loads(sidecar.read_text(encoding="utf-8"))
    data["preset_reworked"] = {preset: {"ATK%": 0.9}}
    sidecar.write_text(json.dumps(data), encoding="utf-8")
    r.edit("mine", PRESETS, _weights(preset, 0.9))
    asked = r.build()
    expect("the maintainer's own state, a preset the program re-worked or "
           "an entry it made for a combatant nobody set up is shipped",
           not asked and r.text() == before)

    r = repo()
    fresh = r.ships(OPTIMIZER)["characters"][rid]
    r.edit("mine", OPTIMIZER, lambda d: d["characters"].update(
        {"99999": dict(fresh, name_hint="Newcomer", extra_pct=37,
                       optimize_for_level=60)}))
    r.build()
    got = r.ships(OPTIMIZER)["characters"].get("99999", {})
    expect("a new combatant's settings ship without their name, or on the "
           "maintainer's level",
           (got.get("name_hint"), got.get("extra_pct"),
            got.get("optimize_for_level", 60)) == ("Newcomer", 37, None))

    r = repo()
    (r.shipped / PRESETS).unlink()
    r.launch()
    expect("a launch copies the maintainer's settings over a missing "
           "shipped file", not (r.shipped / PRESETS).exists())
    asked = r.build()
    expect("a missing shipped file does not stop the build",
           len(asked) == 1 and not r.fine)
    return out


def run():
    add_source_to_path()
    import defaults_sync
    from default_settings.normalize import ship_defaults

    made = []

    def repo():
        made.append(_Repo(ship_defaults, defaults_sync.sync_defaults))
        return made[-1]

    data = json.loads((DEFAULTS / ASSIGNED).read_text(encoding="utf-8"))
    rid, preset = next((r, p) for r, p in data["assignments"].items() if p)
    try:
        out = _cases(repo, preset, rid)
    finally:
        for one in made:
            shutil.rmtree(one.root, ignore_errors=True)
    if not ship_defaults.AGREED.exists():
        out.append("agreed_defaults.json is missing: the next build reads "
                   "which side changed a default off the last launch, "
                   "which cannot tell. Run ship_defaults.py and commit it.")
    return out


SHIP = "default_settings.normalize.ship_defaults"

FAULTS = [
    ("the maintainer's changes never copied",
     f"{SHIP}:decide", '        return "copy"\n    return "ask"',
     '        return "theirs"\n    return "ask"',
     "only the maintainer changed does not ship"),
    ("every difference taken for the maintainer's",
     f"{SHIP}:decide", "    if _equal(kind, mine, agreed):",
     "    if False:", "have not taken in yet"),
    ("both sides changed, the maintainer's taken",
     f"{SHIP}:decide", "and _equal(kind, shipped, agreed)", "",
     "both sides changed is not asked"),
    ("the last launch trusted over the record",
     f"{SHIP}:decide", "    if agreed is MISSING:\n",
     "    if synced is not MISSING:\n        agreed = synced\n"
     "    if agreed is MISSING:\n",
     "both sides changed is not asked"),
    ("a deleted preset taken out unasked",
     f"{SHIP}:decide", "if mine is not MISSING and _equal", "if _equal",
     "deleted leaves the release unasked"),
    ("the program's own entries shipped",
     f"{SHIP}:_made_by_program", "        return mine is None",
     "        return False", "the maintainer's own state"),
    ("a re-worked preset shipped",
     f"{SHIP}:ship", "_equal(kind, a, reworked[key])", "False",
     "the maintainer's own state"),
    ("the maintainer's level shipped",
     f"{SHIP}:entries", "if field not in NOT_SHIPPED",
     "if field != 'name_hint'", "the maintainer's own state"),
    ("a new combatant's name lost",
     f"{SHIP}:_put", '"name_hint": name, ', "",
     "ship without their name"),
    ("--mine forgotten",
     f"{SHIP}:ship", 'verdict == "ask" and who in take', "False",
     "--mine does not ship"),
    ("the record not kept",
     f"{SHIP}:ship", "    if new_agreed != agreed:", "    if False:",
     "both sides changed is not asked"),
    ("the preset table not told",
     f"{SHIP}:ship", "    if moved and table is not None:",
     "    if False:", "not handed to the preset table"),
    ("a missing shipped file passed over",
     f"{SHIP}:ship", "for name in broken], False",
     "for name in broken], True", "does not stop the build"),
    ("a launch filling in a missing shipped file",
     "defaults_sync:sync_defaults", "    # Stage 1.\n",
     "    for fname in _DEFAULTABLE_FILES:\n"
     "        if not (defaults_dir / fname).exists():\n"
     "            shutil.copy2(user_dir / fname, defaults_dir / fname)\n",
     "a launch copies the maintainer's settings"),
]
