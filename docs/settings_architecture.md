<!-- audience: claude -->
# Settings architecture

Read before touching any `*_manager.py`, `defaults_sync.py`, or the Setup & Settings tab's Restore Defaults panel. Runtime behaviour only — the maintainer side (what ships, how it is regenerated) is `how_to_maintain_default_settings.md`.

## User state against shipped defaults

User state in `Vribbels/settings/` (gitignored); shipped defaults in `Vribbels/default_settings/` (tracked). Reconciliation is `defaults_sync.py`, which runs in `OptimizerGUI.__init__` BEFORE any manager calls `load()`.

| File                      | Bundled default? | Holds                                                                                                    |
| ------------------------- | ---------------- | -------------------------------------------------------------------------------------------------------- |
| `presets.json`            | Yes              | Gear Score scoring presets: name → {stat: weight}                                                        |
| `character_preset.json`   | Yes              | Combatant → preset assignment. Id-keyed v2 schema, below                                                 |
| `optimizer_settings.json` | Yes              | Per-combatant optimizer config keyed by `str(res_id)`, plus the top-level keys below                     |
| `settings.json`           | No               | Flat key-value user state: server region, worker count, optimizer filters, upgrade-log filters, `debug_perf_log`, last selections, update timestamps. **Canonical key order and defaults are `SettingsManager.LAYOUT`** — add new keys there so `apply_layout` materializes them into the file |
| `log_presets.json`        | No               | Capture-tab Log Presets flags: res_id → bool. Absent id = selected                                       |
| `checklist.json`          | No               | Checklist shop products the user tracks: product id → bool — except the Galactic Disaster's, keyed by the OFFER (`disaster:<item>:<count>:<price>`) because its product ids carry the season and are all renamed when the next one opens. `ChecklistTab._tracking_id` decides which. Absent id takes `ChecklistManager.DEFAULTS`, then `DEFAULT_TRACKED`. Also what the tab has worked out and cannot re-derive: the currency ledger, finished login streaks, and the events the USER has called finished (kept against the reading each answer was given for) |
| `perf_log.txt`            | No               | Diagnostics (`perf_log.py`), written only while `debug_perf_log` is true. Not settings; safe to delete   |
| `error_log.txt`           | No               | Every error the program caught or nothing caught, with its traceback (`error_log.py`): the Tk, main-thread and thread hooks, plus the handlers that would otherwise hide a stale tab or a lost write. Always on, held under 512 KB. Not settings; safe to delete |
| `game_client.json`        | No               | What the game client was read to say, with the install and build it was read at (`game_client`). Not settings; safe to delete, and read again at the next launch |

`config.json` is legacy. `SettingsManager.apply_layout` absorbs values from either historical location for keys not already in `settings.json`; the file is then left on disk and ignored. Consumers read through `context.config` — `AppConfig` (config.py), an attribute view over `SettingsManager` whose property setters persist immediately.

## Startup sync

`defaults_sync.sync_defaults(user_dir, defaults_dir)`:

1. **New-user bootstrap** — a defaultable file missing from `settings/` but present in defaults → copy across.
2. **Update merge with tombstones** — the sidecar `settings/.defaults_sync.json` records which keys were in defaults at the last sync. Entries new since then are added to the user's file if missing. **Tombstoned entries — in the last sync AND in current defaults but absent from the user file — are NOT re-added**, which is what respects user deletions. When the sidecar does not yet exist, all current defaults are treated as already-known, protecting pre-tombstone deletions on upgrade. Guard, with the legacy `config.json` fold below and Restore Defaults' buckets: `checks/check_settings_sync_rules.py`.

**It never writes into `default_settings/` from `settings/`**, a missing shipped file included: git restores one. The maintainer's changes ship at the build, one entry at a time (`default_settings/normalize/ship_defaults.py`; `how_to_maintain_default_settings.md`, *The shipped files*). A whole-file copy ships without every default `settings/` has not taken in yet.

