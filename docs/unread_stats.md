<!-- audience: claude -->
# Stats the wire sends that nothing reads

What the game sends about the account's standings, lifetime counters, collections and mini-games, written down so that a reader for any of it starts from the fields rather than from a capture. The Sortie's, the Great Rift's and the Full-Scale Offensive's standings are shown, in the Stats & Gacha History tab's three standings lists, whose tables `Vribbels/stats_history.py` works out; nothing else here is shown yet.

The scope is stats a player would look up: ranks, best scores, counts, what is collected. Left out are a run's own state, battle traffic, UI settings and other players' data -- *What is left out* at the end says which commands those are and why. `python docs/wire_catalogue.py` lists every key nothing reads; this is the part of that list worth a reader.

Event progress is in `docs/events.md`, which owns everything a Checklist event row needs; this file covers the rest.

## Whether a snapshot keeps it

A reader can only work off a snapshot if the capture wrote the field into one:

| Case | Where | What a reader needs first |
| ---- | ----- | ------------------------- |
| **Kept whole under `characters`** | the `load/user` reply, which the capture stores entire | nothing -- read `raw["characters"][<key>]` |
| **Kept by name** | the tuple beside the `event_*` sweep in `capture/addon.py`, with `story_event_entities` and the Sortie and Offensive records | nothing |
| **Kept as history** | the lifetime tables, and the Great Rift, Sortie and Full-Scale Offensive ranking readings, carried from one snapshot to the next by `_seed_from_previous` | nothing; `check_capture_history` pins them |
| **Not kept** | only in the debug logs | add the key to that tuple -- a login table is kept whole by one string -- and pin it in `check_capture_event_state` |

Each entry below says which. **A key that is not kept has no history**: the first snapshot to carry it is the first reading there will ever be, so a reader that wants a trend should start keeping before it starts reading.

The history from before snapshots kept it is read out of the debug logs, once. `Vribbels/stats_history.py` runs the capture addon over every old log in `snapshots/`, archived and loose, into `settings/stats_history.json`. It keeps the ranking readings, the lifetime counters, and a sample per change of the account's own Great Rift and Sortie standings at every login, which no snapshot keeps as history at all. The file records the `VERSION` of the reading that wrote it, and a launch reads the logs again only where the file is missing, broken or of another version. So a newly kept field reaches the old logs by bumping `VERSION`. The lists join the file's readings with the loaded snapshot's (`stats_history.merged`), one taken at the same moment counting once.

**Other players are never kept, only their numbers.** A ranking page is twenty strangers with their names, profile cards and teams, and `load/user` carries a `friend_list`. What the capture takes from a ranking page is ranks, scores and times; `check_capture_history` fails if a name, id, profile or team reaches a snapshot.

## Standings

### The Sortie

**`chaos_assault_entity`** -- kept by name. Rides `event/get_list`, `chaos_assault/enter_assault`, and the run end's `chaos_assault_result`.

| Field | Is |
| ----- | -- |
| `schedule_id` | the Sortie season, `assault_1_s7` |
| `highest_clear_level` | the highest clear level ever reached |
| `schedule_highest_clear_level` | the same within this season; 0 before its first clear |
| `total_clear_count` | lifetime clears, one per finished run |

**`chaos_assault/get_ranking`** -- the Hardcore Rankings screen, sent only while it is open, one page per request: `tab` `ongoing` for the season running, `complete` for the one before, `page` 1 to `page_max`. **The game keeps those two seasons and no others.**

| Field | Is |
| ----- | -- |
| `schedule_id` | the season the page is of: `assault_1_s7` on `ongoing`, `assault_1_s6` on `complete` |
| `my_rank` | the account's own row: `rank`, `score`, `record_timestamp`, the four `char_res_ids` and `assault_char_titles` of the run that set it. On `complete`, `rank` is the FINAL placing. **Absent, key and all, on a season the account has not played** -- the page still carries `total_count` and the top row |
| `chaos_assault_rank_entity` | the same standing as a record: `rank`, `best_score`, `best_score_record`, `best_record_timestamp`, `best_clear_time_sec`, `last_rank`. On a finished season `last_rank` is the final placing and `rank` is wherever the record stood when last written -- 383 beside a final 1914 |
| `total_count` | how many accounts are ranked that season -- the denominator a percentile needs, stated outright here and nowhere on the Great Rift |
| `max_rank`, `page_max` | how far the listed board goes: 100 places in pages of 20 |
| `reset_time` | when the season's board closes, epoch seconds |
| `refresh_id` | the board's generation; pages read under one `refresh_id` are one state of it |
| `rank_list` | the page of OTHER players. Only rank 1's `score`, `clear_time_sec` and `penalty_level` are kept |

