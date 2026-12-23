---
name: release
description: Cut a release — refresh the season estimate from the Chaos runs, bump the version, close the CHANGELOG section, and write the release notes for players into .old/. Invoked by hand only. Anything typed after the command is read as part of the request, such as a version number, a theme for the release name or a step to skip.
disable-model-invocation: true
---

# Release

**Invoked by hand, never on inference.** A release is a judgement about what shipped, so nothing here starts because one seems due.

**Read what was typed after the command before starting.** It is part of the request, not a comment — a version number, a release name, a step to skip, a section to leave alone. Say which of the steps below it changes, then run the rest as written. Where no version is given, ask; do not infer one from the last tag.

The writing rules are `docs/repo_conventions.md`'s. This skill carries the ones that decide most cases, and names the section holding the rest where it needs them.

## Order

1. Read the maintainer's edits to the last release, and ask what they leave unclear — see below. Asking first lets the answers arrive while the audit runs.
2. Chaos runs — whether what a run pays has moved, and what the build cannot write itself. See below.
3. The client's facts — `python docs/client_tables.py --ship --audit`, and review its diff: `game_data/from_client.py` and the `# client-based` lines of `game_data`'s own tables are what a player sees whose client the program cannot read (`docs/client_data.md`). A launch from source and the build run it too; what the audit lists is the maintainer's to settle before the release.
4. Doc audit, `/craft:doc-audit`, which reads `.claude/overlays/doc-audit.md`. At minimum, the sweeps. It comes before the CHANGELOG pass because it moves facts between files: run after, it would audit prose you have just rewritten.
5. CHANGELOG pass — accuracy, then register.
6. `version.py` — the version, `RELEASED_ON` (today, UTC) and `RELEASED_IN` (the Galactic Disaster season live today) — and the section header: `## [X.Y.Z] - <short release name>`, no date. The name is one or two themes, not a list. The two `RELEASED_` lines are what tell a player's program how stale its shipped Chaos figures have grown (`chaos_estimate.staleness`), so they move with every release, even one that measured nothing.
7. `.old/RELEASE_NOTES_<X.Y.Z>.md` — a different document, see below — and `.old/CHANGELOG_<X.Y.Z>.md`, the section as delivered, which the next release diffs against (*The maintainer's edits*).
8. `python checks/run_all.py`, then commit.

## The maintainer's edits

What the last release produced, the maintainer edited, and those edits calibrate this release better than any rule below. For the last version, `.old/` holds:

- `.old/CHANGELOG_<X.Y.Z>.md`: its CHANGELOG section as this skill delivered it. Diffed against the repo's section, it shows the maintainer's edits.
- `.old/RELEASE_NOTES_<X.Y.Z>.md`: its release notes as delivered, where the maintainer kept them.
- A `_with_notes` sibling of either: the maintainer's revision, with each edit and cut explained. A CHANGELOG without one was edited in place, unexplained.

Read the older versions' files too. An edit pass can stop partway, and the commit that carries it says where; a section left alone is not an endorsement of it. Where an edit's intent or degree is unclear — a one-off or a rule, how far to take it — ask. The maintainer welcomes those questions, notes or no notes.

## Chaos runs

Run `python docs/chaos_runs.py --ship`, and read what it prints. `--ship` writes the newest season's `SHIPPED` entry in `Vribbels/chaos_estimate.py` between its `# chaos-runs block` markers, and `docs/client_tables.py --ship` the season's client-read terms in `SEASON_ESTIMATE` (`Vribbels/views/checklist.py`) between its `# client-season block` markers; the build runs both. What is left to judge:

- **`The Checklist's built-in figures`** are what `--ship` wrote: each part's bosses as its latest cleared run paid them, and each mark's amount and its count per whole run, all read back to base at each run's own amplification nodes, beside the season's `flat` bosses, which no node raises, and the client's whole node tree by part. Bosses are keyed by their place in the run, 1 to 3, not their floor (`chaos_estimate.boss_places`), so a new map's keys match the old one's. A part the entry lacks was never captured, and borrows its neighbour's in the program; the written comment says so. An entry without markers is the maintainer's, and `--ship` leaves it. A `flat` place the block carries over from the entry it borrows wants checking on a new map: a boss that pays the same at every node count is one, and the report flags a third boss not paying 60.
- **`From one season to the next`**, and the steps it shows between parts and game versions where one shows a possible shift (`STEPS`), say whether a set amount or a mark's rate moved, and with what. A moved amount is a CHANGELOG line only where the estimate moved with it. Where a part and a version changed together, a capture on the far side of either settles which; `too few` is too few fights or runs to say.
- **`Mark rates over N whole run(s)`**, its `shift over time` column, flags a shift in a mark's rate, dated. A shift inside a known event that raised the rates is not one: add the event's window to `chaos_estimate.RATE_EVENTS` and run again.
- **A run with no season** paid a currency `CURRENCY` does not hold, cleared before any Great Rift standings were read. Add the id.
- **`filled `missed` for whole lost runs`** names the lost runs it priced itself. A `!` line where your own `missed` disagrees with the loss wants one of the two corrected.
- **A new season wants its own `SEASON_ESTIMATE` entry**, its `days` and weekly terms hand-counted (`past_plans/seasonal_shop.md`), with an empty `# client-season block` pair for the rest, which `client_tables.py --ship` fills and says so; it names a season the client holds and the table lacks. What a run pays is `SHIPPED`'s.

Commit `docs/chaos_runs.tsv` with the estimate.

## CHANGELOG pass

**Accuracy first.** Every entry describes the shipped build, not the intent at the time it was written. An entry whose feature changed later in the cycle is wrong, and nothing will have flagged it.

Then the register: user-facing terminology, engineer-facing grammar (`docs/repo_conventions.md`, *Who reads what*). The CHANGELOG is written for a player who wants the smaller changes too, not for a maintainer. Cut, in this order of frequency:

- **Anything that argues.** A figure defending a decision, worth-it framing, the reason an alternative was rejected. These documents notify; they never persuade. This applies to the CHANGELOG as much as to the notes.
- **Internal mechanism a user cannot act on**, such as "three pixels short per shop product and Tk clipped the difference", and the explanation of a reading: "a late line with all three small was held back by the game itself".
- **Words.** Default to one line per entry. Most changes need no more. Wordy means slow to absorb as much as long: an entry carrying several things becomes a headline with its parts under it, even where that adds words, and prose is not required. The maintainer's own before and after is in `docs/repo_conventions.md`, *Who reads what*.
- **Shape.** Read each surviving entry once more for structure, not length. It names the tab, the subject and what changed (`Checklist: Simulation Challenges tracks wins as they happen.`), the tab left off under a tab's group. It has one verb, no clause stacked in front of the subject, and no chain of which/where. Short sentences instead of complex sentences.
- **Where something is, when opening the program shows it** — a new tab's place in the tab bar.
- **The program's word where the game has one.** Check `CLAUDE.md` § Naming, and check the game's own screens for anything it does not cover. Where the game names a thing nowhere recognisable, describe it instead of inventing a name.

The release-notes calls below apply here too, and the maintainer's edits have made each of them:

- a step the player must take, given whole;
- the player's word ("player count", not "field");
- a source, linked;
- an estimate saying what it assumes ("one Chaos run a day") rather than when the program shows it.

**An entry earns its place if someone who did not know about the change would be confused, or would act differently**, whatever the size of the edit. The commit history is the complete record, so nothing is kept here merely to be thorough.

**State what the program does now; the section heading says it changed.** Where that alone would not say which thing moved, fold the contrast into the statement ("counts the runs you have taken, not the ones left"). Grep the section for `used to` and `previously`.

The rest, with examples, is in `docs/repo_conventions.md`, *`CHANGELOG.md` — Keep a Changelog format*.

**Read the section as a whole before tightening its entries.** Most of what a pass can win is structural, and none of it is visible one entry at a time:

- **Entries that generalise together.** A popup resized, a tick glyph swapped, a dialog respaced, a tooltip recoloured — four entries and one line. Over any run of small visual changes, ask in order: is it purely visual; would missing it cause a mistake; do the specifics help anyone use the program (`docs/repo_conventions.md`, *Who reads what*). A first pass that tightened each one separately still left four.
- **Entries that group under a tab.** Three or more naming the same tab become a parent with sub-bullets.
- **Bold that has stopped marking anything.** Count the bolded leads against the entries: near 1:1 in a `Fixed` section means the bold is decoration.
- **Entries that should not exist.** A settings-file shape, a build fix caught before release, churn inside a feature the last release called unfinished, and a FIX to anything this release adds — that is the Added entry not having been true yet. Check a `Fixed` entry's feature against the last release's own CHANGELOG section before keeping it: the Seasonal Shop's purchase count read as a fix and was inside shelves new that release.

**Then check each surviving entry states the whole fix.** Tightening is where half a claim goes missing: a guard against both a typed `1e9` and a typed `abc` reads as one or the other unless the line is written to cover both.

Verify by diffing the bolded lead of every entry before and after, and name each delta. A rewrite that silently loses an entry looks exactly like a rewrite that tightened one.

## Release notes

**Not a shorter CHANGELOG.** It is what a player installing this version is told. Written straight to `.old/RELEASE_NOTES_<X.Y.Z>.md`, never the repo root. The maintainer pastes it into the GitHub release, then deletes it or keeps a `_with_notes` revision beside it. It always links the CHANGELOG — that link is what licenses every cut.

**Cut an entry when any of these is true**: it has little practical effect; anyone opening the tab meets it at once; it is common knowledge for this audience; only someone who never saw the bug is affected; it is too minor to be news.

**Two things override a cut**: an exception with no visible reason, which reads as broken, and a change that invites a wrong conclusion, where the line says what it does not do. `docs/repo_conventions.md`, *Release notes — what a player is told*, has an example of each, and the layout.

Expect most entries not to survive, and expect `Fixed` and `Changed` to come out empty or nearly so. That is the normal shape of this document, not a sign of a missed step.

The judgement calls worth slowing down for:

- **Is it unmissable, or merely visible?** Unmissable goes. A player meets a `Delete Archive` button by opening the panel; they do not meet a behaviour that only shows in one state.
- **Does the absence of something read as broken?** One case behaving unlike every comparable case, with nothing on screen explaining it, earns a line. Apply strictly.
- **Could this be over-read?** Say what the change does not do. That is what the relaunch line is for.
- **Does the player have to DO something for it to work?** Then give the steps whole — what to open, how far, how often: open a banner's Rescue Records while capturing, go to its last page, and do it for every banner. Name the way in for someone whose data is elsewhere, such as an import.
- **Would a player ever notice it?** A guarantee they cannot observe ("your own readings always win") is implementation, however true.
- **Is it a fix to something they never had?** A fix inside a feature this release adds, or one the last release called unfinished, is news to nobody installing.
- **Is it the player's word?** "Player count", not "field size"; an event family's internal name ("Love events") is not what the game shows. Where unsure what the game calls it, say it generally ("more events") and ask, saying what the thing is — the maintainer then chooses the game's name or keeps it general.
- **Is it what they will see?** For a change in SPEED, "arrive faster", not "arrive as they happen": say the effect, not an absolute the next slow line disproves. A change in WHEN something updates, on the event rather than at the next capture, is "as they happen".

- **Is it a small feature the UI already makes obvious?** Name it anyway, in a word or two ("Level filter"), where a player would find it useful. Cut one only few players need, the more so when the UI already shouts about it: `Delete Certificate`, red, large and explained beside itself.
- **Did one block's elements move, go and reorder at once?** Then one line sends the player to look ("UI changes: Combatants tab."), so the loud changes do not hide a quiet one -- a new column in an already busy list beside a reworked panel. Padding, font and panel sizes never earn it; elements changing place do.

Write what survives tab first; a panel can come later. Every section groups its lines under bold tab mini headers. Group by tab, order by importance inside each group, and fold lines about one thing into one bullet — a column and its tooltip. Two short sentences read better than one long one. Where the release asks something of players, such as sharing data, ask it in the maintainer's own voice. A tiny sprinkle of whimsy at the top, and none in the entries.

## Verifying

- Entry counts per section, CHANGELOG against release notes, with every difference named and intended.
- `version.py` matches the new section header.
- `run_all.py` green, including `check_repo_root.py` — it fails both ways, and a new root file needs an allowlist line while a gitignored one must NOT have one.

## Related

- `docs/repo_conventions.md` — the CHANGELOG and release-notes rules this follows.
- `.claude/overlays/doc-audit.md` — what the kit's `craft:doc-audit` needs to know about this repo; step 4.
- `docs/chaos_runs.py` — step 2.
- `docs/client_tables.py --ship` — step 3.
