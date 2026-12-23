<!-- audience: claude -->
# Gacha History

Read before touching `Vribbels/gacha_history.py`, `ui/tabs/gacha_history_tab.py`, or the addon's `_merge_gacha` and `_merge_skins` in `capture/addon.py`.

**The game lists about half a year of pulls and then drops them for good.** A longer history exists only if someone read it while it was still listed, so everything here is built around keeping what was read and never losing it.

## What the wire sends

Nothing arrives by itself. The records are sent only when the player opens a banner's records in game, one page per request.

| Command | Reply | What it is |
| ------- | ----- | ---------- |
| `gacha/history {"id": <banner>, "last_db_id": <cursor>}` | `gacha_history_list`, `next_page_exists` | one page of records, newest first. The cursor is the previous page's last record `id`; `0` is the first page |
| `gacha/get_rate {"gacha_id": <banner>}` | `rates`, `total_rate_info`, `pools` | the banner's base rates, its consolidated rates (pity included), and every unit it can pay, grouped by tier |
| `gacha/get_list` | `gacha_pity_entity_list` | one pity record per category. Sent at every login |
| `gacha/run {"id": <banner>, "count": n}` | `list`, `gacha_pity_entity` | the units pulled, each with `res_id`, `is_prism` and the items it paid beside itself (`reward_items`); and the one pity record the pull moved |
| `gacha/pity_target` | `gacha_pity_entity` | the one pity record the target change moved |

A record is `{"id", "user_id", "gacha_id", "count", "reward", "prism", "createAt"}`, and **`reward` and `prism` are JSON TEXT**, `"[1009,30117]"`, not lists.

**Asking for one banner's history returns its whole category.** The request for Olga's banner answers with every Combatant rate-up's records; a rerun's request answers with the reruns'.

**Neither a rates reply nor a history page says which banner it answers**, so the addon remembers each request by qid (`gacha_requests`) like its other intents, and forgets them with the rest on `helo`.

**`prism` is not a 50/50 flag.** It is set on every 4-star and 5-star out of the Prism Module Observation (`gacha_card_factor`), which pays Prism Film for them. hub-czn read it as "won the 50/50", which is why its win rate read 100% on that banner and 0% everywhere else.

**A pull made while capturing is kept off its own reply** (`pulls` in `captured.json`): its `list` names every unit in the order the record will, and its `service_server_time` is the record's `createAt` to the second. It has no `id` until the records are read; a page bringing the record replaces it, matched by second and units, and the loader matches the two the same way so neither can count twice.