Kept as history under `chaos_assault_rankings`, one entry per season: its `reset_time`, and a reading per change of the first page -- `tab`, `total_count`, `rank`, `score`, `last_rank`, `top_score`, `top_clear_time_sec`, `top_penalty_level`, `read_at`, `refresh_id`. Carried from snapshot to snapshot, so a season the game has dropped stays in the newest snapshot.

**`best_score_record` is the score times 10**7 plus a tie-break**: `reset_time + 8189199 − record_timestamp`, so on equal scores the earlier record sorts first. It holds on every row read, across both seasons on hand.

**`chaos_assault/get_records`** -- the Sortie Logs screen; not kept; sent when it opens. One row per attempt this season, **the best one first with `is_best: true`, then every attempt newest first -- the best one again among them**. A reader that counts attempts skips the flagged row.

| Field | Is |
| ----- | -- |
| `timestamp` | when the attempt ended; also its id for `get_record_detail` |
| `score`, `is_complete` | the score and whether all areas were cleared |
| `clear_area`, `progress_floor`, `area_max_floors` | areas cleared, floors reached, and each area's floor count |
| `penalty_level`, `hardcore_flag` | the difficulty taken |
| `duration` | seconds |
| `char_res_ids`, `assault_char_titles` | the team and the titles it wore |

`chaos_assault/get_record_detail` (`timestamp`, `schedule_id`) expands one into `record_detail`: the same fields plus `penalty_ids`, `area_stage_component_ids` and `area_spot_histories` -- every spot of the run by floor, with its type and whether it was cleared.

The run's own breakdown -- `score_detail` in `return_info.chaos_assault_result` -- says where a score came from: `district_score`, `card_score`, `fate_score`, `equip_score`, `total_score`, `final_score`, `bonus_multiplier`, `bonus_ratio`, `score_counts`, with `clear_area` and `is_best_score` beside it.

#### The Sortie's screens, and what each is read from

| Screen, as the game names it | On the wire |
| ---------------------------- | ----------- |
| Hardcore Rankings | `get_ranking`, above |
| Sortie Logs | `get_records`, above; the screen lists the last ten |
| Engagement Data → Sortie Data | `assault_achievement_entities`, not kept, sent with `mission/get_list`: **claimed rungs only**, every one stamped with the date the screen shows; a rung not yet claimed has no row, and its id is a gap in the `assault_achievement_NNN` sequence. The screen's `n/50` and `n/100` are both `total_clear_count` |
| Engagement Data → Combatant Data | the two per-combatant ladders, read by `sortie_progress.py` |
| Archive | `chaos_assault_archive_entities`, not kept, from `stage/get_list`: one `collection` per category, id to count. `assault_01` is Equipment, each piece counting up to 5 -- the screen's Equipment figure is the SUM of every piece's count; `assault_02` Monsters; `assault_03` Bosses, each to 3, with a boss on the wire that the screen does not show; `assault_04` Cards; `assault_05` Fates |
| Tactical Optimization | `assault_tactical_skill_node_entities`, not kept, from `chaos_assault/check_season_reset`, and one node back from `assault_tactical_skill_level_up`: `a_skill_s1_*` the permanent tree, `a_skill_s2_*` the seasonal one, `level` per node. **An unlevelled node has no row**, so a tree's rows are its levelled nodes, not its size |
| Tactical Data | item 3000008, the amount held. What has been earned in all is not on the wire |

None of them is a reward track for clear levels: the step record `event_chaos_assault_1` belongs to the Sortie's launch event, which `docs/events.md` covers.

### The Full-Scale Offensive

**`remnants_entity`** -- kept by name, from `event/get_list`: `define_id` (the Offensive, `remnants_boss_penalty_005`), `rank`, `reward_count`. The boards themselves are `remnants_entities`, already read by the Checklist.

