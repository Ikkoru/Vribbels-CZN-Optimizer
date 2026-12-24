<!-- audience: human -->
# Changelog

All notable changes to Vribbels CZN Optimizer (Ikkoru) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

This fork was branched from [Vorbroker/Vribbels-CZN-Optimizer](https://github.com/Vorbroker/Vribbels-CZN-Optimizer) at v1.7.0 (2026-02-07) and restarts versioning from v1.0.0. For the pre-fork history, see the upstream repository's CHANGELOG.

## [2.7.1] - unreleased

### Added

- Combatants tab (new UI): a 🎁 column, the Favorite Present rewards collected out of 4. It moves as you claim them while capturing.

### Changed

- Checklist: the season estimate uses the first season 6 Chaos runs captured.
- Chizuru's Gear Score preset assumes 4 pieces of Orb of Inhibition: Critical Chance counts for a little more, and Critical Damage for less.

### Fixed

- Checklist: an event shows its count before you start on it. Sortie: Beyond the Singularity counts its 12 clears.
- Combatants tab (new UI): Snowflake of OFM's description was cut off on its Memory Fragments.

## [2.7.1-beta] - Season 6, New UI (Beta)

A beta: the new UI is unfinished, and the changes for the 2026.12.23 patch aren't fully tested. A finished and fully tested version comes later.

### Added

- **New UI (beta)**, built on Qt, with every tab. This release's only exe is `Vribbels_CZN_Optimizer_Ikkoru_Qt.exe`. Put it beside your old exe and it uses the same `settings/` and `snapshots/` folders. Only one of the two can be open at a time.
- **Galactic Disaster season 6**, over its four parts: the Galactic Disaster tab's challenge pages, and the Checklist's Weekly and Season rows, Supply Store and season estimate.
- **Ethea and Tonya**. Ethea has a Gear Score preset and Optimizer settings. Her Potential 7 and Tonya's Critical Chance count in the Optimizer.
- **Dahlia and Edelyn**. Dahlia has a Gear Score preset and Optimizer settings. Her Potential 7 counts in her stats and score, and Edelyn's Critical Chance and Thorough Protection's Critical Damage in the Optimizer.
- Optimizer and Memory Fragments tab: the Research and Proof and Night Sky Lotus sets, and Orb of Inhibition's new Critical Damage.
- Checklist: Dispatch for Ingredients in Events, the Workshop's dispatches sent today out of the slots you have open.
  - Orange once all are sent, since they come back the next day.
  - Open the Workshop's dispatch page while capturing to fill it.
- Checklist: Joint Operation: Core Break in Weekly, the week's Operation Points against the top reward tier.
- Epione tab:
  - Ethea's counseling. The game always offers her the same two openers, so the tab shows which to pick without a click.
  - `Stress left`: the stress a Combatant can still take before a breakdown. `Apx. runs`: about how many successful Chaos runs that is at its average. Both move at the end of each Chaos run while capturing.
- Materials tab: Shortwave Capture Anchor. It isn't counted in Gacha Pulls, which is for Combatant Rescues.

### Changed

- Partner Ego and passive texts follow the 2026.12.02 and 2026.12.23 patches.
- Memory Fragments tab: a Units shortfall reads in x6 runs of Growth - Unit - Difficulty 10.
- Checklist:
  - The Integrated Supply Exchange's weekly shop is named Operation Records, as in the game.
  - Special Tactical Training counts its 36 runs over the whole event where the event has no daily limit.
- Stats & Gacha History tab:
  - Card Skin Packs' Luck and Expected avg count the Super Rare the game guarantees within 120 packs. Super Rares from before the 2026.12.23 patch are judged without it.
  - The Card Skin Packs row turns orange when the game counts packs that aren't in the history yet.
  - The Prism Module's row is named Prism Module Observation, as in the game.

### Fixed

- Galactic Disaster tab:
  - Unidentified Areas that share a name are told apart. An option that belongs to one of them has its number (`Unwavering Faith 1`, `Unwavering Faith 2`), and is grey while you stand on the other.
  - An achievement for a background object (`Check [Faustina's Diary]`) lights only on the Area that has the object, and shows the option leading to it.
- Checklist:
  - Events shows story chapters' star rows again.
  - Sortie: Beyond the Singularity's row counts only its own rewards.
  - A new Basin of Hyperspace season reads 0/26 until you play it.
- Stats & Gacha History tab:
  - An imported history's pulls count their 50/50s from Rossweisse's banner on.
  - A Combatant or Partner Rerun Rescue shows the game's own pity count.
  - Great Rift Stats: season 5's `Top% official` and `Out of` are right.
- Epione tab: counseling options show again, missing since the 2026.12.02 patch.
- Combatants tab: Tiana's Ego text shows its counts, not `None`.
- Setup & Settings tab: mitmproxy no longer reads as not working while the PC is busy.

## [2.7.0] - Galactic Disaster, Two Beta Tabs

### Added

- **Galactic Disaster tab**, after the Checklist: what is left on the season's Challenge Mission pages. A column per page (Mission Records, Chaos Investigation, Battle Report and Annihilation Reward), with the requirements still to meet under it and a done/total count beside its name. It fills in from a capture of a login.
  - Achievements for completing others count, and are not listed. Annihilation Reward lists its named achievements only.
  - An achievement for collecting a list (Season Cards, Seasonal Equipment, Unidentified Areas, Memory Cards, Monster Exploration) names what is left to find in its tooltip.
  - Locked achievements are counted by when they open: `6 Part 2 achievements`, or `1 achievement (in 2d)` for one opening during a part.
  - Equipment names are red, Combatant names purple, and the game's own option text for an achievement follows it in green.
  - While capturing, achievements you can do on the Event you are standing on turn orange.
  - A page with a reward waiting has its count in orange. A page with nothing left moves to a column at the right, green, its count blinking orange while a reward waits.
- **Substat Readjustment tab (beta)**, after Memory Fragments: which fully upgraded Legendary Memory Fragments a Shuffling Quartz does most for.
  - Each MF's expected gain, chance of a gain and best case, for a Reroll (1 Quartz) and for excluding its best substat (2 Quartz). Use names the option that does more per Quartz, and the list is sorted by it. Avg is the average score after a Reroll.
  - Score: Gear Score under the combatant's assigned preset, or Build Score: the rise past the combatant's Top build, the Optimizer's best under their Optimizer tab settings. Build Score leaves out an MF no build can wear, and one whose Gear Score at its very best can't reach the top third of its slot.
  - For: one combatant, or several with a weight each. With several, an MF ranks by what it does for all of them at once, so one that helps one combatant and hurts another as much ranks low. Set weight gives a weight to every combatant picked in the Weights list (Shift and Ctrl pick several).
  - Slots, Sets and MFs (all, worn by them, unequipped) narrow the list.
  - The Shuffling Quartz count: red at 0, orange at 1, yellow at 2, green above.
  - Details, under the list: what the picked MF's readjustment does for every combatant, the most hurt first.
  - Before / After, beside Details: while capturing, a readjustment the game deals is read for every combatant's best build, with a verdict on which to keep.
  - Worked out in the background from the moment a capture loads, at the lowest priority so the game isn't slowed, and kept between launches. Full speed uses every core but one until it's done. How far it has got shows under the counts.
  - Hovering a column heading says what the column is.
- **Epione tab (beta)**, after Stats & Gacha History: each combatant's Therapy Counseling at the Epione Centre.
  - Every combatant you hold, named in its Element's colour, with the dialogue options picked against all 36. The count is red while broken down and awaiting counseling (selected for you when a capture sees it happen), orange with Crystals waiting in the Counseling Records, green at 36/36.
  - The selected combatant's three scenarios, each opener with its two follow-ups and the cure % each pair gives, coloured by the Affinity it pays: green 90%+, yellow 80s, red 70s, grey below. Picked options are dimmed.
  - Click the two openers the game offers, one each side: each says how many counselings offering nothing new are still to come if picked, and the fewer is green, with the follow-up to take.
- **Tab colours**: a bar across the top of each tab in its group's colour. Blue for Optimizer, Memory Fragments, Substat Readjustment, Gear Score and Combatants; green for Materials, Checklist and Galactic Disaster; purple for Capture and Setup & Settings; yellow for Stats & Gacha History and Epione.
- **Checklist tab:**
  - Each Galactic Disaster story chapter's stars are an Event, from the day the chapter opens to the season's end: the stars earned out of 30, red until every star reward is claimed. A Node List event's story chapters with star rewards get the same row, until the event ends.
  - Activity (Weeklies), the week's Activity points out of 1000: green once the week's reward is claimed, blinking orange with 1000 reached and the reward unclaimed.
  - The Integrated Supply Exchange's Mission Records shop under Monthly, with its two monthly Cores.
  - Hovering a Core in Expiring Items says what it does.
- Memory Fragments tab: two rows under Main Stats. The first is the Units needed to level every fragment to 3 and use up your Core of Memory. The second is what you hold against that: spare in green, or short in red with the x6 runs of Growth - Unit - Difficulty 6 it comes to.
- Stats & Gacha History tab: the Full-Scale Offensive list's Top% official, the share your ranking tier reaches down to, as the Great Rift's. From Offensive 7 on.
- `zRUN Chaos Runs Spreadsheet.cmd` makes your Chaos runs table and spreadsheet with a double-click: it checks for Python and openpyxl, says how to get either, and asks for your program's folder. See [Tracking Chaos runs](README.md#tracking-chaos-runs).
- Errors are kept in settings/error_log.txt, for attaching to a bug report.

### Changed

- Optimizer: runs about 1.7× faster.
- Memory Fragments tab: Highest Potential names the preset behind Highest GS too. A maxed MF shows `- [preset]`, and an unmaxed one adds `, GS [preset]` where it differs from the Highest Potential preset.
- **Stats & Gacha History tab:**
  - The Prism Module's and the Card Skin Packs' records are a second column beside the Combatant & Partner banners', leaving the standings more room. A record in the first column shows up to three ties.
  - The Pulls list's columns sit closer, and the other lists take the width saved.
  - The Full-Scale Offensive and Sortie lists sit at the window's foot and show as many seasons as each other. Past the Banners list's width they stretch across the window.
- Setup & Settings: Share Game Data no longer collects banner rates or Combatant Trial slots. The program reads both from the game.
- Capture: a failure while you are on another tab blinks the Capture tab's bar red, in place of a red dot beside its name.
- About: Support Development is two links: a Support me on Ko-fi badge, and Donate through GitHub, to GitHub Sponsors.
- Lists: the header row reaches the list's sides.
- A darker highlight for selected rows and text, offered Epione cards, and hovered headings and scrollbars.
- The download is about 17 MB smaller.

### Fixed

- **Checklist tab:**
  - A Trauma Code's Synchronization and its sticker count when claimed while capturing, not at the next login.
  - Seasonal Accumulated Score counts up to 600000, reads season 5's score, and is orange at 600000 until the week's rewards are claimed.
  - The Zeronium Shop and Blackhorn Trade read their stock again, under their new Integrated Supply Exchange menu.
  - An Event inside another Event's screen has its own name and rewards: Rules of Good Order reads its 17, and Nightmare Dream Park no longer counts them among its own.
  - No more redrawing in stages while the game logs in.
- **Capture:**
  - The proxy stops when the program is closed abruptly.
  - Signing out or shutting down Windows during a capture leaves the game able to connect.
  - The hosts file's redirect is removed even where its marker lines were edited by hand, and is never reported removed while any of it is left.
  - The hosts file is changed by adding and removing the capture's own lines only, never rewritten where that can be avoided. If a rewrite is ever interrupted, the next launch says so and offers to put back the copy taken just before.
- Capture Log: a kept Substat Readjustment reads "Readjusted <MF>: kept After", not "Unequipped".
- Combatants tab and Optimizer: a partner's stats are exact at every level, not only at 60.
- Optimizer: with a Shielding/Healing weight between 1 and 99, the results are the true best 100.
- The Chaos estimate counts season 5's Environment Variables by part again: 13 in part 1, 19 in part 2.

## [2.6.3] - Senectus Tracking, Distortion Adaptation

### Added

- Chaos runs record every fight in order, and Distortion Adaptation: whether it was on, and which partners it assigned. `docs/chaos_runs.py` writes them:
  - `senectus`, the floor a Senectus broke in on, and `fights_before`, the fights before it;
  - `distortion`, `on` or `off`, and `DA` after an assigned partner in `partners`.

### Changed

- Checklist:
  - Events done for the day (orange) sort above the finished ones and the ones you ticked `Finished?`.
  - The season 5 estimate expects more Rare Species a Chaos run, measured over more runs.

### Fixed

- Checklist: a Trauma Code's rewards claimed with the Claim All button count straight away, not at the next login.

## [2.6.2] - Expiring Items, Chaos Run Tracking

### Added

- Checklist:
  - Expiring Items, under the columns: every time-limited item you hold, soonest first, with how many and the time left on the soonest. A line blinks orange inside a week and red inside two days. Command Delegation Modules stay in the Weekly column's rows.
  - Three more events count their rewards:
    - Free Rescues for logging in: the pulls taken against all the event gives. Red while pulls are waiting, orange once today's are taken.
    - A Trauma Code's event: its rewards and sticker. Orange while what is left waits on a battle that opens on a later day.
    - The Nightmare Carnival's gifts on its first page.
  - The Nightmare Carnival's Exchange moves to the top of the Events when two days pass without a tier claimed.
  - The season estimate counts Danger Intuition, Sig's and Peko's Exploration Passive, which makes a Senectus Invasion likelier. It uses the partners of your newest run of the season's Chaos.
- Chaos runs record the partners you took and their limit breaks, Nightmare Mode, the opening pick, the party's HP at each fight's start, and the map.
  - Running from source, `docs/chaos_runs.py` turns your runs into a table and a report, and `docs/chaos_runs_xlsx.py` into a spreadsheet. See [Tracking Chaos runs](README.md#tracking-chaos-runs).
- The program checks for a new release when it starts, and says when one is out: open the releases page, ignore it this time, or ignore it until you update.

### Changed

- Checklist:
  - A Trauma Code's battle openings (`schedule_trc_…_e_1` and on) are part of its event, not events of their own.
  - The season 5 estimate expects fewer Rare Species a Chaos run, measured over more runs.

### Fixed

- Checklist and Materials:
  - Time-limited items gained while capturing count straight away, not at the next login.
  - The Delegation Module counts include the 7-day and 21-day modules, not only the 14-day one.

## [2.6.0] - Rossweisse, Card Skin Packs, Season 5

### Added

- Stats & Gacha History: Card Skin Pack pulls are kept beside the Rescue records, so they outlast the half year the game lists them for. To keep the ones already made, open Shop > Lumina Theater > Probability Info > Pack Purchase History while capturing, and go to its last page.
  - A Card Skin Packs row under the banners: your pulls, Super Rares under 5★ and Rares under 4★, the pulls since your last Super Rare, and your luck against the packs' flat 1.3% and 13%. Its pulls list each skin by the combatant it is for, and say which were duplicates.
  - Overall Gacha Stats: the luck with the Card Skin Packs counted, beside the luck with the Prism Module. The packs' fastest and slowest Super Rare and best streak sit beside the Prism Module's.
  - Each skin's and pack's name is kept as the game gave it. Export JSON carries the packs' pulls, and Import JSON reads them back.
- Checklist:
  - A story event with nothing to claim, such as Escape from Judgment, shows its Progress as the game does, in percent of its episodes cleared.
  - The Nightmare Carnival's countdown and Exchange show their rewards claimed. The Exchange is red while you hold the tokens for a tier still unclaimed.
  - An event the program cannot read has a `Finished?` box.
  - A shop product priced in another currency than its shop's shows its price beside its count, in the shop's colour: the Prism Module shop's Lumina Lens, at 3 Prism Lens.
- Combatants: a partner's Exploration Passives, the ones it brings to Chaos and Sortie runs, list under its Ego card, at its limit break.
- Rossweisse, Sig, Blanche and Capri show even where the game client cannot be read.
  - Rossweisse's Potential 7 is scored, and the Fill button fills its ATK.
  - Rossweisse has a default Gear Score preset and Optimizer settings.
  - When you lack Rossweisse or she wears no partner, she is optimized with Sig, her release partner.
- Optimizer: the Veiled Radiance and Snowflake of OFM sets count, by the Effect % you give them in Set Configuration. Snowflake of OFM counts both its Powder Snow damage and its Critical Damage.
- A partner released after the program shows its Ego card's text, from the game client.

### Changed

- Combatants and partners take their names, classes, stats and plain passive bonuses from the game client, so a patch that rebalances one needs no program update. One released after the program shows with the game's figures.
- Checklist:
  - Every row's maximum comes from the game client, so a patch that raises a cap, a pass's level or an Overclock's runs needs no program update. The Galactic Disaster Shop's pages open on the game's own dates.
  - The Seasonal Shop is the Galactic Disaster Shop, the game's name for it.
  - The Galactic Disaster Shop's whole-season estimate covers season 5, at one Chaos run a day by default:
    - It counts both parts' Great Rift records, the story's rewards, and the weekly Chaos progress at what its score tiers pay, 5,000 a week.
    - Celestial Bulwark's runs count at what its bosses and Rare Species pay, with each part's Memory Resonance Amplification nodes from the game client. Your own runs count at the nodes each was made with.
    - A season the program has no figures for uses your own Rare Species and Aether Eater rates once you have 30 whole runs of it.
  - Excursions count down from your own daily Communication Passes: 3, plus one for each of the two town research nodes that add one.
  - Until the Great Rift opens with the season's second part, the Seasonal Accumulated Score shows the days left until then, uncoloured.
- Combatants:
  - The Partner card's name, stars, class, level, Ego and stats share its first line, the level out of the top a partner reaches. The passive, the Ego skill and the Exploration Passives are labelled.
  - The list's Level columns read `LVL`, and the Equipped Memory Fragments cells are wider.
- Optimizer:
  - `Max Flex Slots` defaults to 4.
  - Order Mode shows the selected combatant's name bold, in its element's colour.
- Stats & Gacha History: Overall Gacha Stats' sections read Combatant & Partner banners, +Prism Module and +Card Skins.
- Stats & Gacha History: a Seasonal rerun's pulls count with the release banners' even before the program has read any banner's rates.
- Item, Chaos and Zero System names come from the game client first, so an id a patch gives to another item shows the new item's name. A Memory Fragment set keeps the program's own name, such as Snowflake of OFM.
- When a patch leaves the game client unreadable, names and figures come from the last time it was read.
- Memory Fragments: Potential's average and middle 80% weigh each new substat by how often the game draws it.
- Substat roll ranges come from the game client. When a patch changes a substat's highest roll, presets you never edited are re-worked to match at launch.
- Settings you never changed take each release's new defaults at launch, without Restore Defaults: Gear Score presets, Combatant presets, Combatant settings and the settings file. Ones you changed keep yours.
  - A launch that changes any backs your files up first, then says what it changed, with Undo.
  - Setup & Settings: `Update unchanged settings to new defaults automatically` turns it off.

### Fixed

- Partners below level 30 show their right level, and the stats that go with it. Combatants' levels read up to 62.
- Tiphera's fifth Potential node raises DEF% and her sixth Crit Rate, not the other way round.
- Eishlen's and Itsuku's Ego card text match the game's.
- Items show the name the game shows: every season's Memory of Light, the Memory Fragment set packages and several other packages, and two stickers that showed each other's.
- Combatants: a combatant wearing no Memory Fragments shows its stats on the Character card, not dashes.
- A Memory Fragment set released after the program is listed in the Memory Fragments tab's Sets filter, and its fragments show while any set is unticked. The Character card shows it by name, not as Flex.
- Capture: a Chaos run carried across captures, or played partly on another device, is recorded as one run instead of not at all.
- Capture Log: a Galactic Disaster clear that earns first-clear rewards shows all of them, and the run's own pay once.
- Checklist:
  - The Nightmare Carnival's events and this season's Virtual Tactical Simulations show their names, not their ids.
  - On the first launch after a patch, the shops name the items the patch added.
  - A Virtual Tactical Simulation counts its own trials: the ★4 and ★5 ones run apart read 2/2 and 1/1, not out of 3.
  - The Prism Module shop's total shows again with the Lumina Lens on sale.
  - Galactic Disaster Shop: the pages not open yet are dated, so a row with everything on sale bought reads orange, not red.

## [2.5.1] - Capture Fixes

### Fixed

- Capture:
  - `Start Capture` unlocks once the prerequisite checks pass. A capture started earlier could record nothing.
  - `Could not resolve game servers` retries until the servers answer, without a restart.

## [2.5.0] - Game Client Data

### Changed

- Checklist:
  - Events show their names from the game client. A name too long for the tab is cut short, with the full name in its tooltip.
  - Events count against their reward totals from the game client, final reward included, and go green once every reward is claimed. Rewards outside an event's missions, such as a summer event's puzzles, are not counted.
  - An event newer than the program, when the game client can't be read, takes its total from earlier instalments of the same event, and reads orange once that is all claimed.
  - `Activity (Dailies)` counts the day's points from its tasks: `100/100` blinks orange until the day's reward is claimed, and turns green once it is.
  - `Delegation Module` rows show their window (`24h!`, `3d!`) in a column of its own between the label and the count. The 7-day row is orange, green with none expiring, blinks red when a module has 1-2 days left, and blinks orange when one has 2-3 days left.
  - Countdowns read `9d left`.
  - The Other column lines up its readings and deadlines in three groups: the rows above the Sortie shop, the Sortie shop, and the Events. The Events' deadlines sit just past the widest reading shown.
  - Shop headings break after `Shop -`, the shop's own name on a second line.
- Combatants:
  - The `Excursion` column counts against each combatant's own number of Excursion types, from the game client.
  - Node 7's and Node 5.1's descriptions on the Character card show the game's full text as a tooltip.
- A Memory Fragment set the program has no description of its own for shows the game's, and one the program doesn't know at all takes its name from the game client.
- Capture Log and Checklist: items show the names the game client gives them.
- Memory Fragments: the `Level:` filter's open list jumps to what you type, as the other dropdowns do.
- Names and counts the game client could not be read for come from the copy shipped with the program.
- Setup & Settings: `Client Status` shows where the game client is, and `Browse...` points the program at an install it did not find. Setup Status and the Capture Log say whether the client was found.

### Fixed

- A settings file that can't be read is repaired at launch, keeping everything in it that still reads, or set aside for the defaults, instead of being saved over. A message names each one and where its original was kept.
- Game data corrected against the game client:
  - Haru's base stats.
  - Every combatant's stat gains at levels 61 and 62.
  - Affinity levels below 20.
  - Potential 7: Tenebria gains 2% per 20 ATK past 600, and Sereniel's second +5% grows from 20% to 40% Crit Chance, as the game applies them. Their tooltips say so where the game's own descriptions do not.
  - Orlea's Attribute is Instinct.
  - Westmacott's Ego costs 2. Rachel's Ego is `Hamburger Delivery, Sir!` and Scarlet's passive is `Noose of Mastery`.
  - Partner passives and Ego names use the game's wording, and Bria and Marianne have their real ids.
  - Partner passive figures: Janet's Critical Chance on 1-Cost cards, Westmacott's Inspiration damage, Asteria's 2-Cost and Pulverize damage, and Itsuku's Fixed Damage, which triggers on 2 hits.
  - Item names: Unit, Command Delegation Module, Heartbeat Perfume, Tactical Manual Processor, the Void Growth Stones, Perfect Taxidermy and Petite Anis (which were swapped), and the Summer Event Illustration and Prism Module items.

## [2.4.0] - UI Scales, Order Mode

### Added

- Setup & Settings: the UI scale also offers 125%, 150% and 175%.
- Optimizer: `Order Mode` in Exclude Combatant's MFs puts the combatants in an order you drag into shape, starting alphabetical. Whoever you optimize can't use the MFs of anyone before them. `Reset Sort Order` puts them back in alphabetical order.
- Memory Fragments: a `Level:` filter under Slots shows the Memory Fragments of one level.
- Capture Log: Ctrl+F marks every place the typed text appears. Escape closes it.
- Capture: `Don't show presets for Slot VI ATK% with Shielding/Healing above:` in Upgrade Log Settings, on at 81 by default. It reads each combatant's Shielding & Healing from the Optimizer.
- Anika's default Gear Score preset and Optimizer settings. Use Restore Defaults → `Presets` and `Combatant Settings` to get them.
- Setup & Settings: `Delete Certificate` takes the mitmproxy certificate out of Windows' trusted certificates and deletes it and its key. `Generate & Install Cert` makes a new one.
- Stats & Gacha History: Full-Scale Offensive Stats shows `3★` in a Score row with no captured score, for an Offensive won with all nine stars. `Score 1`'s tooltip gives the score each star needs.

### Changed

- **Optimizer:**
  - Combatants you don't have can be selected while the Combatants tab's `Show missing characters` is on. They are optimized with their usual partner, max Potential and 20 Affinity.
  - A combatant with no partner equipped is optimized with their usual partner.
  - `Fill in Potential 7 values:` reads `Auto`, with both buttons struck through, for a combatant whose Potential 7 the score already counts. The buttons still work.
  - Selected Build shows the selected combatant's own Memory Fragments in green.
  - Stats Comparison: Crit% and CDMG% switch between their values with and without conditional set effects, marked `*` when included, in both columns.
  - New default card damage and buff shares for Orlea, Maribell and Narja. Use Restore Defaults → `Combatant Settings` to get them.
- **Checklist:**
  - Sortie Currency is orange while the next weekly grant still fits under its cap, red once it would not.
  - A deadline in its last day blinks, and so does a Delegation Module row with any to use. The Daily heading and finished events hold still.
  - `Finished?` removed from Overclock events.
- **Combatants:**
  - `Character` panel's info reordered. Its level, grade, element, class, Ego and Affinity lines are gone: the list has them.
  - `Excursion Types` is the list's new `Excursion` column. A combatant past seven reads `10?`.
  - Equipped Memory Fragments' cells are all one height and always fit three rows of set effect. The list takes the width left of them.

### Fixed

- Combatants: Affinity reads the level reached, not the rewards claimed. The Optimizer's stats follow it.
- Checklist: Simulation Challenges tracks wins as they happen.
- **Stats & Gacha History:**
  - Full-Scale Offensive Stats shows a `~` Top% when it may be outdated.
  - Great Rift Stats keeps its rows while a login is captured.
  - Sortie Stats adds a column for a new season as soon as it starts, with its player count and top score from Hardcore Rankings before you have played it.
  - Opening a banner's Probability Info doesn't turn it orange.
- At the 200% UI scale, the layout matches 100% doubled:
  - Tab strips, labels, checkboxes, and list and text columns are spaced like the rest.
  - The Combatants cards' columns line up.
  - Materials' icon captions are full size.
  - Capture's `Debug WS` doesn't break mid-word.

## [2.3.0] - Potential 7, Faster Tabs

### Added

- **Potential 7** counts wherever a combatant has it: in their stats, in the Optimizer's score, and in `Show all stat contributions`. Its bonus to a card, a mechanic or Weakness Damage is not scored.
  - Optimizer: the score decides for itself whether meeting a Potential 7 requirement is worth the stats (only for Pot 7 that improve stats). Under `Fill in Potential 7 values:` in Have at least, `Minimum` sets the stats the combatant's Potential 7 checks to where it switches on, and `Full Effect` to where it tops out.
  - Combatants: node 7's line says what it raises.
- **Capture:**
  - Two options in Upgrade Log Settings, both off by default:
    - `Show average Potential` adds where each preset's Potential is expected to end up, between the ends of its range: `21-41-80`. The ends are what the best and worst luck reach, and rarely happen.
    - `Show Potential's middle 80%` narrows each range to where 8 upgrade paths in 10 end. The Memory Fragments tab's Potential and Highest Potential columns follow it while that tab's `Upgrade Log Settings` box is on, showing `…` for a moment while they work it out.
  - Every Chaos run is recorded in `snapshots/chaos_runs/`, beside the pull history. The season estimate reads it, counting only the live Galactic Disaster's own Chaos.
  - Each battle's stat sheets, as the server states them, are kept in `snapshots/base_stats/`. Where the program's own combatant or partner stats are missing or wrong, level 61 and 62 included, it uses the server's instead.
- Setup & Settings → Share Game Data: `Export Facts` also saves the combatant and partner stats your battles showed that the program does not have.
- **Stats & Gacha History:**
  - Pulls made while capturing are kept straight away, without opening Rescue Records, and their banner turns orange if the game counts pulls the tab has not seen. You still need to grab old records from `Rescue Records` at least once.
  - A banner whose Rescue Records were read without reaching the pulls already kept turns orange, with a line saying pulls may be missing.
- **Anika**.

### Changed

- Faster:
  - Startup.
  - Opening a tab for the first time: tabs not opened yet are laid out while the program sits idle.
  - Switching tabs. The new tab appears whole, in one go.
  - Live updates while capturing.
- Capture: the Load Latest button is gone, since the newest capture loads by itself at startup and after every save.
- Capture: the Capture Log keeps its newest 20,000 lines, however long a capture runs.
- Checklist: a red countdown turns a deeper red in its last 24 hours.
- Checklist: the Galactic Disaster shop's season estimate counts each part's boss rewards separately, and learns from your own captured Chaos runs once the program's own figures are a season or more old. `chaos_runs_per_day` at the foot of settings.json sets how many runs a day it assumes.
- Gear Score: a preset assigned to a combatant is marked with ∞.
- Gear Score: the shipped presets' weights are worked out from the Optimizer's own score, for an average build of each kind; Restore Defaults picks them up. `Rei (ATK skew)` is now `Rei`, and `Orlea (healing skew)` is new.
- Optimizer: combatants whose Potential 7 the score counts in full come with no Have at least minimums; use Restore Defaults to get the new defaults.
- Optimizer: `Have at least` has three columns: ATK, DEF and HP; Crit% and CDMG%; Extra%, DoT% and Ego.
- Memory Fragments: `Assigned Presets Only` is greyed out while `Upgrade Log Settings` is on, which takes assigned presets only anyway. Its tick applies again once that box is off.
- Stats & Gacha History: each Great Rift division's row is drawn in the division's colour.

### Fixed

- **Checklist:**
  - ~~Simulation Challenges counts the runs done since the last login~~, Galactic Disaster – Chaos the score a Chaos run just added, and Sortie Currency shows the real amount after the weekly top-up instead of a `~` guess.
  - The Seasonal Accumulated Score and Galactic Disaster – Chaos read their threshold once past it, without a `+`.
  - In the weeks between two Galactic Disaster seasons, the Seasonal Shop stays shut and says when it opens, its column keeping its width, and Galactic Disaster – Chaos and the Seasonal Accumulated Score read `Not open`.
  - Arkhianon Supply reads a new pass from its first day, instead of the last one's 70/70 until something is claimed.
  - The Basin of Hyperspace and the Full-Scale Offensive follow what you clear while capturing, and a new Offensive reads 0/9 before its first boss.
  - An event that hands out its tasks one at a time no longer reads as finished on its first day, and counts the tasks you start while capturing.
  - An Overdrive event with six doubled runs a day reads `0/6` from the day's start, instead of `0/2` until the first run.
  - The Full-Scale Offensive keeps counting the stars you claimed after a boss is reset.
- **Capture:**
  - A combatant's level, promotion, Potential nodes and Affinity update while capturing, so the Combatants tab follows them.
  - The Capture Log lists what a pull pays beside the unit (a duplicate's conversion, the item a Prism turns a unit into) and counts it, and logs spending such an item later.
  - The Capture Log lists a Great Rift half's placement reward, paid at the first login after the half ends, and counts it.
  - The Capture Log lists what a Potential node costs.
  - A Simulation run that Overdrive doubles in part is one Capture Log line with what it paid, instead of its drops twice.
  - Crafting and conversions say what was received and what was spent, instead of listing the cost as received.
  - An `Upgraded` line keeps its `Debug WS` timing when a Log Preset or an Upgrade Log option is toggled.
  - Stopping a capture that recorded nothing no longer leaves an empty debug log behind.
- Memory Fragments: the Sub columns sort by their own contents, grouped by stat with the highest roll first, instead of by GS. Main sorts the same way.
- Stats & Gacha History: pulls on a Seasonal Rescue Rate-Up, like Sereniel's, count with the Combatant Rate-Ups whose pity they share, not with the reruns.
- Diana's, Maribell's, Mika's, Tressa's, Veronica's and Yuki's base ATK, DEF and HP are corrected, and Tiphera's sixth Potential node raises DEF%, not CDMG%.
- Peko's passive: Repairs Complete! and the bonus against Ravaged targets are larger, and Repairs Complete! stacks once.

## [2.2.0] - Pull Tracker, Player Stats, Galactic Disaster Shop

### Added

- **A `Stats & Gacha History` tab**:
  - Every pull the game has listed, kept even after the game stops listing it, with each banner type's pity, 50/50s and luck against the game's published rates. While capturing, open each banner's Probability Info → Rescue Records, then **click through to the last page** to add them. You need to do this separately for each banner.
  - A banner type turns orange while the game lists pulls the tab has not read, and red if its records were last read over 90 days ago.
  - An Overall Gacha Stats sheet: luck across every banner with and without the Prism Module, all 50/50s won, the average pulls a rate-up Combatant took against the expected average, and the fastest, slowest and most-5★-in-10-pulls records, each with its ties.
  - `Import JSON` also reads **hub-czn**'s `Export JSON`, dating each pull back to its banner so its 50/50s count.
  - Great Rift, Full-Scale Offensive and Sortie Stats, a column per season. The Great Rift's shows each part's codename (assigned by yours truly), your placement, the percentage the game gives your subdivision, your rank, the season's player count, your best score and every division's top score. The Offensive's shows its percentage, your rank, player count, your total and each stage's score; the Sortie's your top percentage, rank, player count, best score and the season's top score. The note beside each title explains how to capture the data.
  - On the first launch of this version, the stats are read out of any old debug captures in `snapshots/`, once, in the background; the Capture Log says when it is done.
- **Game facts ship with the program** and fill in what your own captures missed. Your own readings always win.
  - Banner rates: a banner whose rates you never opened still counts its 50/50s.
  - Checklist: which slots a Combatant Trial event offers, how many rewards earlier runs of an event held, and which paid a Special Reward.
  - Stats lists, from your own server only: each Great Rift division's top, how many players each season ranked, and the Sortie's top score, in a column for every season they cover, including ones you never took part in. Season 1's Great Rift tops come from the official announcements from [the forum](https://page.onstove.com/chaoszeronightmare/en/view/12183147), seasons 2 to 4 from cznmetadecks.com.
- Setup & Settings → Share Game Data: `Export Facts` saves the game facts your captures hold that the program does not have yet, and nothing about your account, to attach to a new GitHub issue. The line beside it says in yellow how many there are.
- **Checklist:**
  - A fifth column, `Galactic Disaster`, holds the Seasonal Shop's season-long shelves under a heading counting the season down; between seasons it says roughly when the next one opens. It replaces `Galactic Disaster (Seasonal)` in the `Other` column.
  - An item sold on more than one of the shop's pages is one row, counting down from their caps together. A page charging more for the same material gets a row of its own, with the price after its name.
  - A Seasonal Shop row turns orange once everything on sale is bought and the rest is on a page not open yet. A page opens on its Supply round's date from the season's first update notice, or, for a season the program does not have, with the Sortie season it began with.
  - The shelves show only while the shop is open, and stay away through the three weeks before the next season.
  - Hovering the Seasonal Shop says what the season has paid so far, and an estimate of how much you can earn assuming you do 1 Chaos run per day, and get all rewards that contain seasonal currency.
  - Which Seasonal Shop rows you have ticked survives the season ending.
  - An event's Special Reward, the one that unlocks once everything else is claimed, is counted. An event whose earlier runs had one stays red after its last ordinary reward until this run's is claimed; tick `Finished?` if this run turns out not to have one.
- **Capture tab:**
  - With `Debug WS` on, each Capture Log line says in milliseconds how long it took the server, the capture and the app to deliver it.
  - An `Upgraded` line draws a preset's ceiling in the Mythic colour when the fragment, at +3 or past, could beat what that preset's one combatant wears in the same slot.
- The title bar matches the app: dark on Windows 11, and following the system's app theme on Windows 10.
- A tooltip's figures line up by their last digit, closer to their labels.

### Fixed

- **Checklist:**
  - Node List events show their progress, not just their deadline.
  - Events with a single score and a ladder of rewards, like the Love events, count the rewards claimed.
  - An event's total taken from its earlier runs leaves out their leftover rewards, and counts a run the game schedules under two names as one run.
  - The Seasonal Accumulated Score follows each Great Rift run without the Great Rift's screen being opened again, and reads the week's threshold before its reward is claimed.
  - A login event's first day counts toward a ceiling of seven, the fewest any login event has paid, rather than reading as finished.
  - The mouse wheel scrolls a column over a checkbox too, so a column taller than the window shows its last rows.
  - The Weekly column's Seasonal Shop carries no tooltip underline: everything it sells is free, so it has no tooltip.
  - The tab fits a narrower window.
- **Capture Log:**
  - Lines arrive as they happen, even in a busy session, and an `Upgraded` line's Highest Potential always reflects the upgrade.
  - A login event's reward is logged, and its count updates.
  - A run's reward is listed once; the counts were always right. A Simulation's `Total rewards` line is gone, and a Chaos run, paid in pieces along the way, keeps its line as the one statement of the whole run.
- A capture sitting in the snapshots folder both compressed and not is archived once; where the two copies differ, both stay in the folder. An archive already holding one twice drops the identical copy at its next compaction.
- At the 200% UI scale, the Optimizer's help text and its Have at Least note wrap to the space they have.

### Changed

- The selection highlight is a much darker blue, in every list and text field, so a row that keeps its own colour when selected still reads on it.
- Every scrollbar is slimmer.

## [2.1.0] - Checklist of in-game activities, capture archiving

### Added

- **Combatants: a `Sortie` column.** Each combatant's Sortie Data progress, the two ladders added together, beside the preset they are assigned. It reads `-` until a capture has carried the data.

- A Sortie run's full payout is listed. After a run the Capture Log adds a `Total rewards:` line with everything the run paid, on its own line beneath the individual receipts.

- **Old captures are archived instead of piling up.** At launch, in the background, everything but the newest few captures and debug logs is folded into `archived_captures.tar.xz` beside them. A file is deleted only after its archived copy has been read back and matched byte for byte. Controls are in `Setup & Settings` → `Settings`: `Compression` (`Off`, `Balanced`, `Strongest`), the archive's size beside the loose folder's, and `Delete Archive`, which goes to the Recycle Bin.

- The Capture tab says when something failed while you were elsewhere. A failure that stops a background task puts a red dot on the `Capture` tab until you open it, then pulses the `Capture Log` title. Anything that retries and carries on stays an ordinary line in the log.

- **A capture can be left running.** The debug log is compressed as it is written and stays readable, and a new snapshot starts each time the game is relaunched.

- Materials tab: the hardest target on each block is coloured — red under 50%, yellow to 100%, green once covered. The steps on the way keep the ordinary colour.

- An item whose name is only a guess is drawn red in the Capture Log. An id with no name at all stays dim yellow, as before.

- **Each shop on the Checklist says what clearing it costs.** The currency you hold against the bill for its ticked products, green once you can afford the lot. A shop whose products are free, or priced in more than one currency, shows nothing.

- A shop heading's total is inked a shade apart from the products under it, so the block's own total does not read as one more row.

- `Multidimensional Alignment Material` is shortened on the Checklist, with the full name on the row's tooltip. The tip follows the product wherever ticking sorts it.

- **Hovering a shop on the Checklist says what its currency earns, and what a full period of it costs.** Rates are in that shop's own rotation, over two spans: `recent` is the last four rotations, `long run` the last year. A gap between them means something changed, and only the long-run line shows while the record is too young to tell them apart.

- That record starts full rather than empty. It is anchored at the day the account was made, so a year's reading is there on the first capture.

- The Seasonal Shop shows no rates. Its currency is wiped at the end of every season, so what was earned before says nothing about now.

- The launch login event reads `7/7`. If the game ever adds an eighth reward, the row goes back to counting days with a `+?`.

- **You can tell the Checklist an event is finished.** Rows the game never marks carry a `Finished?` checkbox: tick it and the tally goes green and sorts down. If another reward turns up, or another is claimed, the box unticks itself.

- The Checklist reads a point larger. Every row, reading, deadline and checkbox on the tab is up one size; the Daily / Weekly / Monthly / Other headings are unchanged.

- The Checklist's deadlines line up. `Ends in ...` now sits in a column of its own rather than starting wherever the reading beside it ended — one column for the rows above the Sortie shop, one for the Events block.

- An event shaped like a grid says how big it is on its first day, reading `3/21` on the opening afternoon instead of `3/3+?`. Events that are not rectangular are left alone.

- An event can take its total from the last time it ran. Where two past instalments agree, a live one reads `~1/20` instead of `1/3+?`. It still goes green only on the game's own word, and a live event that has issued more than its predecessors held keeps its own figure.

- An event row says when its total is only a guess, reading `16/20+?`. The `+?` comes off, and the row goes green, once the game says the event is finished.

- An event goes green once its final reward is claimed.

### Fixed

- A Sortie's rewards reach the Capture Log, along with the entry deposit coming back. A Chaos report screen and a town calamity had the same problem, each under a key of its own.

- A charge no longer reads as a gift. Entering a Sortie costs Aether and is charged through the same envelope a reward arrives in, so the log said `Received Aether -10`. The wording now follows which way the figures moved.

- The Memory Fragments filters stop blinking during a capture. The Sets panel and the unknown-main-stats row now rebuild only when a set name, one of the counts beside them, or an unknown main changes.

- A fresh install opens with its panels filled, at the size a loaded one uses.

- An event mission's rewards are recorded. They pay under a key nothing read, so the items landed nowhere and the Capture Log reported no receipt.

- A story episode's rewards reach the Capture Log. They arrive nested deeper than anything else pays under, so nothing reported them.

- Memory Fragments won as rewards are kept. Anything a Chaos week reward or a Simulation run paid was missing from the inventory until the next login.

- A doubled Simulation run is counted. The Overclock row is fed by a record inside the stage reply rather than at its top level, so the row sat at its login value all session.

### Changed

- The capture log stopped repeating itself. `Saved:` now appears when the file or the counts change, and a save that fails says so instead of arriving as a bare `Error:`.

- The Log Presets checklist no longer blinks while a capture runs. It was rebuilt from scratch on every snapshot save, and logging in saves several times in a few seconds.

- Daily rows come back on their own. The coffee and the Communication Passes reset with the clock like every other daily row, with or without a capture running.

- **An Overclock event counts the runs you have taken, not the ones left.** A repeating event's finished cycle reads orange rather than green.

- An Overclock event's daily total is read from the runs already played. The game runs these at two a day and at six, and the row assumed two — so a six-a-day event called the day finished after the second run.

- An event that looks finished but cannot be proved finished reads orange. Where the only number available is the rewards handed out so far, a row that has sat at its own total for two days is neither red nor green.

- An event row says what it can prove. Where the game states a total, the row counts against it and can go green; where the only number available is the missions handed out so far, it shows that and stays red.

- The Monthly column counts down on a fresh install, instead of waiting for the first capture to state the month's bounds.

- Combatant Trial events count three trials per Combatant banner running, not three flat, so a second banner doubles them.

- Combatant Trial events count the rewards you have claimed. Which trials an event offers is stated only when you claim one, so the pairing is learned from the claim and remembered; until then the row shows its deadline alone.

## [2.0.0] - Checklist tab, region detection, Materials tab

**The Checklist tab and the UI work are both unfinished.** They are in this release because what is there already works, not because either is done.

### Added

- **Olga and Emilie.**
- **A Checklist tab.** Four columns — Daily, Weekly, Monthly and Other — listing missable tasks. Green means nothing left, red means something is, and a dash means the capture does not carry the answer yet.
  - Each heading counts its own period down, and colours the time by how much of it is left.
  - **Shop rows are read from the game**, so a product the game adds appears on its own.
  - **Live events are listed with their deadline**, and where the game says so, how much of the event is claimed. Login-streak events count the days taken; Overclock events count the doubled Simulation runs left today.
- Combatants tab: `Show missing characters`.
- Memory Fragments tab: `Highest GS/Potential: Upgrade Log Settings`. With it on, the two Highest columns judge a fragment using the settings in Capture tab's `Upgrade Log Settings` panel.

### Changed

- **Default settings improved.**
- **Agony damage can crit.** The game changed; the optimizer follows.
- The **Server Region** is now **automatically detected**.
- The **Materials tab** now counts all upgrade materials.
  - `Total` shows the common-tier equivalent sum of all items in its row.
  - An Element's stones score against three levels of ambition — a best-node build, one that also takes the Neutrals, and one that adds nodes 5.1 and 5.2.
  - The checkbox next to each column's generic item adds its amount to each of that column's **Total**.
- Typing more than one letter with a list or dropdown focused narrows the search, the way Windows Explorer does. Works in the combatant list, the preset list and both dropdowns.
- **Combatants tab:**
  - Added a `Nodes` column, the sum of a combatant's Potential node levels against the maximum.
  - The list keeps the combatant you are looking at through an in-game upgrade or a re-sort.
  - The `Character` panel now lists all Potential nodes, as well as `Excursion Types` at the bottom. `Excursion Types` can't tell if a Combatant with an outfit has 10 or 11 Excursions, but will self-correct when you get the 11th.
  - Moving through the character list is faster.
  - An Equipped Memory Fragments cell's text can be selected and copied like the Character card's.
  - The Combatants list no longer remembers the currently selected row through program restarts.
- **Capture tab:**
  - The Log Presets checklist automatically changes its number of columns to fit the panel.
  - Improved readability of the Capture Log's MF-related lines. A Highest Potential range shows its floor dimmed and its ceiling green, or yellow where the ceiling is 40 or below.
- The `Escape` key closes every window the app opens over the main one — the Stat Contributions popup, the three Restore Defaults dialogs, and a hover tooltip.
- Adjusted popup window style to match the rest of the app.
- Changed font in several places.

### Fixed

- Gear Score weights reject letters and out-of-range numbers.
- Repeated "snapshot saved" messages are condensed into one when there is nothing breaking them up.
- Snapshots are no longer read half-written.
- A capture that records nothing says so, and names the likely cause, rather than reporting the previous capture's file as freshly written.
- Removed bright flashes when a tab first opens: Capture Log, About tab's link buttons, Gear Score spinboxes.
- The Memory Fragments tab's Main Stats filters and the Optimizer tab's Exclude Combatant's MFs list are drawn like every other checkbox.
- The app refreshes its information on every snapshot save.
- Drinking the daily coffee is noticed right away, rather than waiting until some other town action mentions it.
- A combatant with a placeholder id is kept out of the settings files.

## [1.5.0] - Arabella, Fracture, UI update ongoing

### Added

- **Arabella and Licinia**, plus Janet's data.
- **Fracture and Scorched damage.** Important Settings has three damage-type sliders instead of two: Extra, Agony (formerly called DoT) and Fracture, which Scorched shares. Set each to the share of a combatant's damage it accounts for. Agony can't crit and isn't affected by buffs; Fracture and Scorched do both. Existing combatants keep their old setting as Agony, and Fracture starts at 0%.
- **The Upgraded log lines hide presets that can't use the fragment.** Four checkboxes in the Capture tab's Upgrade Log Settings drop a preset when none of its combatants wants that fragment's main stat: an element that isn't theirs, an ATK% main on a DEF-scaling combatant or the reverse, and HP% or Ego mains for damage dealers. Combatants mid-split, and those the program doesn't know, are never filtered. All four on by default.

### Changed

- **The Combatants tab's character list is a real table.** It resizes faster, its columns stay lined up, and each row is coloured by its Element. New Affinity column, and Partner level has its own.
- Combatants tab: Sets and build stats moved into the Character card. The separate Build Stats strip is gone and the card's text can be selected and copied. Total GS is not repeated there — the list's GS column shows it.
- **More things are coloured by Element:** the Memory Fragments tab's elemental Main Stat filters and Sets list, and the Capture tab's Log Preset checkboxes.
- One text size and one checkbox style across the app, with tighter and more consistent spacing on every tab. Gear cells put the slot name on the same row as the main stat.
- Capture tab: `Upgrade Log Presets` is now `Upgrade Log Settings`, wider, with its checkboxes in five columns.
- Removed the Support on Ko-Fi button and the empty strip it sat in, so the tabs start at the top of the window. The message is still on the About tab.

### Fixed

- Capture missed anything the game sent in a batch — most of what arrives after the loading screen, including the reply that says you obtained a new combatant.
- Snapshot and hosts-file reads and writes state their encoding. On a Japanese or Korean system a snapshot with non-ASCII text could fail to load or come back mangled. The hosts file is left exactly as found.
- A failure to install the bundled default settings is reported, rather than leaving the program looking healthy with no presets and no per-combatant settings.

## [1.4.1] - Eunie + Minor Fixes and Improvements

### Added

- **Eunie.**
- Memory Fragments tab: the active Gear Score preset is named below the Slots filter. Reads `Default` when every weight is 1.0 and `Custom` for an unsaved set.
- Optimizer tab: Selected Build has its own LVL column, to the right of Main.
- **The game data files are checked at launch.** A misspelled stat name, an unlisted grade-and-class combination or a duplicated entry all leave the program working with wrong scores. Any such problem now appears in a message box on startup, naming the file, the line and the entry — e.g. `characters.py | Ln: 412 | Hilde (30113) | node_50 'CritRate' is not one of HP%, ATK%, DEF%, CRate, CDmg`. A file that won't parse gives the file, line and column. Every message says which file to edit to widen a check.

### Changed

- The Combatants tab does not redraw for capture events that don't concern it — upgrading, forging or dismantling a fragment nobody has equipped.
- Generating the certificate is quicker. `Generate & Install Cert` continues as soon as the certificate appears, usually well under a second, rather than waiting a fixed three.

### Fixed

- Memory Fragments: the selection really does follow the fragment. The previous fix worked when re-sorting, but an upgrade arriving from a live capture cleared the list before the highlight could be noted.
- Capture can no longer start with the proxy pointed at itself. A capture that ended without cleaning up left its redirect in the Windows hosts file, and the next Start Capture then told the proxy its own address was the game server — filling the Capture Log with thousands of `GET https://127.0.0.1:13701/api/` lines, capturing nothing, and leaving the game hung or erroring. A leftover redirect is removed at launch with a note in the Capture Log, Start Capture removes one and re-checks rather than trusting it, and refuses to start while the game server still resolves locally.
- A capture that fails to start leaves the Server Region dropdown enabled.
- Failures to flush the DNS cache are reported; a cache still holding the old address is another way a capture ends up on the wrong server.
- The Setup tab no longer gets stuck on `Checking...`, with the Capture tab's prerequisite lines missing and an error printed to the console.
- Re-equipping a Partner keeps the rest of the roster. The game's reply lists only the Partner and the two combatants involved, and that short list replaced the whole roster — so gearless combatants vanished from the Combatants tab and from Exclude Combatant's MFs, exclusion checkmarks appeared cleared, and the optimizer stopped excluding. Updates like this are merged rather than replacing. Your choices were never altered on disk; re-capture and they reappear.

## [1.4.0] - Off-Element Filter and Fixes

### Added

- **Hilde.**
- **Two new sets: Battlefield Evolution and Sanguine Thorn.** Both conditional Crit DMG sets, so each gets its own Effect % in Set Configuration.
- Ruixiang is recognized as a partner.
- **`Ignore off-Element MFs` filter.** Excludes Slot V fragments whose main stat is an element DMG% not matching the combatant's element. ATK% and HP% Slot V mains are always considered, and combatants whose element the program doesn't know are never filtered. On by default, one setting shared by all combatants.

### Changed

- Dismissing the Windows Administrator prompt shows no `Elevation Failed` warning — declining is a choice. Genuine failures still report.
- Capture tab: Log Presets are laid out in three columns.
- **The Results status line reports the run differently**, reading e.g. `Done in 0.4s! 1,728,000 builds compared (slots 12×12×12×10×10×10)`. The six numbers are how many fragments were considered for each slot, which is the quickest way to see what a filter or exclusion changed. Where a run finds nothing, the same numbers show which slot was empty.
- Some combatants' default optimizer settings were adjusted. Only affects combatants you haven't configured yourself.
- **`Ignore MFs below level` starts at 4.** Set it to 0 to consider everything; an existing choice is untouched.
- **`Optimize for LVL` defaults to 60 and follows the combatant's own level.** When a combatant is levelled past the highest level the program has seen for them, the setting moves up to match — once, so a lower value set on purpose stays put.

### Fixed

- A newly obtained combatant appears immediately. One that had never unlocked a potential node was mistaken for a partner card and stayed missing from the Combatants tab until an MF was equipped to it. Characters and partner cards are now told apart by the shape of the data the game sends, which doesn't depend on progression.
- Memory Fragments: the selection follows the fragment it's on, and scrolls back into view.
- The window opens in front when launched from a folder without administrator rights.
- The Optimizer tab does not shift when opened for the first time. Every tab settles during startup, like the one shown first.
- Equipping an MF does not change the stats shown for a proposed build. The Results list and the Stats Comparison `New` column were re-computed at the combatant's actual level while everything else used `Optimize for LVL`.
- A fully levelled Rare fragment shows no leftover Potential. Remaining upgrades are counted from the fragment's level against its rarity's cap rather than inferred from roll counts.
- Startup is roughly three seconds faster. Only the tab that needs preparing is prepared.

## [1.3.0] - Optimizer Set Effect Selection Improvement

### Added

- **`Ignore MFs below level` filter.** A spinbox (0–5) excluding fragments below the selected level from the optimizer's candidate pool. One setting shared by all combatants; 0 is the default and matches the previous behaviour.
- Combatants list: Partner column, with each combatant's equipped partner and its level.
- Potential 7 Extra DMG% / DoT% / Ego rows in the Stat Contributions popup and the Stats Comparison panel.
- **Capture tab: Log Presets.** A checklist of the presets assigned to your combatants. Upgraded lines report a fragment's Highest Potential for the top 5 checked presets only. Toggling a preset re-writes the last Upgraded line in place. Remembered per combatant; newly seen combatants start checked.
- **Fei.**

### Changed

- **Each conditional set has its own `Effect %` spinbox**, replacing the global slider. It sets what percent of this combatant's damage benefits from that set's effect; at 0 the effect is ignored but the set's fragments still count for their stats. Unconditional sets always apply and have no spinbox. Existing configurations migrate at your old global percentage; newly added combatants start at 0.
- Set Configuration polish. Hovering a set shows its bonus description, and the three averages spinboxes moved up beside Max Flex Slots.
- The Capture Log hides WebSocket keepalive lines. With `Debug WebSocket traffic` on they still appear — a stalled keepalive is a useful hint when diagnosing a dead capture.
- Ego is shown without decimals in the Stat Contributions popup, matching the Stats Comparison panel.

### Fixed

- The window does not assemble itself in view on startup. It stays hidden until built, loaded and settled, then appears complete.
- Loading a snapshot is faster. The Memory Fragments and Combatants tabs were each rebuilt twice per load.

## [1.2.0] - Multi-core

### Added

- **Partner passives can contribute Crit Rate, DoT% and Ego to builds**, alongside the ATK%/DEF%/HP%, Crit DMG and Extra DMG% they already did. Takes effect per partner as the entries are added.
- **Multi-core optimization.** Large runs are split across worker processes, defaulting to all cores minus one, producing exactly the same builds and ordering. Small runs stay single-threaded, Stop still cancels mid-run, and any failure falls back to the single-threaded run. `optimizer_workers` controls it: 0 auto, 1 off, N exactly N — re-read at every Start, so edits apply without restarting.
- **Results: the build you already have equipped is tagged `(E)`**, so it is clear at a glance whether the optimizer is proposing a change and what the alternatives are worth.
- **Tenebria and Aria.**

### Changed

- **The Optimizer Score column runs 0–100, with the top build at 100.** The damage and shielding/healing sides are each measured against the best value found in the run, then blended by the Shielding & Healing slider — so the slider means "how much a 1% gain in one is worth against the other". Equipping better gear can lower a build's number, because the yardstick moved. Builds and ordering are unchanged; only the numbers are rescaled, to one decimal place.
- **Partner passive bonuses no longer count toward `Have at least` or the Potential 7 rows.** The in-game Potential 7 checks ignore every Partner passive bonus; the Partner's flat class stats still count. Partner bonuses still count fully toward Final stats and the optimizer score.
- **Buffs are not applied to shielding and healing.** Avg Mult Buff% and Avg Add Buff% never affect shields or heals in game. No build's rank or displayed score moves.
- Optimizer tab: the `Have at least` Crit% / CDMG% / Extra% / DoT% minimums accept one decimal place, and the mouse wheel steps them by 0.1 where the buttons step by 1.
- Stat Contributions popup: `Potential 7 CRate` and `Potential 7 CDMG` rows — the final crit values minus everything the in-game checks can't see, which is what `Have at least` compares against.
- Stats Comparison: `Pot7 Crit%` and `Pot7 CDMG` rows, comparable between the current and selected builds.
- Combatants tab: an unknown partner shows its res_id as the name (e.g. `#173021`), so a missing entry is easy to report.
- Materials tab: growth-stone images display before any capture is loaded, with quantities at 0 until data arrives.
- Runs report their wall time and rate, and equal-score builds order deterministically.

### Fixed

- Solia's Extra Attack bonus and Aria's Swelling Melody Crit DMG affect optimization. Their stat names didn't match the optimizer's vocabulary and were silently ignored; Solia's passive description renders its ATK% number again.
- `Have at least` minimums cannot be satisfied by conditional set bonuses. Conditional procs never appear on the in-game stat sheet, so a build meeting a Crit minimum only through them looked valid and fell short in game. The score still models them; only the minimum check ignores them.
- The Important Settings and Set Effect sliders reach every integer 0–100. The wheel steps by exactly 1, and the Extra and DoT sliders moved onto their own full-width rows so dragging lands on every value.
- Excluding or including a combatant's MFs keeps the not-yet-captured combatants. Toggling any checkbox rewrote the list from the checkboxes alone, dropping uncaptured entries that then arrived un-excluded.
- Start is disabled while an optimization is running. Stop then Start in quick succession could revive the cancelled run and leave two workers racing, with the loser's late results overwriting the winner's. Start also refuses when no capture data is loaded.
- A `config.json` with unrecognized entries no longer resets the whole config to defaults.
- Newly released combatants default to excluded again in `Exclude Combatant's MFs`. One added to the program's own character table was treated as already known and skipped, so her equipped fragments were silently up for grabs. Existing unchecks are preserved.
- The Stats Comparison `Now` column agrees with the Stat Contributions popup. The current build was read at the combatant's actual level while everything else used the `Optimize for LVL` stepper.

### Removed

- `capture/addon.py` — superseded by the addon template embedded in `capture/manager.py`.

## [1.1.0] - Optimizer rework

Major Optimizer-tab overhaul. The Optimizer becomes hands-off: instead of dialling priority sliders per build, each character carries a saved profile of build assumptions — damage-type shares, ATK/DEF scaling, shielding/healing weight, set choices, stat biases — and the engine works out the best gear combination on its own. Per-character settings persist between launches, keyed by `res_id` so renames don't lose data.

### Added

- **Adelheid and Clara.**
- `docs/game_formulas.md` — canonical reference for the in-game formulas the optimizer uses. Code disagreements with in-game math are resolved by updating this file first, then the code.
- `MAIN_STAT_VALUES` in `game_data/constants.py` — the max main-stat value per slot and stat for a Legendary fragment. Reference data; the optimizer reads the captured value.
- **Per-character optimizer settings**, persisted and keyed by `res_id` so renames don't lose data. Every known character gets a default entry at startup.
- Element override dropdown in the Optimizer tab, shown only while the selected character's element is Unknown, and hidden once they have a real one.
- Per-character `Optimize for LVL` stepper (60 / 61 / 62). Each character remembers its own, and the value is authoritative — the optimizer is an endgame planning tool, so it is not clamped to the character's actual max level.
- **`Have at least` hard constraints** — eight spinboxes (ATK, DEF, HP, Ego, CRate, CDmg, Extra DMG%, DoT%) acting as minimums on final stat values. Builds missing any are excluded; if all fail, a popup suggests lowering one.
- All / None buttons on the Exclude Combatant's Gear panel.
- **Bundled defaults system.** A `default_settings/` folder ships canonical preset, per-character preset and optimizer-settings files, merged into your `settings/` folder on every launch: first-install seeding, and per-entry additions on update. A tombstone record means a default you deleted does not silently reappear. Documented in `docs/how_to_maintain_default_settings.md`.
- New combatants released in program updates default to excluded in `Exclude Combatant's MFs`, without maintainer intervention per release.
- **Restore Defaults UI** in the Setup tab. Three buttons — Presets, Combatant Presets, Combatant Settings — each opening a dialog with Restore Missing and Replace Changed lists. The Presets dialog adds `Also Rename and Keep Current`, keeping your version aside while accepting the default under the original name. Dependent tabs refresh after a restore.

### Changed

- **Optimizer tab fully overhauled**, rebuilt around per-character persistent settings:
  * **Important Settings**: Extra% and DoT% sliders, ATK↔DEF scaling, Shielding/Healing weight, and four force-main checkboxes.
  * **Have at Least**: eight minimum-threshold spinboxes acting as hard constraints.
  * **Set Configuration**: Maximum Flex Slots, set-effect %, three Average buff spinboxes, and one combined checklist of all sets, 4-piece first. The separate 4-piece and 2-piece multi-selects are gone — select any usable sets and the optimizer finds the best shape.
  * Every per-character widget saves on change and is restored when you re-select that character.
- `SLOT_MAIN_STATS` corrected — DEF% was listed for slots 4 and 5; it only exists on slot 6.
- A set's `stat` type is renamed `unconditional` in `sets.py`, covering four sets. The old label suggested a category distinct from conditional even though some conditional sets also contribute to final stats.
- Optimizer-tab toolbar redesigned: Combatant → Optimize-for-LVL stepper → Start → Stop, with the status label on the right and a three-line help strip below.
- **Optimizer scoring formula rewritten** to match the in-game damage and shield-heal model: ATK-scaling and DEF-scaling damage blended by the ATK/DEF split, Extra and DoT shares applied as multipliers, conditional DMG sets contributing to the damage card multiplier only, Element DMG% picked up from slot-5 mains matching the character's attribute, CRate capped at 100%, and the result blended with shield/heal by the heal-share slider.
- The `Have at least` constraint is applied during enumeration, skipping failing builds before scoring. The `0 builds matched` popup distinguishes "no candidates satisfied set requirements" from "all candidates failed minimums".
- Set-combo search rewritten around a single locked-slot rule covering all six combo shapes (4+2, 4+wild2, 2+2+2, 2+2+wild2, 2+wild4, wild6): a build is valid when the slots not locked into a chosen set's bonus fit the flex cap. Overflow pieces don't count past the threshold — six of a 4-piece set still locks four slots.
- The slot pre-filter keeps at least 10 fragments per slot. Sparse inventories were ending up with one or two candidates per slot, starving the optimizer.
- **The character's assigned preset drives the Optimizer tab**, not the globally active one: both the Selected Build detail tree's GS and Potential columns and the slot pre-filter now use the Combatants-tab assignment, falling back to the active preset and then to all-1.0 weights.
- Three rounds of UI refinement across the Optimizer, Combatants and Memory Fragments tabs: mouse-wheel on every spinbox, type-to-jump on the dropdowns, fixed-ratio panels in place of draggable splits, Maximum Flex Slots auto-raised with a notice where the chosen sets cannot leave a valid build, a reorganized Stats Comparison panel, a right-click `Show all stat contributions` breakdown, a flow layout for Exclude Combatant's MFs, a note under `Have at least` saying its figures are the ones the in-game Combatants menu shows, and a Combatants detail panel sized from the whole roster so switching combatants never shifts the layout.
- **Optimizer Results scores are normalized by a per-character buff baseline**, so a low-scoring roster member reflects weaker fragments and sets rather than lower assumed buffs. Within one list, order and ratio gaps are exact; across characters it is approximate while conditional DMG sets are active. The ranking is untouched.
- A preset assigned to a combatant survives them becoming known. An assignment made while they were captured only as a number stays put once they are named.

### Fixed

- Duplicate placeholder keys in `partners.py` silently dropped a partner. Five partners without known ids shared overlapping negative keys, so Clara was lost entirely.
- Newly released characters vanished when their gear was unequipped. A captured character not yet in `characters.py` only appeared via equipped gear; they now persist regardless.
- The optimizer's `Found N` progress counter jumped wildly, because the in-flight results list is trimmed periodically. The progress line shows search-space progress only; the accurate count appears when the run completes.
- Live updates no longer blank or stale-reference the Optimizer results. A reload re-maps results onto the newly loaded fragments, recomputes each build's stats and score so an upgrade shows immediately, preserves the selected row, and marks a deleted fragment `(deleted)` rather than dropping the build.
- Newly released partners no longer show as character entries. The roster carries characters and partner cards in one array with no type field; the classifier now combines four signals in order rather than relying on a partner being already known. A res_id range rule was deliberately avoided — some new characters also use 5-digit ids.
- The Exclude Combatant's MFs list does not blink when the combatant changes. Only the two affected rows update; the full rebuild fires when the roster or the excluded set actually changes.
- The `How Gear Score Works` frame does not flash white on first load, nor does the Setup tab's instructions frame.
- The Combatants tab loads faster, the character-name lookup being built once rather than once per combatant per refresh.

### Removed

- **Optimizer tab:**
  - Stat Priority sliders — replaced by per-character Important Settings.
  - The Main Stats checkbox grid — replaced by the force-main checkboxes plus an internal per-slot choice.
  - The Top % Filter slider — now an internal performance setting.
  - The Include Equipped Items checkbox — replaced by the per-character exclude list. Equipped fragments are always available except those owned by excluded characters, and the current character's own gear is always available.
  - The Reset button — every setting saves per character, so reset has no clear meaning.

## [1.0.0](https://github.com/Ikkoru/Vribbels-CZN-Optimizer/releases/tag/v1.0.0) - 2026-05-24

Initial release of this fork.

### Added

- **Per-character Gear Score presets** — the Combatants tab assigns a GS rubric per combatant, and the Equipped MFs frame and the list's GS column both use it.
- Link-icon marker on assigned presets — the Scoring tab shows a 🔗 beside a preset at least one character points at, so it is clear that editing or deleting it changes their GS.
- **Letter-key list navigation** — Windows-Explorer-style type-ahead on the Scoring tab preset list and the Combatants character list.
- **Highest Pot. range on the upgrade log** — Upgraded lines end with the post-upgrade Highest Pot. range across every defined preset, e.g. `Upgraded Line of Justice Denial (+3). Highest Pot.: 42-58`.
- `Unequip All` capture handler — the in-game bulk unequip is tracked. Its response shares a key shape with the create flow, which the dedup logic had mistaken for existing pieces.
- **Inventory tab `Highest GS` and `Highest Pot.` columns**, with an `Assigned Presets Only` filter narrowing the search to presets in use, and a tooltip on every column header.
- Main stat and set filters on the Inventory tab.
- **Memory Fragment lifecycle capture** — create and disassemble events tracked, completing the set alongside the equip, unequip, swap and upgrade already covered. Batch operations supported.
- **Right-click level checkpoints** — confirm a combatant's or partner's in-game level, anchoring the exp-to-level table. Combatants 1–62, partners 1–60.
- Character selection memory — the last selected combatant is restored on the next launch.
- Single-instance lock — a second launch is rejected.
- Active preset auto-highlight in the Scoring tab list.
- Level 62 infrastructure — placeholders until the real bonus values land.
- About tab update check against this fork's releases, with no third-party dependencies, no popups, and the cached result restored on the next launch.

### Changed

- **Damage formula overhauled** to layered Final ATK/DEF/HP:
  * `inner = (Base + Partner_flat) × (1 + MF% + Potential%) + Gear_flat + Affection_flat`
  * `Final = inner × (1 + Partner% + Equipment%) + Equipment_flat`
  * Equipment legendary constants: ATK 82, DEF 31, HP 83.
- **Gear Score normalized to 0–100** per preset.
- **Gear Score is normalized per fragment.** A fragment's bounds exclude its own main stat from the substat pool, so 100 is reachable whatever the main stat is. Two fragments with identical substats can score differently: the one whose main is weighted higher under the active preset scores higher, which reflects the build value it actually carries.
- Partner card display is three-state — known partner, unknown res_id, or no partner.
- Internal `friendship` renamed `affection` to match the in-game term.
- About tab links repointed to this fork.
- The Scoring tab preset list gained a gutter column for the assigned-preset link icon, keeping preset names aligned across linked and unlinked rows.
- **First launch opens the Setup tab** rather than the Optimizer tab: the program does nothing useful without captured data, so it lands on the certificate and proxy flow first. Subsequent launches open at the leftmost tab.

### Fixed

- Partner data audited against prydwen.gg; corrections applied.
- `CHARACTER_EXP_TABLE`: Amir 300000 → 320000; levels 41–49, 55 and 61 firmed up from estimates to confirmed checkpoints (45 was 200000 → 213000, 55 was 481000 → 480800, 61 is new at 778200).
- `PARTNER_EXP_TABLE`: Yvonne 110000 → 93500, Zatera 4000 → 1800, max 360000 → 346000.
- Partner max level returns 60 at the cap.
- Elemental DMG% excluded from the substat roll pool — main-stat only.
- Affection bonus at level 41+ uses a closed form.
- 5-digit potential node ids are parsed correctly.
- A set name is lit only when the equipped set is actually complete.
- The addon-script writer is forced to UTF-8, fixing a codec error on non-ASCII paths under cp932.
- Gear Score documentation corrected: 100 requires the fragment's substats to be the preset's top four weighted stats, not just any perfect roll.
- The Optimizer tab refreshes after a live capture, so a newly captured combatant appears without a manual reload.
- User data persists in frozen builds. Presets, level checkpoints, settings and per-character assignments resolved into PyInstaller's read-only temporary directory, which is wiped on exit, silently losing every save.

### Removed

- `update_checker.py` and its consumers, along with the third-party `requests` and `packaging` dependencies.
- Heuristic damage stats (EHP, Average Damage, Max Crit Damage, Bruiser) from results, superseded by the Final ATK/DEF/HP model.
- The Load Data button from the Optimizer toolbar — data loads at startup and after each live capture update.

### Refactored

- A substantial documentation pass across the game data, model, optimizer and tab modules.
- The Gear Score and Potential helpers extracted as pure functions, with per-preset bounds computed once and reused.