Stage 2 merges `presets.json` by name, `character_preset.json` by character key, `optimizer_settings.json` by `res_id` and then field by field (never `name_hint`), and `settings.json` by key. `settings.json` has no bundled file. It follows its code defaults (`SettingsManager.LAYOUT`), except for the program's own state (`SettingsManager.STATE_SECTION`) and the switch below. A newly merged character in `optimizer_settings.json` is also appended to `excluded_gear_chars` — the "new combatants default to excluded" rule.

**An entry the user never changed follows the release; one they changed is theirs.** The sidecar records each default's value at the last sync (`preset_values`, `assignment_values`, `optimizer_values`, `settings_values`). An entry still holding it takes the new one. One that differs is reported as left where its default moved. Where no sync recorded a value, because the sidecar predates them or was deleted, an entry counts as unchanged if it matches any value its default has ever shipped with. Those values are `default_settings/defaults_history.json`, read from git and rewritten by the build (`how_to_maintain_default_settings.md`). The comparison is all the program has to go on, so a user who edited an entry back to a shipped value gets the release's. Presets compare padded, as the preset manager pads (`preset_manager.weights_equal`). Lists compare as sets, since the Optimizer tab saves its selected sets in the order they were ticked.

**An entry the program made itself follows whole**, where no sync recorded its default and it is still as made. There are two kinds: the "Default Preset" assignment `ensure_characters` gives every combatant, and the fresh Optimizer entry `bootstrap_known_characters` makes. As made means equal to `DEFAULT_CHARACTER_SETTINGS` in some version the history holds (`defaults_sync._as_made`). These are the combatants the program met before a release shipped their defaults. Compared field by field, a fresh entry's zeros would read as the user's. An assignment never follows to a preset the user deleted.

**Every file a launch changes is backed up first**, once a launch, into `settings/backups/<date> <time> <version>/`. The newest `defaults_sync.BACKUPS_KEPT` stay; a folder named otherwise is the user's and is never pruned. Once the client read has settled, one notice says what was updated, what was left though its default moved, and where the backup is (`OptimizerGUI._report_defaults_updates`, `ui/defaults_notice.py`). Its **Undo** copies the backup back (`defaults_sync.undo`) and reloads the managers and the tabs that show them. The values it put back are the user's from then on, recorded as the sidecar's `undone`: no later launch updates them, and a release that moves their default reports them as left.

**The switch** is `follow_defaults` in settings.json (`defaults_sync.FOLLOW_KEY`), the Restore Defaults panel's checkbox, on by default and read by the sync itself. Off, nothing follows and nothing is reported, and the recorded values stand where they were: turning it back on brings every entry still unchanged to the defaults that moved meanwhile. Restore Defaults works either way.

