# Notes for Claude

Repo-specific conventions and hazards. Read the topic doc for the area you're working in (index below) before touching it. Tasks and todos go in `tasks.md` or a `plan.md`, never here.

The topic docs are NOT loaded; read them on demand.

**`.claude/rules/` holds the UI and optimizer rules**, which load when you read a file they cover — `px()` and the spacing markers under `Vribbels/ui/`, the parity and scoring invariants under `Vribbels/optimizer/`. Read the rule file yourself if you need it before touching such a file.

## Hard rules

- **`docs/ui_spacing.md` is parsed, not just read.** `check_spacing_markers.py` and `check_spacing_registry.py` navigate it by exact heading text and compare its rules, vocabulary and tables against the `RULE_*` constants and the `# spacing:` comments in the widget code. Renaming one of its headings fails a check. **`grep -rn "<heading text>" checks/` before editing a heading in any doc.**
- **Doc-first.** When in-game behaviour disagrees with the code or with `docs/game_formulas.md`, fix the doc first, then the code. A formula doc records what the user is ASKED TO ENTER as well as what the program computes: the Important Settings shares are read off the deck, not off damage numbers. So establish what an input MEANS before changing math because it "should" behave differently.
- **Load-bearing code that looks removable:** `make_checkbox`'s `winfo_id()`, the `realize_windows()` walks in `_reveal_window` and `TabSlot.build`, `_ScrolledText`'s copy of the wrapper's geometry methods, and `OptimizerSettingsManager.load()`'s unknown-key passthrough. All pinned with a check. The UI ones are in `docs/ui_runtime.md`, the settings one in `docs/settings_architecture.md`.
- **Windows here.** Launching the app (`zRUN.bat`) needs no asking: no bat raises a UAC prompt. The app opens on an `Administrator Required` Yes/No box; answer **No** unless capture is needed, since Yes brings a UAC prompt that waits for the maintainer. The spacing audit needs no asking either: it renders the app without ever showing it, and exits when done. It works in a copy of the data and takes no single-instance lock, so it runs with the program open.
- End-of-turn commits go after `checks/run_all.py`.

## Commands

- **Build: `zCreate exe.bat`** (PyInstaller, onefile), which runs `Vribbels/build_tools/build_exe.py`: the steps below, then PyInstaller on `build_tools/vribbels.spec`. It builds the Qt exe; `--tk` builds the Tk one.
  - **Red in its output is a line that needs something done**, repeated at the end (`build_tools/colour_output.py`). A script a build runs opens such a line with `!`, and nothing else with it: `check_build_output`.
  - **What the exe holds is `build_tools/exe_contents.py`**: data files, exclusions, hidden imports, and `DROP` for files a hook collects that the program never uses. Edit it there, never as a command-line option; the spec only hands it to PyInstaller, and `check_exe_contents` holds that.
  - **A scratch build of a commit**: `git archive` it, then `python build_tools/build_exe.py --bundle-only --dist DIR --work DIR` in the archive's `Vribbels/`. `--bundle-only` skips the steps that rewrite tracked files.
  - **`default_settings/` is never overwritten with `settings/`.** `ship_defaults.py`, the build's first step, copies the entries the maintainer changed since the two last matched, and asks in red where both sides changed one. A default you change is edited in `default_settings/` as ever; leave `Vribbels/default_settings/normalize/agreed_defaults.json` to the script.
  - Four scripts run first, and any failing stops the build: `ship_defaults.py`, `normalize_defaults.py`, `fold_shared_facts.py` and `defaults_history.py` in `Vribbels/default_settings/normalize/` (workflow: `docs/how_to_maintain_default_settings.md`). The Tk build adds `Vribbels/build_tcl/prepare_tcl_data.py`. `docs/client_tables.py --ship` runs among them, then `docs/chaos_runs.py --ship`; neither stops the build when it cannot run.
  - **The two `--ship` steps write the live season's estimate**: `chaos_estimate.SHIPPED` and `views.checklist.SEASON_ESTIMATE`, between `# chaos-runs block` and `# client-season block` markers (`docs/marked_block.py`). Commit what they wrote like any of the maintainer's edits.
  - **`--ship` writes into `game_data/` on its own**, at the build and at a launch from source when the client is a newer build than the shipped copy. Lines marked `# client-based` or between `# client-based block start` / `# client-based block end` are the client's (`docs/client_data.md`, *game_data kept level with the client*). Commit what it wrote at the start of a turn like any of the maintainer's edits.
- Spacing audit: `zRUN Spacing Audit.bat` prints every gap missing its target, at 100% and at 200%. The app is rendered, never shown, so a run takes nothing over and can go any time. A normal launch never imports it. The launchers and how to read the table: the `spacing-audit` skill.