**`remnants_boss_penalty/enter_remnants`** answers with the same `rank` and `reward_count` fresher, plus **`rank_percent`** -- the rank as a percentage of the field -- and the board under `entities`.

**The rank moves when the account does nothing.** Two entries six days apart read rank 386 at 0.8 and rank 441 at 0.83, with every best score on the board unchanged: others overtook it. A reader shows the rank with the date it was read. **The login's rank is the one the last entry computed**, not a fresh one: a login on 2026-09-24 said 441, the entry of 09-15's, and entering a minute later said 506. Only entering the Offensive reads where it stands. **`reward_count` is the star rewards CLAIMED**: 0 with two stars won and 2 once `remnants_boss_penalty/get_star_reward` (`penalty_define_id`) took them, answering with this record under the bare `entity` and the payout under `item_result`. A new Offensive has no record, and ranks `-1`, until a boss is fought.

**A boss has no row on the board until it is fought**: Offensive 006's first login sent `remnants_entities` as `{}`. `reset_remnants` (`list_id`) clears one boss's `deployed_heroes`, freeing its three combatants for the other bosses, and answers with that row and the teams. **It zeroes the row's `star_count`** and keeps its `best_score`, while the star rewards already claimed stay claimed in `reward_count` -- so the Checklist's Offensive row counts the board's stars or the rewards claimed, whichever is more. `get_clear_records` and `get_clear_record_detail` are other players' clearing teams per boss, never kept.

**The 9-star Collection Count is how many Offensives `remnants_user_entity.star_complete_records` holds**: {Offensive: the second its ninth star was won}. It comes first in the result of the clear that wins it (`return_info.remnants_boss_penalty_result.remnants_user_entity`) and in every `event/get_list` after; an account with no 9-starred Offensive is sent no record. Kept per Offensive as `nine_stars_at` beside its rankings. The Full-Scale Offensive Stats list shows it as `3★` in each Score row with no score read; each stage's own `star_count` comes beside its `best_score`, so it never says more than the score does.

Kept as history under `remnants_rankings`, one entry per Offensive: `stages`, each stage's best score as last read, and a reading per change -- `rank`, `rank_percent`, `reward_count`, `rank_id`, `score` (the stages summed), `read_at`. **`rank_id` is the ranking tier**, from Offensive 007 on: `remnants_s07_rank_best_1_<n>`, the Great Rift's thirty-step scale (`remnants_rank@remnants_rank`), `none` until the account has a score; the list's Top% official is the share its tier reaches down to. A login's reading keeps the percentage entering the Offensive last gave where the rank has not moved since, and has none where it has. The Full-Scale Offensive Stats list gives the field as the rank over `rank_percent`, to the hundred, since the percentage comes to two decimals. Then come the stages' sum and each stage's score in the order of their ids. That the Offensive ranks on the sum is untested. The game has no ranking screen for the Offensive, so unlike the Great Rift nothing sends each tier's top score: the account's own standing is all there is.

### The Great Rift's divisions

**The account's own standing is in every snapshot already**: `disaster_boss_rank_entities`, from `disaster/get_list` at login and merged row by row from any reply about a half, per season and per half (`define_id` `disaster_s04_rank_01`, `_02`):

| Field | Is |
| ----- | -- |
| `rank`, `rank_id` | the placing, and the SUBDIVISION it falls in -- see the table below |
| `best_score`, `best_score_turn`, `best_score_record` | the best run, the turn it ended on, and the score with its tie-break |
| `week_total_score`, `week_total_score_reward`, `score_week_id` | the week's figure the Checklist reads |
| `last_rank`, `last_rank_id` | 0 and null on the half running; on a finished half a placing a little lower than `rank` in every one on hand. Which of the two the end-of-half reward is paid on is untested. The Great Rift Stats list reads `last_rank` as where the half finished, `rank` being the last one computed while the account was looking |

`rank_id` names the subdivision: `disaster_s<season>_rank_best_<half>_<N>`, N counting up from Bronze V to Master I. The account's `disaster_s04_rank_best_2_24` is Diamond II. The shares are the game's own, each the part of the field its subdivision reaches down to:

| Division | I | II | III | IV | V |
| -------- | - | -- | --- | -- | - |
| Master | 30 · 0.1% | 29 · 0.5% | 28 · 1% | 27 · 1.5% | 26 · 2% |
| Diamond | 25 · 5% | 24 · 7% | 23 · 8% | 22 · 9% | 21 · 10% |
| Platinum | 20 · 15% | 19 · 19% | 18 · 22% | 17 · 24% | 16 · 26% |
| Gold | 15 · 34% | 14 · 40% | 13 · 44% | 12 · 48% | 11 · 50% |
| Silver | 10 · 55% | 9 · 60% | 8 · 65% | 7 · 70% | 6 · 75% |
| Bronze | 5 · 80% | 4 · 85% | 3 · 90% | 2 · 95% | 1 · 100% |

The first season named them otherwise, `disaster_s01_h<half>_<n>`, on a scale of its own.

The ranking screen asks one division at a time:

| Command | Answers with |
| ------- | ------------ |
| `disaster/enter_disaster_rank` (`season_id`, `define_id`) | the page of the account's own division, and `disaster_boss_rank_entity` |
| `disaster/request_rank_list` (`rank_id`, `page`) | that division's page -- the screen asks for each division's I -- with `refresh_id`, the board's generation |
| `disaster/get_user_savedata` (`target_user_id`) | another player's deck. Never kept |
| `disaster/get_rank_result_reward` (`season_id`, `define_id`) | sent by the first login after a half ends: `result_reward`, holding the half's placement reward as `item_result` and its final row as `disaster_boss_rank_entity`, with `rank_reward` 1 and `best_record_reward` |

**A division's list is its top hundred** -- `max_rank` 100, five pages of twenty -- which is always its subdivision I. No other subdivision's top is ever sent, so the best score in the account's own subdivision is not on the wire; its division's is.

A page is twenty rows of one subdivision: `rank`, `score`, `damage_score`, `damage_score_team2`, `heal_score`, `shield_score`, `bonus_score`, `clear_time`, `list_level`, `turn_bonus`, `turn`, `rank_id` -- and who, which is not kept. **`score` is a record**: the best score times 10**8, plus `list_level` times 10**7, plus `1793239200 − clear_time` in season 4 -- so the board sorts on best score, then the higher list level, then the earlier clear. That holds on every row read, the account's own `disaster_rank_info` included; the constant is the season's own.

Kept as history under `disaster_boss_rank_tops`: per season, per half, per subdivision seen, a sample per change of its top row -- `rank`, `best_score`, `score_record`, `list_level`, `clear_time`, `turn`, `read_at`, `refresh_id`. Carried from snapshot to snapshot, so the samples are that subdivision's top over the season.

**No percentage and no field size ever arrive** -- nothing like the Sortie's `total_count`. Both follow from the division pages: a division's first rank, less one, over the share above it is the field. On 2026-09-24 Diamond started at 941 below Master's 2%, Platinum at 4704 below 10%, Gold at 12228 below 26%, Silver at 23516 below 50% and Bronze at 35273 below 75%: a field of 47,000 to 47,030 by every one of them. The account's 2474 is then 5.3% down the field, inside Diamond II's band of 5 to 7%.

**Each part's shares are its own**: the client's `disaster_rank@disaster_rank` (`remnants_rank@remnants_rank` for an Offensive) states each subdivision's `rank_standard`, the share in percent its ranking reaches down to. Seasons 2 to 4 share one scale, Master I at 0.1% and Diamond I at 5%; season 5's parts reach 0.2% and 10%. `game_client.rank_shares` reads them, `from_client.RANK_SHARES` keeps every ranking ever read, and `stats_history.share` takes them over its standard scale, `SHARES`, for Top% official and the field.

The Great Rift Stats list works the field out the same way, from the lowest subdivision read that half (`stats_history.field_size`): the higher the share above it, the smaller a rank's rounding weighs. The page Merit Ranking opens on gives the account's own division, and with it the field to about fifty; Bronze's page gives the field most exactly, and Master's the best score of all. Its last rows are each division's top, Master's first -- each division's subdivision I, since no other subdivision's top is sent. Division tops no capture holds are written in by hand in `stats_history.RIFT_RECORDED_TOPS`, each part with its source. Season 1's final Master tops come from the game's own announcements. Every division's top for seasons 2 to 4, on both servers, comes from cznmetadecks.com, which keeps each division's top hundred as the game's own rows; `python docs/rift_tops_fetch.py <season>` reads a season's off the site and prints the table's lines. A final stands over any reading. A recorded reading is dated, and the list shows it or a capture's, whichever was read later.