**Where the game client's max substat rolls moved**, `defaults_sync.presets_follow` re-works the shipped presets once the client's facts are laid over (`OptimizerGUI._presets_follow_client`; `preset_weights.md`, *When the game's rolls move*). Every unedited copy gets the result, recorded as `preset_reworked`, with the same backup and notice. A re-worked copy counts as unedited too. The startup sync leaves it until a release changes that preset, and once the rolls are the presets' own again it goes back to the shipped weights. Restore Defaults offers the re-worked weights where they stand (`defaults_sync.effective_presets`).

## Top-level keys in `optimizer_settings.json`

`excluded_gear_chars`, `version`, `excluded_default_initialized`, `exclude_seen_rids`, `exclude_order_mode`, `exclude_order` and `optimize_level_seen` are NEVER touched by the merge; user values are authoritative.

- **`exclude_order_mode`, `exclude_order`** — Exclude Combatant's MFs in Order Mode, and its order as res_ids, first first. Each combatant's gear is kept from everyone after it; one the order does not hold ranks last, by name (`optimizer_tab.exclude_order`). Empty is alphabetical, which is what the shipped file carries and what Reset Sort Order saves.

- **`exclude_seen_rids`** — res_ids the exclude bootstrap has processed. A res_id absent from it is new to the exclude system and gets auto-excluded once (`_ensure_captured_chars_have_settings`). Tracked separately from "has a settings entry" because `bootstrap_known_characters` eagerly creates entries for every known character, which would otherwise mask a newly-added one.
- **`optimize_level_seen`** — the highest level each combatant has been observed at, which makes `optimize_for_level` follow a level-up exactly once rather than overriding the user's choice on every load.

All of these are per-user, so the shipped copy must not carry the maintainer's, and `ship_defaults.py` copies none of them. For what came in any other way, `Vribbels/default_settings/normalize/normalize_defaults.py` empties the collections, sets `excluded_default_initialized` and `exclude_order_mode` false and resets `optimize_for_level`; `zCreate exe.bat` runs it before building. Empty and absent behave identically; the script ships them empty so the shape stays visible. It is idempotent, keeps unrecognised keys, and leaves curated per-combatant values alone.

**`OptimizerSettingsManager.load()` preserves unknown top-level keys verbatim.** A `load()` that re-reads only `version`/`excluded_gear_chars`/`characters` and drops the rest breaks the flag round-trip. Pinned by a check. Don't undo it.

## Character preset assignment: id-keyed v2 schema

```
{"version": 2,
 "assignments": {res_id_str: preset_name | null},
 "name_hints":  {res_id_str: display_name}}
```

Keyed by `str(res_id)`, NOT by name; `name_hints` exists purely for readability when inspecting the file. The manager API still takes names (`get_preset_for`, `set_preset_for`) and resolves them internally.

**Why id-keyed:** a captured-but-unknown character is displayed as `"1055"` and later becomes `"Adelheid"`. Under name keys the user's assignment is silently lost at that moment; under id keys the res_id is stable and only the hint changes. For still-unknown characters the name-to-id resolver falls through to "if it looks numeric, use it".

`character_preset_manager.normalize_to_v2()` is IDEMPOTENT, so it runs on every load and every sync rather than being gated on a version check. Numeric keys keep their value, name keys resolve via `CHARACTERS` (`fold_name_keys`), and a character carrying both resolves to whichever assignment is non-null, the id's where both are. A combatant only the game client names is filed by name until its read lands, so the main window calls `relink_names()` after every client read it applies (`checks/check_preset_name_keys.py`). Mixed-version pairs normalize before the per-key merge, and both files are rewritten in v2 so later loads skip it.

## Restore Defaults

Three buttons on the Setup & Settings tab, one per defaultable file, all opening a generalized modal (`_open_restore_dialog(kind)` in `setup_tab.py`, dispatched via `_RESTORE_KIND_META`). It brings back deleted defaults and picks up updated values at per-entry granularity, overriding the tombstone gate that normally suppresses re-adds.

Two frames: "Restore Missing" (defaults the user has not taken) and "Replace Changed" (same key, different value), each row with a checkbox defaulting to checked. The Presets kind also gets a Rename column, so the user can keep their customized version under a new name while accepting the default under the original. Rename text must be non-empty and must not collide with an existing preset or another rename in the same dialog.

**Bucket semantics for `character_preset`** (the non-obvious part — `None` means "no opinion"):

- defaults' value `None` → skip, nothing to recommend
- user `None`/absent AND defaults non-null → Missing
- both non-null and differing → Changed
- both match → skip

Without the two `None` rules, every combatant reset to Default Preset shows up in Replace Changed against defaults' non-null entries — noise.

**For `optimizer_settings`:** missing = rid absent from the user's `characters` dict; changed = rid present but the per-char dict differs, with `name_hint` excluded from the comparison since it is cosmetic and auto-refreshes on the next bootstrap.

The dialog does NOT update the tombstone sidecar — it mutates the user's file through the manager. The sidecar still tracks last-seen default keys, so a restored entry simply reads as "present" on later syncs.

After Restore, `_refresh_dependent_tabs(kind)` fires the cross-tab refresh: `presets` / `character_preset` → `heroes_tab.refresh_heroes()` plus a scoring-tab list refresh; `optimizer_settings` → `optimizer_tab.refresh_after_load()`.

## Shared game facts

`default_settings/shared_facts/shared_facts.json` holds facts about the GAME rather than any account's, and only those the game client does not hold:

- per server, the Great Rift's division tops and the Sortie's and the Full-Scale Offensive's fields;
- read out of battles in the player's own party, combatants' base stats at levels 60 to 62 and partners' flat stats per level. The client gives these too; the readings are the server's word against it (`checks/check_client_vs_server.py`).

Banner rates and Combatant Trial slots come from the client (`game_client.banner_rates`, `game_client.trial_slots`), so they are neither collected nor shipped, and a file still carrying them has them dropped.

It is never copied into `settings/` and never merged: `defaults_sync` does not know it, the app reads it once at startup into `AppContext.shared_facts`, and each reader combines it with the account's own data in memory, the account's own value winning. The exception is the two read out of battles, where the later reading of the account's and the shipped one wins: they go to `game_data.learned` on every snapshot load (`game_data_files.md`, *Base stats in `characters.py`, against the server*). `shared_facts.py` holds the whitelist, the rules, and the list of readers.

**The rankings are per server**, `global` or `asia`; every other kind is taken as the same on both. A reader takes only the rankings of the loaded snapshot's `detected_region`. The Stats lists give every season they ship a column, so a season the account never read shows the field's figures and leaves its own rows empty; a season it did read keeps its own reading.

**What counts as something to send** is a key the shipped file lacks, or a later ranking reading that says something new of a season that is over. A later reading of the season running is not: its figures move every week. Over means older than the newest season either side knows of (`shared_facts._is_news`). A base stat or partner flat reading is news only where the program's tables do not already give it, or where it is later than the shipped one and says something different: a patch.

`Setup & Settings → Share Game Data` writes the account's facts that the shipped file lacks, through the same whitelist, for a player to attach to a GitHub issue. Folding one in is the maintainer's job: `how_to_maintain_default_settings.md`.

## A settings file that will not read

`settings_repair.repair_folder` runs at launch, before the defaults sync and before any manager loads, over every file in its `KINDS`. A file that reads is left alone. For one that does not:

- **Part of it reads.** It is read leniently: comments, trailing and missing commas, a byte-order mark, an ANSI save, a file cut short. What reads is saved in its place, and the original kept beside it as `<name>_corrupted.json` (`json_file.set_aside`, which never replaces an earlier one).
- **A lost bracket moved records.** The files' shapes are fixed, so a preset or a combatant's settings found beside its collection, or inside the record before it, is put back where it belongs.
- **A record only partly reads.** A scoring preset or a combatant's optimizer settings is left out whole, never kept with defaults standing in for what was lost.
- **Nothing reads.** It is set aside, and the sync copies the shipped default into its place, or the manager starts it afresh.
- **It will not open.** It is left alone, and nothing saves over it that session: not the sync (`defaults_sync._user_json`), not `SettingsManager.apply_layout`, not any store's save.

A repaired file is held to the rules its manager's `load` applies: each manager module's `structure_problem`. One dialog after the window is up names each file and what became of it (`OptimizerGUI._report_settings_repairs`). `check_settings_repair` holds all of it.

## Manager behaviour

- Every manager saves through `json_file.write_json`, which writes a temp file, forces it to disk and only then puts it in the file's place. `check_settings_roundtrip` holds each `_write` to it.
- `OptimizerSettingsManager.ensure_character` updates `name_hint` automatically when called with a non-empty new name that differs from the stored one, so captured-but-unknown combatants get a proper name once `CHARACTERS` is updated.
- `CharacterPresetManager` caches the name↔id lookup tables lazily. The game client's read adds combatants to `CHARACTERS` after launch, so `relink_names()`, called after each read the main window applies, drops the cache and folds the name keys that now resolve (above).