## Headless verification

**Run `python checks/run_all.py` before handing work over** (`zRUN Checks.bat` for a window that stays open; same flags). No GUI, and quick enough to run every time. They cover the invariants that fail QUIETLY: optimizer scoring and parity, game data, settings round-trips, the capture pipeline, the spacing markers and registry, and the UI's own construction and geometry at both scales. `--list` names every one — read that rather than a copy of it here — and naming some runs only those (`run_all.py check_game_data defaults_follow`): the way to re-run what a change touched, rather than a scratch runner. A check with no captured data to work on skips, or notes what it could not cover. Parity runs on a synthetic inventory (`checks/_parity_fixture.py`); `--full` runs the newest snapshot and can take hours.

**Add a check whenever you fix something that failed silently** — that is what the directory is for. `checks/__init__.py` says how. **Prove it fails with `python checks/faults.py <check>`**, not a scratch script: the check lists the faults it must catch in `FAULTS`, and the runner breaks the code one fault at a time, each in a process of its own, without touching the source.

`Vribbels/` imports without Tk, so the optimizer, the managers, the validator and the game-data tables can all be exercised from a snippet run in that directory.

**Measuring the UI headlessly has its own rules** — `.claude/rules/ui.md`, which also carries the spacing audit's recipes.

| To check | Do this |
| --- | --- |
| Any file touched | `python checks/run_all.py check_lint`: ruff under `ruff.toml` (which says what it lints and why), the capture addon `capture/addon.py` included |
| Anything, before handing over | `python checks/run_all.py` |
| A `game_data/` table | `game_data_validator.check_data_files()` and `find_data_problems()` — the launch-time checks, invoked directly |
| A settings or defaults-sync change | Point the managers at a COPY of `Vribbels/settings/` in the scratchpad, never the live folder |

Snapshots are the maintainer's captured game data. Read them; never write to `Vribbels/snapshots/` or `Vribbels/settings/`.

## The topic docs