### The Galactic Disaster

The Great Rift standings (`disaster_boss_rank_entities`) and the seasons (`disaster_entities`) are read by the Checklist. The challenge pages (`disaster_achievement_entities`) and the seasons' collections (`disaster_collection_entities`) are the Galactic Disaster tab's (`docs/disaster_challenges.md`). The rest of `disaster/get_list` is not kept:

| Field | Holds |
| ----- | ----- |
| `board_entities` | one row per FINISHED season: the profile's Display Case -- *The Display Case*, below |
| `disaster_boss_penalty_entities` | per season, per distortion boss: `highest_clear_level`, `best_score`, and `clear_penalty`, which penalty sets each level was cleared under |
| `step1_clear_record` | the season's best Great Rift first step: `score`, `define_id`, `step1_turn`, `turn_bonus`, `heal_score` |
| `disaster_chaos_entities` | each season's Chaos stages' options. The story chapters' stars beside it are the Checklist's (`docs/events.md`) |

From client build 229 three of the fields carry **Nebula Distortion's Singularity**, the mode of one boss against three parties: `singularity_record`, `singularity_best_penalty_count` and `singularity_penalty_counts` on a boss's `disaster_boss_penalty_entities` row, null until it is played, and `clear_hard_chaos_difficulty` on a season's `disaster_entities` row, 0 until a Disaster-grade Chaos is cleared. No capture holds either played. The Singularity's rewards are Challenge Missions, which the Galactic Disaster tab already lists.

#### The Workshop

Galactic Disaster season 6's own content (`ds06_workshop`): cooking, a daily dispatch for ingredients, a ladder of Workshop levels, and story notes. **The login says nothing of the dispatch**: it comes only when the Workshop's page is opened, or a dispatch is sent. The Checklist reads the slots (`docs/events.md`, *Members so far*); nothing reads the rest.

| Field | Arrives with | Holds |
| ----- | ------------ | ----- |
| `workshop` | `workshop_assignment/get_assignment_slot_list`, `cooking/get_bookmark` | `reroll_day_id` and `free_reroll_count`: the day's free Search Agains, three a day by the client's `workshop_assignment_define` |
| `slot_list`, `slot` | `get_assignment_slot_list`, `open_assignment_slot`, `set_assignment_leader`, `start_assignment`, `receive_assignment_result` | a dispatch slot each: `slot_num`, `candidate_area_res_ids` the two sites offered, `leader_res_id`, and once sent `area_res_id` and `assignment_day_id`, the game's day (`weekly_reset.day_index`) it was sent on; 0 before. No row until the slot is first opened; the client gates slots 2 and 3 behind `ds06_mis_leader_slot_1` and `_2` |
| `workshop_progress_mission_entities`, `workshop_progress_entities` | `mission/get_list` | the Workshop levels' missions and the levels claimed, by their names; empty in every login held, from before any was done. The client's ladder is ten levels (`workshop@workshop_progress_step`) of 62 missions |
| `note_info_map` | `workshop/assign_story_note`, `workshop/view_story_note` | the story notes, each with its `view_time` |
| `recipe_record_list` | `cooking/get_recipe_record_list` | per recipe (`s6_recipe_<nn>`) `acquire_time`, `total_craft_count`, `total_sp` the Research Data its dishes made, and when the first Legendary and first Mythic dish came (`first_legend_time`, `first_unique_time`); 0 for never |

Collecting (`receive_assignment_result`) answers every dispatch at once: a `reward_list` row per slot with its site, leader, `event_res_id`, `is_great_success`, `items` and `great_items`, the `slot_list` emptied (`area_res_id` blank, `assignment_day_id` 0), and the items under `add_result`. The page offers it once the day after the dispatch has begun, at 18:00 UTC.

