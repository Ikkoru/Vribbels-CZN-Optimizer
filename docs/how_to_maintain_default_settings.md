<!-- audience: human -->
# Maintaining `default_settings/`

Maintainer workflow: what ships, what to hand-edit before a release, and how to get out of trouble. How it WORKS at runtime — merge stages, tombstone gate, manager APIs, the Restore Defaults dialog — is `settings_architecture.md`, not restated here.

## Before a release

1. If a character was released, or existing defaults need changing, edit them in the program as you would your own: the build copies what you changed into the release. A combatant whose Potential 7 the score prices in full ships no Have-at-least minimum: the score already pays for meeting it. `checks/check_shipped_defaults.py` fails on one.
2. Check every character has a preset assigned. A new combatant's preset is derived, not set by eye: *The default Gear Score presets*, below.
3. Run `zCreate exe.bat`, and read its first lines: every default it copied from your settings, old value and new. Anything there you were only trying out: put it back in the program and build again.
4. Read the build's last lines: they repeat every line that needs you, in red, or say in green that none does. Only the red ones are worth pasting to Claude. Yellow is PyInstaller's own warnings, which come with every build.
5. Run the release build in `dist\`.
6. Commit what the build wrote: the shipped files, `Vribbels/default_settings/normalize/agreed_defaults.json`, and `defaults_history.json`, which it added this release's defaults to.

## The shipped files

Three files, bundled from `default_settings/`, and a fourth that is not a setting: `default_settings/shared_facts/shared_facts.json`, below. Git is its only backup. Everything else under `settings/` is the user's own and is never shipped.

| File                      | Holds                            |
| ------------------------- | -------------------------------- |
| `presets.json`            | Gear Score scoring presets       |
| `character_preset.json`   | Which preset each combatant uses |
| `optimizer_settings.json` | Per-combatant Optimizer config   |

**Never delete or overwrite one of the three by hand.** `zCreate exe.bat` opens by copying what you changed in the program into them (`default_settings/normalize/ship_defaults.py`), one entry at a time: a preset, a combatant's preset, or a single field of a combatant's Optimizer settings. It knows your changes from the repo's by `default_settings/normalize/agreed_defaults.json`, the values both sides last held in common:

| Since the two last matched        | The build                                                                         |
| --------------------------------- | --------------------------------------------------------------------------------- |
| Only you changed it               | Copies yours, and prints the old value and the new                                |
| Only the shipped one changed      | Leaves it; your next launch brings it to your settings                            |
| Both changed, or you deleted a preset that ships | Changes nothing, and asks in red, at every build until it is settled |

A red question is settled one of two ways. For yours, a deletion included, run this in `Vribbels` with the name the question gives:

    python default_settings/normalize/ship_defaults.py --mine "Ethea"

For the shipped one, take it in the program's Restore Defaults dialog. The command without `--mine` does what the build does, to see it without building.

Your own state never ships: exclude lists, their order, the level-seen map and the levels you optimize at are not copied, and `normalize_defaults.py`, which the build runs next, strips any that came in by hand. A copied preset goes into `docs/preset_weights.tsv` as well. The build stops while one of the three is missing or will not read; git has the last good one.

**A setting a player never changed follows the release**: the startup sync brings it to the new shipped value (`settings_architecture.md`, *Startup sync*). That holds for the three files' entries and for the defaults in `SettingsManager.LAYOUT`. So a changed default reaches everyone who kept the old one, without Restore Defaults. A launch that changes anything says so, and backs the files up first. Two files beside the three serve this and are not copied to `settings/`:

| File                     | Holds                                                                                                                        |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------- |
| `defaults_history.json`  | Every value each default has shipped with, from git: the three files' entries, `DEFAULT_CHARACTER_SETTINGS` and `SettingsManager.LAYOUT`. `zCreate exe.bat` rewrites it (`default_settings/normalize/defaults_history.py`) |
| `preset_archetypes.json` | The derivation's archetype averages and the max rolls the presets were derived with (`docs/preset_weights.md`)                |

## The default Gear Score presets

The shipped presets' weights are worked out from the Optimizer's own score, so a weight means the same for every combatant. What a weight is, the reference build it is priced at, and the archetypes behind it: `preset_weights.md`. The tool is `docs/preset_weights.py`, run from the repo root; it reads your settings and newest snapshot and writes only `default_settings/`.

**A new combatant:**

1. Set their Optimizer settings in the Optimizer tab and save. These are what the derivation reads: the shield/heal weight, the ATK/DEF split and the Extra/DoT shares decide which archetype they are priced in, and the selected sets which build their own sets come from. Assign them a preset only if you want it named other than after them.
2. Double-click `docs/preset_weights_new.cmd` and type their name as the Optimizer tab shows it. Press Enter at the second question to take the Ego and HP tie-breakers from the first preset of their archetype, or name a preset to take them from. Same as `python docs/preset_weights.py --new <name> [--like <preset>]`.
3. Read what it prints: the preset's name, the archetype, whose tie-breakers, the build's set bonuses, and the derived weights. The scaling stat reads 1 (DEF% for a healer or DEF scaler, else ATK%); a stat it reads near 0 is one that does nothing for this combatant's score. Answer `y` to write, anything else to write nothing.
4. It writes the preset, the assignment and the Optimizer settings into `default_settings/`, adds the preset as the last row of `docs/preset_weights.tsv`, and rebuilds `defaults_history.json` so that players' untouched copies keep following the defaults. Your own `settings/` get the new preset at the program's next launch.
5. Run `python checks/run_all.py check_preset_weights check_shipped_defaults` and commit.

**All presets, once a Galactic Disaster season from its part 2** (`checks/check_preset_weights.py` fails until it is done):

1. `python docs/preset_weights.py --check`. It re-derives the archetypes from every combatant's best build, without saving them, and lists each weight that would move by more than 10%. No list: done, the check is recorded.
2. With a list: `python docs/preset_weights.py --derive` saves today's archetypes and prints every preset's current and derived weights; the whole proposal is in `_tmp/preset_weights_proposal.json`. Review it, notes included.
3. `python docs/preset_weights.py --write` writes them into `default_settings/presets.json` and `docs/preset_weights.tsv`. A hand-set tie-breaker (Ego, HP) keeps its value.

**One combatant.** When a patch changes which sets are best on someone, `python docs/preset_weights.py --redo <name>` works out their presets again and leaves the others alone. It shows the current and the new weights, and writes on a yes.

**The table.** `docs/preset_weights.tsv` holds every shipped preset's weights, one row each; sort its rows or columns as you like, and the tools keep your order. `zCreate exe.bat` lists, in red, everything where it and `default_settings/presets.json` disagree, and goes on building. `python docs/preset_weights_table.py --fill` brings the table level, and a row for a preset that no longer ships is yours to delete.

Presets that are not a combatant's plain settings (a named 4-piece set, an Upgrade deck, a skew) are entries in `VARIANTS` in `Vribbels/preset_derivation.py`: `preset_weights.md`, *Presets that are not the combatant's own settings*.

## Shared game facts

`default_settings/shared_facts/shared_facts.json` is built rather than copied. `zCreate exe.bat` runs `default_settings/normalize/fold_shared_facts.py`, which folds the game facts your own captures hold into it and prints each one it adds. What the file is and how the program reads it: `settings_architecture.md`, *Shared game facts*.

**The fold only adds**: a new entry, or a later reading that says something different. It stops the build, writing nothing, rather than lose anything: when the shipped file will not read or holds entries the whitelist would drop, and when a fold would leave out anything the file held. The first means the file was damaged or hand-edited — compare it with git. Git is the backup; the write itself goes through a temp copy, so an interrupted run leaves the old file whole.

A player's `Export Facts` file arrives attached to a GitHub issue. Save it anywhere and fold it in, from `Vribbels/`:

    python "default_settings/normalize/fold_shared_facts.py" path/to/shared_facts_2026-09-25.json

The file goes through the same whitelist as your own facts, so nothing but game facts can land in the shipped copy, and a file that is not an export stops the run before anything is written. **Read what it prints, then the diff.** A later ranking reading replacing an earlier one is the fold working. A `?` line is a later reading whose figures went DOWN — fewer players, a lower top score. It is folded, since bans shrink a field for real; a reading from the wrong server or a doctored file looks the same, so check it against the rest of what that file sent. A `!` line is a base stat or partner flat reading that replaced a held one, the case below. The build shows both in red. A Great Rift subdivision's top scoring lower at a deeper rank is not one: its boundary is a share of the field, so a field that grew puts it deeper, where scores are lower, and that is a `+` line.

**A base stat or partner flat reading ships to every player without one of their own**, and the program uses it over `characters.py` and `partners.py`. One that replaces a held reading is a patch, or an account whose combatant carries something of its own: `checks/check_base_stats_on_wire.py`'s `UNEXPLAINED` is where such a case of yours is held. Check a replacement against your own captures before shipping it, and correct the tables to what you keep.

## Getting a user unstuck

**Point them at Restore Defaults first.** The Setup & Settings tab's panel has one button per shipped file, each opening a dialog listing what they are missing and what differs from defaults. It bypasses the tombstone gate, which makes it the sanctioned way back to a deleted or changed default.

Deleting `settings/.defaults_sync.json` also works but is worse: two runs rather than one, and to pull back a CHANGED value they must also delete their own copy of that entry. It also drops the record of what was left unchanged, which the next sync then rebuilds from `defaults_history.json`, and of what the notice's Undo put back. Only if the dialog cannot reach the case.