| Area | Doc |
| --- | --- |
| Game math: damage, shield/heal, set effects, scoring | `docs/game_formulas.md` (canonical) |
| The shipped Gear Score presets' weights: how they are derived and redone, and their table `docs/preset_weights.tsv` | `docs/preset_weights.md` and `docs/preset_weights.py` |
| `*_manager.py`, `defaults_sync.py`, Restore Defaults, settings files, shared game facts | `docs/settings_architecture.md` |
| Shipping `default_settings/` — maintainer workflow | `docs/how_to_maintain_default_settings.md` |
| `capture/`, snapshot parsing, char-vs-partner classification | `docs/capture_pipeline.md` |
| What a debug capture would log and save, replayed through the real addon | `docs/replay_log.py`, from the command line or imported by a probe |
| What a debug capture asked and was answered, request by request, sign-in fields blanked; with `--changes`, every reply that moved a field | `docs/log_requests.py` |
| A debug capture's login played into the Qt window on screen, ten times as fast as captured, over a scratch copy of the settings | `docs/qt_replay_login.py` |
| One Qt tab rendered offscreen to a PNG, over a scratch copy of the settings and the newest snapshot (`TAB OUT.png [--scale S] [--select NAME]`, `--list` for the tabs; `all FOLDER --real` for every tab in the program's real fonts) | `checks/qt_shot.py` |
| Where two such renders differ, region by region, with marked images: a Qt style change's before and after | `checks/qt_shot_diff.py` |
| Folding what a tested exe captured (`Vribbels/dist/snapshots/`: Chaos runs, base stat readings, Gacha History) into the repo's own stores | `docs/adopt_exe_data.py`, `--write` to do it; the dated files are moved by hand |
| Folding superseded captures into the archive | `Vribbels/capture/archive.py`, run by hand with `docs/snapshots_archive.py` |
| The Gacha History: pull records, pity, 50/50s, luck, imports | `docs/gacha_history.md` |
| `game_data/*.py`, the launch-time validator, stat vocabularies | `docs/game_data_files.md` |
| The game client's own tables and English text, and reading them | `docs/client_data.md`, `Vribbels/game_client.py` and `docs/client_tables.py` |
| What a patch changed in the client's tables and text, two archived builds compared | `docs/client_diff.py` |
| An item's icon (or any picture) out of the client, as a PNG for `Vribbels/images/` | `docs/client_image.py` |
| `decks/`: the card catalogue, Save Data as decks, deck points and deck-building rules | `docs/decks.md` |
| Which item res_ids are known, used, or still to identify | `docs/items_id_dump.py` and the item TSVs it writes |
| What each shop sells, at what price and cap | `docs/items_shops.tsv` |
| What each Mutation (a Save Data's `corruption_option_<n>`) does | the game client's `savedata_edit_corruption` table: `docs/client_data.md` |
| Every Galactic Disaster Chaos run and what it paid | `docs/chaos_runs.py` and `docs/chaos_runs.tsv`; `docs/chaos_runs_xlsx.py` makes a spreadsheet of a table |
| The spacing audit's recorded readings | `docs/spacing_baseline*.json`, one per state and scale, written by the Freeze and States launchers |
| Which mission res_ids are known, and which set each belongs to | `docs/missions_id_dump.py` and `docs/missions_id.tsv` |
| Which wire field carries a Checklist row, and the suspects for the rest | `docs/wire_hunt.md` and `docs/wire_hunt.tsv` |
| What the wire has sent that nothing reads | `docs/wire_catalogue.py`, over `settings/wire_catalogue.json`; `docs/wire_catalogue_backfill.py` folds in older captures |
| Standings, lifetime counters, collections the wire sends and nothing shows | `docs/unread_stats.md` |
| Event categories, how to classify one, and what the Checklist does with each | `docs/events.md`; `docs/events_replay.py` replays every login through its readers |
| The Galactic Disaster tab: the season's challenge pages, what counts as done or locked, the lists | `docs/disaster_challenges.md` |
| The Epione tab: counseling options, the record of those picked, who awaits counseling, the whiff count | `docs/epione.md` |
| The Substat Readjustment tab: what a readjustment is worth, per Shuffling Quartz | `docs/readjust.md` |
| Moving a tab's display logic out of `ui/tabs/` into the toolkit-free `views/`, and repointing what imported it | `docs/move_to_view.py` |
| Whether a tab draws the same before and after a change, every widget compared on the newest snapshot | `docs/tab_equiv.py` |
| Tk threading, startup, display quirks | `docs/ui_runtime.md` |
| Panel layout, spacing rules, the ledger | `docs/ui_spacing.md` |
| Fonts, colours, ttk styles, Treeviews, the UI scale | `docs/ui_styles.md` |
| Running a spacing audit and reading its table | `.claude/skills/spacing-audit/SKILL.md` |
| `tasks.md` / `plan.md` / CHANGELOG conventions | `docs/repo_conventions.md` |
| The doc audit's sweeps, the privacy sweep first | `docs/doc_sweeps.py`; how to judge what it finds is the kit's `craft:doc-audit` with `.claude/overlays/doc-audit.md` |
| The executable checks, and how to add one | `checks/__init__.py` |
| Why a settled question was settled: the archive's index | `past_plans/README.md` |

`past_plans/` is an ARCHIVE and the one exception to the no-dates/no-status-tags rule: its dated decisions and `[IMPLEMENTED]` tags are the record. Read one before reopening a question it settled.

## Project identity

**Vribbels CZN Optimizer (Ikkoru fork)** — a Memory Fragment / gear optimizer for **Chaos Zero Nightmare** (CZN). Python 3, Tkinter UI, mitmproxy for capture; source root `Vribbels/`. Forked at v1.7.0 from `Kalamadorel/Vribbels-CZN-Optimizer`, the `upstream` remote, itself a fork of the original, `Vorbroker/Vribbels-CZN-Optimizer`; this fork is `Ikkoru/Vribbels-CZN-Optimizer`, branch `master`.

Version string: `Vribbels/version.py`.

## Naming

**Identifiers inherited from upstream do not use the game's words**, and that mismatch is deliberate — renaming them cascades through saved settings, presets and captured-data keys. User-visible TEXT uses the game's term; identifiers keep upstream's.

| Code says | The game says |
| --- | --- |
| `heroes_tab.py`, `hero` | Combatant |
| `inventory_tab.py`, `piece` | Memory Fragment |
| `materials_tab.py` | growth stones |
| `FRIENDSHIP_BONUSES`, `friendship_index` | Affinity |
| `chaos_assault`, `assault_*`, `ASSAULT_SCHEDULE` | Sortie |
| `half`, `rift_halves`, `disaster_sNN_rank_0N` | a Great Rift season's part |
| `dot_pct`, `dot_share` | the Agony share |

The last row is the sharp one: the `DoT%` STAT is called DoT% in game and improves all three DoT types, while the damage TYPE the program calls DoT is only Agony. `docs/game_formulas.md` §3.4 is canonical.

Rename toward the game when adding user-visible text; never the other way, and don't "fix" an identifier to match.

## Frozen builds: `_MEIPASS` is read-only

- `_MEIPASS` is READ-ONLY in frozen builds. Anything that writes (settings, snapshots, `.defaults_sync.json`) must use `_user_data_dir()`, which returns `sys.executable.parent` when frozen, NOT `__file__`'s parent.