**A dish cooked during a Chaos run pays Research Data, item 3920050, and never the season's currency** (`cooking/craft_food_ingame`: `add_result`): 10 for a Rare or a Legendary dish, 60 for a Mythic. A run's own payouts follow the same rules as the seasons before (`chaos_estimate`), whatever was cooked, gathered or dispatched in it. `cooking/preserve_food_material` is the Preservation Box: the ingredients a finished run takes home, `materials` as `res_id` and `amount`.

**A dish cooked at the Workshop can be handed in for the season's currency, 3920049**, says the client: 10 for a Rare one, 25 Legendary, 300 Mythic (`cooking_food@cooking_food`, whose `tribute_link_item_id` is 3920049), up to 100 dishes a submission (`s6_tribute_select_max_count`), with no daily cap listed. The client's craft rates, 62.5%, 27.5% and 10%, make that about 43 a dish. Every recipe takes one Legendary ingredient, so the Legendary ingredients, from the dispatches and the Preservation Box, set how many can be made. Nothing else rewards handing one in: no achievement, Workshop mission or level counts submissions, and only the achievements for Source of Possibility obtained (`disaster_s06_124` to `_128`) would move with it. The achievements that say `Submit` are about Research Records, the story notes. `cooking/craft_food` is a dish cooked at the Workshop: it adds the dish itself, an item 6100xxx, where a dish cooked in a run becomes a card. **No submission has been captured, and `SEASON_ESTIMATE` counts none of it.**

#### The Display Case

The profile's Display Case and its medal lists draw from `board_entities`, a row per finished season -- the running one is not there. **It arrives with every login** and nothing else: opening Profile, the Display Case or a season's medal list sends no request at all, so a capture running through one login holds all of it.

| Field | The game calls it |
| ----- | ----------------- |
| `info.equip_total` | Obtained Equipment |
| `info.spark_total` | Epiphanies |
| `info.credit_total` | Total Credits |
| `info.mon_card_total` | Monster Cards |
| `info.stage_enter_count` | Chaos Operation |
| `info.stage_clear_count` | Chaos Core Ravage |
| `info.monster_kill_count` | Enemies Defeated |
| `info.rank_1`, `info.rank_2` | each Great Rift half's `best_score` and `total_score`, the same figures `disaster_boss_rank_entities` holds |
| `info.achievement_count`, `story_cleared_count`, `story_total_count` | season tallies, not yet matched to the screen |
| `info.clear_penalty_1` .. `_3` | per distortion boss, the levels cleared |
| `sticker_hash` | every medal earned, with the epoch second it was earned |
| `achievement_hash` | the season's progress counters by achievement; `_126` to `_132` are the tallies above over again |
| `shop_hash` | a count per season shop product |

The tallies are all 0 on the first season, which predates them.

**The season running has no row here.** Its Display Case reads the same tallies off `disaster_achievement_entities`: the rows `_126` to `_132` hold, as their `score`, Total Credits, Obtained Equipment, Epiphanies, Monster Cards, Chaos Operation, Chaos Core Ravage and Enemies Defeated, in that order. They were checked figure for figure against the screen in season 4. A row with a `complete_time` is a medal earned.

**The Display Case's Contribution is not on the wire.** The maintainer's account shows 1061 for season 2, 1133 for season 3 and 1100 for season 4, and none of the three is in any frame. It is not a count of medals either: season 4 has the most, 268 against 237 and 233, and the second-lowest figure. The game's own description of it says why: points accumulated per category, combined with Chaos Operation performance, **by criteria adjusted every season**. The weights live in the client, change each season, and never cross the wire -- so plain sums of the case's figures that give one season miss the others, and it cannot be worked out from a capture.

## Lifetime counters

### `mission_accumulate`

Kept, as history. Sent with `mission/get_list`, one row per counter: `res_id` `ac_collection_<n>` and a `score` that only climbs. **These are the account's lifetime statistics** -- the collection achievements count off them -- and `ac_collection_003` equals Units' `total_amount` to the unit in every reply that carried both.

**The capture writes what a counter counts onto its row**, as `condition_type`, the first time it sees the counter move, and keeps it: the login sends the rows without it, and the next capture starts from the newest snapshot's. So a snapshot's counters say what they mean as far as any capture on this install has seen them move.