A pity record carries `pity_ssr_count` (pulls since the last 5-star) and `pity_sr_count` (since the last 4-star: **a 5-star does not reset it**). It also carries `createAt` (the category's first pull ever), `updateAt` (which moves with some pulls and not others) and `version`, the record's write counter.

## The files

`snapshots/gacha_history/`, a subfolder because the snapshots folder is the one users empty, and `capture/archive.py` only ever sweeps its top level.

| File | Written by | Holds |
| ---- | ---------- | ----- |
| `captured.json` | the capture addon | the records as the wire sent them, keyed by `id`; each banner's rates and when they were seen; the pity records; when each banner's first page was last read; the pulls kept off their replies; how far back each read of the records reached (`reach`); the Card Skin Packs' records and pulls, beside them (`skin_records`, `skin_pulls`, `skin_read`), the names the client gave their skins and packs (`skin_names`, `skin_pack_names`), and the game's count of packs since the last Super Rare (`skin_pity`) |
| `imported.json` | the Import JSON button | batches read out of other files, each marked with the file it came from; the Card Skin Pack records an import brought, and their names (`skin_records`, `skin_names`, `skin_pack_names`) |

**One writer per file** is what makes an import mid-capture safe: neither process can write over what the other just wrote.

Every write goes through a checked copy, and keeps the file it replaces:

1. The merged data is written to `<name>.tmp`.
2. It is read back. It must equal what was meant, and every row the file held before must still be in it, unchanged.
3. `<name>` is renamed to `<name>.bak`. The rename replaces the older backup, which is how that one goes -- there is only ever one.
4. The copy is renamed to `<name>`.

A failure before step 3 leaves the file exactly as it was. **Readers fall back to the backup** where the file is missing or unreadable, which is the state a crash between steps 3 and 4 leaves. Starting fresh there would write a one-page history over the whole of it at the next write.

The addon cannot import the app's code, so the procedure exists twice: `gacha_history.write_verified` and the addon's `_write_gacha_store`. `checks/check_gacha_history.py` drives both, including a copy that loses a record on its way to disk.

A reply only ever ADDS. A record the game has stopped listing stays in the file, which is the point of the file.

## Categories

**Pulls are grouped by the pity counter they advance, not by banner** -- `pool_of`. The Probabilities notices put every banner in a category and say one category shares one 5-star counter, and the in-game records group the same way.

A pickup banner names its unit in its id, `gacha_pickup_combatant_30117`, and **a rerun appends a suffix**, `gacha_pickup_combatant_1052_1`. A rerun is its own category -- "Normal Combatant Rate-Up" -- with its own counter, so the suffix moves it to a pool of its own rather than being dropped.

**A Seasonal Rescue Rate-Up is the exception**: a Seasonal Combatant's return, `gacha_pickup_combatant_30075_1`, carries the suffix and counts on the Combatant Rate-Up counter -- asking for its records answered with Olga's, Arabella's and every release before. **The rates say which reruns these are**: every banner's rates list the Normal Rescues' 5-stars (`general_ssr_*` under `ssr_pool_ids`), and a Seasonal unit is in none of them. Sereniel and Peko are not, where Narja, Gaya, Nine and Alcea, all on Normal Rescue Rate-Ups, are. `load` notes the list off every rates reply it has, the shipped ones included, before it files a record (`note_general_pool`); with none read, a suffix is a rerun. The rate pools agree: a Normal rerun reuses its first run's pickup number (Narja's `pickup_c_5`) where Sereniel's took the next release's (`pickup_c_17`).

The names the tab shows are the notices' spelling, in `POOL_LABELS`. Players call the rate-ups the release or limited banners, and the reruns the rerun banners. The Normal Rescues are the permanent or normal banner. The Prism Module Observation, whose banner is Eternal Moment (the wire's `card_factor`), is the animation or card banner.

Two families are not named after their banner's id, which `PREFIX_POOLS` maps: the Special Rescue Request -- the beginner banner, `gacha_general_first_select_1` -- counts on `gacha_pity_first_select`, and the Partner Special Rescue event, `gacha_partner_reform_1`, on `gacha_pity_partner_reform`. Both guarantee a 5-star within 50 pulls, so the shared schedule below does not describe them, and neither can be opened once over: their rates are never read, and no luck figure is drawn for them.

Whether a category has a 50/50 is read from its rates, not from its name. A Combatant rate-up splits the 5-star chance between `ssr_rate_up_success_ratio` and `ssr_ratio`, where a Partner rate-up and the Prism Module put all of it on the target and a Normal Rescue has no target. Until a banner's rates have been read, `FIFTY_FIFTY_POOLS` holds the notices' answer, so an import read before any capture still counts its 50/50s.

## Rarity

**The rate lists are the only statement of a unit's rarity the game makes**, and they name a unit the week it is released: `general_ssr_c_1004`, `pickup_c_16_rateup_ssr_c_30117`, `general_r_s_20010`. `stars_of` reads them first, the `CHARACTERS` and `PARTNERS` tables second, and **returns None where neither knows** -- drawn red in the tab, a colour no rarity has, never defaulted.

The default is the thing to never reintroduce. hub-czn read an unknown unit as a 3-star, so every 5-star released after it stopped being updated counted as a 3-star and its pity ran on through them.

The Prism Module lists card items (`card_factor_ssr_5201083`), not units, and its entries never match. The rates are kept per banner in the file, so a unit keeps its tier after its banner closes. Every 3-star is a Partner.

A unit's stars index `RARITY_COLORS` directly -- 5 Mythic, 4 Legendary, 3 Rare -- which is what the tab draws its rows in.

## Pity and the 50/50

Every 5-star resets the count. The rate-up notices describe a lost 50/50 as the count running on to a guaranteed rate-up at the 140th pull, which reads like a count only a rate-up resets. Only a count reset by every 5-star reproduces the consolidated rates printed beside that text, where the other reading gives 2.78%.

The schedule is the notices': the base rate to the 57th pull, 4.5 points more on each pull from the 58th through the 69th, certain on the 70th -- `SOFT_PITY_FROM`, `SOFT_PITY_STEP`, `HARD_PITY`. It is not on the wire, so `schedule_matches` holds it to what is: a banner whose stated consolidated rate the schedule does not reproduce gets no expected pity and no luck figure. The check pins it to the two published rates, 2.14343% at a 1% base and 3.52734% at 3%.

After a lost 50/50 the next 5-star is the rate-up, whichever banner it lands on. The rate-up share the game prints, two thirds of the 5-star rate, is exactly what that guarantee gives.

A 5-star's outcome is `Won`, `Lost`, `Guaranteed`, `Rate-up` -- the featured unit after a stretch where nobody can say whether the last 50/50 was lost -- or `?` where the banner is unknown. A loss still makes the next 5-star a known guarantee even where its banner is unknown; one the history shows was NOT the rate-up is reported as the loss it is.

**The first 5-star of a history that starts mid-cycle has a pity that is only a floor**, so it is left out of the averages and the luck figure. The exception is a history that reaches back to the category's first pull, which the pity record's `createAt` dates.

## Luck

Luck starts from `luckier_than`: the chance that a player needed MORE pulls for as many 5-stars, with half of any tie counting as luckier. Exact under the schedule: the pulls behind k 5-stars are a sum of k independent cycles, built one 5-star at a time and kept per base rate for the session (`_SUM_ODDS`).

It is shown as a rank from the nearer end -- `luck_rank`, `Top 12%` or `Bottom 27%` -- so the number is always the small one and the word says which way is good. A bare `Top 93%` reads as praise and means the reverse.

**The tab reads nothing until it is first shown**, so that cost never lands on startup.

A category is **behind** when the game's counters have moved past its history: the count since the last 5-star or the last 4-star disagreeing with what the history adds up to. **Not the pity record's `updateAt`**: a captured single pull ticked the counters and the record's `version` and left it where it was. A stamp that does move past the newest record counts too, though, while it is within `GAME_KEEPS_DAYS` and later than the category's last read. **Opening a banner's Probability Info re-stamps the record with no pull made**, and every read of the records goes through that screen, so a stamp at or before the last read is the read's own. Only for a category that has been read at least once, or pulled on while capturing: a finished beginner selection may have no screen left to open, and a player who captures every pull may never open the list.

Behind is urgent once the category's records were last read more than `URGENT_AFTER_DAYS` ago: the pulls it is missing were made since that read, so the oldest may already be past halfway to `GAME_KEEPS_DAYS`. The tab draws a behind banner orange and an urgent one red, with a line for each colour at the toolbar's right end. A category that is not behind is never urgent, however long ago it was read: it has nothing left to lose.

**The counters are the only sign of a pull nobody captured.** Behind catches pulls made since the history's newest; it cannot see a hole BETWEEN two runs of kept pulls, which a 5-star inside it can leave the counters agreeing over.

A **gap** is that hole, as a read of the records leaves it (`reach_gaps`). The addon notes each read -- the pages from the first on, one unbroken run of the newest pulls -- with how far back it got and whether any page met a record or pull kept before it began. A read that met nothing kept, with kept pulls older than it reached, leaves the pulls between unread: the game listed them and nobody turned the page. A later read closes the gap once it reaches back past where the gap opens, or to the end of the list; a read that itself reached the end leaves nothing more to read, so it opens none. Nor does a gap whose newer end is older than `GAME_KEEPS_DAYS`: the game no longer lists anything in it, so no read could fill it and the warning would stand for good. A gapped banner is drawn orange, with its own line beside the behind one.

No Crystals-spent figure. hub-czn showed pulls times 160, which is wrong for the Prism Module: it spends Prism Lens.

## Across categories

The Overall Gacha Stats sheet under the Banners list is `across_pools`, into `Overall`. The tab is Stats & Gacha History: the lists under this sheet are the account's Sortie, Great Rift and Full-Scale Offensive standings, which `docs/unread_stats.md` covers. **The Prism Module Observation is kept apart**: it spends its own currency and pays a 5-star three times as often, so a figure it would dominate is given without it, and its records are its own. **So are the Card Skin Packs**, whose pulls buy no unit. The sheet's luck reads three ways side by side: the Combatant and Partner banners, those and the Prism Module, and those and the Card Skin Packs. The Prism Module's records and the packs' sit in a second column beside the Combatant and Partner banners' records, the Prism Module's from the first line and the packs' ending on the last, a Super Rare counting as a 5-star. Every section's columns keep room for three ties, their units as wide as the three longest combatant names, one each (`_reserve`), and the second column is as wide as such a record or the packs' heading and note, whichever is wider (`_right_width`), measured once. The two 50-pull categories never reach a luck figure, having no schedule to compare against.

- **Luck across categories is `luckier_than_across`**: the chance that a player who pulled the same categories and got as many 5-stars on each needed more pulls IN TOTAL. It is not an average of the categories' own figures -- a little unlucky on each adds up, and the whole can sit further out than any one of them. Categories on one base rate are one sum of cycles; different base rates are convolved, and the table of a flat chance with no guarantee, the longest, is read last off its tail.
- **The 50/50 record** counts every Combatant rate-up's wins and losses, reruns included, and ranks them with `won_fewer`: the share of players who won fewer, each 50/50 at the chance its rates give.
- **A rate-up Combatant's cost** is the pulls since the rate-up before it, a lost 50/50 included -- `_rate_up_costs`. Only where the start is known: a history starting mid-cycle does not know the first one's, and a 5-star of unknown outcome may have been the rate-up, so the one after it is unknown too. The expected average beside it is `pulls_per_five` times `2 - p`, `p` the chance of winning the 50/50: one cycle, and a second after each loss.
- **The records rest on the same pulls as the averages**: a first 5-star whose pity is only a floor is never the fastest or the slowest. **A record is every pull that ties for it**, oldest first. The tab shows as many ties as fit beside it and drops the newest. A streak is any `STREAK_PULLS` pulls in a row on one category, not only a single 10-pull, read forward from each 5-star so that no two tied streaks hold the same 5-stars.

## Importing

`parse_import` says which files it reads. hub-czn's `Export JSON` is the one that loses things:

- **Each pull's banner is gone.** Every Combatant rate-up, reruns included, became one name, and anything with `supporter` in its id became another -- which files the Normal Partner Rescue under the Partner rate-up.
- **Its `rarity`, `pity` and `is_featured` are ignored**, and worked out again: the rarity was the default above, the pity followed it, and `is_featured` is `prism` masked to what it believed were 5-stars.

A pull with no banner is dated back to one -- `dated_banner`, over `RELEASE_BANNERS` and `RERUN_BANNERS`. A release banner changes over at 02:00 UTC, on the day one closes and the next opens, and a pull gets a banner only where exactly one release of its kind was open and no rerun ran beside it. Where two releases overlapped, the pull stays unknown; where a rerun was open too, it could be the rerun's, whose pity is kept apart, and the tab says how many such pulls there are. Only imports need this: the game's own records name their banner.

**The game's own records win wherever they cover the same pulls.** An import is matched to them by record `id`, by category and second, or by second and every unit in the batch -- the last because only the units can say that two batches filed under different categories are one.

## Card Skin Packs

A Card Skin Pack is a gacha of its own, and the game erases its records like the Rescue records, so the addon keeps them in the same file (`_merge_skins`). **Every pack's pulls are one pool, `SKIN_POOL`**, the Banners list's last row (`_skin_pool`). A Super Rare stands where a 5-star does and a Rare where a 4-star does, so the row's 5★, 4★, averages and Pity read as a Rescue row's do. The pull list names a skin by the combatant it is for, and a pack's rate-up by the combatant its Super Rare is for, since a skin's own name is twice a unit's length. **A pack can offer two Super Rares**, and gives the one chosen before buying. Neither a record nor a pull's reply says which was chosen, so such a pack's rate-up is named on the pull that gave one and left empty on the rest (`pack_featured`). A duplicate says so where a 5-star says its 50/50.

**A Super Rare comes within 120 packs** since 2026-12-23 01:00 UTC (`GUARANTEE_FROM`). The chance stays 1.3% until the 120th, which is certain. The count carries from one pack to the next, resets at a Super Rare and not at a change of the chosen skin, and took in the packs bought since the last Super Rare before the guarantee began: the game went over those by the same rule afterwards, paid 120 Remnants of a Brilliant Moment for each 120 of them without a Super Rare, and carried on what was left, so `_skin_pool` starts its count again at each 120 of them.

| Command | Reply | What it is |
| ------- | ----- | ---------- |
| `card_skin/history {"last_db_id": <cursor>}` | `card_skin_gacha_history_list`, `next_page_exists` | one page of records, newest first: every pack's in one list |
| `card_skin/gacha_run {"id": <pack>, "count": n}` | `reward_list`, `add_result.card_skins`, `pity_sr_count`, `select_card_skin_id` | the skins pulled, each with its `index`, `is_new`, and for a duplicate the item it became (`dup_item_id`, `dup_item_count`); each skin's rarity; the count after the pull and the Super Rare chosen, as in `gacha_info` |
| `card_skin/gacha_info` | `card_skin_gacha_info_list` | sent at login, a row per pack on sale: `pity_sr_count`, the packs bought since the last Super Rare, and `select_card_skin_id`, the Super Rare chosen, 0 before a choice |
| `card_skin/gacha_select {"id": <pack>, "card_skin_id": <skin>}` | `res` alone | the Super Rare chosen |

A record is `{"id", "user_id", "card_skin_package_id", "count", "reward", "dup", "createAt"}`, `reward` and `dup` JSON TEXT as in a Rescue record. `dup` is 1 for a skin already owned, which the game turns into Remnant of a Shining Moment x1 for a Common, Remnant of a Brilliant Moment x2 for a Rare and x10 for a Super Rare. `captured.json` keeps the records as `skin_records`, and when the first page was last read as `skin_read`. A pull off its own reply waits as `skin_pulls` until a page lists it, matched by second and skins, as a Rescue pull is. `skin_pity` is the login's count or the last pull's, and the second it was read, written only when the count moved; the loader runs it on through the pulls after that second (`_counted_on`), and a count the records do not add up to turns the row orange as a Rescue's does (`_judge_freshness`). A pull costs one Lumina Lens a skin. The game lists the records under Shop > Lumina Theater > Probability Info > Pack Purchase History, which the sheet says beside the packs' heading (`SKINS_NOTE`).

**Each skin's and pack's name is kept beside the records**, as the client gave it when the addon first kept a record or pull holding it: `skin_names` {skin id: name} and `skin_pack_names` {pack: name}, the first name standing. Two skins for one combatant can then still be told apart once a client renames or drops one. The addon has the names off the client's tables, or the shipped copy, when it is generated (`SKIN_NAMES`, `SKIN_PACK_NAMES`, from `game_client.known_card_skins`). The tab shows the combatants' names, as above.

**Export JSON writes the packs too**, under `card_skins`: the records and both name tables. Import JSON reads them back into `imported.json` out of an export, an `imported.json` or another install's `captured.json`, its pulls kept off their replies among them (`parse_skin_import`). A record already there by second and skins is not added again, and a name is added only where none is kept. The loader takes an imported record only where the capture holds none with its `id` or its second and skins (`_skin_records`).

**The rates are the client's.** `card_skin_package` gives each pack its common and special pools' shares out of 10,000, 8570 and 1430. `card_skin_pool` gives each skin's weight in its pool: the pack's own Super Rares and Rares share 1.3% and 13% of the pulls, its Commons the rest evenly, the Probabilities notice's figures. `gacha_card_skin_list` links each pack to its guarantee in `gacha_card_skin_pity` (`sr_pity_max_time`). `card_skin` gives each skin's rarity, pack, the combatant it is for and its duplicate conversion (`game_client.card_skins`).

**Their luck is a flat chance's, each cycle under the rules it ended under** (`_skin_pool`). Without the guarantee, the pulls behind k Super Rares follow the negative binomial (`_flat_odds`); with it, a cycle's odds are the flat chance's up to the 119th pull and all the rest on the 120th (`guarded_odds`). The two are convolved, as different Rescue rates are. A cycle longer than the guarantee allows is judged without it. The expected average is each cycle's own, averaged. Each pull has the same chance whatever came before it, so the pulls from the first record to the first Super Rare count like any after it, and no first cycle is cut short. Like a Rescue row's, it counts the pulls up to the last Super Rare; those since it show as Pity now. Packs that disagree on the chance leave the luck and the expected averages unsaid.

## Not yet confirmed

- A rerun category's pity record on the wire. Its name is the client's (`PITY_NAMES`); no capture has carried one, so a rerun shows no game counter yet.
