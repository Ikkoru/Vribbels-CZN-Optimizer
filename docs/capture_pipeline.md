<!-- audience: claude -->
# Capture pipeline

Read before touching `capture/`, the snapshot parser (`optimizer.GearOptimizer._parse_character_data`), or the live-update path in `czn_optimizer_gui.py`.

The chain: mitmdump intercepts the game's WebSocket traffic → the addon, `capture/addon.py`, parses it and maintains `piece_items` + `characters` → `_save_data()` writes `snapshots/memory_fragments_*.json` → the optimizer reads that and builds `character_info` → the tabs render from it.

**One FRAME writes the snapshot at most once, and the frame is the unit rather than the payload.** The client batches its commands whenever it has several to send and the server answers in kind, so a frame carries a LIST of replies. Loading into the game sends the roster, the inventory and the banner schedule that way. Every branch that changes cached data sets `_save_pending`; the single save runs after the payload loop in `websocket_message`. `_save_data` writes the whole cache whenever it runs, so a second call in one frame adds nothing but a duplicate `Saved:` line.

**The addon is never imported; mitmdump runs it in its own Python.** `CaptureManager._generate_addon_script` reads `capture/addon.py` as text (`addon_source()`), appends the constants it needs from the program (output folder, dictionary path, names, region routes, the stores' file names), and writes the result to `snapshots/_capture_addon.py`, which mitmdump loads with `-s`. So the addon imports only the standard library and `zstandard`, and a frozen build carries the file as data, under the bundle's `capture/` (`build_tools/exe_contents.py`'s `DATAS`). Checks that drive it exec `addon_source()` compiled under `ADDON_PATH`, so a traceback names a line of `addon.py`. Guard: `checks/check_addon_template.py` (imports, the generated script compiles, the bundle's entry); `check_lint` lints the file with the appended names as builtins, since on its own it reads them undefined.

## Character vs partner classification

The snapshot lumps characters AND partner cards into one list with no type field, but the game serializes the two with different schemas, and that is the reliable discriminator. Classifier: `optimizer.GearOptimizer._parse_character_data`.

|                         | Character entry                                                          | Partner entry                                   |
| ----------------------- | ------------------------------------------------------------------------ | ----------------------------------------------- |
| Distinguishing keys     | `potential_node_ids`, `friendship_exp`, `psychosis_*`, `card_animations` | `id` (instance id), `lock`                      |
| Instance id             | none                                                                     | `id`                                            |
| What `partner_id` holds | the equipped partner's INSTANCE id                                       | back-reference to the owning character's RES id |

Precedence:

1. Has `potential_node_ids` or `friendship_exp` → character.
2. Has `id` or `lock` → partner.
3. `res_id` in `CHARACTERS` → character (fallback for an entry with neither marker).
4. Else → partner.

**Never test whether `potential_node_ids` is non-EMPTY.** A brand-new character carries `"[]"` until its first node is unlocked; an emptiness test classifies it as a partner, and it then goes missing from every tab until an MF is equipped to it.

**Never split on res_id ranges.** Characters and partners both occupy the 1xxx and 3xxxx ranges in real snapshots.

## The `characters` key on the wire is sometimes a DELTA

The login payload carries every character and partner card. An action response (a partner re-equip, at least) carries the same key holding only the entries the server touched — the partner instance, its new owner, its old owner. `_capture_addon._merge_character_data` therefore replaces its cache only when the incoming list accounts for every entry already cached, and otherwise merges entry by entry, keyed by instance `id` for partners and `res_id` for characters.

**A wholesale replace here is silent, total data loss.** The snapshot on disk keeps its full `piece_items`, so every tab still lists the characters that have gear equipped and only the gearless ones vanish. Exclusion checkmarks read as cleared, because the res_id lookups go through `character_info`. And the exclude step stops excluding, with no error and no recovery short of re-capturing.

The `user` key needs the same care: it arrives with no roster attached, so it is patched into the cached payload rather than replacing it.

**One combatant's row also arrives alone**, the roster not sent again: `character` answers a level-up, a promotion and a level or Affinity reward claim, `char` a Potential node and a gift. Each is the whole row, and `_merge_character_row` puts it in the cached roster by the same identity -- never through `_merge_character_data`, where a row of one accounts for a roster of one and would replace the payload, currencies and all. Left unread, a combatant's row leaves the Combatants tab showing what the login sent until the next launch.

## One frame can carry several replies

The wire shape is `{"cmd": <domain>, "qid": n, "params": {"cmd": <action>, ...}}`, and the client sends a JSON ARRAY of those whenever it has more than one command to send. The server answers in kind: an array of reply objects, each shaped exactly like a solo reply. `websocket_message` unwraps both forms and hands each object to `_handle_server_payload`, which calls one `_read_<table>` method per table the reply may carry (`_read_missions`, `_read_shops`, ...), always in the same order: some read what an earlier one set, and the comment above the calls names those pairs.

The login burst is the only long stretch of solo commands. Everything after the lobby arrives batched, so a handler reading only the object form sees the login and then apparently nothing: no parsing, no snapshot save, and no debug-log line either. So the capture looks like it went quiet rather than like it dropped anything.

`checks/check_capture_batching.py` drives the template with a frame of each shape.

## Reading a reply: where a record sits, and how it is folded in

These hold for every key the addon reads; the sections below are their cases.

**A record is merged by its id, never assigned.** A reply carrying one row updates that row and leaves the rest of the cache alone. A wholesale assignment looks right on every capture ever taken, since the login sends each list whole, and wipes the list the first time a partial one arrives. The roster is the costliest case (*The `characters` key on the wire is sometimes a DELTA*, above). The exception is a reply that IS the whole board, where a row's absence is a reading: the excursion board and the Great Rift's standings list (*Payloads kept aside and written out later*, below).

**A record may sit nested rather than at the top level.** A stage reply nests its whole outcome under `return_info`: `result_overclock_entities` rides there beside the `result_reward_drop_overclock` that pays out, and so does a run's own clear reward. A STORY episode's pay is two levels down, at `result.story_reward_result.reward.{currency, items}`, under a `result` carrying only `is_clear`, the node's id and a title level. `_nested_reward` finds it by its shape, not its name: `story_reward_result` is what a story calls its envelope, and nothing says the next content will agree. Reading only the top level is indistinguishable from the wire being silent. **When a record does not update after an action that plainly changed it, search the reply for the key before concluding the wire is silent.**

**A record arrives under four spellings**: `x_entities` (a list), `result_x_entities` (a list: the rows one action changed), `x_entity` (one record) and, for some claims, the bare `entity`. The singular is the ROW THAT CHANGED and is folded into its collection, not kept beside it: a second copy under a near-identical name is one more thing for a reader to pick the wrong one of. Which collection a bare `entity` belongs to depends on the claim (`events.md`, *The defences*).

**A claim may answer with no record at all.** A Daily Check-in claim sends `received_days_before` and `received_days_after`, numbers rather than an entity, so the cached row is patched from them (`events.md`, *A Daily Check-in claim's reply*).

Guard: `checks/check_capture_event_state.py` (the four spellings), `checks/check_capture_rewards.py` (the nested pay).

## The gacha schedule names unreleased units

The reply to `lobby / lobby_update` carries `event_schedules.GACHA`: every banner, past and upcoming, keyed `gacha_pickup_<combatant|supporter>_<res_id>[_<rerun>]`. Those ids are server-side definitions and do not depend on what the account owns, which makes them the only res_ids a unit's owner-scoped absence cannot hide. The rerun suffix follows the res_id, so the FIRST number is the unit.

The schedule is kept ONCE, as the GACHA group of `event_schedules`; `_banners()` is what reads it out. A second copy under its own key says the same thing twice in every snapshot, and every reader has to be told which one is current. It arrives with no roster and no inventory attached, so it must survive until a save is possible rather than being written on arrival.

`_report_unknown_units` logs any banner naming a res_id absent from `KNOWN_UNIT_IDS` — the character and partner tables, injected by `_generate_addon_script` the same way `CHAR_NAMES` is. Negative placeholder keys are excluded from that set, so a unit awaiting an id still reports.

`checks/check_capture_banners.py` builds the addon through `_generate_addon_script` rather than from the template alone, so it also catches a global the template reads and the generator stops supplying.

## The pull history is kept in a file of its own

`gacha/history` pages, `gacha/get_rate` replies and the pity records go to `snapshots/gacha_history/captured.json` through `_merge_gacha`, never into the snapshot, and the Card Skin Packs' `card_skin/history` pages and pulls beside them through `_merge_skins`. **It is the one record here a later capture cannot rebuild**: the game stops listing a pull after about half a year, so the file only ever gains. Every write goes through a checked copy that keeps the previous file as `.bak`.

The app refreshes the Stats & Gacha History tab's pull history on `GACHA_MARKER`, not `SAVE_MARKER`: a history page is no reason to reload the whole snapshot, which a `[LIVE]` line would also cost. The tab's standings sheets are the snapshot's, redrawn on every load. The file's location and name are handed to the generated addon from `gacha_history.py` rather than spelled twice. Everything else -- the wire shapes, the write, the reading -- is in `docs/gacha_history.md`.

`EVENT_MARKER` carries the Event the player stands on to the Galactic Disaster tab, and `READJUST_MARKER` a Substat Readjustment's deal to the Substat Readjustment tab, the two markers saying something a snapshot does not hold: `docs/disaster_challenges.md`, *Events*, and `docs/readjust.md`, *On the wire*.

## The Chaos runs are kept in a file of their own

A Chaos run is followed through its commands, from `disaster/enter_disaster_chaos_stage`, `zero_orb/enter_zero_stage` or `chaos/enter_embody_chaos_stage` -- a base-game Chaos from its own screen -- to `stage/clear_stage`, and is **learned, not received**. One record per run holds:

- its season and season part, from the schedules, and the Chaos by its stage id. The season falls back to the standings only where no season window holds the run: they gain a season's row only with its Great Rift, three weeks at the least after its window opens;
- the door it came in by, and whether the Delegation Module played it;
- what its entry says it is (`_chaos_setup`): the Chaos's own `chaos_id`, the difficulty a list id names, a Zero System map's codex (level, bonus, penalty and special options), every Zero System effect in force, the planet, the bosses and the floors;
- `nightmare`, whether it was in Nightmare Mode: the entry request's `is_psychosis_mode`, which the client's achievements count as Nightmare Mode clears. `opening`, the option picked at the run's opening event (the map's PRE_START spot, Kyrken's Messenger), the options offered and the rewards the pick gave. The event adds `nb_en_00658` to one of its three options, beside that option's own reward, such as +20% max HP, 100 Credits or a Rare Equipment (the client's `god_opt_select_bonus_reward`; `_chaos_opening`). That stage effect sets every enemy of the first 3 normal battles to 1 HP. `hp`, the party's current and most HP as each fight starts, off the stage's player status (`_chaos_hp`);
- `level_mode`, whether Distortion Adaptation was on: the entry request's `is_chaos_level_mode`, and its per-combatant `chaos_level_mode_custom_supporter_info`. Against the same team with it off, the entry's `stage_info.chars` gave the combatants it adapts extra Potential nodes (05-1 and 05-2) and their `skill_ev_add`, and left the others, the partners and the party's base HP as they were. And `fights`, every fight in order as `[floor, spot, mark]` (`_chaos_fight`), which places a Senectus and what came before it;
- each area's map as first sent (`maps`, by area id: the spot types counted, the `keyword_monster` spots apart, and `path` where the list held one spot a floor), and every spot entered by type (`route`). **A run the Delegation Module plays is sent its route alone**, one spot a floor, so only a run played by hand shows its whole map. A spot an effect turns into another later does not replace the first map (`_note_chaos_map`);
- its `partners`, `[res_id, limit break]` for each combatant's partner in team order, off the stage's `enter_supporters`, which the entry and the stage a run is taken up from both carry. The partners' Exploration Passives are not among the Zero System effects, so this is their only record: `chaos_estimate.run_raise` reads the Invasion raise off it. A run whose reply carried no stage has no `partners`, which reads as unknown, not as a team without;
- the game version (from `helo`);
- the fights by spot, the marked fights, each mark by the spot it was met on, and each payout taken with its floor, spot and mark;
- for a lost run, where it was lost and how many non-boss fights its map had left.

`Addon._note_chaos` says what a payout is and what marks a fight.

**A Chaos keeps its stage id whichever door it is entered by** -- a base-game Chaos from its own screen or the Zero System, a past season's from the Galactic Disaster or the Zero System. `chaos_estimate.CHAOS_NAMES` names them, and `ZERO_SPECIALS` the special options a Zero System map can carry. The entry records the variations because what they change is not on the wire: a special option can rebuild the map, a penalty can turn floors into Elite floors, and the skill trees raise encounter and break-in rates as they are levelled. `docs/chaos_runs.py` says what that does to a rate.

**Every run's effects come from several trees**, told apart by the effect id. The account's Zero System improvements (`zero_orb_s2_*`) are in every Chaos run, whichever door. A Galactic Disaster run adds its season's own tree (`zero_season_s4_*`): season 4's `ZERO_ENCOUNTER_RATEUP__COUNT_RARITY` node first appears on 09-17, taken between two runs. The wire gives that node no value, every `opt_values` slot being -1, and none of the season's encounter-rate nodes is for the Rare Species or the Aether Eater, as read in game. A past season's Chaos in the Zero System carries that season's tree and its backup (`zero_backup_s3_*`); a base-game Chaos from its own screen carries a few nodes of past trees. A Zero System map's options are restated as effects too. A Galactic Disaster run rolls a bonus and penalties of the same ids, with no choice of three. `docs/chaos_runs.py`'s `rolled` names every run's: `zero_orb_bonus_*`, `zero_orb_penalty_*` (groups such as `ELITE_ADD`, `MONSTER_STAT`, `MAX_HP_DOWN`), `zero_orb_special_opt_*` and `zero_orb_special_penalty_*`. Season 5's Effect is `STAGE_MAP_RANDOM_CHANGE`. Divine Intervention is `REWARD_UP` (`opt_2` 400), `MONSTER_STAT` (`opt_3` 20) and `ZERO_NO_SAVEDATA` whichever its type, plus its god's own first-spot encounter, `special_opt_6002` to `_6004` for `_v1_02` to `_v1_04`, and a `ZERO_EMPTY` marking it, `special_penalty_9004` to `_9006`. A penalty effect's id numbers its group's levels in order -- `MONSTER_STAT` `_001` +10%, `_002` +20%, `_004` +40% -- so `ELITE_ADD`'s `_006` to `_008` are its higher levels.

Each run goes, as it clears, to `snapshots/chaos_runs/runs.json.gz`, never into the snapshot, through the same checked copy as the pull history and with its one `.bak`. Every run is kept, each once; runs an older snapshot still carries as `chaos_runs` are folded in by the first capture to start after it. `chaos_store.py` owns the file's place and name and reads it for the Checklist's season estimate (`chaos_estimate`) and `docs/chaos_runs.py`.

### A run across captures and devices

**A run in progress is kept beside the runs' file**, as `snapshots/chaos_runs/open.json`, after every step (`_save_open_chaos`), and the file goes when the run is filed. A capture that meets a Chaos stage with no run open takes it up (`_resume_chaos`). It meets one in `world/get_stage_info`, which a run taken up again asks for first, or in `stage/enter_spot`. It takes up the run left open where the stage's `used_spot_event` begins with the one kept and the difficulty agrees, and else starts a new run marked `started_elsewhere`. **Only a Chaos door's stage is taken up**: a Sortie's carries a `chaos_info` too, naming `assault_info` where a Chaos names `disaster_info`, `zero_info` or `embody_info`.

**The map says what was played while no capture watched.** Every spot that can hold a fight, cleared or being played, that the run never entered goes in `unseen`. Every map lists a start on floor -1, never entered, and a spot on floor 0 that every run enters first, with an event; no capture has seen a fight begin on either, and neither is noted. A spot the resuming reply itself enters is watched from its start. The map's floors start again with each area, and `offsets` holds what the run's count adds to them.

**The clear restates the run's pay**: `return_info.confirm_drop_item` lists every season-currency drop, kept as `restated`, and `chaos_estimate.recovery` matches it against the payouts seen. An amount only bosses pay goes on an unseen boss, one only a mark pays on an unseen fight, and anything else is unexplained. A boss won on another device and finished on this one pays with no `spot_reward/get_drop_item`, so the restatement is the only word of it. A run with an unseen fight is partial, whatever was recovered, since a mark that pays nothing leaves no trace: `chaos_estimate.mark_rates` leaves it out, and `docs/chaos_runs.py` writes each recovered payout with a `~` and says what was recovered under `gaps`.

**A lost Nebula Distortion fight** (`disaster/enter_disaster_penalty_stage`) is no Chaos run: its `battle_end` says `BATTLE_RESULT_TYPE_STAGE_FAILED`, and its close says `FAIL` in `return_info.result` with state `finish` and `curr_floor` 0, pays nothing and carries no `disaster_boss_penalty_result`.

### The Zero System's codex

A Zero System map is a Chaos Codex. Creating one (`zero_orb/get_codex_synthesis_result`) names the Chaos (`selected_chaos_id`), the difficulty (`selected_chaos_level`, 0 for difficulty 4 up to 6 for 10), the Effect (`selected_zero_orb_special_key`, a past or current season's, null for none) and the currency spent (`selected_material_item_id`: 3000005 Chaos Orb, or Units). Chaos Orbs raise the codex's rarity and can bring Divine Intervention. The reply holds three codexes (`add_codex_entities`), and `select_codex_synthesis_result` keeps one in a slot. A cleared map is replaced by three of the same Chaos and Effect at a higher level (`zero_orb/stage_reward_codex`). A codex's level runs from 30 to 130 at most, in bands of difficulty: the game client's `zero_orb_chaos_level` table, whose top band, 76 to 130, is difficulty 10.

A codex carries what the run records under `codex`:

- `lv`: set by the difficulty, 76 to 80 at difficulty 10 and 31 to 39 at 4 on the wire, and higher with each clear; it is what monster stats scale on.
- `option.special_infos`: the Effect (`zero_orb_special_v1_05` to `_10`, seasons 1 to 6), and Divine Intervention beside it or alone, one god's each: `_v1_01` Kyrken, `_02` Diallos, `_03` Sekred, `_04` Nihilum. The wire spells two of them `circen` and `secred`, in the first spot's reward (`get_fate_god_<god>_01`) and in the Archive, which gains `archive_<god>_<n>` a clear. `zero_orb/get_list`'s `zero_orb_codex_special_entities` counts each special's clears. No codex the wire has shown carried `_01`.
- `option.bonus_infos`: one positive trait, `zero_orb_bonus_000` to `_010` seen -- more Chaos Orbs, a higher Rare Fate chance (`FATE_RATIOUP`).
- `option.penalty_infos`: one to four negative traits, `zero_orb_penalty_110` to `_135` seen. Their number goes with the deck quality a clear can keep (the Save Data Storage Limit, 110 to 170 points). Not named one by one.
- `res_id` and `coordinate`: which map and where on the Zero System's board; nothing reads them.

## The base stat readings are kept in a file of their own

A battle's entry -- `world/get_stage_info`, answered with `stage_info` -- carries its combatants under `stage_info.enter_chars` and their partners under `stage_info.enter_supporters`, at the same places in the two lists. Each combatant has its level, `potential_base_status` and a `status.info` block, the stat sheet below. `Addon._note_base_stats` files each distinct battle into `snapshots/base_stats/readings.json`, with the first and last time it was seen:

- its stage (`playing_stage_info.stage_id`) and mode (`ingame_content_config_id`);
- its Zero System effects whose group starts with one of `BASE_EFFECT_GROUPS`, the ones that can move a combatant's sheet, with their values;
- per combatant: the base, the partner's flat stats as the sheet counts them, the Potential 7 value with the inner layer it was computed from, and the partner beside them: its id, level, limit break and own flat stats;
- where the combatant's deck carries one, its `mutation`, below;
- where the game put the combatant in the party, `guest`: the server marks the player's own units `is_own` and a guest `is_custom_char`, as a story stage played as someone else's team fields them. A guest can be a unit no table holds, an unplayable one with an id of its own.

**A Mutation is an effect put on one Save Data**, one combatant's deck, with a Core of Mutation. The wire calls it a corruption: `savedata_manage/pick_corruption` rolls one, `apply_corruption` keeps it, and the deck carries `corruption_res_id`, `corruption_option_<number>`. The number is what is filed; the game client's `savedata_edit_corruption` table says what each does (`docs/client_data.md`, *Where each fact is*). The entered sheet does not carry a Mutation, so its readings are believed: an Adelheid deck read DEF 477 both before its Mutation 9 (DEF +14%) and after. `base_stats_store.mutation_gaps` watches for the same build stated with and without one on differing sheets, and `checks/check_base_stats_on_wire.py` fails on any; such a Mutation goes in `MUTATIONS_ON_THE_SHEET`, and its decks' readings are set aside. A Full-Scale Offensive's and a Great Rift's entry name their decks in `clear_record_savedata_ids`, read against the inventory's `savedata`, which each reply's whole `savedata_entity` keeps current (`Addon._note_savedata`); the Tower sends its decks whole in `savedata_list`. A Simulation stage names only a team index, and is not read.

Each distinct build goes beside the battles, under `builds`: fragments, potential nodes, partner and the whole status, for `base_stats_store.formula_gaps`. The file is written through a read-back copy that keeps a `.bak`, and read by the payload's shape rather than the command, so a battle entered another way is filed too.

**The capture files; it does not judge.** Which readings are believed is `base_stats_store.resolve`'s call. What they are for, and how to verify a combatant, is `game_data_files.md`, *Base stats in `characters.py`, against the server*.

### The stat sheet a battle's entry carries

`game_formulas.md` §1 has the formula these are the layers of.

| Field | What it is |
| ----- | ---------- |
| `BASE_S_ATK`, `_DEF`, `_HP` | the base at the combatant's level, with the mode's bonus in it |
| `S_PARTNER_BASE_*` | the partner's flat stats, as this sheet counts them |
| `S_*_INC_RATE_OUT` | the inner %: fragments, sets and potential nodes |
| `S_*_INC_ADD_OUT` | the inner flat: fragment flats and Affinity |
| `S_*_INC_RATE_IN` | the outer %: the partner's passive |
| `S_ATK`, `S_DEF`, `S_HP` | the final stats |
| `S_CRI`, `S_CRI_DMG_RATE`, `S_ADDI_ATK_DMG_RATE`, `S_DOT_ATK_DMG_RATE` | CRate, CDMG, Extra DMG%, DoT% |
| `potential_base_status` (beside the block) | the inner value of the stat or stats the combatant's Potential 7 check reads, computed outside the battle -- so without the mode's bonus, and without node 7's own %, which the sheet's `S_*_INC_RATE_OUT` does carry. Present only where node 7 is taken |

Some layers are absent where they are zero. Equipment is not among them: see below.

### Battle kinds on the wire

What each `ingame_content_config_id` is in the game, named by what its clears pay (a Simulation stage drops its own material), by `chaos_estimate.CHAOS_NAMES`, and by the modes' own ids:

| `ingame_content_config_id` | In game | What it does to the sheet |
| -------------------------- | ------- | ------------------------- |
| `content_piece` | Simulation: Memory Fragment | nothing |
| `content_ego` | Simulation: Growth Stone, one stage per Element | nothing |
| `content_growth` | Simulation: Unit, Battle Memory and Support Data (`growth_gold_*`, `growth_c_exp_*`, `growth_s_exp_*`) | nothing |
| `content_promotion_combatant` | Simulation: Manual | nothing |
| `content_promotion_supporter` | Simulation: Certificate | nothing |
| `content_boss` | Simulation Challenge | nothing |
| `content_story_simulation_abyss` | a Battle Mission on Abyss difficulty, its bonus missions too | nothing |
| `content_disaster_boss_rank` | the Great Rift | nothing |
| `content_remnants_boss_penalty` | the Full-Scale Offensive | nothing |
| `content_hyperspace` | the Basin of Hyperspace; a stage fought by two teams sends an entry per team | nothing |
| `content_story_simulation` | an event story's stage (Guardian Angel's Vacation, `story_stage/enter_story_simulation_stage`): the player's own team, and a level-50 guest | nothing |
| `content_tower` | the Spiral Tower of Screams (the Tower): five floors of `spiral_tower_01`, one wave each, an entry | nothing |
| `content_combatant_trial` | Combatant Trial | fields level-20 copies |
| `content_story_event_bartender` | the Bartender event's story | fields level-20 copies |
| `content_disaster_chaos` | the season's own Chaos | the Zero System's stat nodes (`ZERO_CHARACTER_STAT__TYPE_VALUE`) add one flat amount per stat to every base; which stat each node raises is not on the wire |
| `content_chaos_zero` | a Chaos entered through the Zero System: an earlier season's, or a base-game one | the same |
| `content_chaos_embody_chaos` | a base-game Chaos from its own screen | the same |
| `content_chaos_assault` | Sortie | its Max HP nodes multiply the base HP, not the partner's, by 1 + their sum, rounded down, and its CRate nodes add CRate. The week's buffed combatants' stat % multiplies their base and their partner's flat of that stat alike, and their CRate adds; the Potential 7 value carries it too. Which combatants and what buff is client data, named only by the entry's `rotation_schedule_id`. Memory Fragments are not worn |
| `content_none` | no battle: the world state between them, with no combatants | -- |

**An escape closes a stage like a clear**: `stage/clear_stage` with `is_emergency_exit`. A Simulation stage's reply says `GIVEUP` in `return_info.result`, where a clear says `CLEAR` and a loss `FAIL`; **a Chaos run's says `CLEAR`**, so the request's flag is what marks it. It pays no drops, and a Simulation stage hands its Aether back in an envelope. The entry's sheet is filed all the same, which is harmless: it states the combatants before any fight. A Chaos run closed this way is filed as given up (`Addon._note_chaos`).

**Equipment is not on the entered sheet.** `stage_info.enter_chars` is the sheet a combatant entered with, and it stays the same from a run's first floor to its last. `stage_info.chars` is the same sheet with Equipment in, listed under `stage_info.equipments`: `char_id` is the combatant's `id` in the entry, `slot_type` 1 a Weapon (ATK), 2 an Armor (DEF), 3 an Accessory (HP), and `star_grade` its level. Each piece adds its flat after everything else, including the outer %. A regular mode's comes from the saved deck, a Chaos run's is what the run has found, and a Sortie's counts a fifth (its Risk Modifier). A piece's own effect can add more on top.

## Payloads kept aside and written out later

The excursion board and the Great Rift standings arrive in a frame carrying no roster and no inventory, as the banner schedule does. `_save_data` returns early without `inventory_data`, so each is held on the addon and written by whatever save comes next:

| Attribute        | Wire key                        | Snapshot key                    | What it is                                            |
| ---------------- | ------------------------------- | ------------------------------- | ------------------------------------------------------ |
| `char_visits`    | `char_visits`                   | `char_visits`                   | the excursion board, one row per combatant that has been on one |
| `disaster_ranks` | `disaster_boss_rank_entities`   | `disaster_boss_rank_entities`   | Great Rift standings; the weekly score up to season 4 |
| `disaster_boss_rewards` | `disaster_boss_reward_entities` | `disaster_boss_reward_entities` | the weekly score from season 5, season -> boss -> row, the rank row reading 0. Entering sends the boss's row as `disaster_boss_reward_entity`, a run's clear under `return_info.disaster_boss_hunt_result`; both merged by slot |

Each is replaced whole rather than merged: the reply IS the board, so a row's absence is a reading. `excursions.py` reads `char_visits`; `checklist_tab.py` reads `disaster_boss_rank_entities` and `disaster_boss_reward_entities` for the Great Rift, the week's higher score winning, and colours a reached week orange until `week_total_score_reward` says its reward is claimed.

**A combatant's Favorite Presents** need no attribute of their own: the login holds every row in `characters.archive_gift_data`, and `town/give_gift` and `receive_visit_archive_reward` answer with the one combatant's row as `archive_gift`, which `_read_presents` puts in its place there. `reward_received_item_id_list` is the rewards claimed, what the Combatants list counts (`presents.py`); `item_id_list` is every present given, favorite or not.

The standings arrive whole only when the Great Rift's screen lists them (`disaster/get_list`). Every reply about one rank -- entering it, finishing a run, claiming its weekly reward -- carries that rank's row alone, as `disaster_boss_rank_entity`, singular, and it is merged into its season and slot. Without it a run's new score waits for the next time the list is opened. The row's `week_total_score_reward` reads 0 until the week's reward is claimed and the threshold after, so a 0 there is not a target.

Three more join them, for what the recurring tasks stand at. The Checklist tab reads the Activities claim off `point_entity` and lists `mission_entities`; `season_pass` is captured so a snapshot taken before anything needs it already carries the history:

| Attribute | Wire key | What it is |
| --------- | -------- | ---------- |
| `point_entity` | `point_entity` | when the Activities reward was last claimed — `{"day_id": 1347, "week_id": 147, "day_point": 20, "week_point": 0}`. Written ONLY by the claim (`guide_system` / `point_reward`), so `day_id` is the day it happened on and `day_point` the total it was paid against. See "The day index" in `wire_hunt.md`: neither is live, and a record from an earlier day carries that day's figures |
| `season_pass` | `season_pass_entity` | the Arkhianon Supply's own record: `res_id` (`season_pass_<season>`), `grade`, `exp`, `free_reward_rank`, `pay_reward_rank` |
| `missions` | `mission_entities` | per-mission state, keyed by `res_id` |

**`mission_entities` arrives in TWO shapes under one key**, which is why it is the only one of the three that is MERGED rather than replaced. The login burst sends `content_01_01_01`-style achievement rows carrying only a `score`; a pass claim sends `pass_mission_<season>_NN` rows carrying `pass_id`, `week_id`, `issued_time` and — the useful part — **`complete_time`**. A wholesale replace keeps only whichever arrived last.

A pass mission's id carries the SEASON, which increments: the seven `pass_mission_008_NN` rows a claim sent are the Arkhianon Supply's daily and weekly missions, and season 9 renumbers every one of them.

`docs/missions_id_dump.py` writes `docs/missions_id.tsv` from whichever capture last carried them, for annotating by hand. It reads the newest SNAPSHOT that holds missions and falls back to the newest WebSocket debug log, because a session that claimed nothing saves none and the addon's cache does not survive one. Its rows are keyed on the id with the season replaced by `*`, so a hand-typed name survives the season turning over.

The rest join them, all merged rather than replaced for the same reason:

| Attribute | Wire key | What it is |
| --------- | -------- | ---------- |
| `shop_products` | `shop_list`, `shop_entity` | one row per shop product; `shop_list` is all of them at login and `shop_entity` is the one just bought |
| `stage_limits` | `stage_limit_entities`; `stage_limit_entity` | per-stage run limits. `content_boss` is the Simulation Challenges. The login sends the table; each run it limits sends its own row again on the clear's reply, as `stage_limit_entity` -- singular, a list |
| `month_start` / `month_end` | `month_start`, `month_end` | when the month rolls: 18:00 UTC on the last day of it. `weekly_reset.month_bounds` derives the same pair to the second, which is what a fresh install counts down to |
| `shop_definitions` | `shop_res_data` | every product's item, count, per-period cap, `limit_type`, price and display order. **This is where a shop's MAX comes from** — a `shop_list` row carries only the tally |
| `season_passes` | `season_pass_entities` | every pass the account has played, the live one among them |
| `basin_stages` / `basin_missions` | `season_entities`, `mission_seasson_entities` | the Basin of Hyperspace's stages and its objectives. The scored tally is what the game shows as its progress. A clear sends the objectives it scored in its `mission_condition`, as `hyperspace_season_condition` with the season in `group_id`, and they are merged in |
| `event_schedules` | `event_schedules` | every content's WINDOW — when each season, event and rotation opened and when it closes. **The only thing that dates any of them**, which is what the Checklist's countdowns read. See `schedules.py` |
| `disaster_achievements` | `disaster_achievement_entities`; `achievement_entities`, `mission_condition.condition.disaster_achievement` | each Galactic Disaster season's challenge pages, `{season: {res_id: row}}`: the login's table whole, then each claim's rows and each move's, folded in. The Galactic Disaster tab reads it (`docs/disaster_challenges.md`). Seeded from the previous snapshot, as the standings are |
| `chaos_codex`, `disaster_collections` | `chaos_archive_entities`, `disaster_collection_entities` | the Chaos codex and the seasons' own collections, whole at login: what the tab's list achievements count. Seeded the same way |
| `chaos_run_finds`, `chaos_run_open` | `chaos_complete_archive`, `disaster_complete_archive`, anywhere in a reply to three levels | what the Chaos runs since the codex was last sent whole have found, saved under these keys: the finished runs' counts added up, and the open run's peak counts, added in at its close or the next run's opening. A run's archive counts that run alone. A whole codex drops the finished runs' `chaos_` items, a collection their `disaster_` ones |
| `character_data["counseling_archive"]`, the roster rows' `psychosis_*` | `counseling_archive` (the login's list; one combatant's dict), `changed_counseling_archive_array`, `psychosis_chars` | each combatant's counseling record and breakdown, inside the roster payload: the login's whole, then a Chaos run's close (the record and breakdown of each combatant it broke down) and the counseling's own replies, each record replacing its combatant's. A counseling's reply sends no roster row, so the breakdown comes off the combatant its request named (`pending_counselings`). The Epione tab reads both (`docs/epione.md`) |
| `disaster_seasons` | `disaster_entities`; `disaster_entity`, `return_info.disaster_chaos_result.disaster_chaos_entity` | one row per Galactic Disaster season, carrying that season's chaos progress and the difficulty cleared. The login sends every season's; a Chaos run sends the live one's again, on its stage clear and on the next disaster reply, and that row replaces its season's |
| `remnants` | `remnants_entities`; `entities` | the Full-Scale Offensive's stages, each with the stars taken and its best score -- a boss has a row only once fought. Entering the Offensive sends the board again under the bare `entities`, beside `rank_percent`, and a reset (`reset_remnants`) its one row; each is taken only in the Offensive's own shape, `entities` being an event claim's key too |
| `zero_orb` | `zero_orb_entity` | the Zero System Chaos Matrix. `reward_level` is how far up its track has been claimed, out of a hundred |
| `overclock` | `overclock_entities`, `result_overclock_entities` | an Overclock event's doubled Simulation runs, counted daily. The second name is the rows one run changed |
| `attendance` | `attendance_entities` | the login-streak events: days shown up against days claimed |
| `season_rewards` | `reward_entities`, `reward_doc` | how many of a season's star rewards have been TAKEN, one row per season and none until the first claim. `reward_doc` is the row a claim changed |
| `combat_trials` | `combat_trial_entities`, `entity` | one row per Combatant Trial slot, whose `complete_time` is when its reward was last claimed. `entity` is the row a claim changed |
| `assault_char_achievements` / `assault_char_titles` | `assault_char_achievement_entities`, `assault_char_title_entities` | the two per-combatant Sortie ladders, keyed by `res_id` (`assault_char_achieve_<char>_<rung>`, `assault_char_title_<char>_<rung>`). Read by `sortie_progress.py` for the Combatants tab's Sortie column |
| `episodes` | `ids` on the reply to `story_system/get_completed_episode_ids`; `result` on `story_system/complete_episode` | every story-map episode the account has cleared, saved as the list `completed_episode_ids`. The login's bare `ids` is taken only on that command's reply, and replaces the list; a clear's `result` with `is_clear` adds its `res_id`. Seeded from the previous snapshot, since a clear is never undone. A story-chapter event's progress counts it (`docs/events.md`, *Story chapters*) |
| `trial_slots` | — | **learned, not received**: which slots a trial event offers, taken from the `reward_combatant_trial` request that claims one. Seeded from the previous snapshot by `_seed_from_previous`, since nothing on the wire restates it |
| `event_defines` | every `event_*_entity` and `event_*_entities` | an event's own record, kept under the key it arrives on. **Every one of them, not a list of the ones in use**: a reader for the next event is written from what captures of the last one kept, and a table nobody kept cannot be read later, since it rides the login burst and nothing else. A singular carrying a `res_id` is one ROW of its collection and is folded into it; `EVENT_FIELDS_HANDLED` keeps out the tables with a reader of their own |
| `login_tables` | `story_event_entities`, `story_event_entity`, the two `marble_*` tables, `remnants_entity`, `chaos_assault_entity` | login tables with no reader yet whose names do not say `event_`, kept whole for the same reason and listed by name beside the sweep. A story episode's claim answers with its one row, keyed by event and story, and it is folded in. `docs/unread_stats.md` says what each holds, and which other tables would be worth adding |
| `lifetime`, `lifetime_types`, `login_total_count` | `mission_accumulate`, `achievements`, `daily_achieve`, `achievement_entity`, the `mission_condition` of any reply, `login_total_count` | the lifetime counters, the Achievements screen and the daily tasks, merged by id and saved as lists. **What a counter counts** arrives only in the `mission_condition` of whatever moved it: written onto the row as `condition_type`, kept through the login that sends the row without it, and seeded from the previous snapshot |
| `rift_tops`, `sortie_rankings` | `result_list` beside a `disaster_boss_rank_entity`; `my_rank` on a ranking's first page | ranking HISTORY: each Great Rift subdivision's top row as one sample per change, and each Sortie season's own standing, field size and top score. Numbers only -- a ranking page is twenty other players, and no name, id, profile or team is kept. Seeded from the previous snapshot, because the game keeps two Sortie seasons and a division top is read once per visit to its screen |

The town's daily block carries no date, and `town_visit_reset_time` is what dates it. The coffee flag and the day's Communication Passes say nothing about which day they belong to, so read alone, a snapshot left open past a reset reads a drunk coffee as still drunk. That field is the moment the game granted the day — lazily, at the first login after the reset — so a block stamped before the last reset is a finished day's and everything in it has come back. Where it is missing, `capture_time` stands in. This is what makes those rows right with no capture running.

**Two payloads arrive at the TOP LEVEL where the cache holds them nested.** `day_changeable_data` (the coffee flag, the excursion count) belongs under `characters.town_data`, and `new_char_visit` is one row of the `char_visits` board. Ordering a coffee or running an excursion sends each on its own, so without merging them the cache keeps whatever the login said and the Checklist reads a stale flag all session.

A Communication Pass is in none of the item counts, because spending one debits nothing: its client item, 2000006, keeps its starting balance. The count is derived from `characters.town_data.day_changeable_data.use_town_visit_count`, against an allowance the account's town research raises (`excursions.daily_passes`). `Vribbels/game_data/constants.py` holds the evidence.

**At LOGIN the pass missions arrive somewhere else entirely**, nested as `season_pass_missions[<pass id>][<mission id>]` rather than in the flat `mission_entities` list, so a reader of the flat list alone sees the `content_*` rows and none of the pass ones. Both shapes fold into one cache.

`mission_entity`, singular, is the claim. A mission's `complete_time` is set when its REWARD IS CLAIMED, not when the task is finished, and the frame that sets it sends that one row rather than the list.

A Sortie rung is complete only when `complete_time` is set. `sortie_progress.py` applies that to both ladders.

- Both ladders are sparse — nothing is sent for a rung the game has not offered — so row presence is not completion.
- An ACHIEVEMENT row is issued while its rung is still in progress. Its presence says only that the rung is live.
- A TITLE row happens to arrive only once earned, so there the two readings agree. Do not rely on it; one rule serves both.
- `score` is not a flag. It runs 1–3 on achievement rows and tracks nothing: one combatant's finished rung scores 3 and another's scores 1.
- `acquired_count` is not a flag. It reaches 3 on title rungs that count once each.
- Ladder LENGTHS are constants in `sortie_progress.py`. Unearned rungs send nothing, so the wire cannot state them, and a rung arriving past the end is the one sign the game has lengthened one.

## The item counts arrive once, and change through the reward keys and a sweep

`inventory.items` and `characters.currencies` come down in the login burst whole. Every later change to either rides on the reply to whatever caused it, in one of two shapes -- and the currencies come once more whole, as a LIST of the same records, on every lobby refresh (`lobby/lobby_update`). That list is what carries a weekly currency's top-up, which lands lazily after the reset and would otherwise be seen only when next spent; `version`, each record's write counter, keeps a late older copy from overwriting a newer one.

**These keys state what a holding NOW IS:**

- `add_result`: a gain.
- `item_result`: a use.
- `dec_result`: a spend.
- `calamity_reward`: a town calamity.
- `result`: an event mission claim, a story episode.
- `result_reward`: a finished Great Rift half's placement reward, paid at the first login after it, one down as `item_result`.
- `currencies`: what a Potential node costs. It is also the login's and the lobby's name for the whole currency table, which is no envelope, so it counts only as one.

One envelope between them:

```
{"items":    {"<res_id>": {"doc": {..., "res_id": 3120013, "amount": 146, ...}, "diff": 10}},
 "currency": {"<res_id>": {"doc": {..., "res_id": 2000002, "amount": 55, ...},  "diff": -100}}}
```

`doc` is the item's whole record in the shape the cache already holds, and **`doc.amount` is the TOTAL, not the change** — so `_apply_totals` writes it in rather than adding `diff`, and a frame arriving twice cannot double a count. Items are a list keyed by `res_id` and currencies a dict keyed by the same id as a string; an id not yet held is appended.

**A third group, `period_items`, carries what the game deletes after a while**: a Galactic Disaster season's Time-Limited cores, the Time-Limited Command Delegation Modules. Its `doc` is the `inventory.period_items` entry, whose copies each carry an `end_time` and a `count` (`period_items.py`), so what it holds is the copies' counts added up, before and after (`Addon._period_count`). A mission paying Abyssal Cores answers with `result.period_items` beside the currency it also pays; read for `items` and `currency` alone, the snapshot keeps the login's count until the next login. `ENVELOPE_GROUPS` names the three; every shape test that tells an envelope reads it.

`drop_item_result` and `chaos_free_reward_result` are the exception: a stage's rewards and a Chaos or encounter report screen's, as a LIST with one entry per drop and no record at all —

```
[{"id": 3120012, "amount": 2, "cur_drop_count": 1}, {"id": 3120012, "amount": 3, "cur_drop_count": 2}, ...]
```

so a x6 run sends six entries for the same item and the total is their sum. Nothing states what the holding becomes, which leaves `_apply_drops` adding — and **adding is what makes a repeat dangerous**, so the frame's `qid` is remembered and one already applied is skipped. An id the currencies already hold is a currency (Units drop this way); everything else is an item.

**A pull pays on its result list** (`gacha/run`'s `list`): each unit drawn carries `reward_items`, `[{res_id, count, count_result}]`, where `count_result` is the holding's total after that unit and a currency adds `total_amount` and `total_use_amount`. `_apply_pull_rewards` writes each id's last `count_result` in like a `doc.amount`, reporting the counts summed. A duplicate's conversion and the item a Prism turns a unit into arrive nowhere else. Unread, an item first held this way never reaches the cache, so spending it later restates a zero the cache already holds: neither the gain nor the use reaches the log.

**A reward's Memory Fragments are shaped nothing like a forged one's.** Forging answers with a top-level `pieces` LIST of documents. A reward answers with a `pieces` DICT keyed by the fragment's id, each value a `{diff, doc}` pair, and always a level down: under `item_result` (a Chaos week reward) or inside `return_info` (a Simulation run, doubled or not). Beside it sits `auto_disassemble_piece`, whose `pieces` are fragments broken down on the way in: they never reach the inventory and must not be added (`_reward_pieces`).

`result` is the most OVERLOADED key on the wire: a string, a bool, a stage's step record. So it counts only where it carries a rewards payload or nests one, two levels down under an envelope of its own.

Without these branches nothing on the wire moves an item count: the Materials tab reads what the account had at login, no save is triggered, and no line reaches the Capture Log. A capture that has gone stale looks exactly like one where nothing has happened. `checks/check_capture_rewards.py` drives every one of them.

**A key missing from the list is close to invisible.** The client asks for the inventory again after a run, so the counts still end up right; the only symptom is the Capture Log staying quiet about something the player watched arrive. `calamity_reward` and `chaos_free_reward_result` were both found by the wire catalogue rather than by reading anything.

**Three keys are payout-shaped and must NOT be applied.** `battle/reward_complete` answers with `drop_item`, a list in exactly the drop shape. It is the RUN's running tally rather than the battle's payout: the same entries come back after every battle and grow as spots are picked up, while the counts they name stay put. One capture sent `[Units 2000, Traces of Memory 2]` four times in fifty seconds with the Units balance unchanged throughout, then carried those entries plus the spot pickups for the rest of the run. `world/get_stage_info|drop_item` and `merchant/*|drop_item_info` carry the same accumulated list. Applied, a five-battle run pays five times over. `checks/check_capture_rewards.py` holds the line.

**A run's own clear reward is NESTED, and nothing at the top level carries it.** `stage/clear_stage` answers with `return_info`, and inside it:

| Where | Pays |
| ----- | ---- |
| `return_info.result_reward_drop_item` | what finishing the run gave — items and currency together |
| `return_info.chaos_assault_result.refund_item_result` | a Sortie's entry deposit back (Aether +10) |
| `return_info.disaster_chaos_result.item_result` | a Galactic Disaster clear's first clears, every difficulty the run's clear covers at once, beside `result_reward_drop_item` restating the run |
| `return_info.confirm_drop_item` | nothing — but it is REPORTED. The run's accumulated pickups, every one of them already paid by an envelope, so applying it doubles the run. It is also the only statement of a run as a WHOLE, where the envelopes arrive split across the frames that paid them, so `_report_run_total` writes it to the log as `Total rewards:` and changes no count. Its own line, because a Sortie's deposit refund lands in the same frame and one line holding both reads as a single receipt. Not written where it would repeat a line: every item already named by an envelope in the same reply, or exactly what the last `Received` line said -- a Simulation's drops pay the whole run before its clear restates it |

**A Simulation run is said in one line, at its clear.** Its drops (`drop_item_result`) pay the runs before the clear, which then restates them in `result_reward_drop_item` beside `result_reward_drop_overclock`, the share an Overclock doubles -- both at the same total. Read off the cache, the restatement would move it by the doubled share and print the drops' figures again, while the doubled share reached no line. So from `simulation/enter_savedata_stage` (`RUN_HOLDS_DROPS`) the drops are applied but not said, and the clear's line is what its envelopes' `diff`s add up to (`_settle_held_run`); a clear that never comes has the held line said at the next run or connection.

So `_nested_rewards` sweeps `return_info` by SHAPE rather than by name: the names are per-content, and there is no reason the next kind of run will reuse them. It takes every totals envelope it finds, bounded and stopping as soon as it has one. **Over-collecting is safe here**: an envelope states what a holding now is, so taking one twice writes the same number. The drop LISTS in the same payload would double, which is why only envelopes are swept.

**Two envelopes of one reply can each pay the same holding**, both stating its one total with a `diff` each: a Galactic Disaster clear restates the run under `result_reward_drop_item` and pays the first clears under `disaster_chaos_result.item_result`. Told by the cache one after the other, the second finds the total the first just wrote and passes for a restatement. So `_judged_together` tells each by the cache as the reply found it plus what the other envelopes moved: the restated run reports nothing, the first clears report their whole payout.

**A Sortie pays at its report screen through `return_info`** (`chaos_assault_result`, above), so a handler reading only the reply's own keys finishes every Sortie in silence. Its other payments are top-level and read with the rest: the entry, `chaos_assault/enter_assault` (Aether −10), and each area's reward, `chaos_assault/receive_area_reward`, which charges a Reason under `dec_result` and pays under `item_result`.

The log's word is picked from the SIGNS, not from the key. A Sortie's entry fee is CHARGED through `item_result`, so reading the key announces it as a receipt: `Received Aether -10`. Where every figure in a payload moved the same way that is the answer. A payload that moved both ways -- crafting, a conversion -- says both on its one line, `Received ...; spent ...` (`_say_moved`).

### A Sortie's fields nothing reads

The Sortie's standing, rankings, attempt records, score breakdowns and ladders are in `docs/unread_stats.md`, *The Sortie*, with every other stat the wire sends and nothing shows. The two per-combatant ladders are the exception — those ARE read, by `sortie_progress.py`.

**`spot_reward/assault_card_reward` is not a holding and must never be treated as one.** It is the roguelite draft a run offers between spots — `cards` is the hand offered, `result_card` the one taken, with `index` and `slot_index` saying where. Those cards exist for that run and are gone when it ends, so nothing in them survives to be counted, shown, or compared against a later capture.

## The proxy's upstream must never be a loopback address

mitmdump runs in reverse-proxy mode with the game server's IP as its upstream and its own listen port as the destination port. So a loopback upstream makes the proxy its own upstream: every request is forwarded back into it, one new client connection per hop, until the log is thousands of lines of `GET https://127.0.0.1:13701/api/` and nothing has reached either the game or the snapshot.

A redirect block left in the hosts file by a run that ended without removing it produces exactly that, because `socket.gethostbyname` then answers 127.0.0.1. `start_capture` clears the block and re-resolves whenever `resolved_to_loopback()` is true, and refuses to start if it still is. The Capture tab's prerequisite probe clears a leftover block at launch, skipping that while a capture is running (when the redirect is load-bearing). `modify_hosts_file` rewrites an existing block rather than accepting it. Only the text between `HOSTS_BLOCK_START` and `HOSTS_BLOCK_END` is ever touched.

**Start Capture stays disabled until that probe has finished and found the servers.** The probe removes redirects and refills the manager's addresses, which `start_capture` writes and reads in turn. So a capture started while it ran would lose its fresh redirect, or route its addon to 127.0.0.1. Where the servers do not resolve, the probe asks again after each of `RESOLVE_RETRY_DELAYS`, then every `RESOLVE_RETRY_EVERY` seconds until they do (`CaptureTab._resolve_with_retries`).

## A capture that ends badly

The program runs as Administrator and edits the system's hosts file, so what a capture leaves when it ends matters past the window. Guards: `checks/check_capture_ends_cleanly.py`, and `checks/check_hosts_file.py` for the hosts file.

- **The proxy dies with the program.** `start_capture` puts mitmdump in a Job Object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` (`capture/job.py`) as soon as it starts; the manager holds the handle, and Windows closes it when the process ends however it ends. Without it, a killed or crashed program left mitmdump bound to the proxy port with nobody reading its pipe, and the next capture could not start. A pip-installed `mitmdump.exe` is a launcher with a `python.exe` child; both go. `stop_capture` closes the job after stopping the proxy.
- **The hosts file is touched only where the program's own lines are** (`capture/hosts.py`; guard: `checks/check_hosts_file.py`). Its lines are known exactly: the two markers and `127.0.0.1 <host>` per game host; any line that differs at all is someone else's.
  - Adding appends the block, in the file's own line ending: nothing before it is written.
  - Removing a block that is still the file's last lines cuts the file short at its start: nothing before it is written.
  - Anything else (a line added after the block, the markers edited by hand, a partial block from a crash mid-append) is a rewrite of the file without the program's exact lines, swapped in whole through `ReplaceFileW`, which keeps the file's permissions and attributes. Removal raises, rather than returning, while any of the program's lines remain.
  - Where Windows refuses the swap (antivirus guarding the file), the file is rewritten in place: copied first to `settings/backups/hosts_before_rewrite`, with `hosts_rewrite_pending` beside it until the write is done, and the Capture Log told. A marker left there means the program stopped mid-write; the next launch's native dialog (`_offer_hosts_restore`, before the window) names both files and their line counts and puts the copy back on Yes. Without Administrator rights it says how and keeps the marker for the elevated launch. While a marker stands, its copy is never overwritten.
  - Read and written as UTF-8 with `surrogateescape` and no newline translation, so every byte round-trips. `hosts_path` and `hosts_backups` are attributes so a check can point them at scratch.
- **A Windows sign-out or shutdown stops the capture.** It never passes through `on_close`. Tk hands `WM_QUERYENDSESSION` to the `WM_SAVE_YOURSELF` protocol, where `OptimizerGUI._install_session_end` registers a dialog-free `stop_capture`, which takes the redirect out.
- **A frozen build's zstd dictionary follows the bundle.** The addon cannot reach the bundle's temporary folder, so it reads a copy beside the snapshots, refreshed whenever its bytes differ from the bundle's (`_find_dictionary_path`). A source run reads the source copy where it lies.

## Logging from the proxy reader thread

**Nothing on the reader thread calls into Tk.** tkinter hands a Tk call from another thread to the UI thread and WAITS for it, `root.after` included. A reader that scheduled its lines would sit behind every snapshot reload, reading nothing off the proxy's pipe until the UI thread was free, and the proxy stops at its next print once that pipe fills. So `capture_log_msg`, `set_capture_status` and `set_detected_region` put an off-thread call in the Capture tab's inbox, and `live_update_callback` and the gacha callback only set flags. `OptimizerGUI._poll_capture`, every `CAPTURE_POLL_MS` on the UI thread, writes the lines out, then runs the reload if one was asked for, then writes the lines that arrived during it. Keep it that way when adding log callers; `check_tabs_build` holds a hand-off to returning while the UI thread is held.

Only the save marker asks for a reload. A `[LIVE]` line is printed while its reply is handled, before the save it leads to, so a reload it asked for would read the old file; and each extra ask is a whole reload on the UI thread. The flag coalesces the rest: saves that land during a reload get one more after it.

### Timing a line, under Debug WS

A line that reaches the Capture Log late was held by the game or by the program, and Debug WS says which. The addon puts `LAG_MARKER` and three times after every line it prints while handling a reply: when that reply's request went out (by qid, from the proxy's own message timestamp), when the reply came in, and when the line was printed. `split_lag` takes it off in the reader, first thing, so every later test of the line sees the text the addon wrote. The reader adds when it read the line, and `capture_log_msg` shows the four gaps after it in dim text: `server`, `capture`, `pipe`, `UI`, in milliseconds. `UI` is taken on the UI thread, so the wait in the inbox is inside it, and an `Upgraded` line's includes the reload it waits for (below).

What none of them can see is the game holding an action before it sends the request. A late line whose four numbers are small was held there, and nothing here can shorten that. A message the server pushes unasked has no request, so it shows no `server`.

The marker exists twice, the addon's and the reader's, and `checks/check_capture_lag.py` holds them equal and drives the real addon with and without debug mode.

## A capture left running, and what a debug log costs

Two things grow with the capture, and neither bounds itself. `saved_path` is chosen once per addon instance and rewritten on every save, so without a rotation a month of capture is one `memory_fragments_*.json` — the newest state, with no history behind it. The debug log has no ceiling at all and is flushed on every frame. What each is answered with is below.

### A debug log's size, per session

The inventory, `piece_items`, is the largest payload in a debug log, and grows with it; `savedata` and `shop_res_data` follow, and in a session with play a battle's `snapshot`. The folder is never pruned and only grows.

### Compressing and rotating the debug log

The log is gzipped, one MEMBER per line. `websocket_debug_*.jsonl.gz`, still one JSON object per line — a reader opens it with `gzip.open(path, "rt", encoding="utf-8")` and changes nothing else.

A member per line rather than one stream over the file, because **a stream is readable only once its end marker is written** and an always-on capture ends by being killed. A sync-flush does not help: Python's `gzip` refuses the file outright with `EOFError`. Per line, the file is complete after every single write, and the ratio stays within a few points of a whole-file stream's, around 11x to 13x.

Dedup was measured and not taken. Two logins minutes apart differ in under 1% of their bytes, half of it the auth cookie. So the login burst, the bulk of every capture, is almost pure repetition between launches. Storing it content-addressed would beat gzip handily, at the cost of the one property that makes these files useful: that a two-line script can read them.

### Replaying a debug log

`docs/replay_log.py` drives debug logs through the addon a capture generates, on each log's own clock, into a scratch folder: what the Capture Log would have said and what the program would have saved. Seeded from the snapshot held before the log (`--seed`), a replay saves what the capture saved, under the same name. The server region is the one thing no log records, since the proxy's routing names it: `--region`, or the seeding snapshot's. A probe asking a question of its own imports it, rather than driving the addon by hand.

### Telling a relaunch from a reconnect

Four signals look like a new game and three of them are traps. **This game drops its connection often**, and a reconnect closes and reopens the websocket, redoes the handshake and re-sends the lobby. So `websocket_end` fires, `helo` arrives with its `qid: 1` and its device block, `lobby_update` comes back with `from_title: true`, and a fresh `session` token is issued. An evening with a few dropped connections is indistinguishable from an evening of relaunches by any of them.

`characters.user.last_login_tm` is the marker, because a reconnect resumes and only a login logs in. Three snapshots written across one evening of dropped connections carried it identical to the second — as they did `activated_tm` and the account payload's own `server_time` — where the launch before them differed.

| Signal | On a relaunch | On a reconnect |
| ------ | ------------- | --------------- |
| `websocket_end` | fires | **fires** |
| `helo` | sent | **sent** |
| `session` | new | **new, and again mid-session** |
| `user.last_login_tm` | moves | stays |

**So a capture rotates its snapshot on `last_login_tm` and nothing else.** The next save picks a new timestamped name and the file the last game filled is left as it was. Nothing is created until there is something to put in it, so a launch that sends nothing costs no file. The addon's CACHE is deliberately kept across the rotation: a snapshot is meant to be the whole account, and the login burst rewrites all of it anyway.

`websocket_end` still earns its keep — it drops the requests still waiting on a reply, which that connection will not answer — but it says nothing to the log and rotates nothing.

### The wire catalogue

Kept in `settings/wire_catalogue.json` — beside the settings rather than among the captures, since the snapshots folder is the one that gets emptied — and whether or not debug logging is on.

Only on a working copy. The `zRUN*.bat` launchers set `VRIBBELS_DEV`; a frozen exe has no way to, and without it the catalogue is off entirely: nothing recorded and nothing written, so a released build's capture is untouched by any of it. It is a switch rather than a setting because a setting would ship to everyone and want explaining, and what it guards is of no use to anybody who is not reading the wire.

The marker has to survive the elevation. Capture needs Administrator, so the program relaunches itself through `ShellExecuteW`'s "runas" -- which starts the new process with a FRESH environment. The elevated copy is the one that captures, and it never sees the variable. Without the flag, every session that accepts the UAC prompt runs with the catalogue off. `DEV_FLAG` rides the relaunch on the command line and `_adopt_dev_flag` reads it back, **only where the program is running from source**: a frozen build ignores the flag whoever types it, so the switch is still closed by construction rather than by trust.

One entry per `command|key` seen, with a count, first and last sighting, the type and a 200-character sample:

```json
"mission/reward_event_limit|entity": {
  "count": 1, "first": "2026-09-14T22:13:07", "last": "2026-09-14T22:13:07",
  "type": "dict", "sample": "{\"res_id\": \"event_bartender_1\", ..."}
```

The command comes from the qid the reply answers, which the addon has seen go past on the request. A reply with no qid, or one whose request predates the capture, is filed under `?`.

It is the record that makes an unread field visible. `entity` and `issued_limit_entities` were both found this way: no amount of reading the addon would have said so — a field nobody reads leaves no trace in the code. `docs/wire_catalogue.py` prints the catalogue against the keys the addon actually asks for, deriving the second half from the source so the two cannot drift.

The captures taken before it exists are foldable in: `docs/wire_catalogue_backfill.py` replays a debug log through the real addon with only the clock replaced, so each sighting is filed under the frame's own timestamp. It reports by default and writes on `--write`, and it reads the uncompressed captures only — compression and the catalogue arrived together, so a `.jsonl.gz` has been catalogued already and folding it in would count one sighting twice.

It MERGES with what is on disk: counts add, the first sighting is the earlier. It must not also start from the file — that would fold the whole history into itself on every write, and one sighting would read as three.

Qids restart at 1 with each `helo`, which is why `_forget_pending` exists: the pending-intent maps are keyed by qid, and an intent left unanswered by a game that went away would otherwise be claimed by an unrelated reply from the next one.

### Saving the snapshot

**The app reloads on `SAVE_MARKER`, `[SYNC] saved`, which goes out on every save.** The reader consumes it and never shows it.

- Do not reload on the human-readable `Saved:` line. It is left out where it would repeat the last save's. The login burst saves several times with identical counts: the first as soon as the inventory lands, the later ones carrying the shops, the schedules and the missions. The app would sit on the first save's snapshot for the whole session.
- Do not take `SAVE_MARKER` for the last line logged. It goes out between saves, so it would sit between two identical reports and stop either reading as a repeat.

Guard: `checks/check_addon_template.py` holds the reader's copy of the literal equal to the addon's.

**A login holds the reload; `LOGIN_MARKER`, `[SYNC] login`, says when one begins.** The addon prints it where `_check_for_relaunch` sees `last_login_tm` move, the capture's first login included, so never on a reconnect. A login then saves a dozen times in a few seconds: a new addon starts with only what `_seed_from_previous` carries over, saves as soon as the inventory lands, and each later save holds more of the account. The reader consumes the marker and calls `login_callback`; the main window holds a wanted reload until the saves have stopped for `LOGIN_QUIET_S` or the login has run for `LOGIN_MAX_S` (`login_hold.py`). The saves are not held: a crash mid-login loses no more than it would without the hold. Nor does the addon hold them itself, since under `docs/replay_log.py` it has no timer, and a login that never sends a table a rule waits for would never save. Guard: `checks/check_login_hold.py`.

**A save reports itself only when it would say something new** — a different file, or different counts (`_last_save`), not a different last line. A `[LIVE]` line lands after every upgrade, delete and reward, so a test against the last line puts the same numbers back on screen, and an evening of capture reads as that one sentence repeated. What is left is the file being written, the numbers moving, and — loudly — a save that FAILS. The write is wrapped for that: unwrapped, an `OSError` surfaces through the frame handler's own catch as a bare `Error:` with no mention of a snapshot, in a log whose every other line is about the game.

**The snapshot's temp-file replace can be refused.** Windows returns `[WinError 5] Access is denied` while another process holds the destination open — the app reading it, an indexer, an antivirus. `_save_data` retries; a save that still cannot land says so and leaves the previous snapshot intact.

### Folding old captures into an archive

`capture/archive.py` moves superseded captures into `archived_captures.tar.xz`, beside the loose ones. `docs/snapshots_archive.py` is the same code with a report attached, for a run by hand; `--list` says what the archive holds.

**One archive, rebuilt, never appended to.** Consecutive snapshots are near-identical and that only pays inside ONE compression stream: over a season's captures, a solid rebuild is about a thirtieth of compressing each file alone. Rebuild cost is proportional to the whole archive, which is what the water marks are for — a rebuild per file would pay the whole cost every time and lose the ratio as well.

"Old" is positional, not temporal. A file is a candidate when it is the Nth back from the newest of its own kind, so what the program reads is never in reach however long ago it was written. `KINDS` carries both marks per kind, and is the only place they are written down — snapshots and logs compact at different counts, since a log is the bigger file and nothing shipped reads an old one.

**A loose file is deleted only after its archived copy has been read back and its SHA-256 matched**, in that same pass. `_delete` refuses anything that is not directly in the folder, not named like a capture, or not verified: `_capture_addon.py` sits in that directory. A verification mismatch is never retried: either the archive is wrong or the file changed underneath, and both want a human, so the run stops with the old archive untouched. A file that will not open, or will not delete, is left loose for the next compaction instead of failing the run.

Logs go in decompressed. xz cannot shrink a `.gz`, and ungzipping on the way in recovers about 85% of a log's archived size. `gzip.open` streams straight into the tar, so nothing is written to a temporary file, and the member keeps the `.jsonl` name.

## Upgraded-line augmentation

`[LIVE] Upgraded` lines carry an internal `[pid=N]` marker so the app can find the upgraded fragment after the post-upgrade reload and append what it scores under each preset; the marker is stripped before the user sees it. A fragment with upgrades left reports a range under the label `Highest Potential`, and one with none reports a single value under `Highest GS` -- the same distinction the Memory Fragments tab's two columns make. Lines are queued (`pending_upgrade_lines`) because the fragment has to be re-read from the new snapshot first, and `_drain_pending_upgrade_lines` emits them after the reload. The fragment object is retained so a later Upgrade Log Settings toggle can re-render the line in place against a different preset selection.

Which presets reach the line is decided in `_upgrade_potentials_suffix`, through `upgrade_log_filters`. Beyond the Log Presets checklist, five mismatch filters (Capture tab, on by default, stored in `settings.json`) drop presets whose combatants cannot use the fragment's MAIN stat:

- **Element** — an element DMG% main that is not the combatant's element. Combatants whose element cannot be resolved are never filtered, matching the optimizer's off-element Slot V candidacy filter.
- **ATK/DEF** — read off the combatant's ATK/DEF Split: 0-33 rejects a DEF% main, 67-100 rejects an ATK% main, the band between accepts both. Keyed on the main stat rather than the slot, so it covers ATK% in slots IV, V and VI as well as DEF% in slot VI.
- **DPS HP% / DPS Ego** — a combatant whose Shielding & Healing weight is 45 or less counts as a damage dealer and rejects an HP% main (slots IV, V, VI) or an Ego main (slot VI). Two separate filters.
- **Slot VI ATK%** — a combatant whose Shielding & Healing weight is above the filter's own spinbox (`SLOT6_ATK_HEAL_ABOVE`) rejects an ATK% main in slot VI only. The one test that reads the slot, so the Memory Fragments tab caches its answers per main stat and slot. The threshold travels inside `filter_flags`, so both readers get it from the one call.

A preset survives if ANY of its selected combatants accepts the fragment — the line lists presets, not combatants, and one preset can be assigned to combatants of different elements, scaling or roles.

A ceiling in the Mythic colour beats what the preset's combatant wears. From `MYTHIC_FROM_LEVEL` on, `_beats_equipped` scores the fragment the combatant has in the same slot under the same preset, as the Memory Fragments tab would. It marks the preset where the new fragment's ceiling prints higher than that one's: its Potential, where it has no upgrades left. Only for a preset assigned to exactly one combatant, and never for an empty slot: a combatant with nothing on is not in use. The capture tab's `_mark_beaten` finds the number by the preset's name ENDING its entry, so `Nine` does not take the ceiling of `Nine (Line of Justice)`.