**The game client states what every counter counts.** `accumulate_condition` gives each `ac_collection_<n>` its `condition_type` and the parameters that split a type several counters share: combatant or partner and rarity, a level band, a faction, the Simulation stages counted. Each achievement names the counter it counts off, with its description in the game's words (`docs/client_data.md`, *Where each fact is*). `python docs/client_tables.py --table accumulate_condition@accumulate_condition` lists them. 070 to 073, for one, are every rarity, COMMON, RARE and UNIQUE, which the achievements call Mythic. The wire names a counter's type only when it moves, in the reply's `mission_condition.condition.accumulate_condition`.

What the client cannot say, read off captures:

- 003, `GET_ITEM__ID` on Units, equals Units' `total_amount`, measured.
- 092 is new with the 2026-09-30 patch and counts from it, a x5 Simulation run as five.
- 093, also new then, counts a Chaos cleared through the Zero System as one.

`lobby/lobby_update` sends **`login_total_count`**, kept, which read the same as counter 033 on 2026-09-24.

### The Achievements screen

`achievements` -- kept, from `mission/get_list` -- is the Achievements screen in the claimable-reward row shape without `issued_time`: ids `battle_*`, `collection_*`, `ingame_*`, `outgame_*`, a `score` and a `complete_time`. Claimed one at a time by `achievement/acquire_achievement_reward`, answering under `achievement_entity`. Rows claimed over rows held is the screen's completion.

### Also in `mission/get_list`

`daily_achieve` is kept; the rest are not.

| Field | Is |
| ----- | -- |
| `daily_achieve` | seven daily tasks, re-issued each day (`issued_time` today). `version` is a lifetime tally of days the task was done: the daily-login task's climbed by one a day, 192 on 2026-05-23 to 315 on 2026-09-24 |
| `chapter_achieve` | `chapter_<nn>_<nn>`, claimable-reward rows |
| `chapter_reward_entities` | per chapter with a star ladder -- battle chapters, event chapters, the Galactic Disaster's story chapters -- `count`, the stars the last step claimed took. Kept; the Checklist reads the Galactic Disaster's and the Node Lists' story chapters' (`docs/events.md`) |
| `commander_missions` | a ladder the account claimed in its first days, claimable-reward rows |
| `savedata_mission_entities`, `mission_messenger_entities`, `mission_outgame_entities`, `story_node_missions` | per-combatant `entity_<combatant>_<n>` rows, the messenger's conditions, one-off guide tasks, and the story map's node conditions |
| `event_chaos_exploration_entities` | `exploration_level` per Chaos exploration |
| `zero_orb_achievement_entities` | the Chaos Matrix's own ladder, claimable-reward rows. `complete_time` is sent as a STRING here |

## Collections and clears

| Field | Arrives with | Kept | Holds |
| ----- | ------------ | ---- | ----- |
| `simulation_entities` | `stage/get_list` | no | `clear_count` per Simulation stage (`boss_<n>_<level>`, `ego_<colour>_<level>`, ...) -- how often each has been run |
| `chaos_entities` | `stage/get_list` | no | per Chaos: `exploration_exp`, `exploration_lv_reward` and `highest_embody_level`, none of them measured against a claim |
| `chaos_archive_entities`, `chaos_assault_archive_entities` | `stage/get_list` | no | the relics each Chaos and the Sortie have shown, with a count each, and `collection_reward` |
| `hyperspace_entities` | `hyperspace/get_list` | no | `clear_count` per Basin content. The Basin's stars and rewards are read |
| `tower_entities` | `tower/get_tower`; a clear's `return_info.tower_result.tower_entity` | no | per Tower (`spiral_tower_01`): `last_cleared_floor` and `restart_floor`. The clear's `tower_result.item_result` is what those floors paid, and is read. `tower_clear_info_entities` beside it has always been `{}` |
| `zero_orb_archive_entities`, `zero_orb_codex_entities`, `zero_orb_codex_special_entities` | `zero_orb/get_list` | no | the Chaos Matrix's archive (`complete_time` per entry), codex pieces (`lv`, `coordinate`, options) and special codex counts. `zero_orb_entity` itself is read |
| `card_archive` | `load/user` | in `characters` | every card id the account has seen |
| `archive_supporters` | `load/user` | in `characters` | the supporters recorded |
| `chaos_complete_archive`, `chaos_week_reward_reward_info` | `chaos_report_reward/get_chaos_reward_info` | no | a finished run's collection, and the week's Chaos report rewards as `[res_id, amount]` pairs |

