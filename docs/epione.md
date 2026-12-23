<!-- audience: claude -->
# The Epione tab: counseling at the Epione Centre

A combatant broken down by a Chaos run is counseled at the Epione Centre before it fights again. A counseling plays one of the combatant's three scenarios: it opens on a caption, offers two of the scenario's four OPENERS, or the only two a short scenario has (Ethea's, *A scenario of two openers*), and the opener picked offers its two FOLLOW-UPS. The two picked add up to the cure result. Every option pays a reward the first time it is picked (5 Crystals, 10 in a short scenario), each scenario's record pays once the scenario is first played (50) and all three records once more (150). The tab lists every combatant held with its options picked against its total, and shows the selected one's scenarios, every opener a card holding its follow-ups and the cure each leads to. Marking the two openers the game offers says which to pick.

`Vribbels/epione.py` is the model, `Vribbels/views/epione.py` words it, `Vribbels/ui_qt/epione_tab.py` and `Vribbels/ui/tabs/epione_tab.py` draw it, and `checks/check_epione.py`, `check_qt_epione` and a case in `check_tabs_build` hold them.

## Where each fact comes from

| Fact | Source |
| ---- | ------ |
| A combatant's scenarios, each one's title, the line it opens on, its options' words and the stability each adds | the client: `game_client.counseling`, shipped as `from_client.COUNSELING` (`docs/client_data.md`) |
| The options picked, and which of their rewards are claimed | the wire: `counseling_archive`, in the login's roster payload |
| Who is broken down, and so counseled next | the wire: a roster row's `psychosis_id` |
| Which scenario is being played, and which two openers are offered | nothing while it plays. The scenario and the two options picked reach the server only once the counseling ends, in its own request, and the opener offered beside the one picked never does (*How a counseling crosses the wire*). The player marks them on the tab |

### The client's tables

- `counseling_archive@counseling_archive`: a row per scenario (`<combatant>_<n>`), naming its story (`counseling_<combatant>_0<n>`), its title's text and its record's reward. `counseling_archive_set@counseling_archive_set`: a row per combatant, its three scenarios and the reward for all three.
- `story_counseling@story`: the stories. Before build 196 the table was `story_counseling_<date>@story`, named for the patch that last wrote it; every one present is read, the undated last, and a story's newest row stands. A scenario's story holds its caption (the first `CAPTION` line, English in `text_en`) and its options, twelve or, in a short scenario, six:
  - `choice` 1-4 the openers, two filed `SCORE_CHOICE_L` and two `SCORE_CHOICE_R`;
  - 5-12 the follow-ups, each naming its opener in `use_choice`, one L and one R an opener: 5 and 6 opener 1's, 7 and 8 opener 2's, 9 and 10 opener 3's, 11 and 12 opener 4's;
  - in a short scenario `choice` 1 and 2 are the openers, one L and one R, 3 and 4 opener 1's follow-ups, 5 and 6 opener 2's.

  An option's `text_en` is `Label<br>Words`.
- An option's wire id is its story's id and its number, `counseling_1003_01_5`. The newer combatants' lines (30115, 30117, 1012, 30134 on build 133) leave `link_story_choice_id` empty, so the id is built, never read.
- `counseling_story_choice@counseling_story_choice`: each option's `counseling_stability`, which goes over the story line's `opt`; the two agree on build 133. `counseling_archive_contents@counseling_archive_contents`: each option's reward, `<combatant>_0<n>_<choice>`.
- `story_content_counseling@story_component_counseling` and `counseling_result@counseling_result`: the cure's tiers. `story_compo_<combatant>_end_<n>` holds a range of the stability total (70-79, 80-89, 90-110 and 0-69 on build 133), and the result whose `stability_point` falls in it pays `reward_friendship` Affinity (5, 10, 15, 1). A total past 100 shows as 100%.

**The cure result is the two options' stabilities added.** Every counseling in the captures from 2026-09-22 to 2026-10-27, 26 of them, sent the end component whose range holds the sum, and the server answered with that tier's result.

Affinity rose by 10 more than `reward_friendship` in each of those captured: 25 for a result of 90, 15 for 70. The tab does not show Affinity for that reason.

### The wire

`counseling_archive` comes with `load/user`, a list of every combatant with a record, and the capture keeps it in the roster payload (the snapshot's `characters`):

```
{"res_id": 1052,
 "counseling_list": [{"counseling_id": "1052_1", "reward_get": true}, ...],
 "counseling_choice_list": [{"counseling_id": "1052_3",
     "counseling_story_choice_list": {"counseling_1052_03_1": true,
                                      "counseling_1052_03_3": false, ...}}],
 "all_reward_get": true}
```

- `counseling_list` lists the scenarios played, each with its record's reward claimed or not.
- An option in `counseling_story_choice_list` is picked: `true` once its reward is claimed in the game's Counseling Records, `false` until then.
- `all_reward_get` is the reward for all three records.

**The record of options picked begins with the 2026-07-29 patch**, which backfilled some of the options picked before it and not all: Tressa's three records were claimed in May, and her record holds one pair. The game pays by the server's record, so an option the record lacks pays again, whatever was played before it.

**What moves it in a session**, folded in by `Addon._note_counseling`:

- A Chaos run's close (`stage/clear_stage`) sends, for each combatant it broke down, the combatant's whole record under `changed_counseling_archive_array`, and its breakdown under `psychosis_chars` (`psychosis_id`, `psychosis_recover_price_id` and the rest of `PSYCHOSIS_FIELDS`), which the capture lays on the roster row.
- `mentalclinic/recover_char_counseling` is the counseling. Its request names the combatant (`char_res_id`) and the two options picked, under the start component the game dealt; its reply sends the combatant's record, the new options `false`, and its `friendship_exp`. The reply carries no roster row, so the capture takes the breakdown off the combatant its request named, and sets the Affinity.
- `mentalclinic/get_counseling_reward` claims a scenario's waiting rewards and sends the record again, `true` now.
- `mentalclinic/get_counseling_reward_all` claims every waiting reward of one combatant at once, and answers its `counseling_archive` as `get_counseling_reward` does.
- `mentalclinic/enter_recover_char_counseling` opens the Centre and says nothing of what is dealt.

### How a counseling crosses the wire

**The server is told the counseling after it is played, and is told only the path taken.** This was read off every frame, both ways and pushed ones included, from each `enter_recover_char_counseling` to its `recover_char_counseling`, in all 26 captured counselings (2026-09-22 to 10-27). The client sends nothing in between but `update_boost_speed_idx`. The server sends nothing but its bare `ok` replies, a `session` refresh, and empty `notice_rollings` and `content_locks`. The client deals the scenario and the openers itself; the server never names either before the picks.

Then `recover_char_counseling` sends the scenario (its start component, `story_compo_<combatant>_start_<n>`), the two options picked and the end component the client worked out from their stabilities. That is all the server needs to pay: it answers the result whose tier holds the picks' total, `counseling_result_id`, and the Affinity with it. The opener offered beside the one picked is in no message, and the tab cannot learn it from a capture.

Nothing earlier carries it either. No server frame in any debug capture names a start component, and every key the server sends naming counseling or psychosis is the records, a roster row's breakdown fields, or a battle's. The breakdown row a run's close sends does not predict the scenario: Mika (1039), broken down as `psychosis_1010_1` each time, was dealt scenarios 2, 3, 1, 1, 3 and 3. What the capture cannot rule out is a channel it does not see: it proxies the game server's WebSocket on port 13701 alone, where every `mentalclinic` command goes.

**The deal is neither stored nor sent: a relaunch deals again.** The client deals the scenario and the openers on entering counseling, keeps the deal nowhere, and sends nothing of it until the counseling's own request. Relaunching the game at the counseling screen deals a new scenario and pair; the maintainer has since seen it change that way. Three relaunches at Hilde's (30113) counseling on 2026-11-03 dealt the same scenario and openers each time, with the capture (`websocket_debug_20261103_221250`) showing only bare `ok` replies to each `enter_recover_char_counseling`; that was her last scenario not yet played, which settled the scenario, and the same openers three times were chance.

A combatant whose roster row carries a `psychosis_id` awaits counseling. It stays set between logins: on 2026-10-21 three combatants broken down in the afternoon were still so at the evening's login.

### The breakdown gauge

**A breakdown is a gauge filling, not a roll.** The game calls the state it leaves a combatant in, awaiting counseling, **Deep Trauma**; a Breakdown in its own words is the in-run one (stress reaching 50 in a battle). These docs and the code say breakdown for the first. Each combatant's roster row carries the gauge:

| Field | What it is |
| ----- | ---------- |
| `psychosis_exp` | the gauge, 0 to 10000. A Chaos run's close that takes it to 10000 breaks the combatant down |
| `psychosis_exp_today` | what the gauge gained on the day `psychosis_day_id` names |
| `psychosis_day_id` | the day of the last gain: the game's day number, turning at the daily reset, 18:00 UTC (`weekly_reset.day_index`); every close that sent one fits it |
| `psychosis_id` | on a login's roster row, set while the combatant awaits counseling (the breakdown it has). The rows a Nightmare Mode entry sends carry it always (a Nightmare-off entry's, never): there it is the combatant's Nightmare penalty in the run (below) |
| `psychosis_recover_price_id` | set with the breakdown, a row of `psychosis_recover_price@psychosis_recover_price` (the cost of the paid recovery) |
| `is_experienced_psychosis` | on a run's member rows: whether the combatant has ever broken down. It is what lets the player turn Nightmare Mode on by hand |

**What a run adds, at its close**, per combatant played:

```
gain = floor(20 x stress_up_value) + 2500 x collapse_experience_count + 10000 x link_crash_experience_count
gain = min(gain, 10000 - psychosis_exp, 10000 - what the day has already added)
psychosis_exp += gain
```

- `stress_up_value` is the stress the combatant took over the run, all of it: healing lowers the stress held (`ego_stress`), never this. Over every capture, a member's held stress fell many times with `stress_up_value` standing still, and no close ever named it below the stress held. So healing and Rest keep a run short of an in-run Breakdown, but take nothing off the gauge; a Shield that blocks all the damage does, as the stress never comes. 20 is the client's `obtain_psychosis_by_stress` (0.2) on the gauge's scale of 100 to a point.
- **Rounded down from the game's own figure**, which carries more places than the two the wire sends, so a gain worked out from the wire is a point off now and then (a few closes in every couple of hundred checked).
- `collapse_experience_count` is the run's in-run Breakdowns, stress reaching the client's `collapse_gauge_max` (50). Each adds 2500, the client's `obtain_psychosis_by_collapse` (25).
- `link_crash_experience_count` counts the run's Link Crashes. **One fills the gauge**, the client's `obtain_psychosis_by_crash` (100). A run made to Link Crash with a nearly empty gauge settled it (2026-12-07): Rei went from 992 to 10000, of which stress (50) and a Breakdown gave 3500.
- The close's `stage_chars` rows carry both counts.
- **Nightmare Mode adds stress, not gauge.** A point of stress weighs the same in or out of it (the three Nightmare-off runs captured, 2026-12-01 and 2026-12-07). What it adds is each member's Nightmare penalty, the client's `psychosis` table under the member's `psychosis_id`: a trigger that raises that combatant's stress, such as 4 Stress each time it equips Equipment, or 2 when a battle opens on 3 or more monsters. The game's help calls Nightmare Mode "enhanced penalties", and turns it on by itself when a member enters awaiting counseling. How much stress a penalty adds in a run depends on the run; three Nightmare-off runs are too few to put a number on it.
- A loss adds nothing of its own: in the three lost runs captured, the members without a Link Crash gained exactly the above.
- A counseling (`mentalclinic/recover_char_counseling`) sets the gauge back to 0, and leaves the day's gain as it is.
- **A day adds no more than 10000**, the client's `obtain_psychosis_day_limit` (100). One awaiting counseling is full, so a run gains it nothing. Counseled the same day, it fills again only as far as the day has left: having gained something on the way to its breakdown, it can never reach 10000 again that day. So a combatant breaks down at most once a day. Mika broke down twice on consecutive game days (2026-10-20 and 21); the second filled the day's gain to exactly 10000.

**The evidence.** Carried from each reading through every run captured from 2026-09-07 (when the closes began sending the counts) to 2026-12-06, the rule puts every breakdown at the close that sent it (33) and none at any other (261), and gives the next reading exactly in 286 of 292. Of the six it misses, three are a run still open at a reading, which adds nothing until it closes, and three follow two to five days without a capture. The client's `psychosis_probability` (30) plays no part in any of it.

**The capture moves the gauge at each close** (`_gauge_after`), since the close itself restates it only for a combatant it broke down (`psychosis_chars`), and the rest only at the next login. It does so for a run it is following (one it saw open, or took up from the capture before), and sets the gauge to 0 at a counseling. Replaying each capture holding a close and holding its roster to the next login's: 237 of 257 members exact, 13 a point off (the rounding above), 6 after days without a capture, and 1 counseled after that login.

**How far off a breakdown is** is `(10000 - psychosis_exp) / 20` points of stress more, an in-run Breakdown taking 125 of them at once. In runs, it depends on the run: a combatant's run added from 0 to 7443 (Mika, 55 runs), and over all 294 member-runs the median was 644 and the mean 1243.

### A filed run's members

**The capture files each Chaos run's members' stress** with the run (`Addon._note_chaos`, `_run_stress`), under `stress` in `snapshots/chaos_runs/runs.json.gz`: `{res_id: [stress_up_value, collapse_experience_count, link_crash_experience_count]}` off the close's `stage_chars`, the stress rounded to two places. A member the close names without its stress is left out.

A run filed before the capture kept it has no `stress`. `docs/chaos_runs_stress.py` gives it one from the debug capture that saw its close, loose in the snapshots folder or in its archive, matching the run's `closed` to the close's `service_server_time`. Without `--write` it says how many it would give; with it, it writes the file as the capture does, through a copy held to the runs before it, keeping the old file as `runs.json.gz.bak`. Run it with no capture running: a capture holds the runs in memory and writes them whole at its next close, dropping what the script added.

```
python docs/chaos_runs_stress.py --write
```

## What the tab counts

- **Completed** is the options picked, claimed or not, against the twelve a scenario has, or a short one's six.
- **A reward waiting**: an option picked and not claimed, a scenario played whose record is not claimed, or all three claimed without the set's. The combatant's count goes orange, its row in the list too, and its options waiting are orange on their cards.
- **Left to earn**: the options not picked, the scenarios not played, and the set's reward while not taken.
- A combatant awaiting counseling is red in the list, and its status line says so. **One newly broken down is selected**: a refresh finding a combatant awaiting that was not at the last one shows it, the first by name where a run broke down two.
- A combatant held whom the client gives no counseling is listed with `-`.
- **Stress left** is the stress a combatant may still take before a run's close breaks it down, `(10000 - psychosis_exp) / 20` rounded up (`epione.stress_left`): a part of a point still counts. 0 while it awaits counseling; `-` with no gauge on its roster row.
- **Apx. runs** is the runs at the combatant's average before one fills the gauge, rounded up, the one that fills it counted (`epione.runs_left`). The average is over the filed runs that keep the combatant's stress (above) and were neither lost nor left, 20 a stress and 2500 an in-run Breakdown (`epione.average_gains`). A Link Crash is left out, as the column assumes runs that succeed; so is a lost run, which ends in one. 0 while awaiting counseling; `-` with no such run filed. The heading's tip says what it assumes (`views.epione.RUNS_TIP`).

## The whiffs

**A whiff is a counseling offering nothing new**: both offered openers picked, with both their follow-ups. A counseling offering an opener with a follow-up left picks one, and every such counseling takes one follow-up off its opener, so a scenario takes exactly as many productive counselings as it has follow-ups left. What a pick changes is how many whiffs come before them. A follow-up's own choice changes nothing there: either takes one off the same opener. So it goes to the better cure.

The state of a scenario is each opener's follow-ups left, `(2, 1, 0, 2)`. With `w` the chance a counseling offers only openers with none left, and the pairs it may offer each as likely:

```
E(left) = (w + sum over the other pairs of chance * min(E(left after picking either))) / (1 - w)
E(nothing left) = 0
```

`epione.whiffs_to_come` solves it, memoised over the 81 states; `check_epione` holds it to a value iteration over all of them. Each offered card says `E` after picking it, and the fewer is the pick. Between two leaving as many, the one whose best new follow-up cures more; then the one not yet picked itself. Offered two with nothing left, the pick is the pair curing most.

**The count is per scenario.** Which scenario a counseling plays is the game's, and a finished scenario's counselings are whiffs whatever is picked, so nothing chosen in one scenario moves another's.

### Which openers come together

**The tab takes a counseling to offer one opener of each side**, four pairs each as likely (`epione.PAIRING`, `ONE_PER_SIDE`): the client files two openers under the left button and two under the right, and nothing else says how the two are dealt. `ANY_TWO`, any two of the four, is the other reading, six pairs; it changes the counts and lets a card mark replace any earlier one instead of its side's. The maintainer has not yet seen which: two openers of one side offered together would settle it for `ANY_TWO`.

### A scenario of two openers

Ethea's (30142), on build 229, are the first: one opener a side, so both are offered every time and there is nothing to mark (`epione.only_pair`). No counseling of one whiffs while an option is left, and four show all of it. Its two cards share the row's width, the first of each side; the pick is green from the start and ends on `Pick this`, or once every option is picked on the best cure. The reader keeps a scenario of either shape and leaves any other out (`game_client.COUNSELING_SHAPES`), which leaves its combatant without counseling on the tab: `check_epione` holds it to every scenario the installed client files.

## The tab

The list (`Combatant`, `Completed`, `Stress left`, `Apx. runs`) sorts by any heading, the gauge's columns the nearest a breakdown first; a letter jumps to a name. Each column is as wide as its widest heading or value (`EpioneTab._fit_columns`). To its right, the selected combatant's name and count, its status (awaiting counseling, Crystals left to earn, what waits to be claimed) and how to use the cards. Under it a row per scenario: its title in the same face, its options picked against its total, the line it opens on, then four cards (two for a scenario of two openers), the two left-button openers and, past a wider gap, the two right-button ones. A card opens on its opener's label, large and centred, with its words centred under it; then each follow-up, the cure its path gives before its label and its words on the line under. A cure is coloured by the Affinity its tier pays, best first: green, yellow, red, grey (90-110, 80-89, 70-79 and below 70 on build 133). Picked options are dimmed; options whose reward waits are orange.

Clicking a card marks its opener offered, taking its side's mark from the other opener on that side; clicking it again unmarks it. Once one each side is marked, both cards end on their whiffs to come, the pick green with its follow-up. A combatant changing, or its options picked moving, unmarks them: the next counseling deals anew.