The counseling records (`counseling_archive`, in `characters`) and a combatant's breakdown (its roster row's `psychosis_id`) are the Epione tab's (`docs/epione.md`).

## The town

`characters.town_data` (kept) carries the town's standing, as `happiness`, `population`, `politics` and `tourist`. It also carries `town_research_level_map`, research id to level, which the Checklist reads for the day's Communication Passes (`excursions.daily_passes`). Its `day_changeable_data` is read by the Checklist. `characters.town_calamity` (kept) is the live calamity: `calamity_id`, `remain_day_count`, the projects it struck. **`town_calamity/enter_calamity` answers with the four standings again, and `damaged`**, and they are not the login's: in the one capture holding both, three of the four were lower and politics unchanged. Nothing keeps that reply.

## Event mini-games

What the Checklist needs from an event is in `docs/events.md`. The mini-games' own results, beside it:

| Table | Kept | Holds |
| ----- | ---- | ----- |
| `event_arena_entities` | yes, as `event_*` | per arena event: `exp` and `reward_lv`, the reward level reached |
| `event_arena_tournament_entities`, `event_arena_sub_entities` | yes | per tournament the `round` reached and the six cards slotted; the sub-stages played |
| `event_stock_entity` | yes, folded into `event_stock_entities` by its `res_id`; sent only while the event runs | `money`, `asset_history` (one figure per event day), `highest_grade_id`, `last_lobby_day_index` |
| `holding_entities`, `market_data` | no | the stock event's holdings (`quantity`, `buy_principal`) and every company's price per day |
| `event_operation_entities` | yes | per operation stage: `clear_chaos_difficulty` and the buff options taken, each with its `point` |
| `marble_achievement_entities`, `marble_mission_entities` | yes, by name | the Disaster Marble's reward ladder (claimable-reward rows) and its missions' scores, per season |
| `story_event_entities` | yes, by name | per story event, every episode's `state` (2 once watched) and `complete_time` |
| `story_trauma_code_event_entities`, `trauma_code_event_entities` | yes, by name, from `trauma_code/get_list` | a Trauma Code's event beside the claims the Checklist reads (`docs/events.md`): the first its story nodes cleared, `{event id: {node: record with createAt}}`; the second empty in every capture so far. `story_node_mission_event_trauma_entities`, the event nodes' conditions met, is not kept |

## Combatants between logins

`character/level_up`, `ascend`, `activate_potential_node`, `receive_friendship_reward` and `receive_char_level_reward` each answer with the combatant's row as it now stands -- `exp`, `ascend`, `friendship_exp`, `friendship_reward_index`, `level_reward_index` -- under `char` (the Potential node) or `character` (the rest). The capture reads combatants from the login, so a combatant levelled mid-session reads its login state until the next login. A reader that wanted it current would merge these rows by `res_id` into `characters.characters`, the way missions are merged.

## What is left out

| Commands | Why |
| -------- | --- |
| `battle/*`, `nonbattle/*`, `encounter/*`, `spot_reward/*`, `merchant/*`, `safety_spot/*`, `stage/enter_spot`, `stage/on_enter_stage` | a run's own state -- the hand offered, the map, the monsters -- gone when the run ends. `docs/capture_pipeline.md` says which of their payouts ARE read |
| `chaos_assault/enter_assault`'s `stage_info`, `playing_stage_info`, `zero_system_effs`; `select_boss`'s `player` and `actions` | the same, for a Sortie run |
| `rank_list`, `friend_list`, `business_card` inside a ranking row | other players |
| `dev_msg`, `cheat_user` | debug output the server sends to every client |
| `user_setting`, `lobby_setting_data`, `my_album_entities`, `equipped_skins`, `live_broadcast`, `notice_page`, `tutorial*` | settings and UI |
| `teams`, `team_presets`, `savedata_teams`, `savedata_slot_entities`, `savedata_bookmark_entities` | loadouts rather than stats |
